#!/usr/bin/python3
"""Restore one hash-bound flat scene unit into a cache or its original path.

Existing evidence is never replaced; consumer identity/path checks stay strict.
Only the local manifest is trusted; the NAS archive must match its SHA-256.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def verify(directory, records):
    require(not directory.is_symlink() and directory.is_dir(), 'nonregular cache directory')
    require({p.name for p in directory.iterdir()} == set(records), 'cache file set differs')
    for name, record in records.items():
        path = directory / name
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_size == record['bytes'], 'file type/size differs: ' + name)
        require(stat.S_IMODE(info.st_mode) == record['mode'] and info.st_mtime_ns == record['mtime_ns'],
                'file metadata differs: ' + name)
        with path.open('rb') as stream:
            require(hashlib.file_digest(stream, 'sha256').hexdigest() == record['sha256'], 'file hash differs: ' + name)


def load_manifest(manifest_path):
    manifest = json.loads(manifest_path.read_text())
    unit, records = manifest['unit'], manifest['files']
    require(manifest['schema'] == 1 and re.fullmatch(r'sample-\d{4}-frame-\d{10}', unit), 'unsupported unit')
    require(isinstance(records, dict) and 0 < len(records) <= 20000, 'invalid file inventory')
    for name, record in records.items():
        require(re.fullmatch(r'[A-Za-z0-9_.-]+', name) and name not in ('.', '..'), 'unsafe filename')
        require(type(record['bytes']) is int and record['bytes'] >= 0, 'invalid file length')
        require(type(record['mode']) is int and record['mode'] & ~0o777 == 0, 'unsafe file mode')
        require(type(record['mtime_ns']) is int, 'invalid modification time')
        require(re.fullmatch(r'[0-9a-f]{64}', record['sha256']), 'invalid file digest')
    require(type(manifest['directory_mode']) is int and manifest['directory_mode'] & ~0o777 == 0,
            'unsafe directory mode')
    return manifest


def restore(manifest_path, cache_root, evidence_root):
    manifest = load_manifest(manifest_path)
    unit, records = manifest['unit'], manifest['files']
    cache_root = cache_root.resolve()
    allowed = evidence_root.resolve(strict=True)
    require(allowed.is_dir() and cache_root.is_relative_to(allowed) and cache_root != allowed,
            'cache must stay inside the declared evidence root')
    destination = cache_root / unit
    require(destination != Path(manifest['original_path']).resolve(), 'refusing original evidence path')
    if destination.exists() or destination.is_symlink():
        verify(destination, records)
        return destination
    archive = Path(manifest['archive'])
    require(re.fullmatch(r'[0-9a-f]{64}', manifest['archive_sha256']), 'invalid archive digest')
    require(type(manifest['archive_bytes']) is int and manifest['archive_bytes'] > 0, 'invalid archive length')
    cache_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.cold-restore-', dir=cache_root) as temporary:
        staging = Path(temporary)
        downloaded = staging / 'archive.tar.zst'
        digest, size = hashlib.sha256(), 0
        with archive.open('rb') as source, downloaded.open('xb') as output:
            while chunk := source.read(1024 * 1024):
                size += len(chunk)
                require(size <= manifest['archive_bytes'], 'archive exceeds bound')
                output.write(chunk)
                digest.update(chunk)
        require(size == manifest['archive_bytes'] and digest.hexdigest() == manifest['archive_sha256'],
                'archive identity differs')
        restored = staging / unit
        restored.mkdir()
        seen = set()
        process = subprocess.Popen(['/usr/bin/zstd', '-d', '-c', str(downloaded)], stdout=subprocess.PIPE)
        try:
            with tarfile.open(fileobj=process.stdout, mode='r|') as contents:
                for member in contents:
                    if member.name.rstrip('/') == unit and member.isdir():
                        continue
                    prefix = unit + '/'
                    require(member.name.startswith(prefix), 'member escapes unit')
                    name = member.name[len(prefix):]
                    require(name in records and name not in seen and member.isfile(), 'unexpected/linked/duplicate member')
                    record = records[name]
                    require(member.size == record['bytes'], 'member length differs')
                    stream = contents.extractfile(member)
                    with (restored / name).open('xb') as output:
                        while chunk := stream.read(1024 * 1024):
                            output.write(chunk)
                    os.chmod(restored / name, record['mode'])
                    os.utime(restored / name, ns=(record['mtime_ns'], record['mtime_ns']))
                    seen.add(name)
            # Drain padding so the decompressor can finish and validate its frame checksum.
            while process.stdout.read(1024 * 1024):
                pass
            require(process.wait() == 0, 'archive decompression failed')
        finally:
            process.stdout.close()
            if process.poll() is None:
                process.terminate()
            process.wait()
        require(seen == set(records), 'missing archive members')
        verify(restored, records)
        os.chmod(restored, manifest['directory_mode'])
        os.utime(restored, ns=(manifest['directory_mtime_ns'], manifest['directory_mtime_ns']))
        publish_without_replacement(restored, destination)
    return destination


def publish_without_replacement(staged, destination):
    # Same-filesystem publication must not replace a concurrent arrival.
    published = subprocess.run(['/usr/bin/mv', '--no-copy', '--update=none-fail',
                                '--no-target-directory', str(staged), str(destination)],
                               capture_output=True, text=True)
    require(published.returncode == 0, 'publication refused: ' + published.stderr.strip())


def restore_original(manifest_path, cache_root, evidence_root):
    manifest = load_manifest(manifest_path)
    original = Path(manifest['original_path'])
    allowed = evidence_root.resolve(strict=True)
    require(original.is_absolute() and original.name == manifest['unit'], 'invalid original unit path')
    require(not original.is_symlink() and original.parent.resolve() == original.parent,
            'original path contains a symlink or noncanonical parent')
    require(allowed.is_dir() and original.is_relative_to(allowed), 'original path outside declared evidence root')
    if original.exists():
        verify(original, manifest['files'])
        return original
    require(original.parent.is_dir(), 'original parent must already exist')
    cached = restore(manifest_path, cache_root, evidence_root)
    with tempfile.TemporaryDirectory(prefix='.cold-publish-', dir=original.parent) as temporary:
        staged = Path(temporary) / manifest['unit']
        shutil.copytree(cached, staged)
        verify(staged, manifest['files'])
        os.chmod(staged, manifest['directory_mode'])
        os.utime(staged, ns=(manifest['directory_mtime_ns'], manifest['directory_mtime_ns']))
        publish_without_replacement(staged, original)
    return original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--evidence-root', type=Path, required=True, help='existing local directory bounding restore destinations')
    parser.add_argument('--cache-root', type=Path, required=True)
    parser.add_argument('--original-path', action='store_true',
                        help='verify the existing original, or restore it if absent; never replace it')
    args = parser.parse_args()
    try:
        destination = (restore_original(args.manifest, args.cache_root, args.evidence_root) if args.original_path
                       else restore(args.manifest, args.cache_root, args.evidence_root))
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        parser.exit(1, 'cold-restore: ' + str(error) + '\n')
    print(json.dumps({'restored': str(destination), 'source_admitted': False, 'original_evidence_modified': False}))


if __name__ == '__main__':
    main()
