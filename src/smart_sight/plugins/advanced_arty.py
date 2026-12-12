# -*- coding: utf-8 -*-
"""AdvancedArty plugin adapted to Tanki 1.46.0.0 ArtyCamera."""

import math

from smart_sight.math.vehicle import scale_vector


def compute_orthogonal_distance_rate(desired_cam_dist, actual_cam_dist):
    """Calculate clamped desired/actual camera distance ratio for FOV and minimap scaling."""
    if actual_cam_dist <= 1e-4 or desired_cam_dist <= 1e-4:
        return 1.0
    rate = float(desired_cam_dist) / float(actual_cam_dist)
    if rate < 0.004:
        return 0.004
    if rate > 2.0:
        return 2.0
    return rate


def compute_orthogonal_fov_multiplier(desired_cam_dist, actual_cam_dist, default_vertical_fov):
    """Calculate FOV multiplier to keep apparent scale when camera pulls back."""
    if actual_cam_dist <= 1e-4 or desired_cam_dist <= 1e-4 or default_vertical_fov <= 1e-4:
        return 1.0
    rate = compute_orthogonal_distance_rate(desired_cam_dist, actual_cam_dist)
    v_half = float(default_vertical_fov) * 0.5
    return math.atan(math.tan(v_half) * rate) / v_half


def _direction_from_rotation(rotation_matrix, vector_cls=None):
    pitch = -float(rotation_matrix.pitch)
    yaw = float(rotation_matrix.yaw)
    if vector_cls is None:
        try:
            import Math
            vector_cls = Math.Vector3
        except ImportError:
            vector_cls = None
    if vector_cls is not None:
        vec = vector_cls()
        if hasattr(vec, 'setPitchYaw') and hasattr(vec, 'normalise'):
            vec.setPitchYaw(pitch, yaw)
            vec.normalise()
            return vec
    cos_p = math.cos(pitch)
    dx = math.sin(yaw) * cos_p
    dy = math.sin(pitch)
    dz = math.cos(yaw) * cos_p
    if vector_cls is not None:
        return vector_cls(dx, dy, dz)
    return (dx, dy, dz)


def compute_instant_camera_state(rotation_matrix, aim_point, desired_distance, collision_dist, vector_cls=None):
    """Compute non-interpolated (sourceMatrix, camViewPoint, collisionDist, translation)."""
    vec_cls = vector_cls if vector_cls is not None else aim_point.__class__
    cam_dir = _direction_from_rotation(rotation_matrix, vector_cls=vec_cls)
    eff_dist = max(float(desired_distance), float(collision_dist))
    translation = aim_point - scale_vector(cam_dir, eff_dist)
    return rotation_matrix, aim_point, float(collision_dist), translation


def _default_fov_getter():
    import AvatarInputHandler.cameras as cameras
    return cameras.FovExtended.instance()


