#!/usr/bin/python3
"""Recover a single retained trace, never a gameplay run or a release permit."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from restore_cold_unit import STORE, require, require_space, require_storage
from restore_gpu_trace import verify

ROOT = Path(__file__).resolve().parents[4]
REVERSE = ROOT / 'tmp/milestone-0.0.1-qualification/reverse'
INDEX = ROOT / 'audit/qualification-cold.json'
TRACE = re.compile(r'RE[123]/[A-Za-z0-9][A-Za-z0-9._-]*/(?:cursor|gameplay|font|navigation)-trace\.jsonl')


def load():
    require(INDEX.resolve() == INDEX and INDEX.is_file(), 'missing or linked cold index')
    data = json.loads(INDEX.read_text())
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


def restore(root, data, key):
    require(TRACE.fullmatch(key) and data['schema'] == 1 and key in data['files'], 'unknown trace')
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
    replica = INDEX.with_suffix('.zst')
    archive = require_storage(replica if root == REVERSE and replica.exists() else Path(data['archive']))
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


def recover_missing(path):
    if path.is_relative_to(REVERSE) and TRACE.fullmatch(str(path.relative_to(REVERSE))) and INDEX.exists():
        data = load()
        key = str(path.relative_to(REVERSE))
        if key in data['files']:
            restore(REVERSE, data, key)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', help='RE3/run-name/gameplay-trace.jsonl or another indexed trace')
    try:
        print(restore(REVERSE, load(), parser.parse_args().trace))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f'Cold restoration refused: {exc}\n')
