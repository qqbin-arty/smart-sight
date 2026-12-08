#!/usr/bin/env python3
"""Extract and decompile tracked client .pyc files from Tanki scripts.pkg."""

import argparse
import os
import re
import subprocess
import zipfile

from env_config import REPO_ROOT, resolve_game_dir, resolve_pycdc_bin

DEFAULT_WATCH_FILE = os.path.join(REPO_ROOT, 'tools', 'watch_scripts.txt')
DEFAULT_OUT_ROOT = os.path.join(REPO_ROOT, '.client_scripts')


def detect_client_version(game_dir):
    version_xml = os.path.join(game_dir, 'version.xml')
    with open(version_xml, 'r', encoding='utf-8', errors='replace') as f:
        text = f.read()
    m = re.search(r'<version>\s*v\.([0-9.]+)', text)
    if not m:
        raise RuntimeError('Could not parse <version> from %s' % version_xml)
    return m.group(1)


def read_watch_list(watch_file):
    entries = []
    with open(watch_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            entries.append(line)
    return entries


def extract_and_decompile(game_dir=None, pycdc_bin=None,
                          watch_file=DEFAULT_WATCH_FILE, out_root=DEFAULT_OUT_ROOT):
    game_dir = resolve_game_dir(game_dir, required=True)
    pycdc_bin = resolve_pycdc_bin(pycdc_bin, required=True)

    version = detect_client_version(game_dir)
    pkg_path = os.path.join(game_dir, 'res', 'packages', 'scripts.pkg')
    if not os.path.isfile(pkg_path):
        raise RuntimeError('scripts.pkg not found at %s' % pkg_path)

    ver_dir = os.path.join(out_root, version)
    pyc_dir = os.path.join(ver_dir, 'pyc')
    src_dir = os.path.join(ver_dir, 'src')
    err_dir = os.path.join(ver_dir, 'errors')

    entries = read_watch_list(watch_file)
    extracted = 0
    decompiled = 0
    warnings = 0

    with zipfile.ZipFile(pkg_path, 'r') as zf:
        available = set(zf.namelist())
        for rel_pyc in entries:
            if rel_pyc not in available:
                print('[WARN] Missing in scripts.pkg: %s' % rel_pyc)
                continue

            pyc_out = os.path.join(pyc_dir, rel_pyc)
            os.makedirs(os.path.dirname(pyc_out), exist_ok=True)
            with open(pyc_out, 'wb') as f:
                f.write(zf.read(rel_pyc))
            extracted += 1

            rel_py = rel_pyc[:-4] + '.py' if rel_pyc.endswith('.pyc') else rel_pyc + '.py'
            src_out = os.path.join(src_dir, rel_py)
            os.makedirs(os.path.dirname(src_out), exist_ok=True)

            proc = subprocess.run(
                [pycdc_bin, pyc_out],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            stdout_text = proc.stdout.decode('utf-8', errors='replace')
            stderr_text = proc.stderr.decode('utf-8', errors='replace').strip()

            with open(src_out, 'w', encoding='utf-8') as f:
                f.write(stdout_text)

            if proc.returncode != 0 or stderr_text:
                warnings += 1
                err_out = os.path.join(err_dir, rel_py + '.err')
                os.makedirs(os.path.dirname(err_out), exist_ok=True)
                with open(err_out, 'w', encoding='utf-8') as f:
                    f.write('returncode=%d\n%s\n' % (proc.returncode, stderr_text))
                print('[PARTIAL] %s (rc=%d, stderr logged)' % (rel_py, proc.returncode))
            else:
                decompiled += 1
                print('[OK] %s' % rel_py)

    print('Done: version=%s extracted=%d clean=%d partial=%d -> %s' % (
        version, extracted, decompiled, warnings, src_dir
    ))
    return version, src_dir


def main():
    parser = argparse.ArgumentParser(description='Extract and decompile Tanki client scripts.')
    parser.add_argument('--game-dir', default=None, help='Path to Tanki game folder (or TANKI_GAME_DIR in .env)')
    parser.add_argument('--pycdc', default=None, help='Path to pycdc binary (or PYCDC_BIN in .env)')
    parser.add_argument('--watch-file', default=DEFAULT_WATCH_FILE)
    parser.add_argument('--out-root', default=DEFAULT_OUT_ROOT)
    args = parser.parse_args()
    extract_and_decompile(args.game_dir, args.pycdc, args.watch_file, args.out_root)


if __name__ == '__main__':
    main()
