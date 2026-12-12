# -*- coding: utf-8 -*-
"""Battle HUD controller managing aiming, target, and manual-lock overlay panels."""

from smart_sight.ui.hud_panel import HudTextPanel, parse_rgba_color
from smart_sight.utils.callbacks import CallbackLoop
from smart_sight.utils.text import format_template

_DRAG_HIGHLIGHT_BG = (35, 85, 145, 200)
_EDIT_HIGHLIGHT_BG = (22, 48, 82, 175)


def _default_time():
    import BigWorld
    return BigWorld.time()


class BattleHudController(object):
    """Updates pure-Python HUD panels periodically during battle and supports mouse dragging."""

    def __init__(
        self,
        config,
        mode_provider,
        aiming_info=None,
        target_provider=None,
        correction_provider=None,
        player_pos_provider=None,
        is_gui_visible_fn=None,
        time_fn=None,
        panel_factory=None,
        register_fn=None,
        cancel_fn=None,
        error_fn=None,
        on_position_saved=None
    ):
        self._cfg = config
        self._mode_provider = mode_provider
        self._aiming_info = aiming_info
        self._target_provider = target_provider
        self._correction_provider = correction_provider
        self._player_pos_provider = player_pos_provider
        self._is_gui_visible_fn = is_gui_visible_fn or (lambda: True)
        self._time_fn = time_fn or _default_time
        self._error_fn = error_fn
        self._on_position_saved = on_position_saved

        self._edit_mode = False
        self._drag_panel_key = None
        self._drag_offset = (0.0, 0.0)

        font = self._cfg.get('font', 'verdana_small.font')
        global_bg_alpha = self._cfg.get('backgroundAlpha')
        if global_bg_alpha is None:
            global_bg_alpha = 120
        global_bg_color = self._cfg.get('backgroundColor')
        if global_bg_color is None:
            global_bg_color = [12, 16, 22]
        panels_cfg = self._cfg.get('panels', {})
        factory = panel_factory or (lambda **kw: HudTextPanel(**kw))

        self._panels = {}
        self._panel_bg_colors = {}
        for key in ('aiming', 'target', 'correction'):
            pcfg = panels_cfg.get(key, {})
            panel_alpha = pcfg.get('backgroundAlpha')
            panel_color = pcfg.get('backgroundColor')
            bg_alpha = global_bg_alpha if panel_alpha is None else panel_alpha
            bg_raw = global_bg_color if panel_color is None else panel_color
            is_transparent_kw = (
                isinstance(bg_raw, basestring)
                and bg_raw.strip().lower() in ('', 'none', 'transparent')
            )
            has_explicit_alpha = (
                (isinstance(bg_raw, basestring) and len(bg_raw.strip().lstrip('#')) == 8)
                or (isinstance(bg_raw, (list, tuple)) and len(bg_raw) >= 4)
            )
            if is_transparent_kw:
                alpha_override = None
            elif not has_explicit_alpha or panel_alpha is not None:
                alpha_override = bg_alpha
            else:
                alpha_override = None
            bg_rgba = parse_rgba_color(bg_raw, default=(12, 16, 22, bg_alpha), alpha_override=alpha_override)
            self._panel_bg_colors[key] = bg_rgba
            self._panels[key] = factory(
                font=font,
                position=pcfg.get('defaultPosition', (0.0, 0.0)),
                color=pcfg.get('defaultColor', (200, 255, 200, 235)),
                horizontal_anchor=pcfg.get('horizontalAnchor', 'LEFT'),
                vertical_anchor=pcfg.get('verticalAnchor', 'TOP'),
                background_alpha=bg_rgba[3],
                background_color=bg_rgba,
            )

        interval = float(self._cfg.get('updateInterval', 0.10))
        self._loop = CallbackLoop(
            interval=interval,
            function=self.update_once,
            register_fn=register_fn,
            cancel_fn=cancel_fn,
            error_fn=error_fn
        )

    @property
    def is_active(self):
        return self._loop.is_active

    @property
    def enabled(self):
        return bool(self._cfg.get('enabled', True))

    @property
    def edit_mode(self):
        return self._edit_mode

    @property
    def is_dragging(self):
        return self._drag_panel_key is not None

    def _canonical_mode(self, mode_key):
        if mode_key in ('arty', 'only_arty', 'assault'):
            return 'arty'
        return mode_key

    def _panel_bg_for(self, key):
        if self._drag_panel_key == key:
            return _DRAG_HIGHLIGHT_BG
        if self._edit_mode:
            return _EDIT_HIGHLIGHT_BG
        return self._panel_bg_colors[key]

    def _get_panel_position(self, key, mode):
        pcfg = self._cfg.get('panels', {}).get(key, {})
        if self._drag_panel_key == key:
            return self._panels[key].position
        return pcfg.get('positions', {}).get(mode, pcfg.get('defaultPosition', (0.0, 0.0)))

    def _update_aiming_panel(self, mode_key):
        panel = self._panels['aiming']
        pcfg = self._cfg.get('panels', {}).get('aiming', {})
        if not pcfg.get('enabled', True):
            panel.set_visible(False)
            return

        data = self._aiming_info.get_data() if self._aiming_info is not None else None
        if data is None:
            if not self._edit_mode:
                panel.set_visible(False)
                return
            data = {
                'remainingAimingTime': 1.25,
                'aimingDistance': 320.0,
                'deviation': 0.95,
                'flyTime': 0.42,
                'hitAngleDeg': -2.5,
            }

        mode = self._canonical_mode(mode_key)
        pos = self._get_panel_position('aiming', mode)
        color = pcfg.get('colors', {}).get(mode, pcfg.get('defaultColor', (160, 245, 195, 235)))
        template = pcfg.get(
            'template',
            u'Aim:  {remainingAimingTime:.2f}s\nDist: {aimingDistance:.1f}m\nDev:  {deviation:.2f}m\nFly:  {flyTime:.2f}s\nAng:  {hitAngleDeg:+.1f} deg'
        )
        panel.set_layout(position=pos, color=color, background_color=self._panel_bg_for('aiming'))
        panel.set_text(format_template(template, data, ascii_safe=True))

    def _update_target_panel(self, mode_key):
        panel = self._panels['target']
        pcfg = self._cfg.get('panels', {}).get('target', {})
        if not pcfg.get('enabled', True):
            panel.set_visible(False)
            return

        target_info = self._target_provider() if self._target_provider is not None else None
        mode = self._canonical_mode(mode_key)
        pos = self._get_panel_position('target', mode)

        now = float(self._time_fn()) if target_info is not None else 0.0
        if target_info is None or target_info.is_expired(now):
            if not self._edit_mode:
                panel.set_visible(False)
                return
            color = pcfg.get('colorInsight', pcfg.get('defaultColor', (255, 110, 60, 240)))
            data = {
                'shortName': 'Target [Preview]',
                'distance': 300.0,
                'speedMS': 10.0,
                'speedKMH': 36.0,
                'insight': True,
                'manualLock': False,
            }
        else:
            player_pos = self._player_pos_provider() if self._player_pos_provider is not None else None
            dist = target_info.get_distance(player_pos=player_pos)
            speed_ms = target_info.get_speed()
            speed_val = float(speed_ms) if speed_ms is not None else 0.0
            insight = target_info.is_insight(now)
            manual_lock = not target_info.is_auto_locked

            if manual_lock and 'colorManual' in pcfg:
                color = pcfg['colorManual']
            elif insight:
                color = pcfg.get('colorInsight', pcfg.get('defaultColor', (255, 110, 60, 240)))
            else:
                color = pcfg.get('colorLost', (255, 175, 70, 230))

            data = {
                'shortName': target_info.short_name,
                'distance': dist if dist is not None else 0.0,
                'speedMS': speed_val,
                'speedKMH': speed_val * 3.6,
                'insight': insight,
                'manualLock': manual_lock,
            }

        template = pcfg.get(
            'template',
            u'Target: {shortName} | {distance:.1f}m | {speedKMH:.0f} km/h{if|{manualLock}: [LOCK]:}'
        )
        panel.set_layout(position=pos, color=color, background_color=self._panel_bg_for('target'))
        panel.set_text(format_template(template, data, ascii_safe=True))

    def _update_correction_panel(self, mode_key):
        panel = self._panels['correction']
        pcfg = self._cfg.get('panels', {}).get('correction', {})
        if not pcfg.get('enabled', True):
            panel.set_visible(False)
            return

        corr = self._correction_provider() if self._correction_provider is not None else None
        mode = self._canonical_mode(mode_key)
        pos = self._get_panel_position('correction', mode)
        color = pcfg.get('colors', {}).get(mode, pcfg.get('color', pcfg.get('defaultColor', (120, 255, 120, 240))))

        text = None
        if corr is not None and getattr(corr, 'enabled', False):
            if mode in ('arcade', 'sniper'):
                manual_dist = getattr(corr, 'manual_distance', None)
                if getattr(corr, 'manual_enabled', False) and manual_dist is not None:
                    tpl = pcfg.get('distanceTemplate', u'Distance locked: {value:.1f}m')
                    text = format_template(tpl, {'value': manual_dist}, ascii_safe=True)
            elif mode in ('strategic', 'arty'):
                manual_y = getattr(corr, 'manual_y', None)
                if getattr(corr, 'manual_enabled', False) and manual_y is not None:
                    tpl = pcfg.get('altitudeTemplate', u'Altitude locked: {value:.1f}m')
                    text = format_template(tpl, {'value': manual_y}, ascii_safe=True)

        if not text and self._edit_mode:
            if mode in ('strategic', 'arty'):
                tpl = pcfg.get('altitudeTemplate', u'Altitude locked: {value:.1f}m')
                text = format_template(tpl, {'value': 25.0}, ascii_safe=True)
            else:
                tpl = pcfg.get('distanceTemplate', u'Distance locked: {value:.1f}m')
                text = format_template(tpl, {'value': 250.0}, ascii_safe=True)

        if text:
            panel.set_layout(position=pos, color=color, background_color=self._panel_bg_for('correction'))
            panel.set_text(text)
        else:
            panel.set_visible(False)

    def update_once(self):
        """Render or hide all HUD panels for current state."""
        mode_key = self._mode_provider()
        if not self.enabled or mode_key is None or not self._is_gui_visible_fn():
            self.hide_all()
            return
        self._update_aiming_panel(mode_key)
        self._update_target_panel(mode_key)
        self._update_correction_panel(mode_key)

    def handle_mouse_button(self, is_down, cursor_pos, ctrl_held=False):
        """Start or finish dragging a HUD panel when Ctrl is held or edit_mode is active."""
        if not self.enabled or cursor_pos is None:
            return False
        mx, my = float(cursor_pos[0]), float(cursor_pos[1])

        if is_down:
            if not (ctrl_held or self._edit_mode):
                return False
            for key in ('correction', 'target', 'aiming'):
                panel = self._panels[key]
                if panel.hit_test(mx, my):
                    px, py = panel.position
                    self._drag_panel_key = key
                    self._drag_offset = (px - mx, py - my)
                    panel.set_background_color(_DRAG_HIGHLIGHT_BG)
                    return True
            return False

        if self._drag_panel_key is not None:
            self._finish_drag(save=True)
            return True
        return False

    def handle_mouse_move(self, cursor_pos):
        """Move currently dragged panel to follow cursor_pos in clip space."""
        if self._drag_panel_key is None or cursor_pos is None:
            return False
        panel = self._panels[self._drag_panel_key]
        nx = max(-0.98, min(0.98, float(cursor_pos[0]) + self._drag_offset[0]))
        ny = max(-0.98, min(0.98, float(cursor_pos[1]) + self._drag_offset[1]))
        panel.set_layout(position=(nx, ny))
        return True

    def _finish_drag(self, save=True):
        key = self._drag_panel_key
        if key is None:
            return
        panel = self._panels[key]
        self._drag_panel_key = None
        panel.set_background_color(_EDIT_HIGHLIGHT_BG if self._edit_mode else self._panel_bg_colors[key])

        if save:
            pos = [round(panel.position[0], 3), round(panel.position[1], 3)]
            mode = self._canonical_mode(self._mode_provider() or 'arcade')
            pcfg = self._cfg.setdefault('panels', {}).setdefault(key, {})
            pcfg.setdefault('positions', {})[mode] = pos
            pcfg['defaultPosition'] = list(pos)
            if self._on_position_saved is not None:
                self._on_position_saved(key, mode, pos)

    def cancel_drag(self, save=True):
        if self._drag_panel_key is not None:
            self._finish_drag(save=save)

    def toggle_edit_mode(self):
        self.cancel_drag(save=True)
        self._edit_mode = not self._edit_mode
        if self.enabled and self._mode_provider() is not None:
            self.update_once()
        return self._edit_mode

    def hide_all(self):
        for panel in self._panels.itervalues():
            panel.set_visible(False)

    def start(self):
        if not self.enabled:
            self.hide_all()
            return False
        self.update_once()
        return self._loop.start()

    def stop(self):
        self.cancel_drag(save=True)
        self._edit_mode = False
        stopped = self._loop.stop()
        self.hide_all()
        return stopped

    def toggle_enabled(self):
        new_state = not self.enabled
        self._cfg['enabled'] = new_state
        if not new_state:
            self.stop()
        elif self._mode_provider() is not None:
            self.start()
        return new_state

    def destroy(self):
        self.cancel_drag(save=False)
        self._edit_mode = False
        self._loop.stop()
        for panel in self._panels.itervalues():
            panel.destroy()
