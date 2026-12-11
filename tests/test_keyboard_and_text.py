# -*- coding: utf-8 -*-
"""Unit tests for KeyboardUtils (KeyEvent/Shortcut) and TextUtils (macros & transliteration)."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.utils.keyboard import KeyEvent, Shortcut, parse_shortcut
from smart_sight.utils.text import format_template, to_ascii_font_text, transliterate_cyrillic


class _MockKeys(object):
    KEY_NONE = 0
    KEY_LSHIFT = 42
    KEY_RSHIFT = 54
    KEY_LCONTROL = 29
    KEY_RCONTROL = 157
    KEY_LALT = 56
    KEY_RALT = 184
    KEY_F6 = 64
    KEY_F9 = 67
    KEY_K = 37
    MODIFIER_SHIFT = 1
    MODIFIER_CTRL = 2
    MODIFIER_ALT = 4


class _RawBwEvent(object):
    def __init__(self, key, modifiers=0, down=True, repeat=False):
        self.key = key
        self.modifiers = modifiers
        self._down = down
        self._repeat = repeat

    def isKeyDown(self):
        return self._down

    def isRepeatedEvent(self):
        return self._repeat


class KeyboardAndTextTestCase(unittest.TestCase):
    def test_key_event_strips_self_modifier_when_pair_not_down(self):
        raw_lalt = _RawBwEvent(_MockKeys.KEY_LALT, modifiers=_MockKeys.MODIFIER_ALT, down=True)
        ev = KeyEvent.from_bigworld(raw_lalt, keys_mod=_MockKeys, is_key_down_fn=lambda k: False)
        self.assertEqual(ev.key, _MockKeys.KEY_LALT)
        self.assertEqual(ev.modifiers, 0)

        # If RALT is also held, ALT modifier remains
        ev_both = KeyEvent.from_bigworld(
            raw_lalt, keys_mod=_MockKeys, is_key_down_fn=lambda k: k == _MockKeys.KEY_RALT
        )
        self.assertEqual(ev_both.modifiers, _MockKeys.MODIFIER_ALT)

        # Right Alt (KEY_RALT) strips its own MODIFIER_ALT and matches single-key hold shortcut
        raw_ralt_down = _RawBwEvent(_MockKeys.KEY_RALT, modifiers=_MockKeys.MODIFIER_ALT, down=True)
        raw_ralt_up = _RawBwEvent(_MockKeys.KEY_RALT, modifiers=0, down=False)
        ev_ralt_down = KeyEvent.from_bigworld(raw_ralt_down, keys_mod=_MockKeys, is_key_down_fn=lambda k: False)
        ev_ralt_up = KeyEvent.from_bigworld(raw_ralt_up, keys_mod=_MockKeys, is_key_down_fn=lambda k: False)
        self.assertEqual(ev_ralt_down.key, _MockKeys.KEY_RALT)
        self.assertEqual(ev_ralt_down.modifiers, 0)
        sc_ralt = Shortcut('KEY_RALT', switch=False, keys_mod=_MockKeys)
        h_ralt_down = sc_ralt.match(ev_ralt_down)
        h_ralt_up = sc_ralt.match(ev_ralt_up)
        self.assertIsNotNone(h_ralt_down)
        self.assertTrue(h_ralt_down.pushed)
        self.assertIsNotNone(h_ralt_up)
        self.assertFalse(h_ralt_up.pushed)

    def test_shortcut_single_combo_hold_switch_and_fallback(self):
        sc_hold = Shortcut('KEY_LALT', switch=False, keys_mod=_MockKeys)
        ev_down = KeyEvent(_MockKeys.KEY_LALT, modifiers=0, is_down=True)
        ev_up = KeyEvent(_MockKeys.KEY_LALT, modifiers=0, is_down=False)
        h_down = sc_hold.match(ev_down)
        h_up = sc_hold.match(ev_up)
        self.assertIsNotNone(h_down)
        self.assertTrue(h_down.pushed)
        self.assertTrue(h_down(False))
        self.assertIsNotNone(h_up)
        self.assertFalse(h_up.pushed)
        self.assertFalse(h_up(True))

        # Combo shortcut KEY_LCONTROL+KEY_K
        sc_combo = Shortcut('KEY_LCONTROL+KEY_K', switch=True, keys_mod=_MockKeys)
        self.assertIsNone(sc_combo.match(KeyEvent(_MockKeys.KEY_K, modifiers=0, is_down=True)))
        h_combo = sc_combo.match(KeyEvent(_MockKeys.KEY_K, modifiers=_MockKeys.MODIFIER_CTRL, is_down=True))
        self.assertIsNotNone(h_combo)
        self.assertTrue(h_combo(False))
        self.assertFalse(h_combo(True))

        # Repeat suppressed unless repeat=True
        self.assertIsNone(sc_combo.match(KeyEvent(_MockKeys.KEY_K, modifiers=_MockKeys.MODIFIER_CTRL, is_down=True, is_repeat=True)))

        # Unbound KEY_NONE
        sc_none = Shortcut('KEY_NONE', keys_mod=_MockKeys)
        self.assertFalse(sc_none.is_bound)
        self.assertIsNone(sc_none.match(KeyEvent(_MockKeys.KEY_NONE, 0, True)))

        # Invalid alias falls back safely
        sc_fb = parse_shortcut('KEY_INVALID_XYZ', default_sequence='KEY_F9', keys_mod=_MockKeys)
        self.assertTrue(sc_fb.is_bound)
        self.assertEqual(sc_fb.key, _MockKeys.KEY_F9)

    def test_transliteration_and_template_macros(self):
        self.assertEqual(transliterate_cyrillic(u'Об. 260'), u'Ob. 260')
        self.assertEqual(transliterate_cyrillic(u'Гарпия'), u'Garpiya')
        self.assertEqual(transliterate_cyrillic('\xd0\xa2-62\xd0\x90'), u'T-62A')
        self.assertEqual(to_ascii_font_text(u'Щука 123'), 'Shchuka 123')

        tpl = u'Target: {shortName} | {distance:.1f}m{if|{manualLock}: [LOCK]:}'
        rendered_lock = format_template(
            tpl, {'shortName': u'Об. 277', 'distance': 312.46, 'manualLock': True}, ascii_safe=True
        )
        self.assertEqual(rendered_lock, u'Target: Ob. 277 | 312.5m [LOCK]')

        rendered_auto = format_template(
            tpl, {'shortName': u'EBR 105', 'distance': 150.0, 'manualLock': False}, ascii_safe=True
        )
        self.assertEqual(rendered_auto, u'Target: EBR 105 | 150.0m')

        # Missing fields degrade cleanly without raising
        safe_missing = format_template(u'Aim: {missing:.2f}s', {}, ascii_safe=True)
        self.assertEqual(safe_missing, u'Aim: -s')


if __name__ == '__main__':
    unittest.main()
