# -*- coding: utf-8 -*-
"""Unit tests for smart_sight.core.hooks.HookManager (Python 2.7)."""

import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from smart_sight.core.hooks import HookManager


class _BaseMode(object):
    def get_point(self, x):
        return x * 2


class _SubMode(_BaseMode):
    pass


class _OwnMode(object):
    def calc(self, a, b=1):
        return a + b

    @staticmethod
    def stat(x):
        return x + 10

    @classmethod
    def clsm(cls, x):
        return (cls.__name__, x)


class HookManagerTestCase(unittest.TestCase):
    def setUp(self):
        self.hooks = HookManager()

    def tearDown(self):
        self.hooks.unhook_all()

    def test_hook_around_own_method_and_unhook(self):
        obj = _OwnMode()
        self.assertEqual(obj.calc(3, b=4), 7)

        def handler(orig, self_obj, a, b=1):
            return orig(self_obj, a, b=b) * 10

        self.hooks.hook_around(_OwnMode, 'calc', handler)
        self.assertEqual(self.hooks.count, 1)
        self.assertEqual(obj.calc(3, b=4), 70)

        self.hooks.unhook_all()
        self.assertEqual(self.hooks.count, 0)
        self.assertEqual(obj.calc(3, b=4), 7)

    def test_hook_inherited_method_does_not_affect_base_and_unhooks(self):
        base = _BaseMode()
        sub = _SubMode()

        def handler(orig, self_obj, x):
            return orig(self_obj, x) + 1

        self.hooks.hook_around(_SubMode, 'get_point', handler)
        self.assertEqual(base.get_point(5), 10)
        self.assertEqual(sub.get_point(5), 11)
        self.assertIn('get_point', _SubMode.__dict__)

        self.hooks.unhook_all()
        self.assertNotIn('get_point', _SubMode.__dict__)
        self.assertEqual(sub.get_point(5), 10)

    def test_hook_before_and_after_order(self):
        events = []

        class _Target(object):
            def run(self, val):
                events.append(('orig', val))
                return val + 1

        self.hooks.hook_before(_Target, 'run', lambda self_obj, val: events.append(('before', val)))
        self.hooks.hook_after(_Target, 'run', lambda self_obj, val: events.append(('after', val)))

        res = _Target().run(5)
        self.assertEqual(res, 6)
        self.assertEqual(events, [('before', 5), ('orig', 5), ('after', 5)])

        self.hooks.unhook_all()
        del events[:]
        self.assertEqual(_Target().run(5), 6)
        self.assertEqual(events, [('orig', 5)])

    def test_hook_module_function_and_descriptors(self):
        class _Box(object):
            pass

        _Box.fn = staticmethod(lambda x: x + 1)
        self.hooks.hook_around(_Box, 'fn', lambda orig, x: orig(x) * 2)
        self.assertEqual(_Box.fn(3), 8)
        self.hooks.unhook_all()
        self.assertEqual(_Box.fn(3), 4)

        self.hooks.hook_around(_OwnMode, 'stat', lambda orig, x: orig(x) * 2)
        self.assertEqual(_OwnMode.stat(5), 30)
        self.hooks.unhook_all()
        self.assertEqual(_OwnMode.stat(5), 15)

        self.hooks.hook_around(_OwnMode, 'clsm', lambda orig, cls, x: (orig(x), 'hooked'))
        self.assertEqual(_OwnMode.clsm(7), (('_OwnMode', 7), 'hooked'))
        self.hooks.unhook_all()
        self.assertEqual(_OwnMode.clsm(7), ('_OwnMode', 7))


if __name__ == '__main__':
    unittest.main()
