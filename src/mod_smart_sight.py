# -*- coding: utf-8 -*-
"""Entry point for Smart Sight mod (scripts/client/gui/mods/mod_smart_sight.pyc)."""

import sys
import traceback


def _log(msg):
    sys.stdout.write('[SmartSight] %s\n' % msg)
    sys.stdout.flush()


def init():
    try:
        import smart_sight.core.loader as loader
        loader.init()
    except Exception:
        _log('Failed to initialize mod:\n%s' % traceback.format_exc())


def fini():
    try:
        import smart_sight.core.loader as loader
        loader.fini()
    except Exception:
        _log('Failed to finalize mod:\n%s' % traceback.format_exc())
