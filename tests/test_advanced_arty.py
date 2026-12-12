# -*- coding: utf-8 -*-
"""Unit tests for AdvancedArtyPlugin and ArtyCamera 1.46.0.0 hooks (Python 2.7)."""

import copy
import math
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.config.settings import DEFAULT_CONFIG
from smart_sight.core.hooks import HookManager
from smart_sight.plugins.advanced_arty import (
    AdvancedArtyPlugin,
    compute_instant_camera_state,
    compute_orthogonal_distance_rate,
    compute_orthogonal_fov_multiplier,
)


class _Vec3(object):
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = float(x)
        self.y = float(y)
        self.z = float(z)

    def setPitchYaw(self, pitch, yaw):
        cos_p = math.cos(pitch)
        self.x = math.sin(yaw) * cos_p
        self.y = math.sin(pitch)
        self.z = math.cos(yaw) * cos_p

    def normalise(self):
        length = math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)
        if length > 1e-8:
            self.x /= length
            self.y /= length
            self.z /= length

    def scale(self, factor):
        return _Vec3(self.x * factor, self.y * factor, self.z * factor)

    def __sub__(self, other):
        return _Vec3(self.x - other.x, self.y - other.y, self.z - other.z)


class _RotMatrix(object):
    def __init__(self, pitch=0.0, yaw=0.0):
        self.pitch = float(pitch)
        self.yaw = float(yaw)
        self.translation = _Vec3()


class _AimingSystem(object):
    def __init__(self, aim_point):
        self.aimPoint = aim_point


class _MockFov(object):
    def __init__(self, default_vfov=math.radians(60.0)):
        self.actualDefaultVerticalFov = default_vfov
        self.multipliers = []
        self.reset_count = 0

    def resetFov(self):
        self.reset_count += 1

    def setFovByMultiplier(self, mult):
        self.multipliers.append(mult)


class _MockArtyCamera(object):
    def __init__(self):
        self._cfg = {'interpolationSpeed': 5.0}
        self._aimingSystem = _AimingSystem(_Vec3(10.0, 20.0, 30.0))
        self._ArtyCamera__sourceMatrix = _RotMatrix()
        self._ArtyCamera__targetMatrix = _RotMatrix()
        self._ArtyCamera__camViewPoint = _Vec3()
        self._ArtyCamera__collisionDist = 0.0
        self._ArtyCamera__desiredCamDist = 100.0
        self._ArtyCamera__camDist = 500.0

    def _makeCfg(self):
        self._cfg['interpolationSpeed'] = 5.0

    def _ArtyCamera__choosePitchLevel(self, aim_point):
        return True

    def _ArtyCamera__interpolateStates(self, delta_time, rotation, desired_distance, collision_dist):
        self._ArtyCamera__sourceMatrix = 'interpolated'
        return self._ArtyCamera__sourceMatrix, self._ArtyCamera__targetMatrix

    def _ArtyCamera__calculateIdealState(self, delta_time):
        return _RotMatrix(pitch=0.5, yaw=0.0), 80.0, 25.0

    def _ArtyCamera__cameraUpdate(self):
        return 0.01

    def enable(self, *args, **kwargs):
        pass

    def disable(self):
        pass


