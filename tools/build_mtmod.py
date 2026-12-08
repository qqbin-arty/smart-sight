#!/usr/bin/env python3
"""Build standalone SmartSight_<version>.mtmod package (offline Python 2.7 .pyc + ZIP_STORED)."""

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile

from deploy_dev import SRC_DIR, compile_tree_py27
from env_config import REPO_ROOT, resolve_game_dir
from extract_client_scripts import detect_client_version

BUILD_DIR = os.path.join(REPO_ROOT, 'output', 'build')
DEFAULT_RELEASE_DIR = os.path.join(REPO_ROOT, 'output', 'release')

META_XML_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<root>
    <id>SmartSight</id>
    <version>{version}</version>
    <name>Smart Sight</name>
    <description>Корректировка дальномера и высоты прицеливания, сканер целей и баллистический HUD для «Мира танков».</description>
</root>
"""


def read_mod_version(src_dir=SRC_DIR):
    init_py = os.path.join(src_dir, 'smart_sight', '__init__.py')
    with open(init_py, 'r', encoding='utf-8') as f:
        text = f.read()
    m = re.search(r"__version__\s*=\s*['\"]([^'\"]+)['\"]", text)
    if not m:
        raise RuntimeError('Could not read __version__ from %s' % init_py)
    return m.group(1)


def build_mtmod(version=None, out_dir=DEFAULT_RELEASE_DIR):
    mod_version = version or read_mod_version(SRC_DIR)
    compiled = compile_tree_py27(SRC_DIR, BUILD_DIR)

    entry_pyc = os.path.join(BUILD_DIR, 'mod_smart_sight.pyc')
    pkg_dir = os.path.join(BUILD_DIR, 'smart_sight')
    if not os.path.isfile(entry_pyc):
        raise RuntimeError('Missing compiled entrypoint: %s' % entry_pyc)

    os.makedirs(out_dir, exist_ok=True)
    mtmod_name = 'SmartSight_%s.mtmod' % mod_version
    mtmod_path = os.path.join(out_dir, mtmod_name)

    meta_xml = META_XML_TEMPLATE.format(version=mod_version).encode('utf-8')

    files_to_pack = [
        (entry_pyc, 'res/scripts/client/gui/mods/mod_smart_sight.pyc'),
    ]
    for base, _, names in os.walk(pkg_dir):
        for name in sorted(names):
            if not name.endswith('.pyc'):
                continue
            full_path = os.path.join(base, name)
            rel_path = os.path.relpath(full_path, pkg_dir).replace(os.path.sep, '/')
            arc_name = 'res/scripts/client/smart_sight/' + rel_path
            files_to_pack.append((full_path, arc_name))

    files_to_pack.sort(key=lambda item: item[1])

    with zipfile.ZipFile(mtmod_path, 'w', compression=zipfile.ZIP_STORED) as zf:
        zf.writestr('meta.xml', meta_xml)
        for src_file, arc_name in files_to_pack:
            zf.write(src_file, arc_name)

    return mtmod_path, mod_version, compiled


def export_default_config(out_path, src_dir=SRC_DIR):
    """Export DEFAULT_CONFIG via python2.7 so release config matches code offline."""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    script = (
        "import sys; sys.path.insert(0, %r); "
        "from smart_sight.config.settings import DEFAULT_CONFIG, save_config; "
        "save_config(DEFAULT_CONFIG, %r)"
    ) % (src_dir, out_path)
    proc = subprocess.run(
        ['python2.7', '-c', script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr.decode('utf-8', errors='replace'))
        raise RuntimeError('Failed to export default config to %s' % out_path)
    return out_path


def build_release_zip(mtmod_path, mod_version, client_version, out_dir=DEFAULT_RELEASE_DIR, config_path=None):
    zip_name = 'SmartSight_%s_tanki_%s.zip' % (mod_version, client_version)
    zip_path = os.path.join(out_dir, zip_name)
    arc_mtmod = 'mods/%s/%s' % (client_version, os.path.basename(mtmod_path))
    with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(mtmod_path, arc_mtmod)
        if config_path and os.path.isfile(config_path):
            zf.write(config_path, 'mods/configs/SmartSight/config.json')
    return zip_path


def install_mtmod(mtmod_path, game_dir):
    version = detect_client_version(game_dir)
    mods_ver_dir = os.path.join(game_dir, 'mods', version)
    os.makedirs(mods_ver_dir, exist_ok=True)
    dst_path = os.path.join(mods_ver_dir, os.path.basename(mtmod_path))
    shutil.copy2(mtmod_path, dst_path)

    dev_entry = os.path.join(game_dir, 'res_mods', version, 'scripts', 'client', 'gui', 'mods', 'mod_smart_sight.pyc')
    has_dev_override = os.path.isfile(dev_entry)
    return version, dst_path, has_dev_override


def main():
    parser = argparse.ArgumentParser(description='Build Smart Sight .mtmod release package.')
    parser.add_argument('--version', default=None, help='Override mod version (defaults to smart_sight.__version__)')
    parser.add_argument('--out-dir', default=DEFAULT_RELEASE_DIR, help='Output directory for .mtmod and release zip')
    parser.add_argument('--release-zip', action='store_true', help='Also create mods/<client_version>/...zip archive')
    parser.add_argument('--client-version', default=None, help='Target Tanki client version for --release-zip (e.g. 1.47.0.0)')
    parser.add_argument('--no-config', action='store_true', help='Do not export default config.json or pack it into release zip')
    parser.add_argument('--install', action='store_true', help='Copy built .mtmod into game mods/<version>/ directory')
    parser.add_argument('--game-dir', default=None, help='Path to Tanki game folder (or TANKI_GAME_DIR in .env)')
    args = parser.parse_args()

    mtmod_path, mod_version, compiled = build_mtmod(version=args.version, out_dir=args.out_dir)
    print('[OK] Built %s (version=%s, %d .pyc files, ZIP_STORED)' % (mtmod_path, mod_version, compiled))

    config_path = None
    if not args.no_config:
        config_path = export_default_config(os.path.join(args.out_dir, 'config.json'))
        print('[OK] Exported default config -> %s' % config_path)

    client_version = args.client_version
    if args.install:
        game_dir = resolve_game_dir(args.game_dir, required=True)
        detected_ver, dst_path, has_dev_override = install_mtmod(mtmod_path, game_dir)
        client_version = client_version or detected_ver
        print('[OK] Installed to %s' % dst_path)
        if has_dev_override:
            print('[WARN] Dev files exist in res_mods/%s/scripts/client/ — remove them to test clean .mtmod loading.' % detected_ver)

    if args.release_zip:
        if not client_version:
            game_dir = resolve_game_dir(args.game_dir, required=False)
            if game_dir:
                client_version = detect_client_version(game_dir)
        if not client_version:
            raise RuntimeError('Specify --client-version (e.g. 1.47.0.0) when using --release-zip offline.')
        zip_path = build_release_zip(
            mtmod_path,
            mod_version,
            client_version,
            out_dir=args.out_dir,
            config_path=config_path
        )
        print('[OK] Created release zip %s' % zip_path)


if __name__ == '__main__':
    main()
