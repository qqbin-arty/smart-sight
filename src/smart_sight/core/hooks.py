# -*- coding: utf-8 -*-
"""Reversible hook manager supporting safe hot-reload in Python 2.7."""

import functools


class _HookRecord(object):
    __slots__ = ('target', 'attr', 'had_own', 'orig_raw')

    def __init__(self, target, attr, had_own, orig_raw):
        self.target = target
        self.attr = attr
        self.had_own = had_own
        self.orig_raw = orig_raw


class HookManager(object):
    """Installs and cleanly reverts monkey-patches on classes, instances, or modules."""

    def __init__(self):
        self._records = []

    def _get_original(self, target, attr):
        if isinstance(target, type) or hasattr(target, '__dict__'):
            target_dict = getattr(target, '__dict__', {})
            had_own = attr in target_dict
            orig_raw = target_dict[attr] if had_own else None
        else:
            had_own = hasattr(target, attr)
            orig_raw = getattr(target, attr, None)
        orig_callable = getattr(target, attr)
        return had_own, orig_raw, orig_callable

    def _wrap_descriptor(self, orig_raw, wrapper_fn):
        if isinstance(orig_raw, staticmethod):
            return staticmethod(wrapper_fn)
        if isinstance(orig_raw, classmethod):
            return classmethod(wrapper_fn)
        return wrapper_fn

    def hook_around(self, target, attr, handler):
        """Replace target.attr with handler(orig_callable, *args, **kwargs)."""
        had_own, orig_raw, orig_callable = self._get_original(target, attr)

        @functools.wraps(orig_callable)
        def _wrapper(*args, **kwargs):
            return handler(orig_callable, *args, **kwargs)

        setattr(target, attr, self._wrap_descriptor(orig_raw, _wrapper))
        self._records.append(_HookRecord(target, attr, had_own, orig_raw))
        return orig_callable

    def hook_before(self, target, attr, callback):
        """Invoke callback(*args, **kwargs) before original method."""
        def _handler(orig, *args, **kwargs):
            callback(*args, **kwargs)
            return orig(*args, **kwargs)

        return self.hook_around(target, attr, _handler)

    def hook_after(self, target, attr, callback):
        """Invoke callback(*args, **kwargs) after original method and return original result."""
        def _handler(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            callback(*args, **kwargs)
            return result

        return self.hook_around(target, attr, _handler)

    def unhook_all(self):
        """Restore all hooked attributes in reverse installation order."""
        while self._records:
            rec = self._records.pop()
            if rec.had_own:
                setattr(rec.target, rec.attr, rec.orig_raw)
            else:
                if hasattr(rec.target, rec.attr):
                    delattr(rec.target, rec.attr)

    @property
    def count(self):
        return len(self._records)
