# -*- coding: utf-8 -*-
"""Target scanners: Standard, XRay (direct collision), BBox, and BEllipse."""

from smart_sight.math.collision import collide_vehicles, get_visible_vehicles
from smart_sight.math.geometry import UnitBoundingBox, UnitBoundingEllipsoid, transform_segment_to_unit_box
from smart_sight.math.vectors import vec_add, vec_normalise, vec_scale, vec_xyz
from smart_sight.scanner.bounds import get_cached_vehicle_local_bounds, get_vehicle_world_to_local
from smart_sight.scanner.vehicle_info import is_vehicle


def _default_target():
    import BigWorld
    return BigWorld.target()


def get_world_scan_segment(max_distance=720.0):
    """Return (scan_start, scan_stop) along active aiming reticle ray."""
    import BigWorld
    import AvatarInputHandler.cameras as cameras

    aim_offset = (0.0, 0.0)
    player = BigWorld.player()
    if player is not None:
        aih = getattr(player, 'inputHandler', None)
        ctrl = getattr(aih, 'ctrl', None) if aih is not None else None
        if ctrl is not None and hasattr(ctrl, '_aimOffset'):
            offset = ctrl._aimOffset
            aim_offset = (float(offset[0]), float(offset[1]))

    scan_dir, scan_start = cameras.getWorldRayAndPoint(*aim_offset)
    unit_dir = vec_normalise(scan_dir, template=scan_start)
    scan_stop = vec_add(scan_start, vec_scale(unit_dir, max_distance, template=scan_start), template=scan_start)
    return scan_start, scan_stop


def filter_candidates_near_ray(entities, scan_start, scan_stop, max_radius=15.0):
    """Fast 6-float broad-phase culling: keep entities within max_radius of ray segment."""
    if not entities:
        return []
    sx, sy, sz = vec_xyz(scan_start)
    ex, ey, ez = vec_xyz(scan_stop)
    dx = ex - sx
    dy = ey - sy
    dz = ez - sz
    seg_len_sqr = dx * dx + dy * dy + dz * dz
    if seg_len_sqr <= 1e-12:
        return list(entities)

    inv_seg_len = 1.0 / (seg_len_sqr ** 0.5)
    ux = dx * inv_seg_len
    uy = dy * inv_seg_len
    uz = dz * inv_seg_len
    seg_len = seg_len_sqr * inv_seg_len
    rad = float(max_radius)
    rad_sqr = rad * rad
    min_t = -rad
    max_t = seg_len + rad

    result = []
    for entity in entities:
        pos = getattr(entity, 'position', None)
        if pos is None:
            result.append(entity)
            continue
        px, py, pz = vec_xyz(pos)
        vx = px - sx
        vy = py - sy
        vz = pz - sz
        t = vx * ux + vy * uy + vz * uz
        if t < min_t or t > max_t:
            continue
        cx = vx - ux * t
        cy = vy - uy * t
        cz = vz - uz * t
        if (cx * cx + cy * cy + cz * cz) <= rad_sqr:
            result.append(entity)
    return result


class BaseTargetScanner(object):
    __slots__ = ('filter_id', 'filter_vehicle')

    def __init__(self, filter_id=None, filter_vehicle=None):
        self.filter_id = filter_id
        self.filter_vehicle = filter_vehicle


class StandardScanner(BaseTargetScanner):
    """Returns BigWorld.target() if it is a valid vehicle passing filters."""

    __slots__ = ('_target_fn',)

    def __init__(self, filter_id=None, filter_vehicle=None, target_fn=None):
        super(StandardScanner, self).__init__(filter_id, filter_vehicle)
        self._target_fn = target_fn or _default_target

    def get_target(self):
        target = self._target_fn()
        if is_vehicle(target):
            if self.filter_id is None or self.filter_id(target.id):
                if self.filter_vehicle is None or self.filter_vehicle(target):
                    return target
        return None


