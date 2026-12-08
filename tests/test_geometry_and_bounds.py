# -*- coding: utf-8 -*-
"""Unit tests for Vec3, Mat4, AxisAlignedBoundingBox, BoundingSphere, and VehicleBounds."""

import math
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.math.geometry import (
    AxisAlignedBoundingBox,
    BoundingSphere,
    UnitBoundingBox,
    UnitBoundingEllipsoid,
    transform_segment_to_unit_box,
)
from smart_sight.math.vectors import Mat4, Vec3, invert_matrix
from smart_sight.scanner.bounds import (
    compute_vehicle_local_bounds,
    get_cached_vehicle_local_bounds,
    get_vehicle_world_to_local,
)


class _HitTester(object):
    def __init__(self, mn, mx):
        self.bbox = (mn, mx, 0.0)


class _Part(object):
    def __init__(self, mn, mx):
        self.hitTester = _HitTester(mn, mx)


class _Chassis(_Part):
    def __init__(self, mn, mx, hull_pos):
        super(_Chassis, self).__init__(mn, mx)
        self.hullPosition = hull_pos


class _Hull(_Part):
    def __init__(self, mn, mx, turret_pos):
        super(_Hull, self).__init__(mn, mx)
        self.turretPositions = (turret_pos,)


class _Turret(_Part):
    def __init__(self, mn, mx, gun_pos):
        super(_Turret, self).__init__(mn, mx)
        self.gunPosition = gun_pos


class _Appearance(object):
    def __init__(self, turret_mat=None, gun_mat=None):
        self.turretMatrix = turret_mat
        self.gunMatrix = gun_mat


class _TypeDesc(object):
    def __init__(self):
        self.chassis = _Chassis((-1.5, 0.0, -3.0), (1.5, 0.8, 3.0), (0.0, 0.8, 0.0))
        self.hull = _Hull((-1.4, 0.0, -2.8), (1.4, 0.8, 2.8), (0.0, 0.8, 0.2))
        self.turret = _Turret((-0.9, 0.0, -1.0), (0.9, 0.7, 1.0), (0.0, 0.3, 0.8))
        self.gun = _Part((-0.15, -0.15, 0.0), (0.15, 0.15, 3.0))


class _Vehicle(object):
    def __init__(self, world_mat=None, appearance=None):
        self.typeDescriptor = _TypeDesc()
        self.matrix = world_mat if world_mat is not None else Mat4.identity()
        self.appearance = appearance


