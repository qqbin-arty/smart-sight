#!/usr/bin/env python3
"""Shared local environment configuration loader (.env + env vars + CLI args)."""

import os
import shutil

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ENV_FILE = os.path.join(REPO_ROOT, '.env')


def load_dotenv(env_path=None):
    """Parse KEY=VALUE pairs from a local .env file without external dependencies."""
    path = env_path or DEFAULT_ENV_FILE
    values = {}
    if not os.path.isfile(path):
        return values
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('export '):
                line = line[len('export '):].strip()
            if '=' not in line:
                continue
            key, val = line.split('=', 1)
            key = key.strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
                val = val[1:-1]
            if key:
                values[key] = os.path.expanduser(val)
    return values


def _lookup_setting(cli_value, env_key, dotenv_values):
    if cli_value:
        return os.path.expanduser(cli_value)
    env_val = os.environ.get(env_key)
    if env_val:
        return os.path.expanduser(env_val)
    file_val = dotenv_values.get(env_key)
    if file_val:
        return file_val
    return None


def resolve_game_dir(cli_value=None, required=True, env_path=None):
    """Resolve Tanki client root directory from CLI -> env -> .env."""
    dotenv_values = load_dotenv(env_path)
    game_dir = _lookup_setting(cli_value, 'TANKI_GAME_DIR', dotenv_values)
    if game_dir:
        return game_dir
    if required:
        raise RuntimeError(
            'Tanki game directory is not configured. '
            'Pass --game-dir, set TANKI_GAME_DIR, or create .env from .env.example.'
        )
    return None


def resolve_pycdc_bin(cli_value=None, required=True, env_path=None):
    """Resolve pycdc binary path from CLI -> env -> .env -> PATH."""
    dotenv_values = load_dotenv(env_path)
    candidate = _lookup_setting(cli_value, 'PYCDC_BIN', dotenv_values) or 'pycdc'
    if os.path.sep in candidate:
        if os.path.isfile(candidate):
            return candidate
    else:
        found = shutil.which(candidate)
        if found:
            return found

    if required:
        raise RuntimeError(
            'pycdc binary not found (%s). '
            'Pass --pycdc, set PYCDC_BIN in .env, or add pycdc to PATH.' % candidate
        )
    return candidate
