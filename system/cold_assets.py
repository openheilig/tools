#!/usr/bin/python3
"""Restore one archived graphics run or retired experiment; never replace live evidence."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from restore_cold_unit import require, require_space

ROOT = Path(__file__).resolve().parents[4]
METADATA = ROOT / 'audit/layout-qZGRMjWC'
STORE = ROOT / 'recovery/layout-qZGRMjWC'
EVIDENCE = ROOT / 'evidence'
REVERSE = EVIDENCE / 'milestone-0.0.1-qualification/reverse'
GRAPHICS_SHA = '7af5612f7b13cd836bad71ce25bff4b18f0652f5478ab1e1600c21f232a5c969'
ROLLBACK_SHA = 'e796b460a4f406e7bb1a2c3aa66d65c4806c6535e6e559fe0f0730f24451282a'
ATTRIBUTES_SHA = '02c73a54822a5be0e0b9935ffe2da75cb8531ea52d417aa0e562e5d2405ccffe'
EXPERIMENTS = ('vita-prototype', 'perf-matrix.LO3NHP', 'porto-click.QBprMg',
               'river-pirates-live.mCZ7lA', 'm001-opening-travel', 'qualification-48.Odu5EjI0',
               'class-coverage.V8e0dR', 'stress-trace.Cuy9dq', 'snapshot-2026-12-05',
               'post-48.0tJyuCSD', 'godot-472-audit.dOeuXBTA')


def checked(path, expected):
    require(path.resolve() == path and path.is_file(), 'unsafe archive path')
    with path.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == expected, 'archive digest mismatch')
    return path


def graphics_index():
    return json.loads(checked(METADATA / 'graphics.json', GRAPHICS_SHA).read_text())


def compare(archive, folder, member=None):
    cmd = ['/usr/bin/tar', '--zstd', '-df', str(archive)]
    if member:
        cmd += ['--', member]
    subprocess.run(cmd, cwd=folder, check=True)


def publish(stage, target):
    subprocess.run(['/usr/bin/mv', '--no-copy', '--update=none-fail', '-T', str(stage), str(target)], check=True)


def experiment(name):
    require(name in EXPERIMENTS, 'unknown historical experiment')
    archive = checked(STORE / 'private-rollback.tar.zst', ROLLBACK_SHA)
    target = EVIDENCE / name
    require(EVIDENCE.resolve() == EVIDENCE and not os.path.lexists(target), 'refusing existing experiment')
    require_space(EVIDENCE, 12 << 30)
    with tempfile.TemporaryDirectory(dir=EVIDENCE, prefix='.experiment-') as scratch:
        subprocess.run(['/usr/bin/tar', '--zstd', '--no-same-owner', '-xpf', str(archive), '--', name],
                       cwd=scratch, check=True)
        compare(archive, scratch, name)
        attributes = json.loads(checked(METADATA / 'attributes.json', ATTRIBUTES_SHA).read_text())
        for relative, values in attributes.items():
            if Path(relative).parts[0] == name:
                path = Path(scratch) / relative
                require(path.resolve() == path and path.is_file(), 'unsafe attribute path')
                for attr, value in values.items():
                    os.setxattr(path, attr, bytes.fromhex(value))
        publish(Path(scratch) / name, target)
        legacy = ROOT / 'tmp' / name
        if not os.path.lexists(legacy):
            legacy.symlink_to(target)
    return target


def file_count(folder, names):
    total = 0
    for name in names:
        require(name == 'bridge-scenes' or (name.startswith('sacred-') and name.endswith('.ppm')
                and name[7:-4].isdigit()), 'unexpected asset name')
        path = folder / name
        require(not path.is_symlink(), 'linked evidence')
        if path.is_file():
            total += 1
            continue
        require(path.is_dir(), 'missing evidence directory')
        for parent, dirs, files in os.walk(path, onerror=raise_error):
            require(not any(os.path.islink(os.path.join(parent, d)) for d in dirs), 'linked evidence subtree')
            require(not any(os.path.islink(os.path.join(parent, f)) for f in files), 'linked evidence file')
            total += len(files)
    return total


def raise_error(error):
    raise error


@contextmanager
def graphics(key, temporary=True):
    records = graphics_index()
    require(key in records, 'unknown graphics run')
    row = records[key]
    folder = REVERSE / key
    require(folder.resolve() == folder and folder.is_dir(), 'unsafe run directory')
    archive = checked(STORE / 'graphics' / row['file'], row['sha256'])
    names = row['names']
    with tempfile.TemporaryDirectory(dir=folder, prefix='.graphics-') as scratch:
        stage = Path(scratch)
        fd = os.open(archive, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            missing = [n for n in names if not os.path.lexists(folder/n)]
            if missing:
                require_space(folder, row['bytes'] + row['count'] * 4096)
                subprocess.run(['/usr/bin/tar', '--zstd', '--no-same-owner', '-xpf', str(archive)], cwd=stage, check=True)
                require(file_count(stage, names) == row['count'], 'archive file count mismatch')
                compare(archive, stage)
                for name in missing:
                    publish(stage / name, folder / name)
            require(file_count(folder, names) == row['count'], 'unexpected live files')
            compare(archive, folder)
            try:
                yield folder
            finally:
                if temporary and missing and not any((folder / p).exists() for p in ('.pin', '.keep', 'PINNED', 'KEEP')):
                    # Changed files are evidence. Keep the whole expansion if a reader changed anything.
                    checked(archive, row['sha256'])
                    require(file_count(folder, names) == row['count'], 'new files; keeping expansion')
                    compare(archive, folder)
                    for name in missing:
                        publish(folder / name, stage / name)
        finally:
            os.close(fd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('unit', help='RE3/run-name or the exact historical experiment name')
    parser.add_argument('--exec', dest='command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        if args.unit in EXPERIMENTS:
            require(args.command is None, 'experiment restore is persistent')
            print(experiment(args.unit))
        else:
            require(args.command is None or args.command, 'missing offline reader')
            with graphics(args.unit, temporary=bool(args.command)) as path:
                if args.command:
                    sys.exit(subprocess.run(args.command).returncode)
                print(path)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f'Cold asset recovery refused: {error}')
