# -*- coding: utf-8 -*-
"""Mod lifecycle loader, AimCorrection, TargetScanner, AimingInfo, HUD overlay, plugins, and hot-reload."""

import sys
import time
import traceback

from smart_sight.aiming.arcade import ArcadeAimCorrection
from smart_sight.aiming.info import AimingInfo
from smart_sight.aiming.sniper import SniperAimCorrection
from smart_sight.aiming.strategic import StrategicAimCorrection
from smart_sight.config.settings import load_config, save_config
from smart_sight.core.hooks import HookManager
from smart_sight.plugins.advanced_arty import AdvancedArtyPlugin
from smart_sight.plugins.gun_marker_fix import GunMarkerFixPlugin
from smart_sight.scanner.tracker import TargetScanMode, TargetScanner
from smart_sight.ui.hud_controller import BattleHudController
from smart_sight.utils.callbacks import CallbackLoop
from smart_sight.utils.keyboard import KeyEvent, parse_shortcut
from smart_sight.utils.messages import show_battle_message, show_notification, to_unicode

_hooks = HookManager()
_initialized = False
_last_shot_log_time = 0.0
_last_err_log_time = 0.0
_active_mode = None
_active_ctrl = None
_last_effective_shot_point = None

_config = None
_config_path = None
_arcade_correction = None
_sniper_correction = None
_spg_correction = None
_arty_correction = None
_target_scanner = None
_scan_loop = None
_aiming_info = None
_hud_controller = None
_advanced_arty = None
_gun_marker_fix = None

_SPG_MODES = ('strategic', 'arty', 'only_arty', 'assault')
_AIM_MODES = ('arcade', 'sniper')


def log(msg):
    if isinstance(msg, unicode):
        msg = msg.encode('utf-8')
    sys.stdout.write('[SmartSight] %s\n' % msg)
    sys.stdout.flush()


def _is_debug_enabled():
    return bool(_config is not None and _config.get('debug', False))


def debug_log(msg):
    if not _is_debug_enabled():
        return
    if isinstance(msg, unicode):
        log(u'[DEBUG] %s' % msg)
    else:
        log('[DEBUG] %s' % msg)


def _notify(text, color='green', key=None, battle_only=False):
    if _config is not None and not _config['notifications'].get('enabled', True):
        return False
    if battle_only:
        return show_battle_message(text, color=color, key=key)
    return show_notification(text, color=color, key=key)


def _get_active_correction():
    if _active_mode == 'arcade':
        return _arcade_correction
    if _active_mode == 'sniper':
        return _sniper_correction
    if _active_mode == 'strategic':
        return _spg_correction
    if _active_mode in ('arty', 'only_arty', 'assault'):
        return _arty_correction
    return _spg_correction


def _get_mode_config_section(mode_key):
    if _config is None:
        return None
    if mode_key in ('arty', 'only_arty', 'assault'):
        return _config.get('arty')
    return _config.get(mode_key)


def _unlock_all_manual():
    if _arcade_correction is not None:
        _arcade_correction.unlock_manual_distance()
    if _sniper_correction is not None:
        _sniper_correction.unlock_manual_distance()
    if _spg_correction is not None:
        _spg_correction.unlock_manual_y()
    if _arty_correction is not None:
        _arty_correction.unlock_manual_y()


def _get_scan_ray_and_point(ctrl):
    if ctrl is None:
        return None, None
    camera = getattr(ctrl, 'camera', None)
    aiming_system = getattr(camera, 'aimingSystem', None) if camera is not None else None
    matrix = getattr(aiming_system, 'matrix', None) if aiming_system is not None else None
    if matrix is None:
        return None, None
    return matrix.applyToAxis(2), matrix.applyToOrigin()


def _get_position_above_vehicle(ctrl):
    if ctrl is None:
        return None
    camera = getattr(ctrl, 'camera', None)
    aiming_system = getattr(camera, 'aimingSystem', None) if camera is not None else None
    prov = getattr(aiming_system, 'positionAboveVehicleProv', None) if aiming_system is not None else None
    if prov is None:
        return None
    val = getattr(prov, 'value', None)
    if val is None:
        return None
    try:
        import Math
        return Math.Vector3(val[0], val[1], val[2])
    except ImportError:
        return (val[0], val[1], val[2])


def _get_player_position():
    try:
        import BigWorld
        player = BigWorld.player()
        if player is not None:
            return player.getOwnVehiclePosition()
    except Exception:
        pass
    return None


def _get_reticle_target():
    try:
        import BigWorld
        return BigWorld.target()
    except Exception:
        return None


def _is_battle_gui_visible():
    try:
        import BigWorld
        player = BigWorld.player()
        aih = getattr(player, 'inputHandler', None) if player is not None else None
        if aih is not None:
            return bool(getattr(aih, 'isGuiVisible', True))
    except Exception:
        pass
    return True


