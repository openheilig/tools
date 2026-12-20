#!/usr/bin/env python3
"""Plan or check a private reference copy. Never uploads, removes or replaces anything."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile

from restore_cold_unit import STORE, require, require_storage, require_space
from restore_gpu_trace import verify, fingerprint

ROOT = Path(__file__).resolve().parents[4]
ALLOWED = ('references', 'evidence/renderdoc-baseline-Zsaaf1')


def original(name):
    path = Path(name)
    legacy = ROOT / 'tmp/renderdoc-baseline-Zsaaf1'
    if path.is_relative_to(legacy):
        path = ROOT / ALLOWED[1] / path.relative_to(legacy)
    require(path.is_absolute() and path.resolve() == path, 'linked or noncanonical original')
    require(any(path.is_relative_to(ROOT / s) for s in ALLOWED) and path.suffix in {'.mkv','.rdc'},
            'only named private reference video or RenderDoc evidence supported')
    return path


def plan(name):
    path = original(name)
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0, 'not a standalone file')
    with path.open('rb') as src:
        digest = hashlib.file_digest(src,'sha256').hexdigest()
        require(fingerprint(os.fstat(src.fileno())) == fingerprint(info) == fingerprint(path.lstat()), 'changed input')
    return {'schema':1,'source':str(path),'NAS_path':str(STORE / digest / path.name),
            'mode':stat.S_IMODE(info.st_mode),'mtime_ns':info.st_mtime_ns,'sha256':digest,'bytes':info.st_size}


def readback(row, publish=False):
    dest = original(row['source'])
    digest = row['sha256']
    require(row['schema']==1 and isinstance(digest,str) and len(digest)==64 and
            all(c in '0123456789abcdef' for c in digest), 'invalid manifest')
    require(type(row['mode']) is int and 0 <= row['mode'] <= 0o777 and type(row['mtime_ns']) is int
            and type(row['bytes']) is int and row['bytes'] > 0, 'invalid metadata')
    remote = STORE / digest / dest.name
    require(str(remote) == row['NAS_path'], 'wrong archive location')
    if dest.exists():
        verify(dest,row)
        if publish: return 'original verified offline'
    remote = require_storage(remote)
    parent = dest.parent if publish else ROOT/'evidence/workflow-reference-20261016'
    require(parent.is_dir() and parent.resolve()==parent, 'missing or linked restore parent')
    require_space(parent,row['bytes'])
    # Exercise a full readback to an independent local inode even when NAS
    # permission bits cannot represent Linux ownership or timestamps.
    with tempfile.TemporaryDirectory(dir=parent,prefix='.reference-restore-') as scratch:
        stage = Path(scratch)/dest.name
        with remote.open('rb') as src, stage.open('xb') as out:
            before = os.fstat(src.fileno())
            require(before.st_size==row['bytes'] and stat.S_ISREG(before.st_mode),'archive size/type')
            left = before.st_size
            while left:
                chunk=src.read(min(left,1<<20))
                require(chunk,'short archive')
                out.write(chunk)
                left-=len(chunk)
            require(fingerprint(os.fstat(src.fileno())) == fingerprint(before),'archive changed')
            out.flush()
            os.fsync(out.fileno())
        os.chmod(stage,row['mode'])
        os.utime(stage,ns=(row['mtime_ns'],)*2)
        verify(stage,row)
        if publish:
            # Same-filesystem publish-if-absent, never a link to NAS or another consumer.
            result=subprocess.run(['/usr/bin/mv','--no-copy','--update=none-fail','-T',str(stage),str(dest)])
            require(result.returncode==0,'publication refused')
            verify(dest,row)
            return 'restored to original path'
    return 'archive and staged readback verified; no removal authority'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['plan','readback','restore-original','verify-local'])
    parser.add_argument('path',type=Path)
    args=parser.parse_args()
    try:
        if args.mode=='plan':
            print(json.dumps(plan(args.path),indent=2))
        else:
            require(args.path.resolve()==args.path.absolute() and args.path.is_file() and
                    args.path.stat().st_size<16384,'unsafe manifest')
            row=json.loads(args.path.read_text())
            if args.mode=='verify-local':
                verify(original(row['source']),row)
                print('verified local original only')
            else: print(readback(row, args.mode=='restore-original'))
    except (OSError,ValueError,KeyError,TypeError) as exc: parser.exit(1,f'cold reference refused: {exc}\n')


if __name__=='__main__': main()
