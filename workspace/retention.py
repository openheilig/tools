"""Private storage census. No retention state authorizes deletion."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
import tempfile

PRIVATE = Path(__file__).resolve().parents[4]
ROOT = PRIVATE
MANIFEST = PRIVATE / 'audit/retention.json'
PINS = {'.keep', '.pin', 'KEEP', 'PINNED'}


def policy(name, info):
    if stat.S_ISLNK(info.st_mode):
        return 'link-only'
    if name.startswith('recovery/'):
        return 'retain-recovery'
    if name.startswith('work/'):
        return 'active-integrations'
    if name.startswith('tmp/'):
        return 'scratch-review'
    name = name.split('/', 1)[-1]
    if name.startswith(('workflow-reference-', 'milestone-', 'm001-', 'preservation-', 'runs')):
        return 'retain-evidence'
    if name.startswith(('engine-reconcile-', 'unify-', 'nas-', 'identity-', 'progress-backup-', 'research-index-')):
        return 'retain-recovery'
    return 'retain-review'


def roots():
    entries = {}
    for kind in ('work', 'evidence', 'recovery', 'tmp'):
        directory = ROOT / kind
        if directory.is_symlink():
            raise ValueError(f'linked {kind} root')
        if not directory.exists():
            continue
        for entry in os.scandir(directory):
            entries[f'{kind}/{entry.name}'] = entry.stat(follow_symlinks=False)
    return entries


def describe(name, info):
    failures = []
    row = dict(identity=[info.st_dev, info.st_ino, stat.S_IFMT(info.st_mode)],
               policy=policy(name, info), files=0, allocated=0, latest_ns=info.st_mtime_ns,
               pins=0, managed=0, inaccessible=failures)
    if stat.S_ISLNK(info.st_mode):
        row['target'] = os.readlink(ROOT / name)
    if not stat.S_ISDIR(info.st_mode):
        row.update(files=int(stat.S_ISREG(info.st_mode)), allocated=info.st_blocks * 512)
        return row
    if info.st_dev != ROOT.stat().st_dev:
        failures.append('foreign mount')
        return row
    pending = [ROOT / name]
    while pending:
        folder = pending.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        item = entry.stat(follow_symlinks=False)
                    except OSError:
                        failures.append(os.path.relpath(entry.path, ROOT))
                        continue
                    row['pins'] += entry.name in PINS
                    row['managed'] += entry.name == '.openheilig-run-v1'
                    if item.st_dev != info.st_dev:
                        failures.append(os.path.relpath(entry.path, ROOT))
                    elif stat.S_ISDIR(item.st_mode):
                        pending.append(entry.path)
                    elif stat.S_ISREG(item.st_mode):
                        row['files'] += 1
                        row['allocated'] += item.st_blocks * 512
                        row['latest_ns'] = max(row['latest_ns'], item.st_mtime_ns)
        except OSError:
            failures.append(os.path.relpath(folder, ROOT))
    return row


def refresh(current):
    rows = {name: describe(name, info) for name, info in sorted(current.items())}
    classes = PRIVATE / 'audit/layout-qZGRMjWC/classification.json'
    if classes.is_file():
        for name, record in json.loads(classes.read_text()).items():
            for kind in ('tmp', 'evidence'):
                row = rows.get(f'{kind}/{name}')
                if row and row['policy'] != 'link-only':
                    row['policy'] = record['tier']
    data = dict(schema=1, measured=datetime.now(timezone.utc).isoformat(), roots=rows)
    MANIFEST.parent.mkdir(mode=0o700, exist_ok=True)
    if MANIFEST.parent.is_symlink() or MANIFEST.is_symlink():
        raise ValueError('linked retention manifest')
    with tempfile.NamedTemporaryFile('w', dir=MANIFEST.parent, delete=False) as out:
        json.dump(data, out, indent=1)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, MANIFEST)


def report(verbose=False):
    current = roots()
    if not MANIFEST.exists():
        print('Retention: no manifest; inventory with ./doctor retention --refresh')
        return False
    data = json.loads(MANIFEST.read_text())
    if data['schema'] != 1:
        raise ValueError('unknown retention schema')
    rows = data['roots']
    changed = {name for name in rows.keys() & current.keys()
               if rows[name]['identity'] != [current[name].st_dev, current[name].st_ino, stat.S_IFMT(current[name].st_mode)]}
    for name in current.keys() & rows.keys():
        if 'target' in rows[name] and (not stat.S_ISLNK(current[name].st_mode)
                or os.readlink(ROOT / name) != rows[name]['target'] or not (ROOT / name).exists()):
            changed.add(name)
    drift = dict(unlisted=current.keys() - rows.keys(), missing=rows.keys() - current.keys(), replaced=changed)
    print(f"Retention snapshot {data['measured'][:10]}: {len(rows)} entries, "
          f"{sum(r['allocated'] for r in rows.values()) / 2**30:.1f} GiB counted, "
          f"{sum(len(r['inaccessible']) for r in rows.values())} unreadable; "
          + ' '.join(f'{k}={len(v)}' for k, v in drift.items()))
    if verbose:
        print(MANIFEST)
        print(dict(Counter(r['policy'] for r in rows.values())))
        for reason, names in drift.items():
            for name in sorted(names):
                print(reason, repr(name))
        for name, row in rows.items():
            if row['inaccessible']:
                print('partial', repr(name), row['inaccessible'])
    return not any(drift.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true')
    parser.add_argument('--verbose', action='store_true')
    args = parser.parse_args()
    if args.refresh:
        refresh(roots())
    raise SystemExit(0 if report(args.verbose or args.refresh) else 1)
