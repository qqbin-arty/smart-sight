# -*- coding: utf-8 -*-
"""Unit tests for ArcadeAimCorrection and SniperAimCorrection."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.aiming.arcade import ArcadeAimCorrection
from smart_sight.aiming.sniper import SniperAimCorrection
from smart_sight.math.vectors import Vec3
from smart_sight.scanner.target_info import TargetInfo


class _DummyEntity(object):
    def __init__(self, vid):
        self.id = vid


class ArcadeAndSniperAimTestCase(unittest.TestCase):
    def _make_target(self, vid=42, pos=(0.0, 0.0, 300.0)):
        return TargetInfo(
            vehicle_id=vid,
            short_name='E-50',
            height=2.5,
            last_height_vector=Vec3(0.0, 2.5, 0.0),
            last_position=Vec3(*pos),
            last_lock_time=10.0,
            expiry_timeout=6.0
        )

    def test_arcade_manual_and_target_correction(self):
        corr = ArcadeAimCorrection(min_distance=50.0, max_distance=720.0)
        pos_above = Vec3(0.0, 3.0, 0.0)
        scan_point = Vec3(0.0, 6.0, -10.0)  # 10m behind pos_above
        scan_ray = Vec3(0.0, -0.02, 1.0)
        far_sky = Vec3(0.0, 0.0, 600.0)
        target = self._make_target(pos=(0.0, 0.0, 300.0))

        # Target correction projects onto flat distance to target (310m from scan_point)
        corrected = corr.correct_shot_point(
            far_sky,
            scan_ray=scan_ray,
            scan_point=scan_point,
            pos_above_vehicle=pos_above,
            target_info=target,
            player_pos=Vec3(0.0, 0.0, 0.0),
            reticle_target=None,
            now=11.0
        )
        self.assertAlmostEqual(corrected.z, 300.0, places=3)

        # If reticle is already directly on locked target, return original shot_point
        direct = corr.correct_shot_point(
            far_sky,
            scan_ray=scan_ray,
            scan_point=scan_point,
            pos_above_vehicle=pos_above,
            target_info=target,
            player_pos=Vec3(0.0, 0.0, 0.0),
            reticle_target=_DummyEntity(42),
            now=11.0
        )
        self.assertEqual(direct, far_sky)

        # Out of min/max bounds -> untouched
        near_target = self._make_target(pos=(0.0, 0.0, 30.0))
        untouched = corr.correct_shot_point(
            far_sky,
            scan_ray=scan_ray,
            scan_point=scan_point,
            pos_above_vehicle=pos_above,
            target_info=near_target,
            player_pos=Vec3(0.0, 0.0, 0.0),
            now=11.0
        )
        self.assertEqual(untouched, far_sky)

        # Manual distance lock overrides everything
        locked = corr.lock_manual_distance(Vec3(0.0, 1.0, 200.0), pos_above)
        self.assertAlmostEqual(locked, 200.0, places=5)
        manual_pt = corr.correct_shot_point(
            far_sky,
            scan_ray=scan_ray,
            scan_point=scan_point,
            pos_above_vehicle=pos_above,
            target_info=target,
            player_pos=Vec3(0.0, 0.0, 0.0),
            now=11.0
        )
        self.assertAlmostEqual(manual_pt.z, 200.0, places=3)

        # Virtual gun marker collision point in arcade
        hit = corr.get_gun_marker_collision_point(
            Vec3(0.0, 5.0, 150.0), Vec3(0.0, 4.0, 250.0), pos_above
        )
        self.assertIsNotNone(hit)
        self.assertAlmostEqual(hit.z, 200.0, places=3)
        self.assertAlmostEqual(hit.y, 4.5, places=3)

        self.assertTrue(corr.unlock_manual_distance())
        self.assertFalse(corr.unlock_manual_distance())

        # Vertical ray guard (flat_ray_len == 0)
        self.assertEqual(
            corr.correct_shot_point(
                far_sky, scan_ray=Vec3(0.0, 1.0, 0.0), scan_point=scan_point,
                pos_above_vehicle=pos_above, target_info=target,
                player_pos=Vec3(0.0, 0.0, 0.0), now=11.0
            ),
            far_sky
        )

        # has_active_correction check
        self.assertTrue(corr.has_active_correction(target_info=target, player_pos=Vec3(0.0, 0.0, 0.0), now=11.0))
        self.assertFalse(corr.has_active_correction(target_info=None, player_pos=Vec3(0.0, 0.0, 0.0), now=11.0))
        self.assertFalse(corr.has_active_correction(target_info=near_target, player_pos=Vec3(0.0, 0.0, 0.0), now=11.0))
        corr.lock_manual_distance(Vec3(0.0, 1.0, 200.0), pos_above)
        self.assertTrue(corr.has_active_correction(target_info=None))

    def test_sniper_manual_and_target_correction(self):
        corr = SniperAimCorrection(min_distance=10.0, max_distance=720.0)
        scan_point = Vec3(0.0, 2.0, 0.0)
        scan_ray = Vec3(0.0, 0.0, 2.0)  # deliberately non-unit length
        far_sky = Vec3(0.0, 2.0, 650.0)
        target = self._make_target(pos=(0.0, 2.0, 250.0))

        corrected = corr.correct_shot_point(
            far_sky,
            scan_ray=scan_ray,
            scan_point=scan_point,
            target_info=target,
            player_pos=Vec3(0.0, 0.0, 0.0),
            now=11.0
        )
        self.assertAlmostEqual(corrected.z, 250.0, places=3)

        # Marker collision along sphere radius 250 around scan_point
        hit = corr.get_gun_marker_collision_point(
            Vec3(0.0, 2.0, 200.0), Vec3(0.0, 2.0, 300.0),
            scan_point, target_info=target, player_pos=Vec3(0.0, 0.0, 0.0), now=11.0
        )
        self.assertIsNotNone(hit)
        self.assertAlmostEqual(hit.z, 250.0, places=3)

        # Manual lock at 180m
        locked = corr.lock_manual_distance(Vec3(0.0, 2.0, 180.0), scan_point)
        self.assertAlmostEqual(locked, 180.0, places=5)
        manual_pt = corr.correct_shot_point(
            far_sky, scan_ray=scan_ray, scan_point=scan_point,
            target_info=target, player_pos=Vec3(0.0, 0.0, 0.0), now=11.0
        )
        self.assertAlmostEqual(manual_pt.z, 180.0, places=3)


if __name__ == '__main__':
    unittest.main()
