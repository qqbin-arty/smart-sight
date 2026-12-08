# -*- coding: utf-8 -*-
"""Periodic callback loop utility compatible with BigWorld.callback and offline tests."""

import traceback


def _default_register(delay, fn):
    import BigWorld
    return BigWorld.callback(delay, fn)


def _default_cancel(cb_id):
    import BigWorld
    try:
        BigWorld.cancelCallback(cb_id)
    except ValueError:
        pass


class CallbackLoop(object):
    """Schedules a recurring callback at fixed interval with safe start/stop/error handling."""

    __slots__ = ('_interval', '_function', '_register_fn', '_cancel_fn', '_error_fn', '_cb_id', '_active')

    def __init__(self, interval, function, register_fn=None, cancel_fn=None, error_fn=None):
        self._interval = float(interval)
        self._function = function
        self._register_fn = register_fn or _default_register
        self._cancel_fn = cancel_fn or _default_cancel
        self._error_fn = error_fn
        self._cb_id = None
        self._active = False

    @property
    def is_active(self):
        return self._active

    @property
    def interval(self):
        return self._interval

    def _on_tick(self):
        if not self._active:
            return
        self._cb_id = self._register_fn(self._interval, self._on_tick)
        try:
            self._function()
        except Exception:
            if self._error_fn is not None:
                self._error_fn(traceback.format_exc())

    def start(self, delay=None):
        """Start periodic loop; no-op if already active."""
        if self._active:
            return False
        self._active = True
        first_delay = self._interval if delay is None else float(delay)
        self._cb_id = self._register_fn(first_delay, self._on_tick)
        return True

    def stop(self):
        """Stop periodic loop and cancel any pending BigWorld callback."""
        if not self._active and self._cb_id is None:
            return False
        self._active = False
        cb_id = self._cb_id
        self._cb_id = None
        if cb_id is not None:
            self._cancel_fn(cb_id)
        return True
