# -*- coding: utf-8 -*-
"""JSON configuration loader/saver for Smart Sight."""

import copy
import io
import json
import os
import sys

DEFAULT_CONFIG = {
    'arcade': {
        'enabled': True,
        'fixGunMarker': True,
        'manualEnabled': True,
        'targetEnabled': True,
        'minDistance': 50.0,
        'maxDistance': 720.0,
    },
    'sniper': {
        'enabled': True,
        'fixGunMarker': True,
        'manualEnabled': True,
        'targetEnabled': True,
        'minDistance': 10.0,
        'maxDistance': 720.0,
    },
    'strategic': {
        'enabled': True,
        'ignoreVehicles': True,
        'targetEnabled': True,
        'manualEnabled': True,
        'heightMultiplier': 0.5,
        'heightStep': 0.1,
        'minHeightMultiplier': 0.0,
        'maxHeightMultiplier': 1.5,
        'fixedHeightOffset': None,
        'defaultVehicleHeight': 2.4,
        'maxTargetOffset': 45.0,
    },
    'arty': {
        'enabled': True,
        'ignoreVehicles': False,
        'targetEnabled': False,
        'manualEnabled': True,
    },
    'targetTracker': {
        'expiryTimeout': 6.0,
        'relockTimeout': 0.16,
        'autoScanEnabled': True,
        'autoScanInterval': 0.08,
        'useStandardMode': True,
        'useXRayMode': True,
        'useBBoxMode': False,
        'useBEpsMode': True,
        'maxDistance': 720.0,
        'boundsScalar': 2.5,
        'skipGun': False,
    },
    'aimingInfo': {
        'enabled': True,
        'aimingThreshold': 1.05,
    },
    'gui': {
        'enabled': True,
        'updateInterval': 0.10,
        'font': 'verdana_small.font',
        'backgroundColor': '#0C1016',
        'backgroundAlpha': 120,
        'panels': {
            'aiming': {
                'enabled': True,
                'horizontalAnchor': 'LEFT',
                'verticalAnchor': 'TOP',
                'backgroundColor': '#0C1016',
                'backgroundAlpha': 120,
                'defaultPosition': [0.35, -0.15],
                'defaultColor': [160, 245, 195, 235],
                'template': u'Aim:  {remainingAimingTime:.2f}s\nDist: {aimingDistance:.1f}m\nDev:  {deviation:.2f}m\nFly:  {flyTime:.2f}s\nAng:  {hitAngleDeg:+.1f} deg',
                'positions': {
                    'arcade': [0.35, -0.10],
                    'sniper': [0.35, -0.25],
                    'strategic': [-0.38, -0.35],
                    'arty': [-0.38, -0.35],
                },
                'colors': {
                    'arcade': [120, 245, 185, 235],
                    'sniper': [115, 200, 250, 235],
                    'strategic': [245, 150, 140, 235],
                    'arty': [245, 150, 140, 235],
                },
            },
            'target': {
                'enabled': True,
                'horizontalAnchor': 'CENTER',
                'verticalAnchor': 'TOP',
                'backgroundColor': '#0C1016',
                'backgroundAlpha': 120,
                'defaultPosition': [0.0, 0.58],
                'defaultColor': [255, 110, 60, 240],
                'colorInsight': [255, 110, 60, 240],
                'colorLost': [255, 175, 70, 230],
                'colorManual': [120, 225, 255, 245],
                'template': u'Target: {shortName} | {distance:.1f}m | {speedKMH:.0f} km/h{if|{manualLock}: [LOCK]:}',
                'positions': {
                    'arcade': [0.0, 0.58],
                    'sniper': [0.0, 0.58],
                    'strategic': [0.0, 0.58],
                    'arty': [0.0, 0.58],
                },
            },
            'correction': {
                'enabled': True,
                'horizontalAnchor': 'CENTER',
                'verticalAnchor': 'TOP',
                'backgroundColor': '#0C1016',
                'backgroundAlpha': 120,
                'defaultPosition': [0.0, 0.48],
                'defaultColor': [120, 255, 120, 240],
                'colors': {
                    'arcade': [120, 255, 120, 240],
                    'sniper': [120, 255, 120, 240],
                    'strategic': [255, 220, 110, 240],
                    'arty': [255, 220, 110, 240],
                },
                'distanceTemplate': u'Distance locked: {value:.1f}m',
                'altitudeTemplate': u'Altitude locked: {value:.1f}m',
                'positions': {
                    'arcade': [0.0, 0.48],
                    'sniper': [0.0, 0.48],
                    'strategic': [0.0, 0.48],
                    'arty': [0.0, 0.48],
                },
            },
        },
    },
    'plugins': {
        'advancedArty': {
            'enabled': True,
            'cameraAdjustment': {
                'enabled': True,
                'interpolationSpeed': 10.0,
                'disableInterpolation': False,
                'disableHighPitchLevel': True,
            },
            'orthogonalView': {
                'enabled': True,
                'activated': True,
                'cameraDistance': 500.0,
                'preserveLastView': True,
            },
        },
    },
    'notifications': {
        'enabled': True,
        'showTargetLock': True,
        'showManualLock': True,
    },
    'hotkeys': {
        'toggleHud': 'KEY_F6',
        'editHudLayout': 'KEY_LCONTROL+KEY_F6',
        'toggleStrategic': 'KEY_F9',
        'toggleTargetCorrection': 'KEY_F7',
        'toggleAutoScan': 'KEY_F8',
        'hotReload': 'KEY_F10',
        'toggleOrthogonalView': 'KEY_P',
        'manualHeightLock': 'KEY_LALT',
        'manualTargetLock': 'KEY_K',
        'heightDecrease': 'KEY_J',
        'heightIncrease': 'KEY_L',
    },
}