def _on_scan_tick():
    if _target_scanner is None or _active_mode is None:
        return
    target_info, event = _target_scanner.update()
    if event is not None and _is_debug_enabled():
        if event == 'locked' and target_info is not None:
            name_u = to_unicode(target_info.short_name)
            if _active_mode in _SPG_MODES:
                corr = _get_active_correction()
                eff_offset = corr.get_effective_height_offset(target_info) if corr is not None else 0.0
                debug_log(u'[%s] Locked target %s (id=%s, height=%.2fm, offset=+%.2fm)' % (
                    _active_mode, name_u, target_info.vehicle_id, target_info.height, eff_offset
                ))
            else:
                debug_log(u'[%s] Locked target %s (id=%s)' % (
                    _active_mode or 'scan', name_u, target_info.vehicle_id
                ))
        elif event in ('expired', 'dead'):
            debug_log('[%s] Target unlocked (%s).' % (_active_mode or 'scan', event))


def _gun_marker_context_provider():
    if _active_mode not in _AIM_MODES or _active_ctrl is None or _target_scanner is None:
        return None
    corr = _get_active_correction()
    if corr is None or not corr.enabled or not corr.fix_gun_marker:
        return None

    target_info = _target_scanner.current_target
    player_pos = _get_player_position()
    try:
        import BigWorld
        now = BigWorld.time()
    except Exception:
        now = None

    if not corr.has_active_correction(target_info=target_info, player_pos=player_pos, now=now):
        return None

    if _active_mode == 'arcade':
        pos_above = _get_position_above_vehicle(_active_ctrl)
        if pos_above is None:
            return None
        is_manual = corr.is_manual_active
        target_id = target_info.vehicle_id if (target_info is not None and not is_manual) else None

        def arcade_collider(start, end):
            return corr.get_gun_marker_collision_point(
                start, end, pos_above, target_info=target_info, player_pos=player_pos, now=now
            )

        return arcade_collider, is_manual, target_id

    if _active_mode == 'sniper':
        _ray, scan_point = _get_scan_ray_and_point(_active_ctrl)
        if scan_point is None:
            return None
        is_manual = corr.is_manual_active
        target_id = target_info.vehicle_id if (target_info is not None and not is_manual) else None

        def sniper_collider(start, end):
            return corr.get_gun_marker_collision_point(
                start, end, scan_point, target_info=target_info, player_pos=player_pos, now=now
            )

        return sniper_collider, is_manual, target_id

    return None


