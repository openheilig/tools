#!/usr/bin/python3
"""Recover a single retained trace, never a gameplay run or a release permit."""
import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'engine/tools'))
import artifact_lifecycle as lifecycle

from restore_cold_unit import STORE, require, require_space, require_storage
from restore_gpu_trace import verify

ROOT = Path(__file__).resolve().parents[4]
REVERSE = ROOT / 'evidence/milestone-0.0.1-qualification/reverse'
INDEX = ROOT / 'audit/qualification-cold.json'
REPLICA = ROOT / 'recovery/qualification-cold.zst'
TRACE = re.compile(r'RE[123]/[A-Za-z0-9][A-Za-z0-9._-]*/(?:cursor|gameplay|font|navigation)-trace\.jsonl')
ALIAS = re.compile(r'integrated-preloads-\d+/source/[\w-]+/[0-9a-f]{12}-(?:cursor|gameplay|font|navigation)-trace\.jsonl')
ALIAS_INDEX = ROOT / 'audit/layout-qZGRMjWC/trace-aliases.json'


def load():
    require(INDEX.resolve() == INDEX and INDEX.is_file(), 'missing or linked cold index')
    raw = INDEX.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == 'eb22b95320eee10b57b46ac3c8172ee84bdff5ec1791cbd36284b9bc4d193081',
            'unreviewed qualification index')
    data = json.loads(raw)
    aliases = ALIAS_INDEX.read_bytes()
    require(hashlib.sha256(aliases).hexdigest() == 'abf8362d940990adde19c9fe3f2da0e4c675624cdc93b0ce09fbc4b47253fffe',
            'unreviewed duplicate-trace index')
    for key, alias in json.loads(aliases).items():
        source = data['files'][alias['source']]
        require(ALIAS.fullmatch(key) and source['sha256'] == alias['sha256'] and key not in data['files'],
                'invalid trace alias')
        data['files'][key] = dict(source, mode=alias['mode'], mtime_ns=alias['mtime_ns'])
    path = Path(data['archive'])
    require(path.is_relative_to(STORE) and '..' not in path.parts and path.name == 'qualification.zst',
            'untrusted archive location')
    return data


@contextmanager
def read_frame(archive, data, row, part):
    # Resume only a private, single-link file. Validate the whole compressed frame before decoding.
    fd = os.open(part, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'r+b') as out:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
                and info.st_size <= row['packed'], 'unsafe partial frame')
        with archive.open('rb', buffering=0) as source:
            require(os.fstat(source.fileno()).st_size == data['size'], 'archive size changed')
            source.seek(row['offset'] + info.st_size)
            out.seek(info.st_size)
            left = row['packed'] - info.st_size
            while left:
                block = source.read(min(left, 1 << 20))
                require(block, 'short frame; retry with NAS connected')
                out.write(block)
                left -= len(block)
        out.flush()
        os.fsync(fd)
        out.seek(0)
        if hashlib.file_digest(out, 'sha256').hexdigest() != row['compressed_sha256']:
            out.truncate(0)
            raise ValueError('compressed frame digest mismatch')
        out.seek(0)
        yield out


def storage(root, data):
    return require_storage(REPLICA if root == REVERSE and REPLICA.exists() else Path(data['archive']))


def restore(root, data, key):
    require((TRACE.fullmatch(key) or ALIAS.fullmatch(key)) and data['schema'] == 1 and key in data['files'], 'unknown trace')
    path = root / key
    require(path.resolve() == path and path.parent.is_dir() and not path.is_symlink(), 'unsafe destination')
    row = data['files'][key]
    require(all(type(row[k]) is int for k in ('mode', 'mtime_ns', 'bytes', 'packed', 'offset'))
            and 0 <= row['mode'] <= 0o777 and 0 < row['bytes'] <= 2**32
            and 0 <= row['offset'] and 0 < row['packed'] <= data['size'] - row['offset']
            and all(re.fullmatch('[a-f0-9]{64}', row[k]) for k in ('sha256', 'compressed_sha256')),
            'invalid trace binding')
    if path.exists():
        require(path.is_file(), 'nonregular original')
        verify(path, row)
        return path
    # Prefer the retained, independently checked local replica. Both sources
    # must satisfy the same compressed-frame and original-file digests.
    archive = storage(root, data)
    require_space(path.parent, row['bytes'] + row['packed'])
    part = path.parent / ('.' + row['compressed_sha256'] + '.part')
    with read_frame(archive, data, row, part) as frame:
        with tempfile.TemporaryDirectory(dir=path.parent, prefix='.restore-') as scratch:
            staged = Path(scratch) / path.name
            with staged.open('xb') as target, subprocess.Popen(
                    ['/usr/bin/zstd', '-dc'], stdin=frame, stdout=subprocess.PIPE) as decoder:
                remaining = row['bytes']
                try:
                    while block := decoder.stdout.read(min(remaining + 1, 1 << 20)):
                        remaining -= len(block)
                        require(remaining >= 0, 'decoded trace exceeds expected length')
                        target.write(block)
                    require(decoder.wait() == 0 and not remaining, 'trace decompression failed')
                finally:
                    decoder.stdout.close()
                target.flush()
                os.fsync(target.fileno())
            os.chmod(staged, row['mode'])
            os.utime(staged, ns=(row['mtime_ns'],) * 2)
            verify(staged, row)
            # Atomic publish-if-absent: never overwrite a file created while downloading.
            os.link(staged, path)
            staged.unlink()
            verify(path, row)
            part.unlink()
    return path