class AdvancedArtyPlugin(object):
    """Adjusts ArtyCamera interpolation, pitch level, and optional orthogonal view."""

    def __init__(
        self,
        config,
        hooks,
        log_fn=None,
        notify_fn=None,
        fov_getter=None,
        math_mod=None,
        player_getter=None
    ):
        self._cfg = config
        self._hooks = hooks
        self._log = log_fn or (lambda msg: None)
        self._notify = notify_fn or (lambda msg, **kw: None)
        self._fov_getter = fov_getter or _default_fov_getter
        self._math_mod = math_mod
        self._player_getter = player_getter
        self._default_ortho_activated = bool(self._cfg['orthogonalView'].get('activated', False))
        self._minimap_scale_matrix = None
        self._last_minimap_scale = 1.0
        self._last_ideal_desired_dist = None

    def _get_math(self):
        if self._math_mod is not None:
            return self._math_mod
        try:
            import Math
            self._math_mod = Math
            return Math
        except ImportError:
            return None

    def _ensure_minimap_scale_matrix(self):
        if self._minimap_scale_matrix is not None:
            return self._minimap_scale_matrix
        math_mod = self._get_math()
        if math_mod is None or not hasattr(math_mod, 'Matrix'):
            return None
        mat = math_mod.Matrix()
        mat.setIdentity()
        self._minimap_scale_matrix = mat
        if abs(self._last_minimap_scale - 1.0) > 1e-6:
            self._apply_scale_to_matrix(mat, self._last_minimap_scale)
        return mat

    def _apply_scale_to_matrix(self, mat, scale):
        math_mod = self._get_math()
        s = float(scale)
        if math_mod is not None and hasattr(math_mod, 'Vector3'):
            mat.setScale(math_mod.Vector3(s, s, s))
        else:
            mat.setScale((s, s, s))

    def _set_minimap_scale(self, scale):
        self._last_minimap_scale = float(scale)
        mat = self._ensure_minimap_scale_matrix()
        if mat is not None:
            self._apply_scale_to_matrix(mat, self._last_minimap_scale)

    def _reset_minimap_scale(self):
        self._last_minimap_scale = 1.0
        self._last_ideal_desired_dist = None
        if self._minimap_scale_matrix is not None:
            self._minimap_scale_matrix.setIdentity()

    def _is_arty_camera_active(self, arty_camera_cls):
        try:
            if self._player_getter is not None:
                player = self._player_getter()
            else:
                import BigWorld
                player = BigWorld.player()
            aih = getattr(player, 'inputHandler', None) if player is not None else None
            ctrl = getattr(aih, 'ctrl', None) if aih is not None else None
            cam = getattr(ctrl, 'camera', None) if ctrl is not None else None
            return cam is not None and isinstance(cam, arty_camera_cls)
        except Exception:
            return False

    def is_orthogonal_active(self):
        return bool(
            self._cfg.get('enabled', False)
            and self._cfg['orthogonalView'].get('enabled', False)
            and self._cfg['orthogonalView'].get('activated', False)
        )

    def _reset_fov(self):
        fov = self._fov_getter()
        if fov is not None:
            fov.resetFov()

    def _on_mode_transition(self):
        self._reset_fov()
        self._reset_minimap_scale()
        ortho = self._cfg['orthogonalView']
        if not ortho.get('preserveLastView', True):
            ortho['activated'] = self._default_ortho_activated

    def toggle_orthogonal_view(self):
        if not (self._cfg.get('enabled', False) and self._cfg['orthogonalView'].get('enabled', False)):
            return False
        ortho = self._cfg['orthogonalView']
        ortho['activated'] = not bool(ortho.get('activated', False))
        if not ortho['activated']:
            self._reset_fov()
            self._reset_minimap_scale()
        msg = u'SmartSight: Ортогональный вид %s' % ('ON' if ortho['activated'] else 'OFF')
        self._log(msg)
        self._notify(
            msg,
            color='green' if ortho['activated'] else 'yellow',
            key='ss_ortho',
            battle_only=True
        )
        return ortho['activated']

    def install(self, arty_camera_cls=None, matrix_factory_mod=None):
        if not self._cfg.get('enabled', False):
            return

        if arty_camera_cls is None:
            import AvatarInputHandler.DynamicCameras.ArtyCamera as arty_cam_mod
            arty_camera_cls = arty_cam_mod.ArtyCamera
        if matrix_factory_mod is None:
            try:
                import gui.battle_control.matrix_factory as matrix_factory_mod
            except ImportError:
                matrix_factory_mod = None

        cfg = self._cfg
        plugin = self

        def after_make_cfg(cam):
            adj = cfg['cameraAdjustment']
            if cfg['enabled'] and adj['enabled']:
                cam._cfg['interpolationSpeed'] = float(adj['interpolationSpeed'])

        def around_choose_pitch_level(orig, cam, *args, **kwargs):
            result = orig(cam, *args, **kwargs)
            adj = cfg['cameraAdjustment']
            if cfg['enabled'] and adj['enabled'] and adj['disableHighPitchLevel']:
                return False
            return result

        def around_interpolate_states(orig, cam, delta_time, rotation, desired_distance, collision_dist):
            adj = cfg['cameraAdjustment']
            if cfg['enabled'] and adj['enabled'] and adj['disableInterpolation']:
                aim_point = cam._aimingSystem.aimPoint
                src_mat, view_pt, coll_d, trans = compute_instant_camera_state(
                    rotation, aim_point, desired_distance, collision_dist
                )
                cam._ArtyCamera__sourceMatrix = src_mat
                cam._ArtyCamera__camViewPoint = view_pt
                cam._ArtyCamera__collisionDist = coll_d
                cam._ArtyCamera__targetMatrix.translation = trans
                return cam._ArtyCamera__sourceMatrix, cam._ArtyCamera__targetMatrix
            return orig(cam, delta_time, rotation, desired_distance, collision_dist)

        def around_calculate_ideal_state(orig, cam, delta_time):
            rotation, desired_distance, collision_dist = orig(cam, delta_time)
            ortho = cfg['orthogonalView']
            if cfg['enabled'] and ortho['enabled'] and ortho['activated']:
                plugin._last_ideal_desired_dist = float(desired_distance)
                return rotation, float(ortho['cameraDistance']), collision_dist
            plugin._last_ideal_desired_dist = None
            return rotation, desired_distance, collision_dist

        def after_camera_update(cam):
            ortho = cfg['orthogonalView']
            if cfg['enabled'] and ortho['enabled'] and ortho['activated']:
                desired_dist = (
                    plugin._last_ideal_desired_dist
                    if plugin._last_ideal_desired_dist is not None
                    else cam._ArtyCamera__desiredCamDist
                )
                actual_dist = cam._ArtyCamera__camDist
                rate = compute_orthogonal_distance_rate(desired_dist, actual_dist)
                plugin._set_minimap_scale(rate)
                fov = plugin._fov_getter()
                if fov is not None:
                    mult = compute_orthogonal_fov_multiplier(
                        desired_dist,
                        actual_dist,
                        fov.actualDefaultVerticalFov
                    )
                    fov.setFovByMultiplier(mult)
                if hasattr(cam, '_cfg') and isinstance(cam._cfg, dict):
                    cam._cfg['camDist'] = cam._ArtyCamera__desiredCamDist
            else:
                plugin._reset_minimap_scale()

        def on_enable(cam, *args, **kwargs):
            plugin._on_mode_transition()

        def on_disable(cam):
            plugin._on_mode_transition()

        def around_make_strategic_camera_matrix(orig, *args, **kwargs):
            result = orig(*args, **kwargs)
            ortho = cfg['orthogonalView']
            if result is None or not (cfg['enabled'] and ortho['enabled']):
                return result
            if not plugin._is_arty_camera_active(arty_camera_cls):
                return result
            math_mod = plugin._get_math()
            scale_mat = plugin._ensure_minimap_scale_matrix()
            if math_mod is None or scale_mat is None or not hasattr(math_mod, 'MatrixProduct'):
                return result
            mp = math_mod.MatrixProduct()
            mp.a = scale_mat
            mp.b = result
            return mp

        self._hooks.hook_after(arty_camera_cls, '_makeCfg', after_make_cfg)
        self._hooks.hook_around(arty_camera_cls, '_ArtyCamera__choosePitchLevel', around_choose_pitch_level)
        self._hooks.hook_around(arty_camera_cls, '_ArtyCamera__interpolateStates', around_interpolate_states)
        self._hooks.hook_around(arty_camera_cls, '_ArtyCamera__calculateIdealState', around_calculate_ideal_state)
        self._hooks.hook_after(arty_camera_cls, '_ArtyCamera__cameraUpdate', after_camera_update)
        self._hooks.hook_before(arty_camera_cls, 'enable', on_enable)
        self._hooks.hook_before(arty_camera_cls, 'disable', on_disable)
        if matrix_factory_mod is not None and hasattr(matrix_factory_mod, 'makeStrategicCameraMatrix'):
            self._hooks.hook_around(
                matrix_factory_mod, 'makeStrategicCameraMatrix', around_make_strategic_camera_matrix
            )