def _init_components_from_config():
    global _config, _config_path
    global _arcade_correction, _sniper_correction, _spg_correction, _arty_correction
    global _target_scanner, _scan_loop, _aiming_info, _hud_controller
    global _advanced_arty, _gun_marker_fix

    _config, _config_path = load_config()
    arc = _config['arcade']
    snp = _config['sniper']
    sc = _config['strategic']
    ac = _config['arty']
    tt = _config['targetTracker']
    ai = _config['aimingInfo']

    _arcade_correction = ArcadeAimCorrection(
        enabled=bool(arc['enabled']),
        manual_enabled=bool(arc['manualEnabled']),
        target_enabled=bool(arc['targetEnabled']),
        fix_gun_marker=bool(arc['fixGunMarker']),
        min_distance=float(arc['minDistance']),
        max_distance=float(arc['maxDistance'])
    )
    _sniper_correction = SniperAimCorrection(
        enabled=bool(snp['enabled']),
        manual_enabled=bool(snp['manualEnabled']),
        target_enabled=bool(snp['targetEnabled']),
        fix_gun_marker=bool(snp['fixGunMarker']),
        min_distance=float(snp['minDistance']),
        max_distance=float(snp['maxDistance'])
    )

    max_target_offset = sc.get('maxTargetOffset', 45.0)
    _spg_correction = StrategicAimCorrection(
        enabled=bool(sc['enabled']),
        ignore_vehicles=bool(sc['ignoreVehicles']),
        target_enabled=bool(sc['targetEnabled']),
        manual_enabled=bool(sc['manualEnabled']),
        height_multiplier=float(sc['heightMultiplier']),
        height_step=float(sc['heightStep']),
        min_height_multiplier=float(sc['minHeightMultiplier']),
        max_height_multiplier=float(sc['maxHeightMultiplier']),
        fixed_height_offset=sc['fixedHeightOffset'],
        max_target_offset=max_target_offset
    )
    _arty_correction = StrategicAimCorrection(
        enabled=bool(ac['enabled']),
        ignore_vehicles=bool(ac['ignoreVehicles']),
        target_enabled=bool(ac['targetEnabled']),
        manual_enabled=bool(ac['manualEnabled']),
        height_multiplier=float(sc['heightMultiplier']),
        height_step=float(sc['heightStep']),
        min_height_multiplier=float(sc['minHeightMultiplier']),
        max_height_multiplier=float(sc['maxHeightMultiplier']),
        fixed_height_offset=sc['fixedHeightOffset'],
        max_target_offset=max_target_offset
    )

    scan_mode = TargetScanMode(
        use_standard=bool(tt.get('useStandardMode', True)),
        use_xray=bool(tt.get('useXRayMode', True)),
        use_bbox=bool(tt.get('useBBoxMode', False)),
        use_beps=bool(tt.get('useBEpsMode', True)),
        max_distance=float(tt.get('maxDistance', 720.0)),
        bounds_scalar=float(tt.get('boundsScalar', 2.5)),
        auto_scan_interval=float(tt.get('autoScanInterval', 0.04)),
        expiry_timeout=float(tt['expiryTimeout']),
        relock_timeout=float(tt.get('relockTimeout', 0.16)),
        skip_gun=bool(tt.get('skipGun', False))
    )
    _target_scanner = TargetScanner(
        scan_mode=scan_mode,
        auto_scan_activated=bool(tt.get('autoScanEnabled', True)),
        default_height=float(sc['defaultVehicleHeight'])
    )
    _scan_loop = CallbackLoop(
        interval=scan_mode.auto_scan_interval,
        function=_on_scan_tick,
        error_fn=lambda tb: log('Error in scan loop:\n%s' % tb)
    )
    _aiming_info = (
        AimingInfo(aiming_threshold=float(ai.get('aimingThreshold', 1.05)))
        if ai.get('enabled', True) else None
    )
    def _on_hud_position_saved(panel_key, mode, pos):
        save_config(_config, _config_path)
        msg = u'SmartSight: Панель %s сохранена (%.2f, %.2f)' % (panel_key, pos[0], pos[1])
        debug_log(msg)
        _notify(msg, color='green', key='ss_hud_pos', battle_only=True)

    _hud_controller = BattleHudController(
        config=_config['gui'],
        mode_provider=lambda: _active_mode,
        aiming_info=_aiming_info,
        target_provider=lambda: _target_scanner.current_target if _target_scanner is not None else None,
        correction_provider=_get_active_correction,
        player_pos_provider=_get_player_position,
        is_gui_visible_fn=_is_battle_gui_visible,
        error_fn=lambda tb: log('Error in HUD loop:\n%s' % tb),
        on_position_saved=_on_hud_position_saved
    )
    _advanced_arty = AdvancedArtyPlugin(
        config=_config['plugins']['advancedArty'],
        hooks=_hooks,
        log_fn=debug_log,
        notify_fn=_notify
    )
    _gun_marker_fix = GunMarkerFixPlugin(
        hooks=_hooks,
        context_provider=_gun_marker_context_provider,
        log_fn=debug_log
    )


def _purge_smart_sight_modules():
    """Remove smart_sight modules from sys.modules and return a snapshot for rollback."""
    snapshot = {}
    for name in list(sys.modules.keys()):
        if name == 'smart_sight' or name.startswith('smart_sight.'):
            snapshot[name] = sys.modules.pop(name)
    return snapshot


def _restore_smart_sight_modules(snapshot):
    """Restore previously loaded smart_sight modules into sys.modules."""
    for name in list(sys.modules.keys()):
        if name == 'smart_sight' or name.startswith('smart_sight.'):
            sys.modules.pop(name, None)
    sys.modules.update(snapshot)


def reload_mod():
    debug_log('Hot-reload triggered...')
    prev_modules = None
    try:
        fini()
        prev_modules = _purge_smart_sight_modules()
        loader_mod = __import__('smart_sight.core.loader', {}, {}, ['init'], 0)
        loader_mod.init()
        loader_mod.debug_log('Hot-reload completed successfully.')
        loader_mod._notify('SmartSight: Hot-reload OK', color='yellow', key='ss_reload')
        return True
    except Exception:
        log('Hot-reload failed:\n%s' % traceback.format_exc())
        if prev_modules:
            try:
                failed_loader = sys.modules.get('smart_sight.core.loader')
                if failed_loader is not None and failed_loader is not prev_modules.get('smart_sight.core.loader'):
                    try:
                        failed_loader.fini()
                    except Exception:
                        pass
                _restore_smart_sight_modules(prev_modules)
                init()
                log('Restored previous SmartSight instance after failed hot-reload.')
                _notify('SmartSight: Hot-reload FAILED (restored)', color='red', key='ss_reload')
            except Exception:
                log('Failed to restore previous SmartSight instance:\n%s' % traceback.format_exc())
        return False


