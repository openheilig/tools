#!/usr/bin/env python3
"""Local OpenHeilig workspace policy. No GitHub writes or automatic synchronization."""
import argparse
import hashlib
import json
from collections import Counter
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile

SCRIPT = Path(__file__).resolve()
PRIVATE = SCRIPT.parents[4]
ORACLE = PRIVATE / 'work/m001-oracle'
GRAFT_HOME = PRIVATE.parents[1] / 'graft-gdscript'
BRANCHES = {'engine': 'integration/engine-4.8', 'research': 'integration/research', 'tools': 'integration/tools'}
MAIN = 'refs/heads/main'
UPSTREAM = 'refs/remotes/origin/main'
LINKS = {PRIVATE / 'godot-port': 'work/m001-oracle/engine',
         PRIVATE / 'doctor': str(SCRIPT.relative_to(PRIVATE)),
         PRIVATE.parent / 'doctor': str(SCRIPT.relative_to(PRIVATE.parent)),
         PRIVATE.parent / 'openheilig-main': str(SCRIPT.with_name('openheilig-main.sh').relative_to(PRIVATE.parent)),
         PRIVATE / 'shim': 'work/m001-oracle/tools/shim',
         PRIVATE / 'analysis/tools': '../work/m001-oracle/tools',
         ORACLE / 'tools/vendor': '../../../analysis/vendor'}
for name in ('formats', 'method', 'log', 'log/autoresearch-results.tsv',
             'builds/armalion-script-api.tsv', 'builds/gold-linux-resource-comparison.tsv'):
    LINKS[PRIVATE / 'analysis' / Path(name).name] = '../work/m001-oracle/research/' + name


def select_repo(name):
    # Hooks operate on one checkout. Doctor checks each pair serially.
    global PUBLIC, ENGINE, BRANCH, BACKUP, SNAPSHOT, CANDIDATE, HOOKS
    require(name in BRANCHES, 'unrecognized workspace checkout')
    PUBLIC = PRIVATE.parent / name
    ENGINE = ORACLE / name
    BRANCH = BRANCHES[name]
    BACKUP = f'refs/backup/{name}-20261219/'
    SNAPSHOT = BACKUP + 'main-working-state'
    CANDIDATE = BACKUP + 'candidate-working-state'
    HOOKS = PUBLIC / '.git/hooks'

