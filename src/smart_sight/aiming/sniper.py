# -*- coding: utf-8 -*-
"""Sniper mode aim correction (manual 3D distance lock and target distance projection)."""

from smart_sight.math.vectors import (
    vec_add,
    vec_dist,
    vec_dist_sqr,
    vec_length,
    vec_normalise,
    vec_scale,
    vec_sub,
)


class SniperAimCorrection(object):
    """Projects sniper camera ray to manual or target 3D distance."""

    def __init__(
        self,
        enabled=True,
        manual_enabled=True,
        target_enabled=True,
        fix_gun_marker=True,
        min_distance=10.0,
        max_distance=720.0
    ):
        self.enabled = bool(enabled)
        self.manual_enabled = bool(manual_enabled)
        self.target_enabled = bool(target_enabled)
        self.fix_gun_marker = bool(fix_gun_marker)
        self.min_distance = float(min_distance)
        self.max_distance = float(max_distance)
        self.manual_distance = None

    @property
    def is_manual_active(self):
        return self.manual_enabled and self.manual_distance is not None

    def has_active_correction(self, target_info=None, player_pos=None, now=None):
        if not self.enabled or not self.fix_gun_marker:
            return False
        if self.is_manual_active:
            return True
        return self._get_valid_target_pos(target_info, player_pos, now) is not None

    def lock_manual_distance(self, shot_point, scan_point):
        """Lock 3D distance from sniper camera origin (scan_point) to shot_point."""
        if not self.manual_enabled or shot_point is None or scan_point is None:
            return None
        self.manual_distance = vec_dist(shot_point, scan_point)
        return self.manual_distance

    def unlock_manual_distance(self):
        if self.manual_distance is None:
            return False
        self.manual_distance = None
        return True

    def _get_valid_target_pos(self, target_info, player_pos, now):
        if not self.target_enabled or target_info is None or target_info.is_expired(now):
            return None
        target_pos = target_info.get_position()
        if target_pos is None:
            return None
        dist_3d = vec_dist(target_pos, player_pos) if player_pos is not None else target_info.get_distance()
        if dist_3d is None or not (self.min_distance <= dist_3d <= self.max_distance):
            return None
        return target_pos

    def correct_shot_point(
        self,
        shot_point,
        scan_ray,
        scan_point,
        target_info=None,
        player_pos=None,
        reticle_target=None,
        now=None
    ):
        """Return corrected shot point along normalized sniper ray from scan_point."""
        if not self.enabled or shot_point is None or scan_ray is None or scan_point is None:
            return shot_point

        if vec_length(scan_ray) <= 1e-6:
            return shot_point
        unit_ray = vec_normalise(scan_ray, template=shot_point)

        if self.manual_enabled and self.manual_distance is not None:
            return vec_add(
                scan_point,
                vec_scale(unit_ray, self.manual_distance, template=shot_point),
                template=shot_point
            )

        if self.target_enabled and target_info is not None and not target_info.is_expired(now):
            if reticle_target is None or getattr(reticle_target, 'id', None) != target_info.vehicle_id:
                target_pos = self._get_valid_target_pos(target_info, player_pos, now)
                if target_pos is not None:
                    dist_from_cam = vec_dist(scan_point, target_pos)
                    return vec_add(
                        scan_point,
                        vec_scale(unit_ray, dist_from_cam, template=shot_point),
                        template=shot_point
                    )

        return shot_point

    def get_gun_marker_collision_point(
        self,
        start,
        end,
        scan_point,
        target_info=None,
        player_pos=None,
        now=None
    ):
        """Intersect trajectory segment [start, end] with virtual sphere around scan_point."""
        if not self.enabled or not self.fix_gun_marker or scan_point is None:
            return None

        distance = None
        if self.manual_enabled and self.manual_distance is not None:
            distance = self.manual_distance
        else:
            target_pos = self._get_valid_target_pos(target_info, player_pos, now)
            if target_pos is not None:
                distance = vec_dist(scan_point, target_pos)

        if distance is None:
            return None

        d_start_sqr = vec_dist_sqr(scan_point, start)
        d_end_sqr = vec_dist_sqr(scan_point, end)
        target_sqr = distance * distance
        if not (d_start_sqr <= target_sqr <= d_end_sqr):
            return None

        d_start = vec_dist(scan_point, start)
        d_end = vec_dist(scan_point, end)
        denom = d_end - d_start
        if abs(denom) <= 1e-6:
            return start
        t = (distance - d_start) / denom
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0

        seg = vec_sub(end, start, template=start)
        return vec_add(start, vec_scale(seg, t, template=start), template=start)