def resolve_config_path(custom_path=None):
    """Resolve external config path relative to game working directory."""
    if custom_path:
        return custom_path
    direct = os.path.join('mods', 'configs', 'SmartSight', 'config.json')
    if os.path.exists(direct) or os.path.isdir('mods'):
        return direct
    parent = os.path.join('..', 'mods', 'configs', 'SmartSight', 'config.json')
    if os.path.exists(parent) or os.path.isdir(os.path.join('..', 'mods')):
        return parent
    return direct


def deep_merge(defaults, loaded):
    """Recursively merge loaded dict into a fresh copy of defaults."""
    result = copy.deepcopy(defaults)
    if not isinstance(loaded, dict):
        return result
    for key, value in loaded.iteritems():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def save_config(config, path=None):
    """Write configuration dict as UTF-8 formatted JSON."""
    target_path = resolve_config_path(path)
    try:
        parent_dir = os.path.dirname(target_path)
        if parent_dir and not os.path.isdir(parent_dir):
            os.makedirs(parent_dir)
        text = json.dumps(config, indent=2, sort_keys=True, ensure_ascii=False)
        if isinstance(text, str):
            text = text.decode('utf-8')
        with io.open(target_path, 'w', encoding='utf-8') as f:
            f.write(text + u'\n')
        return True
    except Exception as exc:
        sys.stdout.write('[SmartSight] Failed to save config %s: %r\n' % (target_path, exc))
        sys.stdout.flush()
        return False


def load_config(path=None):
    """Load config from JSON, auto-creating defaults if absent."""
    target_path = resolve_config_path(path)
    if not os.path.isfile(target_path):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        save_config(cfg, target_path)
        return cfg, target_path

    try:
        with io.open(target_path, 'r', encoding='utf-8') as f:
            raw = f.read()
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError('Config root must be a JSON object')
        return deep_merge(DEFAULT_CONFIG, parsed), target_path
    except Exception as exc:
        sys.stdout.write('[SmartSight] Invalid config %s (%r), using defaults.\n' % (target_path, exc))
        sys.stdout.flush()
        return copy.deepcopy(DEFAULT_CONFIG), target_path