# Git hooks inherit the caller's gitdir, private index and worktree. Never use
# those to inspect another checkout or to decide which branch owns a commit.
ENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_') or k == 'GIT_CONFIG_NOSYSTEM'}
ENV.update(GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0')


class Refusal(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Refusal(message)


def git(repo, *args, data=b''):
    result = subprocess.run(['git', '-C', repo, '--literal-pathspecs', *args], env=ENV,
                            input=data, capture_output=True, timeout=15)
    require(result.returncode == 0, f'{args[0]} failed in {repo}; check refs and permissions')
    return result.stdout


def revision(ref):
    return git(ENGINE, 'rev-parse', '--verify', ref + '^{commit}').decode().strip()


def included(tip, ref):
    require(git(ENGINE, 'rev-list', '--count', '--max-count=1', tip + '..' + ref).strip() == b'0',
            f'{ref} contains work missing from {BRANCH}; integrate it before continuing')


def ownership():
    for repo, branch in ((ENGINE, BRANCH), (PUBLIC, 'main')):
        require(repo.resolve() == repo and git(repo, 'rev-parse', '--show-toplevel').strip() == os.fsencode(repo),
                f'wrong checkout at {repo}')
        require(git(repo, 'symbolic-ref', '-q', 'HEAD').strip() == f'refs/heads/{branch}'.encode(),
                f'{repo} must be on {branch}')
        for key, expected in (('--git-common-dir', PUBLIC / '.git'), ('--git-path', HOOKS)):
            args = [key, 'hooks'] if key == '--git-path' else [key]
            actual = git(repo, 'rev-parse', '--path-format=absolute', *args).strip()
            require(actual == os.fsencode(expected), f'unexpected {key} in {repo}; preserve the existing configuration')
    require(revision(MAIN) == revision(SNAPSHOT + '^'), 'local main moved since reconciliation')
    tip = revision('HEAD')
    for ref in (SNAPSHOT, CANDIDATE):
        included(tip, ref)
    return tip


def public_baseline():
    # Compare actual bytes and modes even if Git's index flags hide edits.
    require(not git(PUBLIC, 'diff', '--cached', '--name-only', '-z', 'HEAD'), 'public index has staged changes')
    paths = set(git(PUBLIC, 'ls-files', '-co', '--exclude-standard', '-z').split(b'\0')[:-1])
    expected = {}
    for entry in git(PUBLIC, 'ls-tree', '-rz', MAIN).split(b'\0')[:-1]:
        meta, name = entry.split(b'\t', 1)
        mode, kind, oid = meta.split()
        require(kind == b'blob' and mode in (b'100644', b'100755') and b'\n' not in name, 'invalid snapshot entry')
        expected[name] = (mode, oid)
    changed = paths.symmetric_difference(expected)
    require(not changed, f'public checkout path drift: {sorted(changed)[:3]!r}')
    for name, (mode, _) in expected.items():
        current = (PUBLIC / os.fsdecode(name)).lstat().st_mode
        require(stat.S_ISREG(current) and bool(current & stat.S_IXUSR) == (mode == b'100755'),
                f'public file type or mode changed: {name!r}')
    hashes = git(PUBLIC, 'hash-object', '--no-filters', '--stdin-paths', data=b'\n'.join(expected) + b'\n')
    for (name, (_, oid)), actual in zip(expected.items(), hashes.splitlines(), strict=True):
        require(oid == actual, f'public checkout content drift: {name!r}')
    require(not git(PUBLIC, 'status', '--porcelain=v1', '-z', '-uall'), 'public main must be clean')


def hooks():
    call = 'exec python3 -IB ' + shlex.quote(str(SCRIPT))
    commit = '#!/bin/sh\n' + call + ' _commit\n'
    label = PUBLIC.name
    return {'pre-commit': commit, 'pre-merge-commit': commit, 'pre-applypatch': commit,
            'reference-transaction': '#!/bin/sh\n[ "$1" = prepared ] || exit 0\n' + call + ' _refs\n',
            'pre-push': f'#!/bin/sh\necho "Private {label} repository: all pushes blocked. Use doctor review and export." >&2\nexit 1\n'}


def wiring(install=False):
    require(HOOKS.is_dir() and not HOOKS.is_symlink(), 'missing or redirected hook directory')
    pending = []
    for name, body in hooks().items():
        path = HOOKS / name
        if install and not os.path.lexists(path):
            pending.append((path, body))
        else:
            require(path.is_file() and not path.is_symlink() and path.read_text() == body and os.access(path, os.X_OK),
                    f'missing or conflicting hook: {path}')
    for path, target in LINKS.items():
        if path.is_symlink() and os.readlink(path) == target:
            continue
        public_target = target.replace('work/m001-oracle/', '../', 1)
        require(install and (not os.path.lexists(path) or
                (path.is_symlink() and os.readlink(path) == public_target)),
                f'missing or unexpected development link: {path}')
        pending.append((path, None))
    for path, body in pending:
        if body is not None:
            with path.open('x') as stream:
                stream.write(body)
            path.chmod(0o755)
        elif path.is_symlink():
            with tempfile.TemporaryDirectory(dir=PRIVATE) as scratch:
                link = Path(scratch) / 'new'
                link.symlink_to(LINKS[path])
                link.replace(path)
        else:
            path.symlink_to(LINKS[path])
    require(os.access(SCRIPT, os.X_OK), 'doctor is not executable')


def commit_guard():
    require(Path.cwd() == ENGINE, f'commits allowed only in {ENGINE} on {BRANCH}')
    ownership()
    public_baseline()
    wiring()


def protect_refs():
    for line in sys.stdin:
        _, new, ref = line.rstrip('\n').split(' ', 2)
        if not ref.startswith(('refs/heads/', 'refs/backup/')):
            continue
        require(ref == 'refs/heads/' + BRANCH, f'protected ref: {ref}')
        commit_guard()
        require(re.fullmatch('[0-9a-f]{40}', new) and new != '0' * 40, 'cannot delete or redirect integration')
        included(new, ref)
        included(new, UPSTREAM)


def check_remote(base, startup):
    try:
        result = git(PUBLIC, 'ls-remote', '--exit-code', 'origin', MAIN)
    except (Refusal, subprocess.TimeoutExpired):
        if not startup:
            raise Refusal('cannot verify remote main; no export authorized')
        print('WARNING: origin unreachable; verified cached origin/main only', file=sys.stderr)
        return
    require(result.strip() == f'{base}\t{MAIN}'.encode(), 'remote main changed; fetch origin and integrate new work')


# Export committed source changes, not a clone, a Git bundle, or whole directories.
SOURCE = re.compile(r'(?:(?:world|view|formats|checks|shaders|parity|tools)/)?[A-Za-z0-9_-]+\.(?:gd(?:\.uid)?|gdshader(?:\.uid)?|gdshaderinc|glsl|tscn|tres)|checks/[a-z_]+/[a-zA-Z0-9_]+_check\.gd(?:\.uid)?|project\.godot|run\.sh|tools/scenarios\.json|tools/[a-z_]+\.(?:py|sh)')
PRIVATE_TEXT = re.compile(rb'(?i)donotpublish|m001-oracle|/home/|/mnt/|native\.sqlite|-----BEGIN [^\n]*PRIVATE KEY|(?:password|token|secret|api_key)\s*[:=]\s*[\x22\x27][^\x22\x27\n]+|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|AKIA[A-Z0-9]{16}')


POLICIES = {
    'engine': SOURCE,
    'research': re.compile(r'(?:(?:builds|engine|formats|method|log)/)?[A-Za-z0-9_-]+\.md'),
    'tools': re.compile(r'(?:(?:binary|drive|formats|live|parity|shim|system|vk|granny_oracle)/(?:tests/)?[A-Za-z0-9_-]+\.(?:py|sh|c|h|md)|README\.md|SOURCE-UPDATE\.md)'),
}


def reviewed_patch(base, tip, paths):
    names = sorted(set(paths))
    for name in names:
        require(POLICIES[PUBLIC.name].fullmatch(name) and not re.search(r'(?i)probe|private|dump|capture|autoresearch|dlssnr|engine_guard|openheilig-main', name),
                f'not an exportable source path: {name!r}')
        if PUBLIC.name != 'engine' or name.startswith('tools/'):
            require(git(ENGINE, 'ls-tree', base, '--', name), f'private-only path: {name}')
        row = git(ENGINE, 'ls-tree', tip, '--', name)
        require(row.startswith((b'100644 blob ', b'100755 blob ')), f'not a regular committed file: {name}')
        oid = row.split()[2].decode()
        require(int(git(ENGINE, 'cat-file', '-s', oid)) <= 2**20, f'oversize source: {name}')
        content = git(ENGINE, 'cat-file', 'blob', oid)
        require(b'\0' not in content and not PRIVATE_TEXT.search(content), f'private or binary content: {name}')
        content.decode('utf-8')
    patch = git(ENGINE, 'diff', '--no-ext-diff', '--no-textconv', '--no-color', '--no-renames',
                '--full-index', '--src-prefix=a/', '--dst-prefix=b/', base, tip, '--', *names)
    require(patch and b'Binary files ' not in patch and not PRIVATE_TEXT.search(patch), 'empty or unsafe patch')
    # Bind approval to both immutable endpoints, the exact selection and patch bytes.
    context = '\0'.join([PUBLIC.name, base, tip, *names, '']).encode()
    return patch, hashlib.sha256(context + patch).hexdigest()


def research_report(*, harness=False):
    try:
        result = subprocess.run([GRAFT_HOME / 'workspace', 'report', '--json'],
                                capture_output=True, timeout=3 if harness else 30, check=True,
                                env={**ENV, 'OPENHEILIG_PRIVATE': str(PRIVATE)})
        report = json.loads(result.stdout)
        fresh = report['freshness']
        docs = fresh['research']
        counts = report['coverage']['documents']
        inventory = report['coverage']['inventory']
        resolution = report['coverage']['resolution']
        matched, total = inventory['current'], inventory['total']
        repositories = inventory['repositories']
        complete = (matched == total == inventory['classified'] and set(repositories) == set(BRANCHES)
                    and all(row['current'] == row['total'] > 0 for row in repositories.values()))
        current = (complete and not any(fresh[group][k] for group in
                   ('research', 'supplement', 'resolution_inputs', 'native_research', 'native_code')
                   for k in ('added', 'removed', 'changed'))
                   and not any(row[k] for row in fresh['code'].values() for k in ('changed', 'removed', 'unindexed'))
                   and not fresh['locations_changed']
                   and fresh['sqlite_input'] == 'current'
                   and all(v == 'current' for v in fresh['wiring_inputs'].values()))
        summary = ', '.join(f"{name} {row['current']}/{row['total']}" for name, row in repositories.items())
        print(f"Graft files: {matched}/{total}{' (100%)' if complete else ''} including metadata; {summary}")
        if harness:
            print(f"Navigation: {'fresh' if current else 'stale; run ./doctor graft'}; not launch authorization")
            return current
        statuses = {'unresolved': 0, **resolution['source']}
        mentions = sum(statuses.values())
        categories = resolution['source_categories']
        if mentions != sum(categories.values()):
            raise ValueError('incomplete source categories; rebuild the local graph')
        print(f"Graft research: {'fresh' if current else 'stale'}; "
              f"{docs['current']} current documents ({counts}); SQLite: {fresh['sqlite_input']}")
        print(f"Graft inventory: {inventory['classified']} classified; {inventory['categories']}")
        print(f"Resolution: {inventory['private_documents']} private documents; "
              f"citation types {resolution['address_types']}")
        print(f"Source mentions: {mentions}; status {statuses}; categories {categories}")
        queue = resolution['queue']
        print(f"Queue evidence: {queue['review']}/{queue['paths']} distinct paths need review; "
              f"{queue['projections']} duplicate projections excluded")
        print(f"Native .text gaps: {resolution['address_types'].get('code-gap', 0)} citations at "
              f"{report['coverage']['native_gaps']} addresses")
        if any(fresh[group][k] for group in ('native_research', 'native_code') for k in ('added', 'removed', 'changed')):
            print('Native relations stale: sync evidence and regenerate the dashboard before the final Graft refresh.')
        return current
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(f'Graft research: unavailable ({error})')
        return False


def graft_report(name):
    if name == 'research':
        return research_report()
    repo = ORACLE / name
    graph = repo / 'graft/.graph/wiring.json'
    try:
        nodes = json.loads(graph.read_bytes())['nodes']
        indexed = {n['path']: n['body_hash'] for n in nodes if n['kind'] == 'file'}
        paths = git(repo, 'ls-files', '-z', '--cached', '--others', '--exclude-standard')
        files = {os.fsdecode(p) for p in paths.split(b'\0') if p and not p.startswith(b'graft/')}
        uncovered = Counter(Path(p).suffix or 'other' for p in files - indexed.keys())
        # Only require the source formats covered by this workspace's structural build.
        formats = {'.py', '.sh', '.glsl', '.c', '.h', '.java', '.kt', '.gd', '.gdshader', '.gdshaderinc', '.tscn', '.tres', '.godot'}
        expected = {p for p in files if Path(p).suffix.lower() in formats}
        stale = expected - indexed.keys()
        for path, digest in indexed.items():
            source = repo / path
            if (path not in files or source.resolve() != source or not source.is_file()
                    or hashlib.sha256(source.read_bytes()).hexdigest() != digest):
                stale.add(path)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f'Graft {name}: unavailable ({error})')
        return False
    coverage = ', '.join(f'{ext}={count}' for ext, count in sorted(uncovered.items()))
    state = f'stale ({len(stale)}): {sorted(stale)[0]}' if stale else 'fresh'
    print(f'Graft {name}: {state}; structural code {len(indexed)}/{len(expected)}; other formats: {coverage or "none"}')
    return not stale


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--remote', action='store_true', help='also check advertised origin/main')
    parser.add_argument('--repo', choices=BRANCHES, help='scope checks or select patch repository (default: engine for patches)')
    sub = parser.add_subparsers(dest='operation')
    sub.add_parser('install', help='activate hooks and local aliases without replacing unrelated files')
    sub.add_parser('startup', help='check live drift before a session; allow local work in progress')
    sub.add_parser('harness', help='offline harness preflight; report local work in progress')
    sub.add_parser('nas', help='print the configured NAS project path without connecting').add_argument(
        '--check', action='store_true', help='require the mounted private cold store; never mount it')
    sub.add_parser('progress', help='check evidence, relations and dashboard, including local edits')
    sub.add_parser('graft', help='check code, research and SQLite freshness').add_argument(
        '--refresh', action='store_true', help='rebuild the private code and research graphs first')
    sub.add_parser('retention', help='report work, evidence and scratch inventory drift; never delete').add_argument(
        '--refresh', action='store_true', help='inventory current workspace roots without following links')
    review = sub.add_parser('review', help='print public diff and approval digest')
    export = sub.add_parser('export', help='write the approved patch to a new private directory; never push')
    export.add_argument('--approve', required=True)
    for command in (review, export):
        command.add_argument('--current', action='store_true', help='review the repository release profile')
        command.add_argument('paths', nargs='*')
    args = parser.parse_args()
    op = args.operation
    if op in (None, 'startup', 'harness', 'nas'):
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPT.parents[1] / 'system'))
        from restore_cold_unit import NAS_PROJECT, STORE, storage_path
        if op == 'nas':
            print(NAS_PROJECT, flush=True)
            if args.check:
                require(storage_path(STORE).is_dir(), 'NAS cold store unavailable')
            return
        print(f'Optional NAS: {NAS_PROJECT} (not probed; ./doctor nas --check)', flush=True)
    if op == 'harness':
        research_report(harness=True)
    if op in (None, 'startup', 'graft'):
        if op == 'startup' or (op == 'graft' and args.refresh):
            try:
                subprocess.run([GRAFT_HOME / 'workspace', 'build'], check=True, timeout=300,
                               env={**ENV, 'OPENHEILIG_PRIVATE': str(PRIVATE)}, stdout=subprocess.DEVNULL)
            except (OSError, subprocess.SubprocessError) as error:
                require(op == 'startup', f'Graft refresh failed: {error}')
                print(f'Graft refresh warning: {error}', file=sys.stderr)
        targets = [args.repo] if args.repo else BRANCHES
        fresh = all([graft_report(name) for name in targets])
        if op == 'graft':
            require(fresh, 'run ./doctor graft --refresh; see MAP.md')
            return
    if op in (None, 'startup', 'retention'):
        command = [sys.executable, '-B', SCRIPT.with_name('retention.py')]
        if op == 'retention':
            command.append('--refresh' if args.refresh else '--verbose')
        result = subprocess.run(command, env=ENV, timeout=300 if op == 'retention' else 15)
        if op == 'retention':
            require(not result.returncode, 'retention manifest needs review')
            return
        if result.returncode:
            print('Retention warning: inspect ./doctor retention before refreshing.', file=sys.stderr)
    if op in (None, 'startup', 'progress'):
        result = subprocess.run([sys.executable, '-B', SCRIPT.parents[1] / 'progress/evidence_progress.py', 'check'],
                                env=ENV, timeout=30)
        require(not result.returncode, 'evidence check failed; inspect inputs, sync and regenerate progress')
        if op == 'progress':
            return
    targets = [args.repo] if args.repo else (['engine'] if op in ('review', 'export') else BRANCHES)
    for name in targets:
        select_repo(name)
        try:
            run(args)
        except (Refusal, OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise Refusal(f'{name}: {error}') from error


def run(args):
    op = args.operation
    tip = ownership()
    base = revision(UPSTREAM)
    included(tip, base)
    public_baseline()
    dirty = git(ENGINE, 'status', '--porcelain=v1', '-z', '-uall').split(b'\0')[:-1]
    if dirty:
        print(f'Integration work in progress: {dirty[:5]!r}', file=sys.stderr)
        require(op in ('startup', 'harness'), 'integration checkout is not clean; preserve and review local edits')
    wiring(op == 'install')
    if args.remote or op in ('startup', 'export'):
        check_remote(base, op == 'startup')
    if op not in ('review', 'export'):
        print(f'{BRANCH} @ {tip[:12]} | cached origin/main {base[:12]} included | '
              'public main clean | hooks and routing active')
        return
    require(args.current != bool(args.paths), 'choose --current or explicit source paths, not both')
    report = None
    if args.current:
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(SCRIPT.parent))
        from publication import current_patch
        patch, digest, preview, report = current_patch(PUBLIC.name, ENGINE, PRIVATE, base, tip, ENV, PRIVATE_TEXT)
    else:
        patch, digest = reviewed_patch(base, tip, args.paths)
        preview = patch
    if op == 'review':
        if report:
            print(json.dumps(report, indent=2), flush=True)
        sys.stdout.buffer.write(preview + f'\nApproval SHA-256: {digest}\n'.encode())
        return
    require(args.approve == digest, 'approval does not match; review the exact patch again')
    exports = PRIVATE / 'evidence/exports'
    require(exports.resolve() == exports, 'linked export destination')
    exports.mkdir(mode=0o700, parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix=f'{PUBLIC.name}-export-', dir=exports)) / f'{PUBLIC.name}.patch'
    output.write_bytes(patch)
    if report:
        output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    print(output)


if __name__ == '__main__':
    try:
        if sys.argv[1:] in (['_commit'], ['_refs']):
            select_repo(Path.cwd().name)
            if sys.argv[1] == '_commit':
                commit_guard()
            else:
                protect_refs()
        else:
            main()
    except (Refusal, OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f'Workspace guard: {error}')
