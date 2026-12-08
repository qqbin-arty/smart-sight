# -*- coding: utf-8 -*-
"""Vehicle 3D bounding-box calculation in vehicle local space."""

import itertools
import math

from smart_sight.math.vectors import Mat4, Vec3, invert_matrix, to_mat4, vec_xyz

_LOCAL_BOUNDS_CACHE = {}


def _bbox_corners(bbox):
    p0 = vec_xyz(bbox[0])
    p1 = vec_xyz(bbox[1])
    xs = (p0[0], p1[0])
    ys = (p0[1], p1[1])
    zs = (p0[2], p1[2])
    return [Vec3(x, y, z) for x, y, z in itertools.product(xs, ys, zs)]


def _safe_mat4(mat_or_provider):
    if mat_or_provider is None:
        return Mat4.identity()
    try:
        return to_mat4(mat_or_provider)
    except Exception:
        return Mat4.identity()


def compute_vehicle_local_bounds(vehicle):
    """Compute (local_min, local_max) Vec3 bounds across chassis, hull, turret, and gun.

    Incorporates current turretMatrix and gunMatrix if available on vehicle.appearance.
    Returns (Vec3, Vec3) or None if vehicle descriptor/hitTesters are unavailable.
    """
    if vehicle is None:
        return None
    type_desc = getattr(vehicle, 'typeDescriptor', None)
    if type_desc is None:
        return None
    try:
        chassis = type_desc.chassis
        hull = type_desc.hull
        turret = type_desc.turret
        gun = type_desc.gun

        chassis_bbox = chassis.hitTester.bbox
        hull_bbox = hull.hitTester.bbox
        turret_bbox = turret.hitTester.bbox
        gun_bbox = gun.hitTester.bbox

        hull_pos = chassis.hullPosition
        turret_pos = hull.turretPositions[0]
        gun_pos = turret.gunPosition
    except Exception:
        return None

    appearance = getattr(vehicle, 'appearance', None)
    turret_rot = _safe_mat4(getattr(appearance, 'turretMatrix', None))
    gun_rot = _safe_mat4(getattr(appearance, 'gunMatrix', None))

    chassis_local = Mat4.identity()
    hull_local = Mat4.translation(hull_pos).multiply(chassis_local)
    turret_local = turret_rot.multiply(Mat4.translation(turret_pos)).multiply(hull_local)
    gun_local = gun_rot.multiply(Mat4.translation(gun_pos)).multiply(turret_local)

    min_x = min_y = min_z = float('inf')
    max_x = max_y = max_z = float('-inf')

    components = (
        (chassis_bbox, chassis_local),
        (hull_bbox, hull_local),
        (turret_bbox, turret_local),
        (gun_bbox, gun_local),
    )
    for bbox, transform in components:
        for corner in _bbox_corners(bbox):
            pt = transform.applyPoint(corner)
            if pt.x < min_x:
                min_x = pt.x
            if pt.y < min_y:
                min_y = pt.y
            if pt.z < min_z:
                min_z = pt.z
            if pt.x > max_x:
                max_x = pt.x
            if pt.y > max_y:
                max_y = pt.y
            if pt.z > max_z:
                max_z = pt.z

    if min_x >= max_x or min_y >= max_y or min_z >= max_z:
        return None
    return (Vec3(min_x, min_y, min_z), Vec3(max_x, max_y, max_z))


def get_cached_vehicle_local_bounds(vehicle):
    """Return cached conservative rotational local (min, max) Vec3 bounds per vehicle type.

    Avoids per-tick Mat4 allocations during background scanning while accounting for 360-deg turret rotation.
    """
    if vehicle is None:
        return None
    type_desc = getattr(vehicle, 'typeDescriptor', None)
    if type_desc is None:
        return None

    cache_key = getattr(type_desc, 'name', None) or id(type_desc)
    cached = _LOCAL_BOUNDS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    try:
        chassis = type_desc.chassis
        hull = type_desc.hull
        turret = type_desc.turret
        gun = type_desc.gun

        chassis_bbox = chassis.hitTester.bbox
        hull_bbox = hull.hitTester.bbox
        turret_bbox = turret.hitTester.bbox
        gun_bbox = gun.hitTester.bbox

        hull_pos = vec_xyz(chassis.hullPosition)
        turret_pos = vec_xyz(hull.turretPositions[0])
        gun_pos = vec_xyz(turret.gunPosition)
    except Exception:
        return None

    c0, c1 = vec_xyz(chassis_bbox[0]), vec_xyz(chassis_bbox[1])
    h0, h1 = vec_xyz(hull_bbox[0]), vec_xyz(hull_bbox[1])
    t0, t1 = vec_xyz(turret_bbox[0]), vec_xyz(turret_bbox[1])
    g0, g1 = vec_xyz(gun_bbox[0]), vec_xyz(gun_bbox[1])

    min_x = min(c0[0], h0[0] + hull_pos[0])
    max_x = max(c1[0], h1[0] + hull_pos[0])
    min_y = min(c0[1], h0[1] + hull_pos[1])
    max_y = max(c1[1], h1[1] + hull_pos[1])
    min_z = min(c0[2], h0[2] + hull_pos[2])
    max_z = max(c1[2], h1[2] + hull_pos[2])

    # Turret pivot in chassis-local space
    piv_x = hull_pos[0] + turret_pos[0]
    piv_y = hull_pos[1] + turret_pos[1]
    piv_z = hull_pos[2] + turret_pos[2]

    # Max horizontal radius around turret pivot across turret and gun corners
    max_r_xz = 0.0
    for dx, dz in (
        (t0[0], t0[2]), (t0[0], t1[2]), (t1[0], t0[2]), (t1[0], t1[2]),
        (g0[0] + gun_pos[0], g0[2] + gun_pos[2]),
        (g0[0] + gun_pos[0], g1[2] + gun_pos[2]),
        (g1[0] + gun_pos[0], g0[2] + gun_pos[2]),
        (g1[0] + gun_pos[0], g1[2] + gun_pos[2]),
    ):
        r = math.hypot(dx, dz)
        if r > max_r_xz:
            max_r_xz = r

    # Gun elevation could pitch up/down; take conservative Y span
    gun_len = max(abs(g0[2]), abs(g1[2]), abs(g0[1]), abs(g1[1]))
    top_y = max(max_y, piv_y + t1[1], piv_y + gun_pos[1] + max(g1[1], gun_len * 0.5))
    bot_y = min(min_y, piv_y + t0[1], piv_y + gun_pos[1] + min(g0[1], -gun_len * 0.3))

    min_x = min(min_x, piv_x - max_r_xz)
    max_x = max(max_x, piv_x + max_r_xz)
    min_z = min(min_z, piv_z - max_r_xz)
    max_z = max(max_z, piv_z + max_r_xz)

    if min_x >= max_x or bot_y >= top_y or min_z >= max_z:
        return None
    result = (Vec3(min_x, bot_y, min_z), Vec3(max_x, top_y, max_z))
    _LOCAL_BOUNDS_CACHE[cache_key] = result
    return result


def get_vehicle_world_to_local(vehicle):
    """Return inverse world matrix for vehicle (world -> chassis-local), or None."""
    if vehicle is None:
        return None
    matrix = getattr(vehicle, 'matrix', None)
    if matrix is None:
        return None
    return invert_matrix(matrix)
