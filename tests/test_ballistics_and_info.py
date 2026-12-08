# -*- coding: utf-8 -*-
"""Unit tests for BallisticsMath and AimingInfo (Tanki 1.47 split & classic formats)."""

import math
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.aiming.info import AimingInfo
from smart_sight.math.ballistics import (
    compute_ballistics_from_shot_params,
    get_aiming_factor,
    get_deviation,
    get_dispersion_angle,
    get_full_aiming_time,
    get_player_aiming_info,
    get_player_ballistics_info,
    get_remaining_aiming_time,
    vector_pitch_rad,
)
from smart_sight.math.vectors import Vec3


class _GunDescr(object):
    def __init__(self, disp=0.35):
        self.shotDispersionAngle = disp


class _VehDescr(object):
    def __init__(self, disp=0.35):
        self.gun = _GunDescr(disp)


class _Rotator(object):
    def __init__(self, target_pt):
        self.markerInfo = (target_pt, Vec3(0.0, 0.0, 1.0), 1.0)

    def getShotParams(self, target_point, ignoreYawLimits=True):
        # Launch at 45 deg upward-ish or gentle arc: v_z = 400 m/s, v_y = 20 m/s, g = -10 m/s^2
        return Vec3(0.0, 2.0, 0.0), Vec3(0.0, 20.0, 400.0), Vec3(0.0, -10.0, 0.0)


class _Player147(object):
    def __init__(self, start_time=10.0, start_factor=2.5, disp_factor=1.0, exp_time=2.0, target_pt=None):
        self._PlayerAvatar__aimingInfo = [start_time, start_factor, 0.0, 0.0]
        self._PlayerAvatar__dispersionInfo = [disp_factor, 0.1, 0.2, 0.2, exp_time, 1.0]
        self.gunRotator = _Rotator(target_pt or Vec3(0.0, 2.0, 400.0))

    def getVehicleDescriptor(self):
        return _VehDescr(0.32)


class _PlayerClassic(object):
    def __init__(self):
        self._PlayerAvatar__aimingInfo = [5.0, 3.0, 1.1, 0.0, 0.0, 0.0, 2.5]
        self.vehicleTypeDescriptor = _VehDescr(0.40)


class BallisticsAndAimingInfoTestCase(unittest.TestCase):
    def test_aiming_convergence_math(self):
        # t_full = 2.0 * ln(2.0 / 1.0) = 1.38629s
        t_full = get_full_aiming_time(2.0, 1.0, 2.0)
        self.assertAlmostEqual(t_full, 2.0 * math.log(2.0), places=5)
        self.assertAlmostEqual(get_full_aiming_time(1.0, 1.0, 2.0), 0.0, places=5)
        self.assertAlmostEqual(get_remaining_aiming_time(10.0, t_full, 10.5), t_full - 0.5, places=5)
        self.assertAlmostEqual(get_remaining_aiming_time(10.0, t_full, 20.0), 0.0, places=5)

        f_mid = get_aiming_factor(10.0, 2.0, 1.0, 2.0, now=11.0, aiming_threshold=1.05)
        self.assertAlmostEqual(f_mid, 2.0 * math.exp(-0.5), places=5)

        # Below threshold -> snaps directly to dispersion_factor
        f_thresh = get_aiming_factor(10.0, 1.02, 1.0, 2.0, now=10.1, aiming_threshold=1.05)
        self.assertAlmostEqual(f_thresh, 1.0, places=5)

        disp_angle = get_dispersion_angle(0.35, 1.5)
        self.assertAlmostEqual(disp_angle, 0.525, places=5)
        self.assertAlmostEqual(get_deviation(0.004, 300.0), 1.2, places=5)

    def test_vector_pitch_and_trajectory_ballistics(self):
        # Upward (+Y) -> negative BigWorld pitch; downward (-Y) -> positive hit angle
        self.assertLess(vector_pitch_rad(Vec3(0.0, 10.0, 100.0)), 0.0)
        self.assertGreater(vector_pitch_rad(Vec3(0.0, -10.0, 100.0)), 0.0)

        dist, fly_time, shot_ang, hit_ang = compute_ballistics_from_shot_params(
            Vec3(0.0, 2.0, 0.0),
            Vec3(0.0, 5.0, 400.0),
            Vec3(0.0, -10.0, 0.0),
            Vec3(0.0, 2.0, 400.0),
        )
        self.assertAlmostEqual(dist, 400.0, places=5)
        self.assertAlmostEqual(fly_time, 1.0, places=5)
        # Shot vel y=+5 -> shot_ang < 0; after 1s gravity -10 -> hit vel y=-5 -> hit_ang > 0
        self.assertLess(shot_ang, 0.0)
        self.assertGreater(hit_ang, 0.0)
        self.assertAlmostEqual(abs(shot_ang), abs(hit_ang), places=5)

    def test_tanki_147_split_and_classic_readers(self):
        p147 = _Player147(start_time=10.0, start_factor=2.5, disp_factor=1.0, exp_time=2.0)
        info = get_player_aiming_info(p147)
        self.assertEqual(info, (0.32, 10.0, 2.5, 1.0, 2.0))

        # Uninitialized aimingInfo[0] == 0 -> None
        p_zero = _Player147(start_time=0.0)
        self.assertIsNone(get_player_aiming_info(p_zero))

        p_leg = _PlayerClassic()
        self.assertEqual(get_player_aiming_info(p_leg), (0.40, 5.0, 3.0, 1.1, 2.5))

        ball = get_player_ballistics_info(p147)
        self.assertIsNotNone(ball)
        self.assertAlmostEqual(ball[0], 400.0, places=4)
        self.assertAlmostEqual(ball[1], 1.0, places=4)

    def test_aiming_info_get_data(self):
        p147 = _Player147(start_time=10.0, start_factor=2.0, disp_factor=1.0, exp_time=2.0)
        ai = AimingInfo(
            aiming_threshold=1.05,
            aiming_info_fn=lambda: get_player_aiming_info(p147),
            ballistics_info_fn=lambda target_point=None: get_player_ballistics_info(p147, target_point),
            time_fn=lambda: 10.5
        )
        data = ai.get_data()
        self.assertIsNotNone(data)
        self.assertAlmostEqual(data['aimingDistance'], 400.0, places=3)
        self.assertAlmostEqual(data['flyTime'], 1.0, places=3)
        self.assertAlmostEqual(data['fullAimingTime'], 2.0 * math.log(2.0), places=4)
        self.assertAlmostEqual(data['remainingAimingTime'], 2.0 * math.log(2.0) - 0.5, places=4)
        self.assertGreater(data['deviation'], 0.0)
        self.assertAlmostEqual(data['shotAngleDeg'], math.degrees(data['shotAngleRad']), places=5)
        self.assertAlmostEqual(data['hitAngleDeg'], math.degrees(data['hitAngleRad']), places=5)


if __name__ == '__main__':
    unittest.main()
