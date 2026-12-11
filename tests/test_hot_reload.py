# -*- coding: utf-8 -*-
"""Unit tests for safe F10 hot-reload, mid-battle mode restore, and rollback (Python 2.7)."""

import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


def _build_mock_game_modules():
    """Create minimal fake BigWorld/client modules to exercise loader.init/reload_mod offline."""
    bw = types.ModuleType('BigWorld')
    bw._player = None
    bw._callbacks = {}
    bw._next_cb = 1

    def _callback(delay, fn):
        cid = bw._next_cb
        bw._next_cb += 1
        bw._callbacks[cid] = fn
        return cid

    def _cancel_callback(cid):
        bw._callbacks.pop(cid, None)

    bw.player = lambda: bw._player
    bw.target = lambda: None
    bw.time = lambda: 100.0
    bw.isKeyDown = lambda key: False
    bw.callback = _callback
    bw.cancelCallback = _cancel_callback

    gui_mod = types.ModuleType('GUI')

    class _FakeCursor(object):
        visible = False
        position = (0.0, 0.0)

    gui_mod.mcursor = lambda: _FakeCursor()
    gui_mod.addRoot = lambda node: None
    gui_mod.delRoot = lambda node: None

    keys_mod = types.ModuleType('Keys')
    keys_mod.KEY_NONE = 0
    keys_mod.KEY_LEFTMOUSE = 256
    keys_mod.KEY_LSHIFT = 42
    keys_mod.KEY_RSHIFT = 54
    keys_mod.KEY_LCONTROL = 29
    keys_mod.KEY_RCONTROL = 157
    keys_mod.KEY_LALT = 56
    keys_mod.KEY_RALT = 184
    keys_mod.KEY_F6 = 64
    keys_mod.KEY_F7 = 65
    keys_mod.KEY_F8 = 66
    keys_mod.KEY_F9 = 67
    keys_mod.KEY_F10 = 68
    keys_mod.KEY_P = 25
    keys_mod.KEY_J = 36
    keys_mod.KEY_K = 37
    keys_mod.KEY_L = 38
    keys_mod.MODIFIER_SHIFT = 1
    keys_mod.MODIFIER_CTRL = 2
    keys_mod.MODIFIER_ALT = 4

    game_mod = types.ModuleType('game')
    game_mod.handleKeyEvent = lambda event: False
    game_mod.handleMouseEvent = lambda event: False

    aih_const = types.ModuleType('aih_constants')

    class _CtrlModeName(object):
        ARCADE = 'arcade'
        SNIPER = 'sniper'
        STRATEGIC = 'strategic'
        ARTY = 'arty'

    aih_const.CTRL_MODE_NAME = _CtrlModeName

    vehicle_mod = types.ModuleType('Vehicle')

    class _Vehicle(object):
        def _Vehicle__onVehicleDeath(self, isDeadStarted=False):
            pass

    vehicle_mod.Vehicle = _Vehicle

    vgr_mod = types.ModuleType('VehicleGunRotator')

    class _VehicleGunRotator(object):
        def _VehicleGunRotator__getGunMarkerPosition(self, *args, **kwargs):
            return None

        def _VehicleGunRotator__getCappedShotTargetInfos(self, *args, **kwargs):
            return None

    vgr_mod.VehicleGunRotator = _VehicleGunRotator

    const_mod = types.ModuleType('constants')
    const_mod.SERVER_TICK_LENGTH = 0.1
    const_mod.SHELL_TRAJECTORY_EPSILON_CLIENT = 0.04

    aih_pkg = types.ModuleType('AvatarInputHandler')

    class _AvatarInputHandler(object):
        def start(self):
            pass

        def stop(self):
            pass

    aih_pkg.AvatarInputHandler = _AvatarInputHandler

    cm_mod = types.ModuleType('AvatarInputHandler.control_modes')

    class _BaseCtrlMode(object):
        isEnabled = True

        def enable(self, **kwargs):
            self.isEnabled = True

        def disable(self):
            self.isEnabled = False

        def getDesiredShotPoint(self, ignoreAimingMode=False):
            return (0.0, 0.0, 100.0)

    class ArcadeControlMode(_BaseCtrlMode):
        pass

    class SniperControlMode(_BaseCtrlMode):
        pass

    class StrategicControlMode(_BaseCtrlMode):
        pass

    class ArtyControlMode(_BaseCtrlMode):
        pass

    class OnlyArtyControlMode(_BaseCtrlMode):
        pass

    class AssaultControlMode(_BaseCtrlMode):
        pass

    cm_mod.ArcadeControlMode = ArcadeControlMode
    cm_mod.SniperControlMode = SniperControlMode
    cm_mod.StrategicControlMode = StrategicControlMode
    cm_mod.ArtyControlMode = ArtyControlMode
    cm_mod.OnlyArtyControlMode = OnlyArtyControlMode
    cm_mod.AssaultControlMode = AssaultControlMode
    aih_pkg.control_modes = cm_mod

    return {
        'BigWorld': bw,
        'GUI': gui_mod,
        'Keys': keys_mod,
        'game': game_mod,
        'aih_constants': aih_const,
        'Vehicle': vehicle_mod,
        'VehicleGunRotator': vgr_mod,
        'constants': const_mod,
        'AvatarInputHandler': aih_pkg,
        'AvatarInputHandler.control_modes': cm_mod,
    }


class HotReloadTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='ss_reload_test_')
        self.orig_cwd = os.getcwd()
        os.chdir(self.tmp_dir)
        os.makedirs(os.path.join('mods', 'configs', 'SmartSight'))

        self._saved_modules = {}
        self._fake_modules = _build_mock_game_modules()
        for name, mod in self._fake_modules.iteritems():
            if name in sys.modules:
                self._saved_modules[name] = sys.modules[name]
            sys.modules[name] = mod

    def tearDown(self):
        loader_mod = sys.modules.get('smart_sight.core.loader')
        if loader_mod is not None:
            try:
                loader_mod.fini()
            except Exception:
                pass

        for name in self._fake_modules:
            if name in self._saved_modules:
                sys.modules[name] = self._saved_modules[name]
            else:
                sys.modules.pop(name, None)

        os.chdir(self.orig_cwd)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def _write_config(self, data):
        cfg_path = os.path.join('mods', 'configs', 'SmartSight', 'config.json')
        text = json.dumps(data, indent=2)
        if isinstance(text, str):
            text = text.decode('utf-8')
        with io.open(cfg_path, 'w', encoding='utf-8') as f:
            f.write(text)

    def test_repeated_reload_mod_reloads_config_and_restores_battle_mode(self):
        self._write_config({
            'gui': {'enabled': False},
            'notifications': {'enabled': False},
            'plugins': {'advancedArty': {'enabled': False}},
            'hotkeys': {'manualHeightLock': 'KEY_LALT'},
        })

        cm_mod = self._fake_modules['AvatarInputHandler.control_modes']
        bw = self._fake_modules['BigWorld']
        active_sniper = cm_mod.SniperControlMode()
        active_sniper.isEnabled = True

        class _FakeAih(object):
            isStarted = True
            isGuiVisible = True
            ctrl = active_sniper

        class _FakePlayer(object):
            inputHandler = _FakeAih()

        bw._player = _FakePlayer()

        import smart_sight.core.loader as loader
        loader.init()
        self.assertTrue(loader._initialized)
        self.assertEqual(loader._config['hotkeys']['manualHeightLock'], 'KEY_LALT')
        self.assertEqual(loader._active_mode, 'sniper')
        self.assertIs(loader._active_ctrl, active_sniper)

        # Change key to KEY_RALT and hot-reload twice (previously crashed with super() TypeError)
        self._write_config({
            'gui': {'enabled': False},
            'notifications': {'enabled': False},
            'plugins': {'advancedArty': {'enabled': False}},
            'hotkeys': {'manualHeightLock': 'KEY_RALT'},
        })

        ok1 = loader.reload_mod()
        self.assertTrue(ok1)

        loader2 = sys.modules['smart_sight.core.loader']
        self.assertIsNot(loader2, loader)
        self.assertTrue(loader2._initialized)
        self.assertEqual(loader2._config['hotkeys']['manualHeightLock'], 'KEY_RALT')
        self.assertEqual(loader2._active_mode, 'sniper')
        self.assertIs(loader2._active_ctrl, active_sniper)

        ok2 = loader2.reload_mod()
        self.assertTrue(ok2)
        loader3 = sys.modules['smart_sight.core.loader']
        self.assertTrue(loader3._initialized)
        self.assertEqual(loader3._active_mode, 'sniper')

        # Verify KEY_RALT works via live handleKeyEvent and unlocks even if Ctrl is held on release
        keys_mod = self._fake_modules['Keys']
        game_mod = self._fake_modules['game']

        class _FakeMatrix(object):
            def applyToAxis(self, idx):
                return (0.0, 0.0, 1.0)

            def applyToOrigin(self):
                return (0.0, 0.0, 0.0)

        class _FakeAimingSystem(object):
            matrix = _FakeMatrix()

        class _FakeCamera(object):
            aimingSystem = _FakeAimingSystem()

        active_sniper.camera = _FakeCamera()

        class _RawKeyEvent(object):
            def __init__(self, key, modifiers, down):
                self.key = key
                self.modifiers = modifiers
                self._down = down

            def isKeyDown(self):
                return self._down

            def isRepeatedEvent(self):
                return False

        # Press Right Alt -> locks manual distance in sniper mode
        game_mod.handleKeyEvent(_RawKeyEvent(keys_mod.KEY_RALT, keys_mod.MODIFIER_ALT, True))
        self.assertTrue(loader3._sniper_correction.is_manual_active)
        self.assertAlmostEqual(loader3._sniper_correction.manual_distance, 100.0, places=3)

        # Release Right Alt while Ctrl is held -> must still unlock cleanly
        game_mod.handleKeyEvent(_RawKeyEvent(keys_mod.KEY_RALT, keys_mod.MODIFIER_CTRL, False))
        self.assertFalse(loader3._sniper_correction.is_manual_active)

    def test_failed_reload_rolls_back_and_keeps_mod_alive(self):
        self._write_config({
            'gui': {'enabled': False},
            'notifications': {'enabled': False},
            'plugins': {'advancedArty': {'enabled': False}},
        })

        import smart_sight.core.loader as loader
        loader.init()
        self.assertTrue(loader._initialized)
        orig_hooks_count = loader._hooks.count
        self.assertGreater(orig_hooks_count, 0)

        # Simulate broken import during reload_mod
        orig_purge = loader._purge_smart_sight_modules

        def _broken_purge():
            snap = orig_purge()
            # Poison smart_sight.core.loader so re-import fails cleanly
            bad_mod = types.ModuleType('smart_sight.core.loader')
            def _boom():
                raise RuntimeError('Simulated reload failure')
            bad_mod.init = _boom
            sys.modules['smart_sight.core.loader'] = bad_mod
            return snap

        loader._purge_smart_sight_modules = _broken_purge
        try:
            ok = loader.reload_mod()
        finally:
            loader._purge_smart_sight_modules = orig_purge

        self.assertFalse(ok)
        # Previous working loader must be restored and re-initialized with hooks intact
        self.assertIs(sys.modules['smart_sight.core.loader'], loader)
        self.assertTrue(loader._initialized)
        self.assertEqual(loader._hooks.count, orig_hooks_count)


if __name__ == '__main__':
    unittest.main()
