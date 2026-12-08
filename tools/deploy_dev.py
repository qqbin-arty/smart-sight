#!/usr/bin/env python3
"""Compile src/ using Python 2.7 and deploy unpacked mod files to Tanki res_mods."""

import argparse
import os
import shutil
import subprocess
import sys

from env_config import REPO_ROOT, resolve_game_dir
from extract_client_scripts import detect_client_version

SRC_DIR = os.path.join(REPO_ROOT, 'src')
STAGE_DIR = os.path.join(REPO_ROOT, 'output', 'dev')
EXPECTED_PYC_MAGIC = b'\x03\xf3\x0d\x0a'


def compile_tree_py27(src_root, dst_root):
    if os.path.exists(dst_root):
        shutil.rmtree(dst_root)
    shutil.copytree(
        src_root,
        dst_root,
        ignore=shutil.ignore_patterns('*.pyc', '*.pyo', '__pycache__')
    )

    # Compile all .py files using python2.7 so .pyc magic is 03f30d0a
    proc = subprocess.run(
        ['python2.7', '-m', 'compileall', '-f', '-q', dst_root],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout.decode('utf-8', errors='replace'))
        sys.stderr.write(proc.stderr.decode('utf-8', errors='replace'))
        raise RuntimeError('python2.7 compileall failed with code %d' % proc.returncode)

    compiled_count = 0
    for base, _, names in os.walk(dst_root):
        for name in names:
            if name.endswith('.pyc'):
                pyc_path = os.path.join(base, name)
                with open(pyc_path, 'rb') as f:
                    magic = f.read(4)
                if magic != EXPECTED_PYC_MAGIC:
                    raise RuntimeError(
                        'Invalid .pyc magic %r in %s (expected %r)' % (
                            magic.hex(), pyc_path, EXPECTED_PYC_MAGIC.hex()
                        )
                    )
                compiled_count += 1
    return compiled_count


def ensure_default_config(game_dir, reset=False):
    config_path = os.path.join(game_dir, 'mods', 'configs', 'SmartSight', 'config.json')
    existed = os.path.isfile(config_path)

    script = (
        "import io, json, sys; sys.path.insert(0, %r); "
        "from smart_sight.config.settings import DEFAULT_CONFIG, load_config, save_config; "
        "path = %r; existed = %r; reset = %r; "
        "\nif reset:\n"
        "    save_config(DEFAULT_CONFIG, path)\n"
        "    print('reset')\n"
        "else:\n"
        "    before = io.open(path, 'r', encoding='utf-8').read() if existed else None\n"
        "    cfg, _ = load_config(path)\n"
        "    changed = False\n"
        "    if existed:\n"
        "        parsed = json.loads(before)\n"
        "        if cfg != parsed:\n"
        "            save_config(cfg, path)\n"
        "            changed = True\n"
        "    print('created' if not existed else ('updated' if changed else 'unchanged'))"
    ) % (SRC_DIR, config_path, existed, reset)
    proc = subprocess.run(
        ['python2.7', '-c', script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode('utf-8', errors='replace'))
        raise RuntimeError('Failed to sync config at %s' % config_path)
    status = proc.stdout.decode('utf-8', errors='replace').strip()
    return config_path, status


def deploy_to_res_mods(stage_dir, game_dir, version):
    res_mods_client = os.path.join(game_dir, 'res_mods', version, 'scripts', 'client')
    gui_mods_dir = os.path.join(res_mods_client, 'gui', 'mods')
    pkg_dst_dir = os.path.join(res_mods_client, 'smart_sight')

    os.makedirs(gui_mods_dir, exist_ok=True)
    entry_pyc_src = os.path.join(stage_dir, 'mod_smart_sight.pyc')
    entry_pyc_dst = os.path.join(gui_mods_dir, 'mod_smart_sight.pyc')
    if not os.path.isfile(entry_pyc_src):
        raise RuntimeError('Missing compiled entrypoint: %s' % entry_pyc_src)
    shutil.copy2(entry_pyc_src, entry_pyc_dst)

    pkg_src_dir = os.path.join(stage_dir, 'smart_sight')
    if os.path.exists(pkg_dst_dir):
        shutil.rmtree(pkg_dst_dir)
    # Keep both .py and .pyc in smart_sight/ so F10 hot-reload works seamlessly
    shutil.copytree(pkg_src_dir, pkg_dst_dir)

    return entry_pyc_dst, pkg_dst_dir


def main():
    parser = argparse.ArgumentParser(description='Build and deploy Smart Sight to res_mods.')
    parser.add_argument('--game-dir', default=None, help='Path to Tanki game folder (or TANKI_GAME_DIR in .env)')
    parser.add_argument('--compile-only', action='store_true', help='Compile to output/dev without copying to game dir')
    parser.add_argument('--reset-config', action='store_true', help='Overwrite config.json with DEFAULT_CONFIG')
    args = parser.parse_args()

    compiled = compile_tree_py27(SRC_DIR, STAGE_DIR)
    print('[OK] Compiled %d .pyc files (magic=03f30d0a) -> %s' % (compiled, STAGE_DIR))

    if not args.compile_only:
        game_dir = resolve_game_dir(args.game_dir, required=True)
        version = detect_client_version(game_dir)
        entry_dst, pkg_dst = deploy_to_res_mods(STAGE_DIR, game_dir, version)
        cfg_path, cfg_status = ensure_default_config(game_dir, reset=args.reset_config)
        print('[OK] Deployed for Tanki v.%s:' % version)
        print('     Entry:   %s' % entry_dst)
        print('     Package: %s' % pkg_dst)
        print('     Config:  %s (%s)' % (cfg_path, cfg_status))


if __name__ == '__main__':
    main()
