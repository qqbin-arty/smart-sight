# -*- coding: utf-8 -*-
"""Unified keyboard event normalization and shortcut matching (single keys and modifier combos)."""


def _get_keys_mod(keys_mod=None):
    if keys_mod is not None:
        return keys_mod
    import Keys
    return Keys


def _default_is_key_down(key):
    import BigWorld
    return BigWorld.isKeyDown(key)


class KeyEvent(object):
    """Normalized keyboard event with self-modifier stripping."""

    __slots__ = ('key', 'modifiers', 'is_down', 'is_repeat')

    def __init__(self, key, modifiers=0, is_down=True, is_repeat=False):
        self.key = int(key)
        self.modifiers = int(modifiers)
        self.is_down = bool(is_down)
        self.is_repeat = bool(is_repeat)

    @classmethod
    def from_bigworld(cls, event, keys_mod=None, is_key_down_fn=None):
        """Parse BigWorld KeyEvent, stripping self-modifier flag when single modifier is pressed."""
        Keys = _get_keys_mod(keys_mod)
        key = int(event.key)
        mods = int(getattr(event, 'modifiers', 0))
        is_down = bool(event.isKeyDown())
        is_repeat = bool(event.isRepeatedEvent())

        mod_pairs = {
            Keys.KEY_LSHIFT: (Keys.KEY_RSHIFT, Keys.MODIFIER_SHIFT),
            Keys.KEY_RSHIFT: (Keys.KEY_LSHIFT, Keys.MODIFIER_SHIFT),
            Keys.KEY_LCONTROL: (Keys.KEY_RCONTROL, Keys.MODIFIER_CTRL),
            Keys.KEY_RCONTROL: (Keys.KEY_LCONTROL, Keys.MODIFIER_CTRL),
            Keys.KEY_LALT: (Keys.KEY_RALT, Keys.MODIFIER_ALT),
            Keys.KEY_RALT: (Keys.KEY_LALT, Keys.MODIFIER_ALT),
        }
        if key in mod_pairs:
            pair_key, flag = mod_pairs[key]
            down_fn = is_key_down_fn or _default_is_key_down
            if not down_fn(pair_key):
                mods &= ~flag

        return cls(key=key, modifiers=mods, is_down=is_down, is_repeat=is_repeat)


class ShortcutHandle(object):
    """Match result returned by Shortcut.match(key_event)."""

    __slots__ = ('switch', 'pushed')

    def __init__(self, switch, pushed):
        self.switch = bool(switch)
        self.pushed = bool(pushed)

    def __call__(self, current_value):
        if self.switch:
            return bool(current_value) != bool(self.pushed)
        return bool(self.pushed)


class Shortcut(object):
    """Matches single keys (e.g. 'KEY_LALT') or modifier combos ('KEY_LCONTROL+KEY_K')."""

    __slots__ = ('sequence', 'key', 'modifiers', 'switch', 'invert', 'repeat', 'is_bound')

    def __init__(self, sequence, switch=True, invert=False, repeat=False, keys_mod=None):
        Keys = _get_keys_mod(keys_mod)
        self.sequence = sequence or 'KEY_NONE'
        self.switch = bool(switch)
        self.invert = bool(invert)
        self.repeat = bool(repeat)
        self.key, self.modifiers, self.is_bound = self._parse_sequence(self.sequence, Keys)

    @staticmethod
    def _parse_sequence(sequence, Keys):
        if not sequence or not isinstance(sequence, basestring):
            return -1, 0, False
        parts = [p.strip() for p in str(sequence).split('+') if p.strip()]
        if not parts:
            return -1, 0, False

        mod_key_to_flag = {
            Keys.KEY_LSHIFT: Keys.MODIFIER_SHIFT,
            Keys.KEY_RSHIFT: Keys.MODIFIER_SHIFT,
            Keys.KEY_LCONTROL: Keys.MODIFIER_CTRL,
            Keys.KEY_RCONTROL: Keys.MODIFIER_CTRL,
            Keys.KEY_LALT: Keys.MODIFIER_ALT,
            Keys.KEY_RALT: Keys.MODIFIER_ALT,
        }

        codes = []
        for alias in parts:
            code = getattr(Keys, alias, None)
            if code is None:
                raise LookupError('Unknown key alias: %r' % alias)
            codes.append(code)

        main_key = codes.pop()
        if main_key == getattr(Keys, 'KEY_NONE', -1):
            return -1, 0, False

        modifiers = 0
        for mod_code in codes:
            if mod_code not in mod_key_to_flag:
                raise LookupError('Only Shift/Ctrl/Alt keys can be used as modifiers')
            modifiers |= mod_key_to_flag[mod_code]

        return int(main_key), int(modifiers), True

    def match(self, key_event):
        if not self.is_bound:
            return None
        if key_event.key == self.key and key_event.modifiers == self.modifiers:
            if not key_event.is_repeat or self.repeat:
                return ShortcutHandle(self.switch, bool(key_event.is_down) != bool(self.invert))
        return None


def parse_shortcut(sequence, default_sequence=None, switch=True, invert=False, repeat=False, keys_mod=None):
    """Safely build a Shortcut from config string, falling back to default_sequence on error."""
    try:
        return Shortcut(sequence, switch=switch, invert=invert, repeat=repeat, keys_mod=keys_mod)
    except Exception:
        if default_sequence is not None:
            try:
                return Shortcut(default_sequence, switch=switch, invert=invert, repeat=repeat, keys_mod=keys_mod)
            except Exception:
                pass
        return Shortcut('KEY_NONE', switch=switch, invert=invert, repeat=repeat, keys_mod=keys_mod)
