# -*- coding: utf-8 -*-
"""Static terrain/geometry and dynamic vehicle collision helpers for Tanki 1.46/1.47."""

from smart_sight.math.vectors import vec_add, vec_cross, vec_dot, vec_normalise, vec_scale, vec_sub


def _get_vector_cls(shot_point, vector_cls=None):
    if vector_cls is not None:
        return vector_cls
    try:
        import Math
        return Math.Vector3
    except ImportError:
        return shot_point.__class__


def collide_static(start_point, end_point, collision_flags=128):
    """Raycast static scene geometry (ignoring dynamic vehicle colliders)."""
    import BigWorld
    player = BigWorld.player()
    if player is None:
        return None
    return BigWorld.collideSegment(player.spaceID, start_point, end_point, collision_flags)


def get_ground_point(shot_point, top_offset=0.25, bottom_offset=25.0, collider=None, vector_cls=None):
    """Resolve static surface point beneath/around shot_point, ignoring vehicles and overhangs."""
    if shot_point is None:
        return None
    vec_cls = _get_vector_cls(shot_point, vector_cls)
    start_point = vec_cls(shot_point.x, shot_point.y + top_offset, shot_point.z)
    end_point = vec_cls(shot_point.x, shot_point.y - bottom_offset, shot_point.z)
    result = (collider or collide_static)(start_point, end_point)
    if result is not None:
        closest = getattr(result, 'closestPoint', None)
        if closest is not None and closest.y <= shot_point.y + 0.05:
            return closest
    return shot_point


def get_visible_vehicles(filter_id=None, filter_vehicle=None, skip_player=True):
    """Return list of started, visible Vehicle entities matching optional ID/entity filters."""
    import BigWorld
    from smart_sight.scanner.vehicle_info import is_started_vehicle

    player = BigWorld.player()
    if player is None:
        return []
    arena = getattr(player, 'arena', None)
    if arena is None:
        return []
    vehicles_map = getattr(arena, 'vehicles', None)
    if not vehicles_map:
        return []

    excluded_id = None
    if skip_player:
        excluded_id = getattr(player, 'observedVehicleID', None) or getattr(player, 'playerVehicleID', None)

    result = []
    for vid in vehicles_map.iterkeys():
        if skip_player and vid == excluded_id:
            continue
        if filter_id is not None and not filter_id(vid):
            continue
        entity = BigWorld.entity(vid)
        if not is_started_vehicle(entity):
            continue
        if filter_vehicle is not None and not filter_vehicle(entity):
            continue
        result.append(entity)
    return result


def collide_vehicle(vehicle, start_point, end_point, skip_gun=False, gun_part_idx=None):
    """Test ray segment against a vehicle's collision component (XRay).

    Returns (distance, hit_angle_cos, armor) for the first valid hit, or None.
    """
    if vehicle is None:
        return None
    appearance = getattr(vehicle, 'appearance', None)
    collisions_comp = getattr(appearance, 'collisions', None) if appearance is not None else None
    if collisions_comp is None:
        return None

    if gun_part_idx is None:
        try:
            from vehicle_systems.tankStructure import TankPartIndexes
            gun_part_idx = TankPartIndexes.GUN
        except ImportError:
            gun_part_idx = 3

    collisions = collisions_comp.collideAllWorld(start_point, end_point)
    if not collisions:
        return None

    for entry in collisions:
        distance, hit_angle_cos, mat_kind, part_index = entry
        if skip_gun and part_index == gun_part_idx:
            continue
        mat_info = None
        if hasattr(vehicle, 'getMatinfo'):
            mat_info = vehicle.getMatinfo(part_index, mat_kind)
        if mat_info is not None:
            armor = getattr(mat_info, 'armor', 0)
            return float(distance), float(hit_angle_cos), (armor if armor is not None else 0)
    return None


def collide_vehicles(vehicles, start_point, end_point, skip_gun=False, gun_part_idx=None):
    """Find closest collision across candidate vehicles.

    Returns (collision_point, vehicle, hit_angle_cos, armor) or None.
    """
    best = None
    for vehicle in vehicles:
        hit = collide_vehicle(vehicle, start_point, end_point, skip_gun=skip_gun, gun_part_idx=gun_part_idx)
        if hit is not None:
            distance, hit_angle_cos, armor = hit
            if best is None or distance < best[0]:
                best = (distance, vehicle, hit_angle_cos, armor)
    if best is None:
        return None
    distance, vehicle, hit_angle_cos, armor = best
    direction = vec_normalise(vec_sub(end_point, start_point, template=start_point), template=start_point)
    coll_point = vec_add(start_point, vec_scale(direction, distance, template=start_point), template=start_point)
    return coll_point, vehicle, hit_angle_cos, armor


def compute_trajectory_points(begin_point, velocity, acceleration, time_step, epsilon):
    """Compute parabolic trajectory subdivision points matching client projectile_trajectory."""
    try:
        from projectile_trajectory import computeProjectileTrajectory
        return computeProjectileTrajectory(begin_point, velocity, acceleration, time_step, epsilon)
    except ImportError:
        pass

    check_points = []
    end_point = vec_add(
        begin_point,
        vec_add(
            vec_scale(velocity, time_step, template=begin_point),
            vec_scale(acceleration, 0.5 * time_step * time_step, template=begin_point),
            template=begin_point
        ),
        template=begin_point
    )
    acc_dir = vec_normalise(acceleration, template=begin_point)
    plane_normal = vec_normalise(vec_cross(velocity, acc_dir), template=begin_point)
    stack = [(velocity, begin_point, end_point)]
    eps = float(epsilon)
    while stack:
        v1, p1, p2 = stack.pop()
        seg = vec_sub(p2, p1, template=begin_point)
        normal = vec_cross(seg, plane_normal)
        proj_norm = vec_dot(acc_dir, normal)
        if proj_norm * proj_norm < eps:
            check_points.append(p2)
            continue
        unit_n = vec_normalise(normal, template=begin_point)
        n_vel = vec_dot(unit_n, v1)
        n_acc = vec_dot(unit_n, acceleration)
        if abs(n_acc) <= 1e-12:
            check_points.append(p2)
            continue
        extreme_time = -n_vel / n_acc
        if n_vel * extreme_time * 0.5 > eps:
            extreme_vel = vec_add(v1, vec_scale(acceleration, extreme_time, template=begin_point), template=begin_point)
            avg_vel = vec_scale(vec_add(v1, extreme_vel, template=begin_point), 0.5 * extreme_time, template=begin_point)
            mid_pt = vec_add(p1, avg_vel, template=begin_point)
            stack.append((extreme_vel, mid_pt, p2))
            stack.append((v1, p1, mid_pt))
            continue
        check_points.append(p2)
    return check_points

