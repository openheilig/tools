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


def require_space(parent, size):
    while not parent.exists():
        parent = parent.parent
    require(shutil.disk_usage(parent).free >= size + (4 << 30), 'insufficient staging space plus 4 GiB reserve')


NAS = Path('/mnt/nas-projects')
NAS_PROJECT = NAS / 'Code/openheilig'
STORE = NAS_PROJECT / '.openheilig-cold-units'


def storage_path(path):
    require(path.is_absolute() and '..' not in path.parts, 'noncanonical storage path')
    if not path.is_relative_to(NAS):
        require(path.resolve() == path, 'linked archive')
        return path
    require(path.is_relative_to(STORE), 'outside private cold store')
    if not NAS.is_symlink():
        require(os.path.ismount(NAS) and path.resolve() == path, 'NAS not mounted or linked')
        return path
    # Only the root-owned desktop alias may redirect. Never auto-mount or
    # fall back to a local directory when the SMB session disappears.
    from nas_projects_session import PROJECT_PATH, project_ready
    project = Path(PROJECT_PATH)
    mount = Path(f'/run/user/{os.getuid()}/gvfs')
    require(NAS.lstat().st_uid == 0 and NAS.readlink() == project and project.is_relative_to(mount),
            'unexpected NAS alias')
    with open('/proc/self/mountinfo') as stream:
        require(any(line.split()[4] == str(mount) and ' - fuse.gvfsd-fuse ' in line
                    for line in stream), 'GVfs not mounted')
    require(project_ready(), 'configured SMB share unavailable')
    target = project / path.relative_to(NAS)
    device = mount.stat().st_dev
    current = mount
    for part in target.relative_to(mount).parts:
        current /= part
        info = current.lstat()
        require(not stat.S_ISLNK(info.st_mode) and info.st_dev == device and not current.is_mount(),
                'linked or foreign NAS component')
    return target


def require_storage(path):
    target = storage_path(path)
    require(target.is_file(), 'missing or linked archive')
    return target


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


def restore(manifest_path, cache_root, evidence_root=None):
    manifest = load_manifest(manifest_path)
    unit, records = manifest['unit'], manifest['files']
    require(cache_root.absolute() == cache_root.resolve(), 'noncanonical cache root')
    cache_root = cache_root.resolve()
    allowed = (evidence_root.resolve(strict=True) if evidence_root is not None
               else Path(__file__).resolve().parents[4] / 'evidence/workflow-reference-20261016')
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
    archive = require_storage(archive)
    require_space(cache_root, manifest['archive_bytes'] + sum(r['bytes'] + 4096 for r in records.values()))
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
        require(not destination.exists() and not destination.is_symlink(), 'cache appeared during restoration')
        published = subprocess.run(['/usr/bin/mv', '--no-copy', '--update=none-fail', '-T',
                                    str(restored), str(destination)], capture_output=True, text=True)
        require(published.returncode == 0, 'cache publication refused: ' + published.stderr.strip())
    return destination


def restore_original(manifest_path, cache_root, evidence_root=None):
    manifest = load_manifest(manifest_path)
    original = Path(manifest['original_path'])
    workspace = Path(__file__).resolve().parents[4]
    allowed = (workspace / 'evidence/workflow-reference-20261016',
               workspace / 'evidence/milestone-0.0.1-qualification/reverse')
    if evidence_root is not None:
        allowed = (evidence_root.resolve(strict=True),)
        require(allowed[0].is_dir(), 'evidence root must be a directory')
    require(original.is_absolute() and original.name == manifest['unit'], 'invalid original unit path')
    require(not original.is_symlink() and original.parent.resolve() == original.parent,
            'original path contains a symlink or noncanonical parent')
    require(any(original.is_relative_to(root) for root in allowed), 'original path outside permitted evidence roots')
    if original.exists():
        verify(original, manifest['files'])
        return original
    require(original.parent.is_dir(), 'original parent must already exist')
    cached = restore(manifest_path, cache_root, evidence_root)
    require_space(original.parent, sum(r['bytes'] + 4096 for r in manifest['files'].values()))
    with tempfile.TemporaryDirectory(prefix='.cold-publish-', dir=original.parent) as temporary:
        staged = Path(temporary) / manifest['unit']
        subprocess.run(['/usr/bin/cp', '--reflink=auto', '-a', '--', str(cached), str(staged)], check=True)
        verify(staged, manifest['files'])
        os.chmod(staged, manifest['directory_mode'])
        os.utime(staged, ns=(manifest['directory_mtime_ns'], manifest['directory_mtime_ns']))
        # Same-parent staging permits atomic publication without replacing a concurrent arrival.
        published = subprocess.run(['/usr/bin/mv', '--no-copy', '--update=none-fail',
                                    '--no-target-directory', str(staged), str(original)],
                                   capture_output=True, text=True)
        require(published.returncode == 0, 'original path publication refused: ' + published.stderr.strip())
    return original


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--cache-root', type=Path, required=True)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--original-path', action='store_true',
                        help='verify the existing original, or restore it if absent; never replace it')
    args = parser.parse_args()
    try:
        action = restore_original if args.original_path else restore
        destination = action(args.manifest, args.cache_root, args.evidence_root)
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.SubprocessError) as error:
        parser.exit(1, 'cold-restore: ' + str(error) + '\n')
    print(json.dumps({'restored': str(destination), 'source_admitted': False, 'original_evidence_modified': False}))


if __name__ == '__main__':
    main()