@contextmanager
def locked(root, key):
    require(TRACE.fullmatch(key) or ALIAS.fullmatch(key), 'invalid trace key')
    parent = (root / key).parent
    require(parent.resolve() == parent, 'linked trace parent')
    fd = os.open(parent, lifecycle.DIR)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        require(os.path.samestat(parent.stat(), os.fstat(fd)), 'trace parent changed')
        yield fd
    finally:
        os.close(fd)


def receipt(root, key):
    directory = (INDEX.parent if root == REVERSE else root) / 'qualification-cache'
    require(directory.resolve() == directory, 'linked receipt directory')
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory / (hashlib.sha256(key.encode()).hexdigest() + '.json')


def intact_frame(root, data, row):
    with storage(root, data).open('rb') as source:
        if os.fstat(source.fileno()).st_size != data['size']:
            return False
        source.seek(row['offset'])
        digest = hashlib.sha256()
        left = row['packed']
        while left > 0:
            block = source.read(min(left, 1 << 20))
            if not block:
                return False
            digest.update(block)
            left -= len(block)
        return digest.hexdigest() == row['compressed_sha256']


def evict(root, data, key):
    """Only retire unchanged expansions made by borrow; a live reader prevents a write lease."""
    try:
        with locked(root, key) as fd:
            marker = receipt(root, key)
            if marker.is_symlink() or not marker.is_file():
                return False
            path = root / key
            row = data['files'][key]
            sig = lifecycle.identity(path.lstat())
            if json.loads(marker.read_text()) != [key, row['sha256'], list(sig)]:
                return False
            if any(lifecycle.PINS.intersection(os.listdir(d)) for d in (root, path.parent.parent, path.parent)):
                return False
            if not intact_frame(root, data, row):
                return False
            lifecycle.retire(fd, '', [(path.name, sig)], apply=True)
            marker.unlink()
            return True
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


@contextmanager
def borrow(root, data, key):
    require(key in data['files'], 'unknown trace')
    with locked(root, key):
        path = root / key
        existing = os.path.lexists(path)
        restore(root, data, key)
        marker = receipt(root, key)
        if not existing:
            with tempfile.NamedTemporaryFile('w', dir=marker.parent, delete=False) as out:
                json.dump([key, data['files'][key]['sha256'], lifecycle.identity(path.lstat())], out)
            os.replace(out.name, marker)
        # Keep a real descriptor for the whole reader lifetime, including gaps between opens.
        handle = path.open('rb')
    try:
        yield path
    finally:
        handle.close()
        evict(root, data, key)


def acquire(stack, path):
    if path.is_relative_to(REVERSE) and INDEX.exists():
        data = load()
        key = str(path.relative_to(REVERSE))
        if key in data['files']:
            stack.enter_context(borrow(REVERSE, data, key))


def select(data, names):
    keys = set()
    for name in names:
        matches = {k for k in data['files'] if k == name or k.rpartition('/')[0] == name}
        require(matches, 'unknown indexed trace or run: ' + name)
        keys.update(matches)
    return sorted(keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('names', nargs='*', help='indexed trace(s) or RE3/run-name')
    parser.add_argument('--sweep', action='store_true', help='retry cleanup after interrupted consumers')
    parser.add_argument('--exec', dest='command', nargs=argparse.REMAINDER,
                        help='run an offline reader with the selected traces, then release them')
    args = parser.parse_args()
    data = load()
    if args.sweep:
        require(not args.names and args.command is None, 'sweep takes no reader')
        print('Evicted:', sum(evict(REVERSE, data, key) for key in data['files']))
        return 0
    require(args.names, 'select a run or trace')
    keys = select(data, args.names)
    if args.command is None:
        # Explicit manual restore remains persistent, unlike a scoped cache lease.
        for key in keys:
            with locked(REVERSE, key):
                print(restore(REVERSE, data, key))
                receipt(REVERSE, key).unlink(missing_ok=True)
        return 0
    require(args.command, 'missing offline reader command')
    with ExitStack() as stack:
        from cold_assets import graphics, graphics_index
        runs = graphics_index()
        for name in sorted(set(args.names) & runs.keys()):
            stack.enter_context(graphics(name))
        for key in keys:
            stack.enter_context(borrow(REVERSE, data, key))
        return subprocess.run(args.command).returncode


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError) as exc:
        sys.exit(f'Cold restoration refused: {exc}')
