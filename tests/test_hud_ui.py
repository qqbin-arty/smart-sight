# -*- coding: utf-8 -*-
"""Unit tests for pure-Python battle HUD panels and BattleHudController."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.aiming.info import AimingInfo
from smart_sight.config.settings import DEFAULT_CONFIG
from smart_sight.math.vectors import Vec3
from smart_sight.scanner.target_info import TargetInfo
from smart_sight.ui.hud_controller import BattleHudController
from smart_sight.ui.hud_panel import HudTextPanel, parse_rgba_color


class _Enum(object):
    BLEND = 1
    CLIP = 2
    LEFT = 1
    CENTER = 2
    RIGHT = 3
    TOP = 1
    BOTTOM = 3


class _MockNode(object):
    def __init__(self, initial=''):
        self.text = initial
        self.textureName = initial
        self.font = ''
        self.multiline = False
        self.materialFX = 0
        self.horizontalPositionMode = 0
        self.verticalPositionMode = 0
        self.widthMode = 0
        self.heightMode = 0
        self.horizontalAnchor = 0
        self.verticalAnchor = 0
        self.colour = (255, 255, 255, 255)
        self.position = (0.0, 0.0, 0.0)
        self.size = (0.0, 0.0)
        self.visible = False


class _MockSimpleCls(object):
    eMaterialFX = _Enum
    ePositionMode = _Enum
    eSizeMode = _Enum
    eHAnchor = _Enum
    eVAnchor = _Enum

    def __call__(self, tex=''):
        n = _MockNode(tex)
        return n


class _MockGUI(object):
    def __init__(self):
        self.roots = []
        self.Simple = _MockSimpleCls()

    def Text(self, initial=''):
        return _MockNode(initial)

    def addRoot(self, node):
        self.roots.append(node)

    def delRoot(self, node):
        if node in self.roots:
            self.roots.remove(node)

    def screenResolution(self):
        return (1920, 1080)


class _DummyCorrection(object):
    def __init__(self, enabled=True, manual_enabled=True, manual_distance=None, manual_y=None):
        self.enabled = enabled
        self.manual_enabled = manual_enabled
        self.manual_distance = manual_distance
        self.manual_y = manual_y


class HudUiTestCase(unittest.TestCase):
    def test_hud_text_panel_lifecycle_dedup_and_destroy(self):
        gui_mod = _MockGUI()
        panel = HudTextPanel(
            font='verdana_small.font',
            position=(0.3, -0.2),
            color=(100, 200, 255, 235),
            background_alpha=120,
            gui_mod=gui_mod
        )

        # Before text, no roots created
        self.assertEqual(len(gui_mod.roots), 0)

        panel.set_text(u'Об. 260\nDist: 250m')
        self.assertEqual(len(gui_mod.roots), 2)
        self.assertTrue(panel.is_visible)
        bg_node, text_node = gui_mod.roots[0], gui_mod.roots[1]
        self.assertEqual(text_node.text, 'Ob. 260\nDist: 250m')
        self.assertTrue(text_node.visible)
        self.assertTrue(bg_node.visible)
        self.assertGreater(bg_node.size[0], 0.04)

        # Empty text hides panel without destroying roots
        panel.set_text('')
        self.assertFalse(panel.is_visible)
        self.assertFalse(text_node.visible)
        self.assertFalse(bg_node.visible)

        # Destroy removes roots cleanly and is idempotent
        panel.destroy()
        panel.destroy()
        self.assertEqual(len(gui_mod.roots), 0)

    def test_hud_controller_updates_and_respects_visibility(self):
        gui_mod = _MockGUI()
        created_panels = []

        def factory(**kw):
            p = HudTextPanel(gui_mod=gui_mod, **kw)
            created_panels.append(p)
            return p

        mode = ['sniper']
        gui_vis = [True]
        now = [100.0]
        corr = [_DummyCorrection(manual_distance=310.5)]
        target = [
            TargetInfo(
                vehicle_id=7,
                short_name=u'Т-62А',
                height=2.2,
                last_height_vector=Vec3(0.0, 2.2, 0.0),
                last_position=Vec3(0.0, 0.0, 300.0),
                last_lock_time=99.9,
                expiry_timeout=6.0,
                relock_timeout=0.16
            )
        ]

        aiming_info = AimingInfo(
            aiming_info_fn=lambda: (0.32, 99.0, 2.0, 1.0, 2.0),
            ballistics_info_fn=lambda: (300.0, 0.5, -0.01, 0.02),
            time_fn=lambda: now[0]
        )

        import copy
        cfg = copy.deepcopy(DEFAULT_CONFIG['gui'])
        scheduled = {}
        ctrl = BattleHudController(
            config=cfg,
            mode_provider=lambda: mode[0],
            aiming_info=aiming_info,
            target_provider=lambda: target[0],
            correction_provider=lambda: corr[0],
            player_pos_provider=lambda: Vec3(0.0, 0.0, 0.0),
            is_gui_visible_fn=lambda: gui_vis[0],
            time_fn=lambda: now[0],
            panel_factory=factory,
            register_fn=lambda d, fn: scheduled.setdefault(len(scheduled) + 1, fn) or len(scheduled),
            cancel_fn=lambda cid: scheduled.pop(cid, None)
        )

        self.assertTrue(ctrl.start())
        self.assertTrue(ctrl.is_active)
        # All 3 panels visible: aiming, target, correction
        self.assertTrue(all(p.is_visible for p in created_panels))
        self.assertIn('T-62A', created_panels[1]._last_text)
        self.assertEqual(created_panels[2]._last_text, 'Distance locked: 310.5m')

        # Target loses sight (past relockTimeout=0.16) -> switches to colorLost
        now[0] = 101.0
        ctrl.update_once()
        self.assertEqual(created_panels[1]._color, tuple(cfg['panels']['target']['colorLost']))

        # Manual lock -> switches to colorManual
        target[0].last_lock_time = None
        ctrl.update_once()
        self.assertEqual(created_panels[1]._color, tuple(cfg['panels']['target']['colorManual']))
        target[0].last_lock_time = 99.9

        # Pressing V hides game GUI -> all HUD panels hide
        gui_vis[0] = False
        ctrl.update_once()
        self.assertFalse(any(p.is_visible for p in created_panels))

        # Re-show GUI and switch to strategic with manual altitude lock
        gui_vis[0] = True
        mode[0] = 'strategic'
        corr[0] = _DummyCorrection(manual_y=42.7)
        ctrl.update_once()
        self.assertEqual(created_panels[2]._last_text, 'Altitude locked: 42.7m')

        # Toggle HUD off via hotkey -> stops loop and hides panels
        self.assertFalse(ctrl.toggle_enabled())
        self.assertFalse(ctrl.is_active)
        self.assertFalse(any(p.is_visible for p in created_panels))

        ctrl.destroy()
        self.assertEqual(len(gui_mod.roots), 0)

    def test_parse_rgba_color_and_panel_dragging_and_edit_mode(self):
        self.assertEqual(parse_rgba_color('#FF8800'), (255, 136, 0, 255))
        self.assertEqual(parse_rgba_color('#11223380'), (17, 34, 51, 128))
        self.assertEqual(parse_rgba_color('#F80'), (255, 136, 0, 255))
        self.assertEqual(parse_rgba_color([10, 20, 30]), (10, 20, 30, 255))
        self.assertEqual(parse_rgba_color([10, 20, 30, 300]), (10, 20, 30, 255))
        self.assertEqual(parse_rgba_color('invalid', default=(1, 2, 3, 4)), (1, 2, 3, 4))
        self.assertEqual(parse_rgba_color('transparent', alpha_override=120), (0, 0, 0, 0))
        self.assertEqual(parse_rgba_color('none', alpha_override=120), (0, 0, 0, 0))
        self.assertEqual(parse_rgba_color('', alpha_override=120), (0, 0, 0, 0))

        # Global gui.backgroundAlpha=0 makes all panels transparent by default (panel values are None)
        gui_trans = _MockGUI()
        trans_panels = {}

        def trans_factory(**kw):
            p = HudTextPanel(gui_mod=gui_trans, **kw)
            trans_panels[len(trans_panels)] = p
            return p

        import copy
        trans_cfg = copy.deepcopy(DEFAULT_CONFIG['gui'])
        trans_cfg['backgroundAlpha'] = 0
        trans_cfg['panels']['target']['backgroundColor'] = '#101820AA'
        trans_ctrl = BattleHudController(
            config=trans_cfg,
            mode_provider=lambda: 'arcade',
            aiming_info=AimingInfo(
                aiming_info_fn=lambda: (0.32, 99.0, 2.0, 1.0, 2.0),
                ballistics_info_fn=lambda: (300.0, 0.5, -0.01, 0.02),
                time_fn=lambda: 100.0
            ),
            target_provider=lambda: None,
            correction_provider=lambda: None,
            panel_factory=trans_factory,
            time_fn=lambda: 100.0,
            register_fn=lambda d, fn: 1,
            cancel_fn=lambda cid: None
        )
        trans_ctrl.update_once()
        # aiming inherits gui.backgroundAlpha=0 -> no backdrop node created
        self.assertEqual(trans_panels[0]._background_color[3], 0)
        self.assertIsNone(trans_panels[0]._bg_node)
        # target explicitly set #101820AA -> keeps alpha 0xAA
        self.assertEqual(trans_panels[1]._background_color, (16, 24, 32, 170))
        # correction inherits gui.backgroundAlpha=0
        self.assertEqual(trans_panels[2]._background_color[3], 0)

        # Edit mode temporarily highlights transparent panels, then hides backdrop again on exit
        self.assertTrue(trans_ctrl.toggle_edit_mode())
        self.assertIsNotNone(trans_panels[0]._bg_node)
        self.assertTrue(trans_panels[0]._bg_node.visible)
        self.assertFalse(trans_ctrl.toggle_edit_mode())
        self.assertFalse(trans_panels[0]._bg_node.visible)
        trans_ctrl.destroy()

        gui_mod = _MockGUI()
        created_panels = []

        def factory(**kw):
            p = HudTextPanel(gui_mod=gui_mod, **kw)
            created_panels.append(p)
            return p

        saved = []
        import copy
        cfg = copy.deepcopy(DEFAULT_CONFIG['gui'])
        ctrl = BattleHudController(
            config=cfg,
            mode_provider=lambda: 'arcade',
            aiming_info=None,
            target_provider=lambda: None,
            correction_provider=lambda: None,
            panel_factory=factory,
            time_fn=lambda: 100.0,
            register_fn=lambda d, fn: 1,
            cancel_fn=lambda cid: None,
            on_position_saved=lambda key, mode, pos: saved.append((key, mode, pos))
        )

        # Edit mode shows preview for all 3 panels even without live target/aiming data
        self.assertTrue(ctrl.toggle_edit_mode())
        self.assertTrue(all(p.is_visible for p in created_panels))

        aim_panel = created_panels[0]
        start_x, start_y = aim_panel.position
        self.assertTrue(aim_panel.hit_test(start_x + 0.02, start_y - 0.02))
        self.assertFalse(aim_panel.hit_test(-0.99, 0.99))

        # Drag aiming panel by (+0.10, -0.05)
        self.assertTrue(ctrl.handle_mouse_button(True, (start_x + 0.02, start_y - 0.02), ctrl_held=False))
        self.assertTrue(ctrl.is_dragging)
        self.assertTrue(ctrl.handle_mouse_move((start_x + 0.12, start_y - 0.07)))
        self.assertTrue(ctrl.handle_mouse_button(False, (start_x + 0.12, start_y - 0.07), ctrl_held=False))
        self.assertFalse(ctrl.is_dragging)

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0][0], 'aiming')
        self.assertEqual(saved[0][1], 'arcade')
        self.assertAlmostEqual(saved[0][2][0], start_x + 0.10, places=3)
        self.assertAlmostEqual(saved[0][2][1], start_y - 0.05, places=3)
        self.assertEqual(cfg['panels']['aiming']['positions']['arcade'], saved[0][2])

        ctrl.destroy()


if __name__ == '__main__':
    unittest.main()
