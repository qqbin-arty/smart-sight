# -*- coding: utf-8 -*-
"""Target tracker for capturing enemy vehicle under reticle with expiry and events."""

from smart_sight.math.collision import get_visible_vehicles
from smart_sight.math.vehicle import DEFAULT_VEHICLE_HEIGHT, get_vehicle_height, get_vehicle_height_vector
from smart_sight.scanner.scanners import (
    BEllipseScanner,
    BBoxScanner,
    StandardScanner,
    XRayScanner,
    filter_candidates_near_ray,
    get_world_scan_segment,
)
from smart_sight.scanner.target_info import TargetInfo
from smart_sight.scanner.vehicle_info import get_vehicle_short_name, is_alive_vehicle, is_enemy_vehicle


def _default_time():
    import BigWorld
    return BigWorld.time()


def _default_target():
    import BigWorld
    return BigWorld.target()


def _default_entity(entity_id):
    import BigWorld
    return BigWorld.entity(entity_id)


class SimpleTargetTracker(object):
    """Tracks enemy vehicle currently or recently targeted under the cursor."""

    def __init__(
        self,
        expiry_timeout=10.0,
        default_height=DEFAULT_VEHICLE_HEIGHT,
        time_fn=None,
        target_fn=None,
        entity_fn=None,
        enemy_filter=None,
        alive_filter=None,
        height_fn=None,
        height_vec_fn=None,
        name_fn=None
    ):
        self.expiry_timeout = float(expiry_timeout)
        self.default_height = float(default_height)
        self._time_fn = time_fn or _default_time
        self._target_fn = target_fn or _default_target
        self._entity_fn = entity_fn or _default_entity
        self._enemy_filter = enemy_filter or is_enemy_vehicle
        self._alive_filter = alive_filter or is_alive_vehicle
        self._height_fn = height_fn
        self._height_vec_fn = height_vec_fn or get_vehicle_height_vector
        self._name_fn = name_fn or get_vehicle_short_name
        self._current = None

    @property
    def current_target(self):
        if self._current is not None and self._current.is_expired(self._time_fn()):
            self._current = None
        return self._current

    def _compute_height(self, target):
        if self._height_fn is not None:
            return self._height_fn(target)
        return get_vehicle_height(target, default_height=self.default_height)

    def update(self):
        """Refresh target lock from current reticle target. Returns (TargetInfo, event)."""
        now = self._time_fn()
        target = self._target_fn()

        if target is not None and self._alive_filter(target) and self._enemy_filter(target.id, target):
            if self._current is not None and self._current.vehicle_id == target.id:
                self._current.refresh_lock(now, target)
                return self._current, None

            height = self._compute_height(target)
            height_vec = self._height_vec_fn(target, height)
            short_name = self._name_fn(target.id, target)
            self._current = TargetInfo(
                vehicle_id=target.id,
                short_name=short_name,
                height=height,
                last_height_vector=height_vec,
                last_position=getattr(target, 'position', None),
                last_lock_time=now,
                expiry_timeout=self.expiry_timeout,
                height_vec_fn=self._height_vec_fn
            )
            return self._current, 'locked'

        if self._current is not None:
            if self._current.is_expired(now):
                self._current = None
                return None, 'expired'
            visible = self._entity_fn(self._current.vehicle_id)
            if visible is not None:
                if not self._alive_filter(visible):
                    self._current = None
                    return None, 'dead'
                pos = getattr(visible, 'position', None)
                if pos is not None:
                    self._current.last_position = pos
                if self._height_vec_fn is not None:
                    self._current.last_height_vector = self._height_vec_fn(visible, self._current.height)

        return self._current, None

    def on_vehicle_death(self, vehicle_id):
        if self._current is not None and self._current.vehicle_id == vehicle_id:
            self._current = None
            return True
        return False

    def clear(self):
        self._current = None


class TargetScanMode(object):
    """Configuration for multi-stage TargetScanner."""

    __slots__ = (
        'use_standard',
        'use_xray',
        'use_bbox',
        'use_beps',
        'max_distance',
        'bounds_scalar',
        'auto_scan_interval',
        'expiry_timeout',
        'relock_timeout',
        'skip_gun',
    )

    def __init__(
        self,
        use_standard=True,
        use_xray=True,
        use_bbox=False,
        use_beps=True,
        max_distance=720.0,
        bounds_scalar=2.5,
        auto_scan_interval=0.04,
        expiry_timeout=6.0,
        relock_timeout=0.16,
        skip_gun=False
    ):
        self.use_standard = bool(use_standard)
        self.use_xray = bool(use_xray)
        self.use_bbox = bool(use_bbox)
        self.use_beps = bool(use_beps)
        self.max_distance = float(max_distance)
        self.bounds_scalar = float(bounds_scalar)
        self.auto_scan_interval = float(auto_scan_interval)
        self.expiry_timeout = float(expiry_timeout)
        self.relock_timeout = float(relock_timeout)
        self.skip_gun = bool(skip_gun)


