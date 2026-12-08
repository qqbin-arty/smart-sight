#!/usr/bin/env python3
"""Check client updates by extracting current scripts and diffing against a previous version."""

import argparse
import difflib
import os
import sys

from extract_client_scripts import (
    DEFAULT_OUT_ROOT,
    DEFAULT_WATCH_FILE,
    extract_and_decompile,
)


def collect_py_files(root_dir):
    files = {}
    for base, _, names in os.walk(root_dir):
        for name in names:
            if name.endswith('.py'):
                full = os.path.join(base, name)
                rel = os.path.relpath(full, root_dir)
                files[rel] = full
    return files


def diff_versions(prev_dir, curr_dir, show_unified=False):
    prev_files = collect_py_files(prev_dir)
    curr_files = collect_py_files(curr_dir)
    all_keys = sorted(set(prev_files.keys()) | set(curr_files.keys()))

    changed = []
    for rel in all_keys:
        if rel not in prev_files:
            print('[ADDED] %s' % rel)
            changed.append(rel)
            continue
        if rel not in curr_files:
            print('[REMOVED] %s' % rel)
            changed.append(rel)
            continue
        with open(prev_files[rel], 'r', encoding='utf-8', errors='replace') as f:
            prev_lines = f.readlines()
        with open(curr_files[rel], 'r', encoding='utf-8', errors='replace') as f:
            curr_lines = f.readlines()
        if prev_lines == curr_lines:
            print('[UNCHANGED] %s' % rel)
        else:
            diff_lines = list(difflib.unified_diff(
                prev_lines, curr_lines,
                fromfile='prev/' + rel, tofile='curr/' + rel, n=2
            ))
            print('[CHANGED] %s (%d diff lines)' % (rel, len(diff_lines)))
            changed.append(rel)
            if show_unified:
                sys.stdout.writelines(diff_lines)
    return changed


def main():
    parser = argparse.ArgumentParser(description='Check Tanki client updates against previous decompiled scripts.')
    parser.add_argument('--game-dir', default=None, help='Path to Tanki game folder (or TANKI_GAME_DIR in .env)')
    parser.add_argument('--pycdc', default=None, help='Path to pycdc binary (or PYCDC_BIN in .env)')
    parser.add_argument('--watch-file', default=DEFAULT_WATCH_FILE)
    parser.add_argument('--out-root', default=DEFAULT_OUT_ROOT)
    parser.add_argument('--prev', help='Previous client version directory name under .client_scripts (e.g. 1.47.0.0)')
    parser.add_argument('--diff', action='store_true', help='Print unified diff for changed files')
    args = parser.parse_args()

    version, curr_src_dir = extract_and_decompile(
        args.game_dir, args.pycdc, args.watch_file, args.out_root
    )

    if args.prev:
        prev_src_dir = os.path.join(args.out_root, args.prev, 'src')
        if not os.path.isdir(prev_src_dir):
            print('Previous version directory not found: %s' % prev_src_dir, file=sys.stderr)
            sys.exit(2)
        print('\n--- Comparing %s -> %s ---' % (args.prev, version))
        changed = diff_versions(prev_src_dir, curr_src_dir, show_unified=args.diff)
        print('Summary: %d changed/added/removed files.' % len(changed))


if __name__ == '__main__':
    main()
