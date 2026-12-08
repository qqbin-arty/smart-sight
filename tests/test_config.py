# -*- coding: utf-8 -*-
"""Unit tests for JSON config loader and saver (Python 2.7)."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.config.settings import DEFAULT_CONFIG, load_config, save_config


class ConfigSettingsTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp(prefix='ss_cfg_test_')

    def tearDown(self):
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_load_creates_default_file_if_missing(self):
        cfg_path = os.path.join(self.tmp_dir, 'nested', 'config.json')
        cfg, resolved = load_config(cfg_path)
        self.assertEqual(resolved, cfg_path)
        self.assertTrue(os.path.isfile(cfg_path))
        self.assertEqual(cfg['strategic']['heightMultiplier'], DEFAULT_CONFIG['strategic']['heightMultiplier'])

    def test_load_merges_partial_user_config_with_defaults(self):
        cfg_path = os.path.join(self.tmp_dir, 'config.json')
        with io.open(cfg_path, 'w', encoding='utf-8') as f:
            f.write(u'{"strategic": {"heightMultiplier": 0.75}}\n')

        cfg, _ = load_config(cfg_path)
        self.assertFalse(cfg['debug'])
        self.assertAlmostEqual(cfg['strategic']['heightMultiplier'], 0.75, places=5)
        self.assertTrue(cfg['strategic']['ignoreVehicles'])
        self.assertAlmostEqual(cfg['strategic']['maxTargetOffset'], 45.0, places=5)
        self.assertTrue(cfg['arcade']['enabled'])
        self.assertTrue(cfg['arcade']['fixGunMarker'])
        self.assertAlmostEqual(cfg['arcade']['minDistance'], 50.0, places=5)
        self.assertAlmostEqual(cfg['arcade']['maxDistance'], 720.0, places=5)
        self.assertTrue(cfg['sniper']['enabled'])
        self.assertTrue(cfg['sniper']['fixGunMarker'])
        self.assertAlmostEqual(cfg['sniper']['minDistance'], 10.0, places=5)
        self.assertAlmostEqual(cfg['sniper']['maxDistance'], 720.0, places=5)
        self.assertTrue(cfg['arty']['enabled'])
        self.assertFalse(cfg['arty']['ignoreVehicles'])
        self.assertFalse(cfg['arty']['targetEnabled'])
        self.assertTrue(cfg['arty']['manualEnabled'])
        self.assertTrue(cfg['targetTracker']['useStandardMode'])
        self.assertTrue(cfg['targetTracker']['useXRayMode'])
        self.assertTrue(cfg['targetTracker']['useBEpsMode'])
        self.assertAlmostEqual(cfg['targetTracker']['relockTimeout'], 0.16, places=5)
        self.assertAlmostEqual(cfg['targetTracker']['autoScanInterval'], 0.08, places=5)
        self.assertTrue(cfg['aimingInfo']['enabled'])
        self.assertAlmostEqual(cfg['aimingInfo']['aimingThreshold'], 1.05, places=5)
        self.assertTrue(cfg['gui']['enabled'])
        self.assertAlmostEqual(cfg['gui']['updateInterval'], 0.10, places=5)
        self.assertEqual(cfg['gui']['font'], 'verdana_small.font')
        self.assertEqual(cfg['gui']['backgroundColor'], '#0C1016')
        self.assertTrue(cfg['gui']['panels']['aiming']['enabled'])
        self.assertTrue(cfg['gui']['panels']['target']['enabled'])
        self.assertTrue(cfg['gui']['panels']['correction']['enabled'])
        self.assertIn('colorManual', cfg['gui']['panels']['target'])
        self.assertTrue(cfg['plugins']['advancedArty']['enabled'])
        self.assertTrue(cfg['plugins']['advancedArty']['orthogonalView']['activated'])
        self.assertTrue(cfg['plugins']['advancedArty']['orthogonalView']['preserveLastView'])
        self.assertEqual(cfg['hotkeys']['toggleHud'], 'KEY_F6')
        self.assertEqual(cfg['hotkeys']['editHudLayout'], 'KEY_LCONTROL+KEY_F6')
        self.assertEqual(cfg['hotkeys']['toggleOrthogonalView'], 'KEY_P')
        self.assertEqual(cfg['hotkeys']['toggleTargetCorrection'], 'KEY_F7')
        self.assertEqual(cfg['hotkeys']['toggleAutoScan'], 'KEY_F8')
        self.assertEqual(cfg['hotkeys']['manualTargetLock'], 'KEY_K')
        self.assertEqual(cfg['hotkeys']['heightDecrease'], 'KEY_J')
        self.assertEqual(cfg['hotkeys']['heightIncrease'], 'KEY_L')
        self.assertEqual(cfg['hotkeys']['manualHeightLock'], 'KEY_LALT')

    def test_invalid_json_falls_back_to_defaults(self):
        cfg_path = os.path.join(self.tmp_dir, 'broken.json')
        with io.open(cfg_path, 'w', encoding='utf-8') as f:
            f.write(u'{broken json')

        cfg, _ = load_config(cfg_path)
        self.assertEqual(cfg['targetTracker']['expiryTimeout'], 6.0)

    def test_save_config_round_trip(self):
        cfg_path = os.path.join(self.tmp_dir, 'saved.json')
        cfg, _ = load_config(cfg_path)
        cfg['strategic']['heightMultiplier'] = 0.8
        self.assertTrue(save_config(cfg, cfg_path))

        reloaded, _ = load_config(cfg_path)
        self.assertAlmostEqual(reloaded['strategic']['heightMultiplier'], 0.8, places=5)

    def test_debug_flag_controls_loader_debug_log(self):
        import StringIO
        import smart_sight.core.loader as loader

        orig_cfg = loader._config
        orig_stdout = sys.stdout
        try:
            buf = StringIO.StringIO()
            sys.stdout = buf

            loader._config = {'debug': False}
            loader.debug_log('hidden message')
            self.assertEqual(buf.getvalue(), '')

            loader._config = {'debug': True}
            loader.debug_log(u'visible сообщение')
            out = buf.getvalue()
            self.assertIn('[SmartSight] [DEBUG] visible ', out)
        finally:
            sys.stdout = orig_stdout
            loader._config = orig_cfg


if __name__ == '__main__':
    unittest.main()
