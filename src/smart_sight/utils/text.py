# -*- coding: utf-8 -*-
"""Template macro formatting and ASCII/font-safe transliteration helpers."""

import re

from smart_sight.utils.messages import to_unicode

_CYRILLIC_MAP = {
    u'А': u'A', u'Б': u'B', u'В': u'V', u'Г': u'G', u'Д': u'D', u'Е': u'E',
    u'Ё': u'E', u'Ж': u'Zh', u'З': u'Z', u'И': u'I', u'Й': u'Y', u'К': u'K',
    u'Л': u'L', u'М': u'M', u'Н': u'N', u'О': u'O', u'П': u'P', u'Р': u'R',
    u'С': u'S', u'Т': u'T', u'У': u'U', u'Ф': u'F', u'Х': u'Kh', u'Ц': u'Ts',
    u'Ч': u'Ch', u'Ш': u'Sh', u'Щ': u'Shch', u'Ъ': u'', u'Ы': u'Y', u'Ь': u'',
    u'Э': u'E', u'Ю': u'Yu', u'Я': u'Ya',
    u'а': u'a', u'б': u'b', u'в': u'v', u'г': u'g', u'д': u'd', u'е': u'e',
    u'ё': u'e', u'ж': u'zh', u'з': u'z', u'и': u'i', u'й': u'y', u'к': u'k',
    u'л': u'l', u'м': u'm', u'н': u'n', u'о': u'o', u'п': u'p', u'р': u'r',
    u'с': u's', u'т': u't', u'у': u'u', u'ф': u'f', u'х': u'kh', u'ц': u'ts',
    u'ч': u'ch', u'ш': u'sh', u'щ': u'shch', u'ъ': u'', u'ы': u'y', u'ь': u'',
    u'э': u'e', u'ю': u'yu', u'я': u'ya',
}

_IF_MACRO_RE = re.compile(r'\{if\|([^{}]*(?:\{[^{}]*\}[^{}]*)*):([^:{}]*):([^}]*)\}')
_FIELD_RE = re.compile(r'\{([a-zA-Z_][a-zA-Z0-9_]*)(?::([^{}]*))?\}')


def transliterate_cyrillic(text):
    """Transliterate Russian Cyrillic text to ASCII for BigWorld .font rendering."""
    u = to_unicode(text)
    return u''.join(_CYRILLIC_MAP.get(ch, ch) for ch in u)


def to_ascii_font_text(text):
    """Convert text to clean ASCII-safe unicode (transliterating Cyrillic and replacing unknown chars)."""
    trans = transliterate_cyrillic(text)
    return trans.encode('ascii', 'replace').decode('ascii')


def _is_truthy_condition(cond_str):
    s = cond_str.strip().lower()
    if s in ('', '0', '0.0', 'false', 'no', 'n', 'none', 'null', 'off'):
        return False
    if s in ('1', 'true', 'yes', 'y', 'on'):
        return True
    try:
        return float(s) != 0.0
    except ValueError:
        return True


def _format_fields(text, data):
    def _replace(match):
        key = match.group(1)
        spec = match.group(2)
        if key not in data or data[key] is None:
            return u'-'
        val = data[key]
        if spec:
            try:
                return (u'{:' + to_unicode(spec) + u'}').format(val)
            except Exception:
                return to_unicode(val)
        return to_unicode(val)

    return _FIELD_RE.sub(_replace, text)


def format_template(template, data=None, ascii_safe=False):
    """Evaluate {if|cond:true:false} macros and {field:spec} placeholders safely."""
    text = to_unicode(template)
    ctx = data or {}

    def _replace_if(match):
        cond_raw, true_branch, false_branch = match.groups()
        cond_eval = _format_fields(cond_raw, ctx)
        return true_branch if _is_truthy_condition(cond_eval) else false_branch

    # Resolve conditional macros (up to a few passes for safety)
    for _ in xrange(4):
        updated = _IF_MACRO_RE.sub(_replace_if, text)
        if updated == text:
            break
        text = updated

    result = _format_fields(text, ctx)
    if ascii_safe:
        return to_ascii_font_text(result)
    return result
