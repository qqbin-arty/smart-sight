# -*- coding: utf-8 -*-
"""On-screen battle panel and hangar system notifications for Tanki 1.46.0.0."""

import sys
import traceback


def to_unicode(value):
    """Safely convert Python 2.7 str/unicode/other to unicode text."""
    if isinstance(value, unicode):
        return value
    if isinstance(value, str):
        try:
            return value.decode('utf-8')
        except UnicodeDecodeError:
            return value.decode('latin-1', 'replace')
    try:
        return unicode(value)
    except Exception:
        return unicode(repr(value))


def _log_err(msg):
    if isinstance(msg, unicode):
        msg = msg.encode('utf-8')
    sys.stdout.write('[SmartSight] %s\n' % msg)
    sys.stdout.flush()


def show_battle_message(text, color='green', key=None):
    """Display fading message on battlePlayerMessages panel. Returns True if shown."""
    try:
        from frameworks.wulf import WindowLayer
        from gui.Scaleform.daapi.view.battle.shared.messages import fading_messages
        from helpers import dependency
        from skeletons.gui.app_loader import IAppLoader

        app_loader = dependency.instance(IAppLoader)
        battle_app = app_loader.getDefBattleApp() if app_loader is not None else None
        if battle_app is None or battle_app.containerManager is None:
            return False

        view_container = battle_app.containerManager.getContainer(WindowLayer.VIEW)
        battle_page = view_container.getView() if view_container is not None else None
        if battle_page is None or not hasattr(battle_page, 'components'):
            return False

        panel = battle_page.components.get('battlePlayerMessages')
        method_name = fading_messages._COLOR_TO_METHOD.get(color)
        if panel is None or not method_name or not hasattr(panel, method_name):
            return False

        getattr(panel, method_name)(key or 'ss_msg', to_unicode(text))
        return True
    except Exception:
        _log_err('Battle message error:\n%s' % traceback.format_exc())
        return False


def show_hangar_message(text):
    """Display notification in hangar SystemMessages center. Returns True if shown."""
    try:
        from gui import SystemMessages
        SystemMessages.pushMessage(to_unicode(text), type=SystemMessages.SM_TYPE.Information)
        return True
    except Exception:
        _log_err('Hangar message error:\n%s' % traceback.format_exc())
        return False


def show_notification(text, color='green', key=None):
    """Show message in battle panel if in battle, otherwise in hangar notification center."""
    if show_battle_message(text, color=color, key=key):
        return True
    return show_hangar_message(text)
