# -*- coding: utf-8 -*-
"""Strategic (top-down SPG) aim correction — Variant A + Variant B manual altitude lock."""

from smart_sight.math.collision import get_ground_point
from smart_sight.math.vehicle import scale_vector


def _make_vector(template, x, y, z):
    try:
        import Math
        return Math.Vector3(x, y, z)
    except ImportError:
        return template.__class__(x, y, z)


class StrategicAimCorrection(object):
    """Adjusts SPG desired shot point using static ground, target height, or manual altitude lock."""

    def __init__(
        self,
        enabled=True,
        ignore_vehicles=True,
        target_enabled=True,
        manual_enabled=True,
        height_multiplier=0.5,
        height_step=0.1,
        min_height_multiplier=0.0,
        max_height_multiplier=1.5,
        fixed_height_offset=None,
        max_target_offset=45.0,
        ground_resolver=None
    ):
        self.enabled = enabled
        self.ignore_vehicles = ignore_vehicles
        self.target_enabled = target_enabled
        self.manual_enabled = manual_enabled
        self.height_multiplier = float(height_multiplier)
        self.height_step = float(height_step)
        self.min_height_multiplier = float(min_height_multiplier)
        self.max_height_multiplier = float(max_height_multiplier)
        self.fixed_height_offset = float(fixed_height_offset) if fixed_height_offset is not None else None
        self.max_target_offset = float(max_target_offset) if max_target_offset is not None else None
        self._ground_resolver = ground_resolver or get_ground_point
        self.manual_y = None

    def lock_manual_y(self, shot_point):
        """Lock current shot_point.y as fixed altitude (e.g., to shoot under roofs/bridges)."""
        if not self.manual_enabled or shot_point is None:
            return None
        self.manual_y = float(shot_point.y)
        return self.manual_y

    def unlock_manual_y(self):
        """Release manual altitude lock. Returns True if a lock was active."""
        if self.manual_y is None:
            return False
        self.manual_y = None
        return True

    def adjust_height_multiplier(self, delta):
        """Shift height_multiplier within configured bounds and return rounded value."""
        updated = self.height_multiplier + float(delta)
        if updated < self.min_height_multiplier:
            updated = self.min_height_multiplier
        elif updated > self.max_height_multiplier:
            updated = self.max_height_multiplier
        self.height_multiplier = round(updated, 2)
        return self.height_multiplier

    def get_effective_height_offset(self, target_info):
        """Return vertical offset in meters applied for target_info."""
        if not self.target_enabled:
            return 0.0
        if self.fixed_height_offset is not None:
            return float(self.fixed_height_offset)
        if target_info is None:
            return 0.0
        return float(target_info.height) * self.height_multiplier

    def _is_within_target_offset(self, point, target_info):
        if self.max_target_offset is None or self.max_target_offset <= 0.0:
            return True
        pos = target_info.last_position
        if pos is None:
            return True
        dx = float(point.x) - float(pos.x)
        dz = float(point.z) - float(pos.z)
        return (dx * dx + dz * dz) <= (self.max_target_offset * self.max_target_offset)

    def correct_shot_point(self, shot_point, target_info=None, now=None):
        """Return corrected 3D shot point based on manual lock, static ground, and target height."""
        if not self.enabled or shot_point is None:
            return shot_point

        if self.manual_enabled and self.manual_y is not None:
            return _make_vector(shot_point, shot_point.x, self.manual_y, shot_point.z)

        base_point = shot_point
        if self.ignore_vehicles:
            resolved = self._ground_resolver(shot_point)
            if resolved is not None:
                base_point = resolved

        if (
            self.target_enabled
            and target_info is not None
            and not target_info.is_expired(now)
            and self._is_within_target_offset(base_point, target_info)
        ):
            height_vec = target_info.get_height_vector()
            if self.fixed_height_offset is not None:
                offset_m = float(self.fixed_height_offset)
                if height_vec is not None and target_info.height > 0.01:
                    return base_point + scale_vector(height_vec, offset_m / float(target_info.height))
                return base_point + _make_vector(base_point, 0.0, offset_m, 0.0)
            if height_vec is not None:
                return base_point + scale_vector(height_vec, self.height_multiplier)

        return base_point
