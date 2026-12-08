# -*- coding: utf-8 -*-
"""Unit tests for GunMarkerFixPlugin (Tanki 1.46/1.47 VehicleGunRotator)."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.aiming.sniper import SniperAimCorrection
from smart_sight.core.hooks import HookManager
from smart_sight.math.collision import compute_trajectory_points
from smart_sight.math.vectors import Vec3
from smart_sight.plugins.gun_marker_fix import GunMarkerFixPlugin, find_virtual_gun_marker_hit


class _ShotDescr(object):
    def __init__(self, speed=800.0, gravity=9.81, max_distance=720.0):
        self.speed = speed
        self.gravity = gravity
        self.maxDistance = max_distance


class _CollEntity(object):
    def __init__(self, vid):
        self.id = vid


class _EntityCollisionData(object):
    def __init__(self, entity):
        self.entity = entity

    def isVehicle(self):
        return self.entity is not None


class _MockVehicleGunRotator(object):
    def __init__(self, real_end, real_coll=None):
        self._real_end = real_end
        self._real_coll = real_coll
        self.shot_descr = _ShotDescr()

    def _VehicleGunRotator__getGunMarkerPosition(self, shot_pos, shot_vec, dispersion_angles):
        end_pos, direction, coll_data, _used_max = self._VehicleGunRotator__getCappedShotTargetInfos(
            self.shot_descr, shot_pos, shot_vec
        )
        dist = (end_pos - shot_pos).length
        return (
            end_pos,
            direction,
            2.0 * dist * dispersion_angles[0],
            2.0 * dist * dispersion_angles[1],
            2.0 * dist * dispersion_angles[2],
            2.0 * dist * dispersion_angles[3],
            coll_data,
        )

    def _VehicleGunRotator__getTargetedEnemyForGun(self, shot_pos, shot_vec):
        # Calls __getCappedShotTargetInfos OUTSIDE __getGunMarkerPosition -> must NOT be modified
        return self._VehicleGunRotator__getCappedShotTargetInfos(self.shot_descr, shot_pos, shot_vec)

    def _VehicleGunRotator__getCappedShotTargetInfos(self, shot_descr, shot_pos, shot_vec):
        return (self._real_end, shot_vec, self._real_coll, False)


class _Constants(object):
    SERVER_TICK_LENGTH = 0.1
    SHELL_TRAJECTORY_EPSILON_CLIENT = 0.04


class GunMarkerFixTestCase(unittest.TestCase):
    def test_compute_trajectory_points_fallback(self):
        pts = compute_trajectory_points(
            Vec3(0.0, 2.0, 0.0),
            Vec3(0.0, 10.0, 500.0),
            Vec3(0.0, -9.81, 0.0),
            0.1,
            0.04
        )
        self.assertTrue(len(pts) >= 1)
        self.assertAlmostEqual(pts[-1].z, 50.0, places=3)

    def test_find_virtual_gun_marker_hit_before_far_terrain(self):
        corr = SniperAimCorrection()
        scan_point = Vec3(0.0, 2.0, 0.0)
        corr.lock_manual_distance(Vec3(0.0, 2.0, 200.0), scan_point)

        hit = find_virtual_gun_marker_hit(
            shot_pos=Vec3(0.0, 2.0, 0.0),
            velocity=Vec3(0.0, 0.0, 800.0),
            acceleration=Vec3(0.0, -9.81, 0.0),
            real_end=Vec3(0.0, -5.0, 600.0),
            max_distance=720.0,
            collider_fn=lambda s, e: corr.get_gun_marker_collision_point(s, e, scan_point)
        )
        self.assertIsNotNone(hit)
        hit_pt, hit_dir = hit
        self.assertAlmostEqual(hit_pt.z, 200.0, places=3)
        self.assertAlmostEqual(hit_dir.z, 1.0, places=2)

        # If a real obstacle (rock at 120m) is closer than virtual 200m, keep real hit
        closer_real = find_virtual_gun_marker_hit(
            shot_pos=Vec3(0.0, 2.0, 0.0),
            velocity=Vec3(0.0, 0.0, 800.0),
            acceleration=Vec3(0.0, -9.81, 0.0),
            real_end=Vec3(0.0, 1.8, 120.0),
            max_distance=720.0,
            collider_fn=lambda s, e: corr.get_gun_marker_collision_point(s, e, scan_point)
        )
        self.assertIsNone(closer_real)

    def test_plugin_7_tuple_isolation_and_armor_pen_preservation(self):
        hooks = HookManager()
        corr = SniperAimCorrection()
        scan_point = Vec3(0.0, 2.0, 0.0)
        corr.lock_manual_distance(Vec3(0.0, 2.0, 250.0), scan_point)

        ctx = [None]
        plugin = GunMarkerFixPlugin(hooks=hooks, context_provider=lambda: ctx[0])
        plugin.install(rotator_cls=_MockVehicleGunRotator, constants_mod=_Constants)

        rotator = _MockVehicleGunRotator(real_end=Vec3(0.0, -4.0, 600.0))
        shot_pos = Vec3(0.0, 2.0, 0.0)
        shot_vec = Vec3(0.0, 0.0, 1.0)
        disp = (0.003, 0.002, 0.004, 0.0025)

        # Manual virtual stop at 250m
        ctx[0] = (lambda s, e: corr.get_gun_marker_collision_point(s, e, scan_point), True, None)
        res = rotator._VehicleGunRotator__getGunMarkerPosition(shot_pos, shot_vec, disp)
        self.assertEqual(len(res), 7)
        self.assertAlmostEqual(res[0].z, 250.0, places=3)
        self.assertAlmostEqual(res[2], 2.0 * 250.0 * disp[0], places=2)  # diameter scaled to 250m
        self.assertIsNone(res[6])

        # __getTargetedEnemyForGun outside __getGunMarkerPosition must still see real_end (600m)
        targeted_res = rotator._VehicleGunRotator__getTargetedEnemyForGun(shot_pos, shot_vec)
        self.assertAlmostEqual(targeted_res[0].z, 600.0, places=3)

        # Auto target mode: if real collision IS the locked target vehicle, preserve collData for armor pen indicator
        locked_coll = _EntityCollisionData(_CollEntity(77))
        rotator_direct = _MockVehicleGunRotator(real_end=Vec3(0.0, 2.0, 260.0), real_coll=locked_coll)
        ctx[0] = (lambda s, e: Vec3(0.0, 2.0, 250.0), False, 77)
        direct_res = rotator_direct._VehicleGunRotator__getGunMarkerPosition(shot_pos, shot_vec, disp)
        self.assertIs(direct_res[6], locked_coll)
        self.assertAlmostEqual(direct_res[0].z, 260.0, places=3)

        hooks.unhook_all()
        self.assertEqual(hooks.count, 0)


if __name__ == '__main__':
    unittest.main()
