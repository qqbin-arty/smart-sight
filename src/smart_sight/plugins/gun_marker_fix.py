# -*- coding: utf-8 -*-
"""GunMarkerFix plugin adapted to Tanki 1.46/1.47 VehicleGunRotator."""

from smart_sight.math.collision import compute_trajectory_points
from smart_sight.math.vectors import (
    vec_add,
    vec_dist_sqr,
    vec_flat_dist_sqr,
    vec_flat_length,
    vec_length,
    vec_normalise,
    vec_scale,
    vec_sub,
)


def _progress_metric(origin, point, use_flat):
    if use_flat:
        return vec_flat_dist_sqr(origin, point)
    return vec_dist_sqr(origin, point)


def find_virtual_gun_marker_hit(
    shot_pos,
    velocity,
    acceleration,
    real_end,
    max_distance,
    collider_fn,
    tick_length=0.1,
    epsilon=0.04,
    trajectory_fn=None
):
    """Trace parabolic trajectory to find a virtual marker stop strictly before real_end.

    Returns (hit_point, hit_direction) or None if real_end is closer or no virtual hit occurs.
    """
    if collider_fn is None or shot_pos is None or velocity is None or real_end is None:
        return None

    speed = vec_length(velocity)
    if speed <= 1e-3:
        return None

    traj = trajectory_fn or compute_trajectory_points
    use_flat = vec_flat_length(velocity) > 1e-2
    real_progress = _progress_metric(shot_pos, real_end, use_flat)
    max_dist_sqr = float(max_distance) * float(max_distance)
    tick = float(tick_length)
    max_time = min(15.0, float(max_distance) / max(speed, 1.0) * 1.5 + tick * 2.0)

    current_time = 0.0
    current_point = shot_pos
    current_speed = velocity

    while current_time < max_time:
        check_points = traj(current_point, current_speed, acceleration, tick, epsilon)
        seg_start = current_point
        for seg_stop in check_points:
            hit_pt = collider_fn(seg_start, seg_stop)
            if hit_pt is not None:
                hit_progress = _progress_metric(shot_pos, hit_pt, use_flat)
                if hit_progress < real_progress - 1e-4 and vec_dist_sqr(shot_pos, hit_pt) <= max_dist_sqr:
                    hit_dir = vec_normalise(vec_sub(seg_stop, seg_start, template=hit_pt), template=hit_pt)
                    return hit_pt, hit_dir
            if _progress_metric(shot_pos, seg_stop, use_flat) >= real_progress:
                return None
            if vec_dist_sqr(shot_pos, seg_stop) > max_dist_sqr:
                return None
            seg_start = seg_stop

        current_time += tick
        current_point = vec_add(
            shot_pos,
            vec_add(
                vec_scale(velocity, current_time, template=shot_pos),
                vec_scale(acceleration, 0.5 * current_time * current_time, template=shot_pos),
                template=shot_pos
            ),
            template=shot_pos
        )
        current_speed = vec_add(
            velocity,
            vec_scale(acceleration, current_time, template=velocity),
            template=velocity
        )

    return None


class GunMarkerFixPlugin(object):
    """Prevents gun dispersion circle from dropping onto distant terrain/sky when AimCorrection is active."""

    def __init__(self, hooks, context_provider, log_fn=None):
        self._hooks = hooks
        self._context_provider = context_provider
        self._log = log_fn or (lambda msg: None)
        self._in_gun_marker_calc = False

    def install(self, rotator_cls=None, constants_mod=None):
        if rotator_cls is None:
            import VehicleGunRotator
            rotator_cls = VehicleGunRotator.VehicleGunRotator
        if constants_mod is None:
            import constants as constants_mod

        tick_length = getattr(constants_mod, 'SERVER_TICK_LENGTH', 0.1)
        epsilon = getattr(constants_mod, 'SHELL_TRAJECTORY_EPSILON_CLIENT', 0.04)
        plugin = self

        def around_get_gun_marker_position(orig, rotator, shot_pos, shot_vec, dispersion_angles):
            plugin._in_gun_marker_calc = True
            try:
                return orig(rotator, shot_pos, shot_vec, dispersion_angles)
            finally:
                plugin._in_gun_marker_calc = False

        def around_get_capped_shot_target_infos(orig, rotator, shot_descr, shot_pos, shot_vec):
            real_res = orig(rotator, shot_descr, shot_pos, shot_vec)
            if not plugin._in_gun_marker_calc:
                return real_res

            ctx = plugin._context_provider()
            if not ctx:
                return real_res

            collider_fn, is_manual, target_vehicle_id = ctx
            if collider_fn is None:
                return real_res

            real_end, real_dir, real_coll, _real_used_max = real_res
            if (
                not is_manual
                and real_coll is not None
                and hasattr(real_coll, 'isVehicle')
                and real_coll.isVehicle()
                and target_vehicle_id is not None
                and getattr(getattr(real_coll, 'entity', None), 'id', None) == target_vehicle_id
            ):
                return real_res

            velocity = vec_scale(shot_vec, shot_descr.speed, template=shot_pos)
            acceleration = vec_scale((0.0, -1.0, 0.0), shot_descr.gravity, template=shot_pos)
            virt_hit = find_virtual_gun_marker_hit(
                shot_pos,
                velocity,
                acceleration,
                real_end,
                shot_descr.maxDistance,
                collider_fn,
                tick_length=tick_length,
                epsilon=epsilon
            )
            if virt_hit is not None:
                virt_end, virt_dir = virt_hit
                return (virt_end, virt_dir, None, False)

            return real_res

        self._hooks.hook_around(
            rotator_cls, '_VehicleGunRotator__getGunMarkerPosition', around_get_gun_marker_position
        )
        self._hooks.hook_around(
            rotator_cls, '_VehicleGunRotator__getCappedShotTargetInfos', around_get_capped_shot_target_infos
        )