def _install_spg_mode_hooks(mode_cls, mode_key, label, correction):
    import BigWorld

    def on_enable(self, *args, **kwargs):
        global _active_mode, _active_ctrl
        if not getattr(self, 'isEnabled', True):
            return
        _active_mode = mode_key
        _active_ctrl = self
        if _scan_loop is not None:
            _scan_loop.start()
        if _hud_controller is not None:
            _hud_controller.start()
        if _is_debug_enabled():
            state = 'ON' if correction.enabled else 'OFF'
            if mode_key in ('arty', 'only_arty') and _advanced_arty is not None:
                ortho_state = 'ON' if _advanced_arty.is_orthogonal_active() else 'OFF'
                debug_log('Entered %s (AimCorrection=%s, target=%s, ortho=%s, h*%.2f).' % (
                    label, state, correction.target_enabled, ortho_state, correction.height_multiplier
                ))
            else:
                debug_log('Entered %s (AimCorrection=%s, h*%.2f).' % (
                    label, state, correction.height_multiplier
                ))

    def on_disable(self, *args, **kwargs):
        global _active_mode, _active_ctrl, _last_effective_shot_point
        correction.unlock_manual_y()
        if _active_mode == mode_key:
            _active_mode = None
            _active_ctrl = None
            _last_effective_shot_point = None
            if _scan_loop is not None:
                _scan_loop.stop()
            if _hud_controller is not None:
                _hud_controller.stop()
            debug_log('Left %s.' % label)

    def on_get_desired_shot_point(orig, self, *args, **kwargs):
        global _last_shot_log_time, _last_err_log_time, _last_effective_shot_point
        orig_point = orig(self, *args, **kwargs)
        if orig_point is None:
            return None
        try:
            now = BigWorld.time()
            target_info = _target_scanner.current_target

            corrected = correction.correct_shot_point(
                orig_point, target_info=target_info, now=now
            )
            _last_effective_shot_point = corrected

            if _is_debug_enabled():
                wall_now = time.time()
                if wall_now - _last_shot_log_time >= 2.0:
                    _last_shot_log_time = wall_now
                    delta_y = corrected.y - orig_point.y
                    target_label = to_unicode(target_info.short_name) if (target_info is not None and not target_info.is_expired(now)) else u'None'
                    debug_log(u'[%s] shotPoint origY=%.2f -> corrY=%.2f (dY=%+.2f), target=%s, manualY=%r, enabled=%s' % (
                        mode_key, orig_point.y, corrected.y, delta_y, target_label, correction.manual_y, correction.enabled
                    ))
            return corrected
        except Exception:
            wall_now = time.time()
            if wall_now - _last_err_log_time >= 5.0:
                _last_err_log_time = wall_now
                log('Error in %s getDesiredShotPoint:\n%s' % (label, traceback.format_exc()))
            return orig_point

    _hooks.hook_after(mode_cls, 'enable', on_enable)
    _hooks.hook_before(mode_cls, 'disable', on_disable)
    _hooks.hook_around(mode_cls, 'getDesiredShotPoint', on_get_desired_shot_point)


def _install_aim_mode_hooks(mode_cls, mode_key, label, correction):
    import BigWorld

    def on_enable(self, *args, **kwargs):
        global _active_mode, _active_ctrl
        if not getattr(self, 'isEnabled', True):
            return
        _active_mode = mode_key
        _active_ctrl = self
        if _scan_loop is not None:
            _scan_loop.start()
        if _hud_controller is not None:
            _hud_controller.start()
        if _is_debug_enabled():
            debug_log('Entered %s (AimCorrection=%s, target=%s, fixGunMarker=%s).' % (
                label,
                'ON' if correction.enabled else 'OFF',
                correction.target_enabled,
                correction.fix_gun_marker
            ))

    def on_disable(self, *args, **kwargs):
        global _active_mode, _active_ctrl, _last_effective_shot_point
        correction.unlock_manual_distance()
        if _active_mode == mode_key:
            _active_mode = None
            _active_ctrl = None
            _last_effective_shot_point = None
            if _scan_loop is not None:
                _scan_loop.stop()
            if _hud_controller is not None:
                _hud_controller.stop()
            debug_log('Left %s.' % label)

    def on_get_desired_shot_point(orig, self, *args, **kwargs):
        global _last_err_log_time, _last_effective_shot_point
        orig_point = orig(self, *args, **kwargs)
        if orig_point is None:
            return None
        try:
            now = BigWorld.time()
            target_info = _target_scanner.current_target
            scan_ray, scan_point = _get_scan_ray_and_point(self)
            player_pos = _get_player_position()
            reticle_target = _get_reticle_target()

            if mode_key == 'arcade':
                pos_above = _get_position_above_vehicle(self)
                corrected = correction.correct_shot_point(
                    orig_point,
                    scan_ray=scan_ray,
                    scan_point=scan_point,
                    pos_above_vehicle=pos_above,
                    target_info=target_info,
                    player_pos=player_pos,
                    reticle_target=reticle_target,
                    now=now
                )
            else:
                corrected = correction.correct_shot_point(
                    orig_point,
                    scan_ray=scan_ray,
                    scan_point=scan_point,
                    target_info=target_info,
                    player_pos=player_pos,
                    reticle_target=reticle_target,
                    now=now
                )
            _last_effective_shot_point = corrected
            return corrected
        except Exception:
            wall_now = time.time()
            if wall_now - _last_err_log_time >= 5.0:
                _last_err_log_time = wall_now
                log('Error in %s getDesiredShotPoint:\n%s' % (label, traceback.format_exc()))
            return orig_point

    _hooks.hook_after(mode_cls, 'enable', on_enable)
    _hooks.hook_before(mode_cls, 'disable', on_disable)
    _hooks.hook_around(mode_cls, 'getDesiredShotPoint', on_get_desired_shot_point)


