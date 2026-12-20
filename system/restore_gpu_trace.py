#!/usr/bin/python3
"""Restore a hash-bound GPU trace from NAS without replacing existing evidence.

This only copies data. It never replays a trace or launches a retail executable.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from restore_cold_unit import require, require_space, require_storage

WORKSPACE = Path(__file__).resolve().parents[4]
NAMES = ('walk.trace', 'startscene.trace')


def fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_mode)


def verify(path, record):
    require(not path.is_symlink(), 'trace symlink refused')
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size == record['bytes'], 'trace type/size differs')
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        require(fingerprint(os.fstat(stream.fileno())) == fingerprint(before), 'trace changed during verification')
    require(digest == record['sha256'], 'trace SHA-256 differs')
    require(stat.S_IMODE(before.st_mode) == record['mode'] and before.st_mtime_ns == record['mtime_ns'],
            'trace Linux metadata differs')


def restore(record, destination, evidence_root=None):
    destination = Path(destination)
    require(destination.is_absolute() and destination.name in NAMES, 'unsupported trace destination')
    require(destination.parent.resolve() == destination.parent and not destination.is_symlink(),
            'trace path contains a symlink or noncanonical parent')
    scratch = WORKSPACE / 'evidence/workflow-reference-20261016'
    if evidence_root is not None:
        allowed = evidence_root.resolve(strict=True)
        require(allowed.is_dir() and destination.parent.is_relative_to(allowed),
                'trace destination outside declared evidence root')
    else:
        require(destination.parent == WORKSPACE / 'evidence/apitrace' or destination.parent.is_relative_to(scratch),
                'trace destination outside permitted private roots')
    require(type(record['bytes']) is int and record['bytes'] > 0, 'invalid trace length')
    require(isinstance(record['sha256'], str) and len(record['sha256']) == 64 and
            all(c in '0123456789abcdef' for c in record['sha256']), 'invalid trace SHA-256')
    require(type(record['mode']) is int and record['mode'] & ~0o777 == 0, 'unsafe trace mode')
    require(type(record['mtime_ns']) is int, 'invalid trace modification time')
    if destination.exists():
        verify(destination, record)
        return destination
    require(destination.parent.is_dir(), 'trace parent must already exist')
    archive = require_storage(Path(record['NAS_path']))
    require_space(destination.parent, record['bytes'])
    temporary = None
    try:
        digest, size = hashlib.sha256(), 0
        with tempfile.NamedTemporaryFile(prefix='.gpu-restore-', dir=destination.parent, delete=False) as output:
            temporary = Path(output.name)
            with archive.open('rb') as source:
                while chunk := source.read(1024 * 1024):
                    size += len(chunk)
                    require(size <= record['bytes'], 'NAS trace exceeds expected size')
                    output.write(chunk)
                    digest.update(chunk)
            require(size == record['bytes'] and digest.hexdigest() == record['sha256'], 'NAS trace identity differs')
            output.flush()
            os.fsync(output.fileno())
        os.chmod(temporary, record['mode'])
        os.utime(temporary, ns=(record['mtime_ns'], record['mtime_ns']))
        published = subprocess.run(['/usr/bin/mv', '--no-copy', '--update=none-fail',
                                    '--no-target-directory', str(temporary), str(destination)],
                                   capture_output=True, text=True)
        require(published.returncode == 0, 'trace publication refused: ' + published.stderr.strip())
        temporary = None
        return destination
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('name', choices=NAMES)
    parser.add_argument('--evidence-root', type=Path)
    args = parser.parse_args()
    try:
        record = json.loads(args.manifest.read_text())['files'][args.name]
        require(Path(record['source']).name == args.name, 'manifest names a different trace')
        destination = restore(record, Path(record['source']), args.evidence_root)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, 'GPU trace restore: ' + str(error) + '\n')
    print(json.dumps({'available': str(destination), 'existing_evidence_replaced': False,
                      'trace_replayed': False, 'source_admitted': False}))


if __name__ == '__main__':
    main()
