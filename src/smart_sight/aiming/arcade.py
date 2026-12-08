# -*- coding: utf-8 -*-
"""Arcade mode aim correction (manual flat distance lock and target distance projection)."""

from smart_sight.math.vectors import (
    vec_add,
    vec_dist,
    vec_flat_dist,
    vec_flat_dist_sqr,
    vec_flat_length,
    vec_scale,
)


class ArcadeAimCorrection(object):
    """Projects arcade camera ray to manual or target flat distance."""

    def __init__(
        self,
        enabled=True,
        manual_enabled=True,
        target_enabled=True,
        fix_gun_marker=True,
        min_distance=50.0,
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
        return self._get_target_distance_flat(target_info, player_pos, now) is not None

    def lock_manual_distance(self, shot_point, pos_above_vehicle):
        """Lock flat distance from pos_above_vehicle to shot_point."""
        if not self.manual_enabled or shot_point is None or pos_above_vehicle is None:
            return None
        self.manual_distance = vec_flat_dist(pos_above_vehicle, shot_point)
        return self.manual_distance

    def unlock_manual_distance(self):
        if self.manual_distance is None:
            return False
        self.manual_distance = None
        return True

    def _get_target_distance_flat(self, target_info, player_pos, now):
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
        pos_above_vehicle,
        target_info=None,
        player_pos=None,
        reticle_target=None,
        now=None
    ):
        """Return corrected shot point along scan_ray from scan_point."""
        if not self.enabled or shot_point is None or scan_ray is None or scan_point is None:
            return shot_point

        flat_ray_len = vec_flat_length(scan_ray)
        if flat_ray_len <= 1e-6:
            return shot_point

        if self.manual_enabled and self.manual_distance is not None and pos_above_vehicle is not None:
            flat_dist = vec_flat_dist(scan_point, pos_above_vehicle) + self.manual_distance
            return vec_add(
                scan_point,
                vec_scale(scan_ray, flat_dist / flat_ray_len, template=shot_point),
                template=shot_point
            )

        if self.target_enabled and target_info is not None and not target_info.is_expired(now):
            if reticle_target is None or getattr(reticle_target, 'id', None) != target_info.vehicle_id:
                target_pos = self._get_target_distance_flat(target_info, player_pos, now)
                if target_pos is not None:
                    flat_dist = vec_flat_dist(scan_point, target_pos)
                    return vec_add(
                        scan_point,
                        vec_scale(scan_ray, flat_dist / flat_ray_len, template=shot_point),
                        template=shot_point
                    )

        return shot_point

    def get_gun_marker_collision_point(
        self,
        start,
        end,
        pos_above_vehicle,
        target_info=None,
        player_pos=None,
        now=None
    ):
        """Intersect trajectory segment [start, end] with virtual vertical cylinder around pos_above_vehicle."""
        if not self.enabled or not self.fix_gun_marker or pos_above_vehicle is None:
            return None

        flat_distance = None
        if self.manual_enabled and self.manual_distance is not None:
            flat_distance = self.manual_distance
        else:
            target_pos = self._get_target_distance_flat(target_info, player_pos, now)
            if target_pos is not None:
                flat_distance = vec_flat_dist(pos_above_vehicle, target_pos)

        if flat_distance is None:
            return None

        d_start_sqr = vec_flat_dist_sqr(pos_above_vehicle, start)
        d_end_sqr = vec_flat_dist_sqr(pos_above_vehicle, end)
        target_sqr = flat_distance * flat_distance
        if not (d_start_sqr <= target_sqr <= d_end_sqr):
            return None

        seg_flat = vec_flat_dist(start, end)
        if seg_flat <= 1e-6:
            return start
        d_start = vec_flat_dist(pos_above_vehicle, start)
        t = (flat_distance - d_start) / seg_flat
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0

        from smart_sight.math.vectors import vec_sub
        seg = vec_sub(end, start, template=start)
        return vec_add(start, vec_scale(seg, t, template=start), template=start)