def _install_game_hooks():
    import BigWorld
    import GUI
    import Keys
    import game
    import aih_constants
    import Vehicle
    import AvatarInputHandler
    import AvatarInputHandler.control_modes as control_modes

    hk = _config['hotkeys']
    reload_sc = parse_shortcut(hk.get('hotReload'), 'KEY_F10')
    edit_hud_sc = parse_shortcut(hk.get('editHudLayout'), 'KEY_LCONTROL+KEY_F6')
    toggle_hud_sc = parse_shortcut(hk.get('toggleHud'), 'KEY_F6')
    toggle_sc = parse_shortcut(hk.get('toggleStrategic'), 'KEY_F9')
    toggle_target_sc = parse_shortcut(hk.get('toggleTargetCorrection'), 'KEY_F7')
    toggle_autoscan_sc = parse_shortcut(hk.get('toggleAutoScan'), 'KEY_F8')
    ortho_sc = parse_shortcut(hk.get('toggleOrthogonalView'), 'KEY_P')
    manual_sc = parse_shortcut(hk.get('manualHeightLock'), 'KEY_LALT', switch=False)
    manual_target_sc = parse_shortcut(hk.get('manualTargetLock'), 'KEY_K')
    dec_sc = parse_shortcut(hk.get('heightDecrease'), 'KEY_J')
    inc_sc = parse_shortcut(hk.get('heightIncrease'), 'KEY_L')

    def _get_cursor_pos():
        try:
            pos = GUI.mcursor().position
            return (float(pos[0]), float(pos[1]))
        except Exception:
            return None

    def on_game_mouse_event(orig, event):
        if _hud_controller is not None and _hud_controller.is_dragging:
            cursor_pos = _get_cursor_pos()
            if cursor_pos is not None and _hud_controller.handle_mouse_move(cursor_pos):
                return True
        return orig(event)

    def on_game_key_event(orig, event):
        if (
            _hud_controller is not None
            and _active_mode is not None
            and event.key == Keys.KEY_LEFTMOUSE
            and not event.isRepeatedEvent()
        ):
            ctrl_held = bool(
                BigWorld.isKeyDown(Keys.KEY_LCONTROL)
                or BigWorld.isKeyDown(Keys.KEY_RCONTROL)
                or (int(getattr(event, 'modifiers', 0)) & Keys.MODIFIER_CTRL)
            )
            cursor_visible = False
            try:
                cursor_visible = bool(GUI.mcursor().visible)
            except Exception:
                cursor_visible = False
            if event.isKeyDown():
                if (ctrl_held or _hud_controller.edit_mode) and (cursor_visible or ctrl_held):
                    if _hud_controller.handle_mouse_button(True, _get_cursor_pos(), ctrl_held=ctrl_held):
                        return True
            elif _hud_controller.is_dragging:
                if _hud_controller.handle_mouse_button(False, _get_cursor_pos(), ctrl_held=ctrl_held):
                    return True

        kb_event = KeyEvent.from_bigworld(event)

        if not kb_event.is_down and _hud_controller is not None and _hud_controller.is_dragging:
            if kb_event.key in (Keys.KEY_LCONTROL, Keys.KEY_RCONTROL) and not _hud_controller.edit_mode:
                _hud_controller.cancel_drag(save=True)

        if kb_event.is_down and not kb_event.is_repeat:
            if reload_sc.match(kb_event) is not None:
                reload_mod()
                return True

            if edit_hud_sc.match(kb_event) is not None and _hud_controller is not None and _active_mode is not None:
                edit_on = _hud_controller.toggle_edit_mode()
                msg = u'SmartSight HUD Редактирование: %s (перетаскивайте панели ЛКМ)' % ('ON' if edit_on else 'OFF')
                debug_log(msg)
                _notify(msg, color='yellow' if edit_on else 'green', key='ss_hud_edit', battle_only=True)
                return True

            if toggle_hud_sc.match(kb_event) is not None and _hud_controller is not None:
                new_hud_state = _hud_controller.toggle_enabled()
                save_config(_config, _config_path)
                msg = u'SmartSight HUD: %s' % ('ON' if new_hud_state else 'OFF')
                debug_log(msg)
                _notify(msg, color='green' if new_hud_state else 'yellow', key='ss_hud')
                return True

            if toggle_sc.match(kb_event) is not None:
                if _active_mode in _AIM_MODES:
                    corr = _get_active_correction()
                    corr.enabled = not corr.enabled
                    _get_mode_config_section(_active_mode)['enabled'] = corr.enabled
                    if not corr.enabled:
                        corr.unlock_manual_distance()
                    save_config(_config, _config_path)
                    msg = u'SmartSight %s AimCorrection: %s' % (_active_mode.upper(), 'ON' if corr.enabled else 'OFF')
                    debug_log(msg)
                    _notify(msg, color='green' if corr.enabled else 'red', key='ss_toggle', battle_only=True)
                    return True

                if _active_mode in ('arty', 'only_arty', 'assault'):
                    corr = _arty_correction
                    corr.enabled = not corr.enabled
                    _config['arty']['enabled'] = corr.enabled
                    mode_label = 'ASSAULT' if _active_mode == 'assault' else 'ARTY'
                elif _active_mode == 'strategic':
                    corr = _spg_correction
                    corr.enabled = not corr.enabled
                    _config['strategic']['enabled'] = corr.enabled
                    mode_label = 'STRATEGIC'
                else:
                    new_state = not _spg_correction.enabled
                    _spg_correction.enabled = new_state
                    _arty_correction.enabled = new_state
                    _config['strategic']['enabled'] = new_state
                    _config['arty']['enabled'] = new_state
                    corr = _spg_correction
                    mode_label = 'SPG'
                if not corr.enabled:
                    corr.unlock_manual_y()
                save_config(_config, _config_path)
                if corr.enabled:
                    msg = u'SmartSight %s AimCorrection: ON (x%.2f)' % (mode_label, corr.height_multiplier)
                    color = 'green'
                else:
                    msg = u'SmartSight %s AimCorrection: OFF' % mode_label
                    color = 'red'
                debug_log(msg)
                _notify(msg, color=color, key='ss_toggle')
                return True

            if toggle_target_sc.match(kb_event) is not None and _active_mode is not None:
                corr = _get_active_correction()
                corr.target_enabled = not corr.target_enabled
                section = _get_mode_config_section(_active_mode)
                if section is not None:
                    section['targetEnabled'] = corr.target_enabled
                    save_config(_config, _config_path)
                msg = u'SmartSight %s TargetMode: %s' % (_active_mode.upper(), 'ON' if corr.target_enabled else 'OFF')
                debug_log(msg)
                _notify(msg, color='green' if corr.target_enabled else 'red', key='ss_target_mode', battle_only=True)
                return True

            if toggle_autoscan_sc.match(kb_event) is not None and _active_mode is not None:
                _target_scanner.auto_scan_activated = not _target_scanner.auto_scan_activated
                _config['targetTracker']['autoScanEnabled'] = _target_scanner.auto_scan_activated
                save_config(_config, _config_path)
                msg = u'SmartSight AutoScan: %s' % ('ON' if _target_scanner.auto_scan_activated else 'OFF')
                debug_log(msg)
                _notify(msg, color='green' if _target_scanner.auto_scan_activated else 'yellow', key='ss_autoscan', battle_only=True)
                return True

            is_ortho_hotkey = _active_mode in ('arty', 'only_arty') and ortho_sc.match(kb_event) is not None
            is_dec_hotkey = _active_mode in _SPG_MODES and dec_sc.match(kb_event) is not None
            is_inc_hotkey = _active_mode in _SPG_MODES and inc_sc.match(kb_event) is not None
            is_manual_target_hotkey = _active_mode is not None and manual_target_sc.match(kb_event) is not None

            if is_ortho_hotkey or is_dec_hotkey or is_inc_hotkey or is_manual_target_hotkey:
                handled = orig(event)
                if handled:
                    return True
                if is_ortho_hotkey and _advanced_arty is not None:
                    _advanced_arty.toggle_orthogonal_view()
                    return True
                if is_dec_hotkey:
                    new_val = _spg_correction.adjust_height_multiplier(-_spg_correction.height_step)
                    _arty_correction.height_multiplier = new_val
                    _config['strategic']['heightMultiplier'] = new_val
                    save_config(_config, _config_path)
                    msg = u'SmartSight: Высота цели x%.2f' % new_val
                    debug_log(msg)
                    _notify(msg, color='yellow', key='ss_height', battle_only=True)
                    return True
                if is_inc_hotkey:
                    new_val = _spg_correction.adjust_height_multiplier(_spg_correction.height_step)
                    _arty_correction.height_multiplier = new_val
                    _config['strategic']['heightMultiplier'] = new_val
                    save_config(_config, _config_path)
                    msg = u'SmartSight: Высота цели x%.2f' % new_val
                    debug_log(msg)
                    _notify(msg, color='yellow', key='ss_height', battle_only=True)
                    return True
                if is_manual_target_hotkey:
                    info, scan_evt = _target_scanner.engage_manual_override()
                    if _is_debug_enabled():
                        if scan_evt == 'manual_locked' and info is not None:
                            debug_log(u'Manual target locked: %s (id=%s)' % (to_unicode(info.short_name), info.vehicle_id))
                        elif scan_evt == 'manual_cleared':
                            debug_log('Manual target cleared.')
                        elif scan_evt == 'ambiguous':
                            debug_log('Manual target lock ambiguous (multiple targets).')
                    return True
                return False

            active_corr = _get_active_correction()
            manual_handle = manual_sc.match(kb_event)
            if (
                _active_mode is not None
                and manual_handle is not None
                and manual_handle.pushed
                and active_corr.enabled
                and active_corr.manual_enabled
            ):
                point = _last_effective_shot_point
                if point is None and _active_ctrl is not None and hasattr(_active_ctrl, 'getDesiredShotPoint'):
                    point = _active_ctrl.getDesiredShotPoint()

                if _active_mode in _SPG_MODES:
                    locked_y = active_corr.lock_manual_y(point)
                    if locked_y is not None:
                        debug_log('Manual height locked: Y=%.1fm' % locked_y)
                elif _active_mode == 'arcade':
                    pos_above = _get_position_above_vehicle(_active_ctrl)
                    locked_dist = active_corr.lock_manual_distance(point, pos_above)
                    if locked_dist is not None:
                        debug_log('Manual distance locked (arcade): %.1fm' % locked_dist)
                elif _active_mode == 'sniper':
                    _ray, scan_point = _get_scan_ray_and_point(_active_ctrl)
                    locked_dist = active_corr.lock_manual_distance(point, scan_point)
                    if locked_dist is not None:
                        debug_log('Manual distance locked (sniper): %.1fm' % locked_dist)
                # Do NOT swallow KEY_LALT so native game alt-markers remain active.

        elif not kb_event.is_down:
            manual_handle = manual_sc.match(kb_event)
            manual_released = (
                (manual_handle is not None and not manual_handle.pushed)
                or (manual_sc.is_bound and kb_event.key == manual_sc.key)
            )
            if manual_released:
                spg_unlocked = _spg_correction.unlock_manual_y() or _arty_correction.unlock_manual_y()
                aim_unlocked = _arcade_correction.unlock_manual_distance() or _sniper_correction.unlock_manual_distance()
                if spg_unlocked:
                    debug_log('Manual height unlocked.')
                elif aim_unlocked:
                    debug_log('Manual distance unlocked.')

        return orig(event)

    def on_aih_before_start(self, *args, **kwargs):
        global _active_mode, _active_ctrl, _last_effective_shot_point
        _active_mode = None
        _active_ctrl = None
        _last_effective_shot_point = None
        if _scan_loop is not None:
            _scan_loop.stop()
        if _hud_controller is not None:
            _hud_controller.stop()
        _unlock_all_manual()
        _target_scanner.clear()

    def on_aih_after_start(self, *args, **kwargs):
        if _is_debug_enabled():
            debug_log('Battle started: ctrlMode=%r, isSPG=%r, activeMode=%r' % (
                getattr(self, 'ctrlModeName', None),
                getattr(self, 'isSPG', None),
                _active_mode
            ))

    def on_aih_stop(self):
        global _active_mode, _active_ctrl, _last_effective_shot_point
        _active_mode = None
        _active_ctrl = None
        _last_effective_shot_point = None
        if _scan_loop is not None:
            _scan_loop.stop()
        if _hud_controller is not None:
            _hud_controller.stop()
        _unlock_all_manual()
        _target_scanner.clear()

    def on_vehicle_death(self, isDeadStarted=False):
        if _target_scanner.on_vehicle_death(self.id):
            debug_log('Target destroyed (id=%s), lock cleared.' % self.id)

    _hooks.hook_around(game, 'handleKeyEvent', on_game_key_event)
    _hooks.hook_around(game, 'handleMouseEvent', on_game_mouse_event)
    _hooks.hook_before(AvatarInputHandler.AvatarInputHandler, 'start', on_aih_before_start)
    _hooks.hook_after(AvatarInputHandler.AvatarInputHandler, 'start', on_aih_after_start)
    _hooks.hook_before(AvatarInputHandler.AvatarInputHandler, 'stop', on_aih_stop)

    _install_aim_mode_hooks(control_modes.ArcadeControlMode, 'arcade', 'ArcadeControlMode', _arcade_correction)
    _install_aim_mode_hooks(control_modes.SniperControlMode, 'sniper', 'SniperControlMode', _sniper_correction)
    _install_spg_mode_hooks(control_modes.StrategicControlMode, 'strategic', 'StrategicControlMode', _spg_correction)
    if hasattr(control_modes, 'ArtyControlMode'):
        _install_spg_mode_hooks(control_modes.ArtyControlMode, 'arty', 'ArtyControlMode', _arty_correction)
    if hasattr(control_modes, 'OnlyArtyControlMode'):
        _install_spg_mode_hooks(control_modes.OnlyArtyControlMode, 'only_arty', 'OnlyArtyControlMode', _arty_correction)
    if hasattr(control_modes, 'AssaultControlMode'):
        _install_spg_mode_hooks(control_modes.AssaultControlMode, 'assault', 'AssaultControlMode', _arty_correction)

    if _advanced_arty is not None:
        _advanced_arty.install()
    if _gun_marker_fix is not None:
        _gun_marker_fix.install()

    if hasattr(Vehicle.Vehicle, '_Vehicle__onVehicleDeath'):
        _hooks.hook_after(Vehicle.Vehicle, '_Vehicle__onVehicleDeath', on_vehicle_death)
    else:
        log('Warning: Vehicle._Vehicle__onVehicleDeath not found; relying on alive/expiry checks.')

    if _is_debug_enabled():
        debug_log('Hooks installed (%d). Config: %s | Modes: ARCADE=%r, SNIPER=%r, STRATEGIC=%r, ARTY=%r' % (
            _hooks.count,
            _config_path,
            aih_constants.CTRL_MODE_NAME.ARCADE,
            aih_constants.CTRL_MODE_NAME.SNIPER,
            aih_constants.CTRL_MODE_NAME.STRATEGIC,
            aih_constants.CTRL_MODE_NAME.ARTY
        ))