class AdvancedArtyTestCase(unittest.TestCase):
    def setUp(self):
        self.hooks = HookManager()
        self.fov = _MockFov()

    def tearDown(self):
        self.hooks.unhook_all()

    def test_fov_multiplier_math_and_guards(self):
        self.assertAlmostEqual(
            compute_orthogonal_fov_multiplier(100.0, 100.0, math.radians(60.0)),
            1.0,
            places=5
        )
        # Pulling camera 5x farther should narrow FOV multiplier (< 1.0)
        mult = compute_orthogonal_fov_multiplier(100.0, 500.0, math.radians(60.0))
        self.assertTrue(0.1 < mult < 0.3)
        # Zero / invalid guards
        self.assertEqual(compute_orthogonal_fov_multiplier(100.0, 0.0, 1.0), 1.0)
        self.assertEqual(compute_orthogonal_fov_multiplier(0.0, 100.0, 1.0), 1.0)
        self.assertEqual(compute_orthogonal_fov_multiplier(100.0, 100.0, 0.0), 1.0)

    def test_instant_camera_state(self):
        rot = _RotMatrix(pitch=0.0, yaw=0.0)
        aim_pt = _Vec3(10.0, 20.0, 30.0)
        src, view_pt, coll_d, trans = compute_instant_camera_state(
            rot, aim_pt, desired_distance=50.0, collision_dist=60.0, vector_cls=_Vec3
        )
        self.assertIs(src, rot)
        self.assertIs(view_pt, aim_pt)
        self.assertEqual(coll_d, 60.0)
        # Direction with pitch=0, yaw=0 is (0, 0, 1), so translation = aim_pt - (0, 0, 60)
        self.assertAlmostEqual(trans.x, 10.0, places=5)
        self.assertAlmostEqual(trans.y, 20.0, places=5)
        self.assertAlmostEqual(trans.z, -30.0, places=5)

    def test_plugin_hooks_and_unhook(self):
        cfg = copy.deepcopy(DEFAULT_CONFIG['plugins']['advancedArty'])
        cfg['cameraAdjustment']['disableInterpolation'] = True
        cfg['cameraAdjustment']['interpolationSpeed'] = 12.5
        cfg['cameraAdjustment']['disableHighPitchLevel'] = True

        plugin = AdvancedArtyPlugin(cfg, self.hooks, fov_getter=lambda: self.fov)
        plugin.install(arty_camera_cls=_MockArtyCamera)
        self.assertEqual(self.hooks.count, 7)

        cam = _MockArtyCamera()
        cam._makeCfg()
        self.assertEqual(cam._cfg['interpolationSpeed'], 12.5)
        self.assertFalse(cam._ArtyCamera__choosePitchLevel(_Vec3()))

        src, tgt = cam._ArtyCamera__interpolateStates(0.1, _RotMatrix(0.0, 0.0), 80.0, 25.0)
        self.assertNotEqual(src, 'interpolated')
        self.assertAlmostEqual(tgt.translation.z, -50.0, places=5)

        # Orthogonal view starts ON by default
        self.assertTrue(plugin.is_orthogonal_active())
        _, dist, _ = cam._ArtyCamera__calculateIdealState(0.1)
        self.assertEqual(dist, 500.0)
        cam._ArtyCamera__cameraUpdate()
        self.assertEqual(len(self.fov.multipliers), 1)

        # Toggle orthogonal view OFF -> original ideal distance
        self.assertFalse(plugin.toggle_orthogonal_view())
        self.assertFalse(plugin.is_orthogonal_active())
        self.assertGreaterEqual(self.fov.reset_count, 1)
        _, dist, _ = cam._ArtyCamera__calculateIdealState(0.1)
        self.assertEqual(dist, 80.0)
        cam._ArtyCamera__cameraUpdate()
        self.assertEqual(len(self.fov.multipliers), 1)

        # preserveLastView=True keeps OFF state across disable/enable
        cam.disable()
        self.assertFalse(cfg['orthogonalView']['activated'])

        # Toggle orthogonal view back ON
        self.assertTrue(plugin.toggle_orthogonal_view())
        _, dist, _ = cam._ArtyCamera__calculateIdealState(0.1)
        self.assertEqual(dist, 500.0)
        cam._ArtyCamera__cameraUpdate()
        self.assertEqual(len(self.fov.multipliers), 2)

        # Disable/enable with preserveLastView=True preserves ON
        reset_before = self.fov.reset_count
        cam.disable()
        self.assertTrue(cfg['orthogonalView']['activated'])
        self.assertGreater(self.fov.reset_count, reset_before)

        # When preserveLastView=False, transition restores default activated state (True)
        cfg['orthogonalView']['preserveLastView'] = False
        plugin.toggle_orthogonal_view()
        self.assertFalse(cfg['orthogonalView']['activated'])
        cam.enable()
        self.assertTrue(cfg['orthogonalView']['activated'])

        # Unhook restores original behavior
        self.hooks.unhook_all()
        self.assertEqual(self.hooks.count, 0)
        cam._makeCfg()
        self.assertEqual(cam._cfg['interpolationSpeed'], 5.0)
        self.assertTrue(cam._ArtyCamera__choosePitchLevel(_Vec3()))

    def test_orthogonal_minimap_matrix_scaling_and_zoom(self):
        class _FakeMatrix(object):
            def __init__(self):
                self.scale = (1.0, 1.0, 1.0)

            def setIdentity(self):
                self.scale = (1.0, 1.0, 1.0)

            def setScale(self, v):
                self.scale = (v.x, v.y, v.z) if hasattr(v, 'x') else tuple(v)

        class _FakeMatrixProduct(object):
            def __init__(self):
                self.a = None
                self.b = None

        class _FakeMath(object):
            Matrix = _FakeMatrix
            MatrixProduct = _FakeMatrixProduct
            Vector3 = _Vec3

        class _FakeStrategicCam(object):
            pass

        active_cam = [_MockArtyCamera()]

        class _FakeCtrl(object):
            @property
            def camera(self):
                return active_cam[0]

        class _FakeAih(object):
            ctrl = _FakeCtrl()

        class _FakePlayer(object):
            inputHandler = _FakeAih()

        orig_sentinel = object()

        class _FakeMatrixFactory(object):
            @staticmethod
            def makeStrategicCameraMatrix():
                return orig_sentinel

        cfg = copy.deepcopy(DEFAULT_CONFIG['plugins']['advancedArty'])
        plugin = AdvancedArtyPlugin(
            cfg,
            self.hooks,
            fov_getter=lambda: self.fov,
            math_mod=_FakeMath,
            player_getter=lambda: _FakePlayer()
        )
        plugin.install(arty_camera_cls=_MockArtyCamera, matrix_factory_mod=_FakeMatrixFactory)
        self.assertEqual(self.hooks.count, 8)

        # ArtyCamera active -> minimap matrix wrapped in MatrixProduct(scale, orig)
        mp = _FakeMatrixFactory.makeStrategicCameraMatrix()
        self.assertIsInstance(mp, _FakeMatrixProduct)
        self.assertIs(mp.b, orig_sentinel)

        # Zooming out (desired=60m, actual=500m) -> scale = 0.12
        cam = active_cam[0]
        cam._ArtyCamera__desiredCamDist = 60.0
        cam._ArtyCamera__camDist = 500.0
        cam._ArtyCamera__cameraUpdate()
        self.assertAlmostEqual(mp.a.scale[0], 60.0 / 500.0, places=5)
        self.assertAlmostEqual(cam._cfg['camDist'], 60.0, places=5)

        # Zooming in (desired=15m, actual=500m) -> minimap reticle shrinks to 0.03
        cam._ArtyCamera__desiredCamDist = 15.0
        cam._ArtyCamera__cameraUpdate()
        self.assertAlmostEqual(mp.a.scale[0], 15.0 / 500.0, places=5)

        # Toggling orthogonal view OFF resets minimap scale back to 1.0
        self.assertFalse(plugin.toggle_orthogonal_view())
        self.assertEqual(mp.a.scale, (1.0, 1.0, 1.0))

        # StrategicCamera (top-down Shift mode) is never wrapped
        active_cam[0] = _FakeStrategicCam()
        self.assertIs(_FakeMatrixFactory.makeStrategicCameraMatrix(), orig_sentinel)

        # Distance rate guard checks
        self.assertAlmostEqual(compute_orthogonal_distance_rate(2.0, 500.0), 0.004, places=5)
        self.assertEqual(compute_orthogonal_distance_rate(0.0, 500.0), 1.0)


if __name__ == '__main__':
    unittest.main()