class TargetScanResult(object):
    """Result of a single scan pass across primary and secondary scanners."""

    NOTHING = 'nothing'
    PRIMARY = 'primary'
    SECONDARY = 'secondary'
    AMBIGUOUS = 'ambiguous'

    __slots__ = ('category', 'target')

    def __init__(self, category, target=None):
        self.category = category
        self.target = target

    @property
    def is_nothing(self):
        return self.category == self.NOTHING

    @property
    def is_primary(self):
        return self.category == self.PRIMARY

    @property
    def is_secondary(self):
        return self.category == self.SECONDARY

    @property
    def is_ambiguous(self):
        return self.category == self.AMBIGUOUS


class TargetScanner(object):
    """Full target scanner orchestrating Standard, XRay, BBox, BEllipse, timeouts, and manual lock."""

    def __init__(
        self,
        scan_mode=None,
        auto_scan_activated=True,
        default_height=DEFAULT_VEHICLE_HEIGHT,
        time_fn=None,
        target_fn=None,
        entity_fn=None,
        entities_fn=None,
        ray_fn=None,
        collide_fn=None,
        bounds_fn=None,
        inv_matrix_fn=None,
        enemy_filter=None,
        alive_filter=None,
        height_fn=None,
        height_vec_fn=None,
        name_fn=None
    ):
        self.scan_mode = scan_mode or TargetScanMode()
        self.auto_scan_activated = bool(auto_scan_activated)
        self.default_height = float(default_height)

        self._time_fn = time_fn or _default_time
        self._entity_fn = entity_fn or _default_entity
        self._entities_fn = entities_fn or get_visible_vehicles
        self._enemy_filter = enemy_filter or (lambda vid: is_enemy_vehicle(vid))
        self._alive_filter = alive_filter or is_alive_vehicle
        self._height_fn = height_fn
        self._height_vec_fn = height_vec_fn or get_vehicle_height_vector
        self._name_fn = name_fn or get_vehicle_short_name

        self._ray_fn = ray_fn
        self._standard = StandardScanner(
            filter_id=self._enemy_filter,
            filter_vehicle=self._alive_filter,
            target_fn=target_fn
        )
        self._xray = XRayScanner(
            filter_id=self._enemy_filter,
            filter_vehicle=self._alive_filter,
            max_distance=self.scan_mode.max_distance,
            skip_gun=self.scan_mode.skip_gun,
            ray_fn=ray_fn,
            entities_fn=self._entities_fn,
            collide_fn=collide_fn
        )
        self._bbox = BBoxScanner(
            filter_id=self._enemy_filter,
            filter_vehicle=self._alive_filter,
            max_distance=self.scan_mode.max_distance,
            bounds_scalar=self.scan_mode.bounds_scalar,
            ray_fn=ray_fn,
            entities_fn=self._entities_fn,
            bounds_fn=bounds_fn,
            inv_matrix_fn=inv_matrix_fn
        )
        self._beps = BEllipseScanner(
            filter_id=self._enemy_filter,
            filter_vehicle=self._alive_filter,
            max_distance=self.scan_mode.max_distance,
            bounds_scalar=self.scan_mode.bounds_scalar,
            ray_fn=ray_fn,
            entities_fn=self._entities_fn,
            bounds_fn=bounds_fn,
            inv_matrix_fn=inv_matrix_fn
        )

        self._current = None

    @property
    def current_target(self):
        if self._current is not None and self._current.is_expired(self._time_fn()):
            self._current = None
        return self._current

    @property
    def is_manual_override(self):
        return self._current is not None and not self._current.is_auto_locked

    def _compute_height(self, target):
        if self._height_fn is not None:
            return self._height_fn(target)
        return get_vehicle_height(target, default_height=self.default_height)

    def _make_target_info(self, target, last_lock_time):
        height = self._compute_height(target)
        height_vec = self._height_vec_fn(target, height)
        short_name = self._name_fn(target.id, target)
        return TargetInfo(
            vehicle_id=target.id,
            short_name=short_name,
            height=height,
            last_height_vector=height_vec,
            last_position=getattr(target, 'position', None),
            last_lock_time=last_lock_time,
            expiry_timeout=self.scan_mode.expiry_timeout,
            height_vec_fn=self._height_vec_fn,
            relock_timeout=self.scan_mode.relock_timeout
        )

    def _perform_scan(self):
        primary_target = self._standard.get_target() if self.scan_mode.use_standard else None

        candidates = None
        scan_segment = None
        if primary_target is None and (self.scan_mode.use_xray or self.scan_mode.use_bbox or self.scan_mode.use_beps):
            candidates = self._entities_fn(self._enemy_filter, self._alive_filter, True)
            if candidates:
                scan_segment = (
                    self._ray_fn(self.scan_mode.max_distance)
                    if self._ray_fn is not None
                    else get_world_scan_segment(self.scan_mode.max_distance)
                )
                broad_radius = max(12.0, 6.0 * self.scan_mode.bounds_scalar)
                candidates = filter_candidates_near_ray(
                    candidates, scan_segment[0], scan_segment[1], max_radius=broad_radius
                )

        if primary_target is None and self.scan_mode.use_xray and candidates:
            primary_target = self._xray.get_target(candidates, scan_segment=scan_segment)

        if primary_target is not None:
            return primary_target, []

        secondary = []
        seen_ids = set()
        if candidates:
            if self.scan_mode.use_bbox:
                for ent in self._bbox.get_targets(candidates, scan_segment=scan_segment):
                    if ent.id not in seen_ids:
                        seen_ids.add(ent.id)
                        secondary.append(ent)
            if self.scan_mode.use_beps:
                for ent in self._beps.get_targets(candidates, scan_segment=scan_segment):
                    if ent.id not in seen_ids:
                        seen_ids.add(ent.id)
                        secondary.append(ent)
        return None, secondary

    def scan_target(self):
        primary, secondary = self._perform_scan()
        if primary is not None:
            return TargetScanResult(TargetScanResult.PRIMARY, primary)
        if len(secondary) == 1:
            return TargetScanResult(TargetScanResult.SECONDARY, secondary[0])
        if secondary:
            return TargetScanResult(TargetScanResult.AMBIGUOUS, None)
        return TargetScanResult(TargetScanResult.NOTHING, None)

    def _refresh_visible_entity(self):
        """Sync live position/height and check death of currently locked target."""
        if self._current is None:
            return None
        visible = self._entity_fn(self._current.vehicle_id)
        if visible is not None:
            if not self._alive_filter(visible):
                self._current = None
                return 'dead'
            pos = getattr(visible, 'position', None)
            if pos is not None:
                self._current.last_position = pos
            if self._height_vec_fn is not None:
                self._current.last_height_vector = self._height_vec_fn(visible, self._current.height)
        return None

    def update(self):
        """Run one scanner tick. Returns (TargetInfo or None, event_or_None)."""
        now = self._time_fn()

        if self._current is not None and self._current.is_expired(now):
            self._current = None
            expired_event = 'expired'
        else:
            expired_event = None

        if self.is_manual_override:
            death_event = self._refresh_visible_entity()
            if death_event == 'dead':
                return None, 'dead'
            return self._current, None

        if not self.auto_scan_activated:
            death_event = self._refresh_visible_entity()
            if death_event == 'dead':
                return None, 'dead'
            return self._current, expired_event

        primary, secondary = self._perform_scan()
        if primary is not None:
            if self._current is not None and self._current.vehicle_id == primary.id:
                self._current.refresh_lock(now, primary)
                return self._current, None
            self._current = self._make_target_info(primary, last_lock_time=now)
            return self._current, 'locked'

        if len(secondary) == 1:
            sec = secondary[0]
            if self._current is None or self._current.is_expired(now):
                self._current = self._make_target_info(sec, last_lock_time=now)
                return self._current, 'locked'
            if self._current.vehicle_id == sec.id:
                self._current.refresh_lock(now, sec)
                return self._current, None

        death_event = self._refresh_visible_entity()
        if death_event == 'dead':
            return None, 'dead'

        return self._current, expired_event

    def engage_manual_override(self):
        """Manually lock target under ray, or clear manual lock if pointing at empty space."""
        primary, secondary = self._perform_scan()
        if primary is not None:
            self._current = self._make_target_info(primary, last_lock_time=None)
            return self._current, 'manual_locked'
        if len(secondary) == 1:
            self._current = self._make_target_info(secondary[0], last_lock_time=None)
            return self._current, 'manual_locked'
        if not secondary:
            had_target = self._current is not None
            self._current = None
            return None, ('manual_cleared' if had_target else None)
        return self._current, 'ambiguous'

    def disengage_manual_override(self):
        if self._current is not None and not self._current.is_auto_locked:
            self._current = None
            return True
        return False

    def on_vehicle_death(self, vehicle_id):
        if self._current is not None and self._current.vehicle_id == vehicle_id:
            self._current = None
            return True
        return False

    def clear(self):
        self._current = None