def _sync_active_battle_mode():
    """Restore active battle control mode after mid-battle hot-reload."""
    global _active_mode, _active_ctrl
    try:
        import BigWorld
        import AvatarInputHandler.control_modes as control_modes
    except ImportError:
        return False

    player = BigWorld.player()
    aih = getattr(player, 'inputHandler', None) if player is not None else None
    if aih is None or not getattr(aih, 'isStarted', False):
        return False

    ctrl = getattr(aih, 'ctrl', None)
    if ctrl is None or not getattr(ctrl, 'isEnabled', True):
        return False

    mode_pairs = (
        ('OnlyArtyControlMode', 'only_arty'),
        ('AssaultControlMode', 'assault'),
        ('ArtyControlMode', 'arty'),
        ('StrategicControlMode', 'strategic'),
        ('SniperControlMode', 'sniper'),
        ('ArcadeControlMode', 'arcade'),
    )
    detected_mode = None
    for cls_name, mode_key in mode_pairs:
        mode_cls = getattr(control_modes, cls_name, None)
        if mode_cls is not None and isinstance(ctrl, mode_cls):
            detected_mode = mode_key
            break

    if detected_mode is None:
        return False

    _active_mode = detected_mode
    _active_ctrl = ctrl
    if _scan_loop is not None:
        _scan_loop.start()
    if _hud_controller is not None:
        _hud_controller.start()
    debug_log('Restored active battle mode: %s' % detected_mode)
    return True


def init():
    global _initialized
    if _initialized:
        return
    from smart_sight import __version__
    _init_components_from_config()
    try:
        _install_game_hooks()
    except Exception:
        _hooks.unhook_all()
        raise
    _initialized = True
    debug_log('Loaded Smart Sight v%s. Keys: %s' % (__version__, _config['hotkeys']))
    _sync_active_battle_mode()


def fini():
    global _initialized, _active_mode, _active_ctrl, _last_effective_shot_point
    if not _initialized:
        return
    _active_mode = None
    _active_ctrl = None
    _last_effective_shot_point = None
    if _scan_loop is not None:
        _scan_loop.stop()
    if _hud_controller is not None:
        _hud_controller.destroy()
    _unlock_all_manual()
    if _target_scanner is not None:
        _target_scanner.clear()
    _hooks.unhook_all()
    _initialized = False
    debug_log('Finalized and unhooked all handlers.')
