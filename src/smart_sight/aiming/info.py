# -*- coding: utf-8 -*-
"""Real-time aiming & ballistics telemetry calculator."""

import math

from smart_sight.math.ballistics import (
    get_aiming_factor,
    get_deviation,
    get_dispersion_angle,
    get_full_aiming_time,
    get_player_aiming_info,
    get_player_ballistics_info,
    get_remaining_aiming_time,
)


def _default_time():
    import BigWorld
    return BigWorld.time()


class AimingInfo(object):
    """Computes live aiming convergence and projectile flight parameters."""

    __slots__ = ('aiming_threshold', '_aiming_info_fn', '_ballistics_info_fn', '_time_fn')

    def __init__(self, aiming_threshold=1.05, aiming_info_fn=None, ballistics_info_fn=None, time_fn=None):
        self.aiming_threshold = float(aiming_threshold)
        self._aiming_info_fn = aiming_info_fn or get_player_aiming_info
        self._ballistics_info_fn = ballistics_info_fn or get_player_ballistics_info
        self._time_fn = time_fn or _default_time

    def get_data(self, target_point=None):
        """Return dict of aiming and ballistics metrics, or None if unavailable."""
        player_aim = self._aiming_info_fn()
        if player_aim is None:
            return None

        ballistics = self._ballistics_info_fn(target_point=target_point) if target_point is not None else self._ballistics_info_fn()
        if ballistics is None:
            return None

        static_disp, start_time, start_factor, disp_factor, exp_time = player_aim
        aiming_distance, fly_time, shot_angle_rad, hit_angle_rad = ballistics
        now = float(self._time_fn())

        aiming_factor = get_aiming_factor(
            start_time, start_factor, disp_factor, exp_time, now, aiming_threshold=self.aiming_threshold
        )
        full_time = get_full_aiming_time(start_factor, disp_factor, exp_time)
        rem_time = get_remaining_aiming_time(start_time, full_time, now)
        real_disp = get_dispersion_angle(static_disp, aiming_factor)
        deviation = get_deviation(real_disp, aiming_distance)

        return {
            'expAimingTime': exp_time,
            'fullAimingTime': full_time,
            'remainingAimingTime': rem_time,
            'staticDispersionAngle': static_disp,
            'realDispersionAngle': real_disp,
            'dispersionFactor': disp_factor,
            'aimingFactor': aiming_factor,
            'aimingDistance': aiming_distance,
            'deviation': deviation,
            'flyTime': fly_time,
            'shotAngleRad': shot_angle_rad,
            'shotAngleDeg': math.degrees(shot_angle_rad),
            'hitAngleRad': hit_angle_rad,
            'hitAngleDeg': math.degrees(hit_angle_rad),
        }