class _AdvancedScanner(BaseTargetScanner):
    __slots__ = ('max_distance', 'skip_player', '_ray_fn', '_entities_fn')

    def __init__(self, filter_id=None, filter_vehicle=None, max_distance=720.0,
                 skip_player=True, ray_fn=None, entities_fn=None):
        super(_AdvancedScanner, self).__init__(filter_id, filter_vehicle)
        self.max_distance = float(max_distance)
        self.skip_player = bool(skip_player)
        self._ray_fn = ray_fn
        self._entities_fn = entities_fn

    def _get_scan_segment(self):
        if self._ray_fn is not None:
            return self._ray_fn(self.max_distance)
        return get_world_scan_segment(self.max_distance)

    def _get_entities(self, entities=None):
        if entities is not None:
            return entities
        if self._entities_fn is not None:
            return self._entities_fn(self.filter_id, self.filter_vehicle, self.skip_player)
        return get_visible_vehicles(self.filter_id, self.filter_vehicle, self.skip_player)


class XRayScanner(_AdvancedScanner):
    """Raycasts visible enemy collision meshes (sees through destructibles/terrain)."""

    __slots__ = ('skip_gun', '_collide_fn')

    def __init__(self, filter_id=None, filter_vehicle=None, max_distance=720.0,
                 skip_gun=False, skip_player=True, ray_fn=None, entities_fn=None, collide_fn=None):
        super(XRayScanner, self).__init__(
            filter_id, filter_vehicle, max_distance, skip_player, ray_fn=ray_fn, entities_fn=entities_fn
        )
        self.skip_gun = bool(skip_gun)
        self._collide_fn = collide_fn or collide_vehicles

    def get_target(self, entities=None, scan_segment=None):
        scan_start, scan_stop = scan_segment if scan_segment is not None else self._get_scan_segment()
        candidates = self._get_entities(entities)
        if not candidates:
            return None
        hit = self._collide_fn(candidates, scan_start, scan_stop, skip_gun=self.skip_gun)
        return hit[1] if hit is not None else None


class _BoundingScanner(_AdvancedScanner):
    __slots__ = ('bounds_scalar', '_bounds_fn', '_inv_matrix_fn', '_shape')

    _SHAPE_CLS = None

    def __init__(self, filter_id=None, filter_vehicle=None, max_distance=720.0,
                 bounds_scalar=2.5, skip_player=True, ray_fn=None, entities_fn=None,
                 bounds_fn=None, inv_matrix_fn=None):
        super(_BoundingScanner, self).__init__(
            filter_id, filter_vehicle, max_distance, skip_player, ray_fn=ray_fn, entities_fn=entities_fn
        )
        self.bounds_scalar = float(bounds_scalar)
        self._bounds_fn = bounds_fn or get_cached_vehicle_local_bounds
        self._inv_matrix_fn = inv_matrix_fn or get_vehicle_world_to_local
        self._shape = self._SHAPE_CLS()

    def get_targets(self, entities=None, scan_segment=None):
        scan_start, scan_stop = scan_segment if scan_segment is not None else self._get_scan_segment()
        candidates = self._get_entities(entities)
        matched = []
        for entity in candidates:
            bounds = self._bounds_fn(entity)
            if bounds is None:
                continue
            world_to_local = self._inv_matrix_fn(entity)
            unit_seg = transform_segment_to_unit_box(
                scan_start, scan_stop, bounds[0], bounds[1], world_to_local, self.bounds_scalar
            )
            if unit_seg is not None and self._shape.collision_segment(unit_seg[0], unit_seg[1]):
                matched.append(entity)
        return matched

    def get_target(self, entities=None, scan_segment=None):
        targets = self.get_targets(entities, scan_segment=scan_segment)
        return targets[0] if len(targets) == 1 else None


class BBoxScanner(_BoundingScanner):
    """Detects vehicles whose scaled 3D bounding box intersects the aiming ray."""

    __slots__ = ()
    _SHAPE_CLS = UnitBoundingBox


class BEllipseScanner(_BoundingScanner):
    """Detects vehicles whose scaled inscribed 3D ellipsoid intersects the aiming ray."""

    __slots__ = ()
    _SHAPE_CLS = UnitBoundingEllipsoid