class GeometryAndBoundsTestCase(unittest.TestCase):
    def test_mat4_translation_rotation_and_inversion(self):
        m = Mat4.rotate_y(math.pi / 2.0).multiply(Mat4.translation((10.0, 2.0, -5.0)))
        inv = invert_matrix(m)
        self.assertIsNotNone(inv)
        p = Vec3(1.0, 3.0, 4.0)
        world_p = m.applyPoint(p)
        back_p = inv.applyPoint(world_p)
        self.assertEqual(back_p, p)

        singular = Mat4([[0.0] * 4 for _ in xrange(4)])
        self.assertIsNone(invert_matrix(singular))

    def test_aabb_collisions_and_parallel_rays(self):
        box = AxisAlignedBoundingBox((0.0, 0.0, 0.0), (2.0, 2.0, 2.0))
        self.assertTrue(box.is_point_inside((1.0, 1.0, 1.0)))
        self.assertFalse(box.is_point_inside((2.5, 1.0, 1.0)))

        # Segment passing through
        self.assertTrue(box.collision_segment((-1.0, 1.0, 1.0), (3.0, 1.0, 1.0)))
        pt = box.intersect_segment((-1.0, 1.0, 1.0), (3.0, 1.0, 1.0))
        self.assertEqual(pt, Vec3(0.0, 1.0, 1.0))

        # Segment entirely inside
        self.assertTrue(box.collision_segment((0.5, 0.5, 0.5), (1.5, 1.5, 1.5)))

        # Segment stops before box
        self.assertFalse(box.collision_segment((-5.0, 1.0, 1.0), (-1.0, 1.0, 1.0)))
        # Ray still hits
        self.assertTrue(box.collision_ray((-5.0, 1.0, 1.0), (1.0, 0.0, 0.0)))

        # Parallel outside
        self.assertFalse(box.collision_segment((-1.0, 3.0, 1.0), (3.0, 3.0, 1.0)))

        with self.assertRaises(ValueError):
            AxisAlignedBoundingBox((0.0, 0.0, 0.0), (0.0, 1.0, 1.0))

    def test_unit_box_vs_inscribed_ellipsoid(self):
        ubox = UnitBoundingBox()
        uells = UnitBoundingEllipsoid()

        # Corner region (x=0.05, y=0.05): inside unit box, outside inscribed sphere (dist to center > 0.5)
        p0 = (0.05, 0.05, -1.0)
        p1 = (0.05, 0.05, 2.0)
        self.assertTrue(ubox.collision_segment(p0, p1))
        self.assertFalse(uells.collision_segment(p0, p1))

        # Center ray hits both
        self.assertTrue(uells.collision_segment((0.5, 0.5, -1.0), (0.5, 0.5, 2.0)))

    def test_bounding_sphere_segment_edge_cases(self):
        sphere = BoundingSphere((0.0, 0.0, 0.0), 1.0)
        self.assertTrue(sphere.collision_segment((-2.0, 0.0, 0.0), (2.0, 0.0, 0.0)))
        self.assertFalse(sphere.collision_segment((-5.0, 0.0, 0.0), (-2.0, 0.0, 0.0)))
        self.assertTrue(sphere.collision_segment((0.0, 0.0, 0.0), (0.2, 0.2, 0.2)))

    def test_vehicle_local_bounds_with_rotated_turret(self):
        veh_default = _Vehicle()
        bounds_default = compute_vehicle_local_bounds(veh_default)
        self.assertIsNotNone(bounds_default)
        mn, mx = bounds_default
        # Gun forward (+Z): hull_z(0) + turret_z(0.2) + gun_z(0.8) + 3.0 = 4.0
        self.assertAlmostEqual(mx.z, 4.0, places=5)
        self.assertAlmostEqual(mn.y, -0.15 + 0.3 + 0.8 + 0.8 if False else 0.0, places=5)

        # Rotate turret 90 deg -> gun extends sideways along X!
        veh_rotated = _Vehicle(appearance=_Appearance(turret_mat=Mat4.rotate_y(math.pi / 2.0)))
        bounds_rot = compute_vehicle_local_bounds(veh_rotated)
        self.assertIsNotNone(bounds_rot)
        mn_r, mx_r = bounds_rot
        # Gun length ~3.8 along rotated axis -> abs(min_x) or max_x significantly wider than 1.5
        self.assertTrue(max(abs(mn_r.x), abs(mx_r.x)) > 3.0)

        # World-to-local + unit transform
        world_veh = _Vehicle(world_mat=Mat4.translation((100.0, 10.0, 200.0)))
        inv = get_vehicle_world_to_local(world_veh)
        seg = transform_segment_to_unit_box(
            (100.0, 11.0, 190.0), (100.0, 11.0, 210.0),
            bounds_default[0], bounds_default[1], inv, bounds_scalar=1.0
        )
        self.assertIsNotNone(seg)
        self.assertTrue(UnitBoundingBox().collision_segment(seg[0], seg[1]))

        # Missing descriptor returns None safely
        self.assertIsNone(compute_vehicle_local_bounds(object()))
        self.assertIsNone(get_cached_vehicle_local_bounds(object()))

        # Cached rotational bounds cover rotated turret/gun and cache by descriptor name
        veh_default.typeDescriptor.name = 'test:MockTank'
        c1 = get_cached_vehicle_local_bounds(veh_default)
        c2 = get_cached_vehicle_local_bounds(veh_default)
        self.assertIsNotNone(c1)
        self.assertIs(c1, c2)
        self.assertGreaterEqual(c1[1].x, 3.0)


if __name__ == '__main__':
    unittest.main()
