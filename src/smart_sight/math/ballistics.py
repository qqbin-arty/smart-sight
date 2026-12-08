# -*- coding: utf-8 -*-
"""Ballistics math and aiming dispersion calculations for Tanki 1.47.0.0."""

import math

from smart_sight.math.vectors import (
    vec_add,
    vec_dist,
    vec_flat_dist,
    vec_flat_length,
    vec_length,
    vec_scale,
    vec_xyz,
)


def get_aiming_factor(aiming_start_time, aiming_start_factor, dispersion_factor, exp_aiming_time, now, aiming_threshold=1.05):
    """Compute current aiming factor from exponential aiming start parameters."""
    disp = float(dispersion_factor)
    exp_t = float(exp_aiming_time)
    start_f = float(aiming_start_factor)
    if disp <= 0.0 or exp_t <= 0.0:
        return max(0.0, disp)
    if (start_f / disp) >= float(aiming_threshold):
        elapsed = max(0.0, float(now) - float(aiming_start_time))
        factor = start_f * math.exp(-elapsed / exp_t)
        return disp if factor < disp else factor
    return disp


def get_full_aiming_time(aiming_start_factor, dispersion_factor, exp_aiming_time):
    """Compute total time required to fully converge from aiming_start_factor to dispersion_factor."""
    disp = float(dispersion_factor)
    exp_t = float(exp_aiming_time)
    start_f = float(aiming_start_factor)
    if disp <= 0.0 or exp_t <= 0.0 or start_f <= disp:
        return 0.0
    return exp_t * math.log(start_f / disp)


def get_remaining_aiming_time(aiming_start_time, full_aiming_time, now):
    """Return remaining aiming time in seconds (clamped >= 0.0)."""
    return max(0.0, float(aiming_start_time) + float(full_aiming_time) - float(now))


def get_dispersion_angle(static_dispersion_angle, aiming_factor):
    """Compute current dispersion angle (radians) at target distance."""
    return float(static_dispersion_angle) * float(aiming_factor)


def get_deviation(dispersion_angle, aiming_distance):
    """Compute linear shell spread radius (meters) at aiming_distance."""
    return float(dispersion_angle) * float(aiming_distance)


def vector_pitch_rad(vec):
    """Return BigWorld-compatible pitch angle in radians (positive when pointing down)."""
    if hasattr(vec, 'pitch'):
        return float(vec.pitch)
    vx, vy, vz = vec_xyz(vec)
    flat = math.hypot(vx, vz)
    if flat <= 1e-12 and abs(vy) <= 1e-12:
        return 0.0
    return math.atan2(-vy, flat)


def compute_ballistics_from_shot_params(shot_point, shot_velocity, shot_gravity, target_point):
    """Compute (distance, fly_time, shot_angle_rad, hit_angle_rad) from launch state."""
    if shot_point is None or shot_velocity is None or shot_gravity is None or target_point is None:
        return None
    distance = vec_dist(target_point, shot_point)
    flat_speed = vec_flat_length(shot_velocity)
    if flat_speed > 1e-4:
        fly_time = vec_flat_dist(target_point, shot_point) / flat_speed
    else:
        speed = vec_length(shot_velocity)
        fly_time = (distance / speed) if speed > 1e-4 else 0.0

    shot_angle_rad = vector_pitch_rad(shot_velocity)
    hit_velocity = vec_add(shot_velocity, vec_scale(shot_gravity, fly_time, template=shot_velocity), template=shot_velocity)
    hit_angle_rad = vector_pitch_rad(hit_velocity)
    return float(distance), float(fly_time), float(shot_angle_rad), float(hit_angle_rad)


def get_player_aiming_info(player=None):
    """Read (static_dispersion_angle, aiming_start_time, aiming_start_factor, dispersion_factor, exp_aiming_time).

    Supports Tanki 1.47 split (_PlayerAvatar__aimingInfo + _PlayerAvatar__dispersionInfo)
    as well as classic 7-element _PlayerAvatar__aimingInfo.
    """
    if player is None:
        try:
            import BigWorld
            player = BigWorld.player()
        except Exception:
            return None
    if player is None:
        return None

    aiming_info = getattr(player, '_PlayerAvatar__aimingInfo', None)
    if not aiming_info or float(aiming_info[0]) == 0.0:
        return None

    aiming_start_time = float(aiming_info[0])
    aiming_start_factor = float(aiming_info[1])

    dispersion_info = getattr(player, '_PlayerAvatar__dispersionInfo', None)
    if dispersion_info is not None and len(dispersion_info) >= 5:
        dispersion_factor = float(dispersion_info[0])
        exp_aiming_time = float(dispersion_info[4])
    elif len(aiming_info) >= 7:
        dispersion_factor = float(aiming_info[2])
        exp_aiming_time = float(aiming_info[6])
    else:
        return None

    if dispersion_factor <= 0.0 or exp_aiming_time <= 0.0:
        return None

    descr = None
    if hasattr(player, 'getVehicleDescriptor'):
        try:
            descr = player.getVehicleDescriptor()
        except Exception:
            descr = None
    if descr is None:
        descr = getattr(player, 'vehicleTypeDescriptor', None)
    if descr is None or getattr(descr, 'gun', None) is None:
        return None

    static_dispersion_angle = float(descr.gun.shotDispersionAngle)
    return (
        static_dispersion_angle,
        aiming_start_time,
        aiming_start_factor,
        dispersion_factor,
        exp_aiming_time,
    )


def get_player_ballistics_info(player=None, target_point=None):
    """Compute (distance, fly_time, shot_angle_rad, hit_angle_rad) for current player gun marker."""
    if player is None:
        try:
            import BigWorld
            player = BigWorld.player()
        except Exception:
            return None
    if player is None:
        return None

    rotator = getattr(player, 'gunRotator', None)
    if rotator is None:
        return None

    if target_point is None:
        marker_info = getattr(rotator, 'markerInfo', None)
        if not marker_info:
            return None
        target_point = marker_info[0]

    if target_point is None or not hasattr(rotator, 'getShotParams'):
        return None

    try:
        shot_point, shot_velocity, shot_gravity = rotator.getShotParams(target_point, ignoreYawLimits=True)
    except TypeError:
        shot_point, shot_velocity, shot_gravity = rotator.getShotParams(target_point, True)
    except Exception:
        return None

    return compute_ballistics_from_shot_params(shot_point, shot_velocity, shot_gravity, target_point)
