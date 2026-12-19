#!/usr/bin/env python3
"""Local-only storage census. No data mutation, content indexing or cleanup authority."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

MIB = 1 << 20
CACHE = {'display-rgba-v1', 'tex-cache', 'shader_cache', 'shader_cache_vulkan', '__pycache__'}
KINDS = {
    'media': 'mkv mp4 mov webm avi', 'gpu': 'rdc trace gfxr', 'traces': 'jsonl ndjson',
    'frames': 'png jpg jpeg webp bmp tga exr ppm', 'packages': 'apk aab pck vpk tpz',
    'archives': 'tar gz zst zip 7z rar xz bz2 tgz iso cab', 'runtime': 'pak bin cue grn dds wav ogg',
    'toolchains': 'so dll exe a o jar aar class elf', 'databases': 'sqlite sqlite3 db idb i64 gpr',
    'crash': 'core dmp crash', 'reports': 'txt log tsv csv xml html', 'state': 'json sav save res',
    'source': 'gd gdshader c cpp h py sh md rs tscn godot java kt',
}
SUFFIX = {ext: group for group, extensions in KINDS.items() for ext in extensions.split()}


def mounts():
    with open('/proc/self/mountinfo') as stream:
        return {re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), line.split()[4]) for line in stream}


def scan(root, *, compare=False, hash_limit=512*MIB):
    root = Path(root).absolute()
    if not root.is_dir() or root.resolve() != root or str(root).startswith('/mnt/'):
        raise ValueError('local canonical directory required')
    device = root.stat().st_dev
    boundaries = mounts()
    groups = defaultdict(Counter)
    links, candidates, errors, cache_roots = set(), defaultdict(list), [], {}
    started = time.time()

    def walk(folder, relative, kind=None, cache=None):
        components = relative.split('/') if relative else []
        depth = len(components)
        unit = depth <= (3 if relative.startswith('donotpublish/tmp/') else 2)
        subtotal = Counter()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    name = entry.name
                    path = relative + '/' + name if relative else name
                    try:
                        if entry.path in boundaries:
                            errors.append([path, 'mount skipped'])
                            continue
                        s = entry.stat(follow_symlinks=False)
                        if s.st_dev != device:
                            errors.append([path, 'other device'])
                            continue
                        if stat.S_ISDIR(s.st_mode):
                            if s.st_ino == 256 and os.statvfs(entry.path).f_fsid != os.statvfs(root).f_fsid:
                                errors.append([path, 'subvolume'])
                                continue
                            family = kind
                            if name in CACHE: family = 'derived-cache'
                            elif name == '.godot': family = 'godot-import'
                            elif name == '.git': family = 'git'
                            elif name in ('drive_c', 'dosdevices'): family = 'wine'
                            elif name in ('export_templates', 'platforms', 'ndk', '.gradle'): family = 'build-tools'
                            child = walk(entry.path, path, family, cache or (path if name in CACHE or name == '.godot' else None))
                            subtotal.update(child)
                            continue
                        if not stat.S_ISREG(s.st_mode):
                            subtotal['symlinks' if stat.S_ISLNK(s.st_mode) else 'special'] += 1
                            continue
                        family = kind or SUFFIX.get(name.rsplit('.', 1)[-1].lower(), 'other')
                        if name.startswith('core.'): family = 'crash'
                        n = s.st_size
                        fields = {'files': 1, 'logical': n}
                        if s.st_nlink > 1 and s.st_ino in links:
                            fields['hardlink_aliases'] = 1
                        else:
                            if s.st_nlink > 1: links.add(s.st_ino)
                            fields['blocks'] = s.st_blocks * 512
                            fields['inode_bytes'] = n
                            if s.st_blocks*512 < n: fields['underallocated_files'] = 1
                            if compare and n >= 8*MIB and family in ('packages','archives','frames','gpu','media'):
                                candidates[n].append((path, s))
                        subtotal.update(fields)
                        groups['family:'+family].update(fields)
                        if n >= 64*MIB:
                            groups['large:'+path].update(fields)
                        if depth < 3:
                            groups['loose:'+(relative or '.')].update(fields)
                    except OSError as exc:
                        errors.append([path, exc.strerror])
        except OSError as exc:
            errors.append([relative, exc.strerror])
        if cache == relative: cache_roots[relative] = dict(subtotal)
        if unit or (depth <= 6 and subtotal['logical'] >= 128*MIB):
            groups['dir:'+(relative or '.')]=subtotal
        return subtotal

    walk(str(root), '')
    duplicates, hashed = [], 0
    for size, same in sorted(candidates.items(), reverse=True):
        if len(same) < 2 or size*2 > hash_limit-hashed: continue
        matches = defaultdict(list)
        for path, s in same:
            if size > hash_limit-hashed: break
            try:
                fd = os.open(root / path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, 'rb') as stream:
                    if os.fstat(fd) != s: continue
                    hashed += size
                    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                    after = os.fstat(fd)
                    if after == s and after.st_mtime_ns == s.st_mtime_ns: matches[digest].append(path)
            except OSError as exc: errors.append([path, exc.strerror])
        for digest, paths in matches.items():
            if len(paths)>1: duplicates.append({'bytes':size,'sha256':digest,'paths':paths})
    return {'root':str(root),'started':started,'finished':time.time(),'groups':groups,'cache_roots':cache_roots,
            'errors':errors,'duplicates':duplicates,'hashed_bytes':hashed,
            'units':'bytes; directories overlap; blocks are st_blocks once per inode, not compressed bytes or reclaim'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--compare-packages',action='store_true',help='bounded SHA256 comparison of selected equal-size payloads')
    parser.add_argument('--previous',type=Path)
    args=parser.parse_args()
    report=scan(args.root,compare=args.compare_packages)
    if args.previous:
        old=json.loads(args.previous.read_text())
        if old['root'] != report['root']: parser.error('different inventory root')
        a,b=report['groups'],old['groups']
        report['logical_delta']={key:a.get(key,{}).get('logical',0)-b.get(key,{}).get('logical',0) for key in a.keys()|b.keys()}
        report['growth_over_64_mib'] = sorted(
            ((key,delta) for key,delta in report['logical_delta'].items() if delta>=64*MIB),
            key=lambda item:-item[1])
    print(json.dumps(report,sort_keys=True))


if __name__=='__main__': main()
