#!/usr/bin/env python3
"""Local OpenHeilig engine policy. No GitHub writes and no automatic synchronization."""
import argparse
import hashlib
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
PUBLIC = PRIVATE.parent / 'engine'
ENGINE = PRIVATE / 'tmp/m001-oracle/engine'
BRANCH = 'integration/engine-4.8'
MAIN = 'refs/heads/main'
UPSTREAM = 'refs/remotes/origin/main'
BACKUP = 'refs/backup/engine-20261219/'
SNAPSHOT = BACKUP + 'main-working-state'
CANDIDATE = BACKUP + 'candidate-working-state'
HOOKS = PUBLIC / '.git/hooks'
ALIAS = PRIVATE / 'godot-port'
LINKS = {ALIAS: 'tmp/m001-oracle/engine', PRIVATE / 'doctor': str(SCRIPT.relative_to(PRIVATE)),
         PRIVATE.parent / 'doctor': str(SCRIPT.relative_to(PRIVATE.parent)),
         PRIVATE.parent / 'openheilig-main': str(SCRIPT.with_name('openheilig-main.sh').relative_to(PRIVATE.parent))}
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
    # The reconciled public checkout includes a previously untracked plan.
    # An empty diff against HEAD, a count, or a filename list alone is not proof.
    require(not git(PUBLIC, 'diff', '--cached', '--name-only', '-z', 'HEAD'), 'public index has staged changes')
    paths = set(git(PUBLIC, 'ls-files', '-co', '--exclude-standard', '-z').split(b'\0')[:-1])
    expected = {}
    for entry in git(PUBLIC, 'ls-tree', '-rz', SNAPSHOT).split(b'\0')[:-1]:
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
    return len(git(PUBLIC, 'status', '--porcelain=v1', '-z', '-uall').split(b'\0')) - 1


def hooks():
    call = 'exec python3 -IB ' + shlex.quote(str(SCRIPT))
    commit = '#!/bin/sh\n' + call + ' _commit\n'
    return {'pre-commit': commit, 'pre-merge-commit': commit, 'pre-applypatch': commit,
            'reference-transaction': '#!/bin/sh\n[ "$1" = prepared ] || exit 0\n' + call + ' _refs\n',
            'pre-push': '#!/bin/sh\necho "Private engine repository: all pushes blocked. Use doctor review and export." >&2\nexit 1\n'}


def wiring(install=False):
    require(HOOKS.is_dir() and not HOOKS.is_symlink(), 'missing or redirected engine hook directory')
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
        require(install and (not os.path.lexists(path) or
                (path == ALIAS and path.is_symlink() and os.readlink(path) == '../engine')),
                f'missing or unexpected development link: {path}')
        pending.append((path, None))
    for path, body in pending:
        if body is not None:
            with path.open('x') as stream:
                stream.write(body)
            path.chmod(0o755)
        elif path == ALIAS and path.is_symlink():
            with tempfile.TemporaryDirectory(dir=PRIVATE) as scratch:
                link = Path(scratch) / 'new'
                link.symlink_to(LINKS[path])
                link.replace(path)
        else:
            path.symlink_to(LINKS[path])
    require(ALIAS.resolve(strict=True) == ENGINE and os.access(SCRIPT, os.X_OK), 'development routing is unavailable')


def commit_guard():
    require(Path.cwd() == ENGINE, f'commits allowed only in {ENGINE} on {BRANCH}')
    ownership()
    public_baseline()
    wiring()


def protect_refs():
    for line in sys.stdin:
        _, new, ref = line.rstrip('\n').split(' ', 2)
        if not ref.startswith(('refs/heads/', BACKUP)):
            continue
        require(ref == 'refs/heads/' + BRANCH, f'protected engine ref: {ref}')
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
SOURCE = re.compile(r'(?:(?:world|view|formats|checks|shaders|parity|tools)/)?[A-Za-z0-9_-]+\.(?:gd(?:\.uid)?|gdshader(?:\.uid)?|gdshaderinc|glsl|tscn|tres)|project\.godot|run\.sh|tools/scenarios\.json|tools/[a-z_]+\.(?:py|sh)')
PRIVATE_TEXT = re.compile(rb'(?i)donotpublish|m001-oracle|/home/|/mnt/|native\.sqlite|-----BEGIN [^\n]*PRIVATE KEY|(?:password|token|secret|api_key)\s*[:=]\s*[\x22\x27][^\x22\x27\n]+|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_|AKIA[A-Z0-9]{16}')


def reviewed_patch(base, tip, paths):
    names = sorted(set(paths))
    for name in names:
        require(SOURCE.fullmatch(name) and not re.search(r'(?i)probe|private|dump|capture|autoresearch|dlssnr|oracle', name),
                f'not an exportable source path: {name!r}')
        if name.startswith('tools/'):
            require(git(ENGINE, 'ls-tree', base, '--', name), f'private-only tool: {name}')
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
    context = '\0'.join([base, tip, *names, '']).encode()
    return patch, hashlib.sha256(context + patch).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--remote', action='store_true', help='also check advertised origin/main')
    sub = parser.add_subparsers(dest='operation')
    sub.add_parser('install', help='activate hooks and local aliases without replacing unrelated files')
    sub.add_parser('startup', help='check live drift before a session; allow local work in progress')
    sub.add_parser('review', help='print proposed public patch and approval digest').add_argument('paths', nargs='+')
    export = sub.add_parser('export', help='write the approved patch to a new private directory; never push')
    export.add_argument('--approve', required=True)
    export.add_argument('paths', nargs='+')
    args = parser.parse_args()
    op = args.operation
    tip = ownership()
    base = revision(UPSTREAM)
    included(tip, base)
    changes = public_baseline()
    dirty = git(ENGINE, 'status', '--porcelain=v1', '-z', '-uall').split(b'\0')[:-1]
    if dirty:
        print(f'Integration work in progress: {dirty[:5]!r}', file=sys.stderr)
        require(op == 'startup', 'integration checkout is not clean; preserve and review local edits')
    wiring(op == 'install')
    if args.remote or op in ('startup', 'export'):
        check_remote(base, op == 'startup')
    if op not in ('review', 'export'):
        print(f'{BRANCH} @ {tip[:12]} | cached origin/main {base[:12]} included | '
              f'public baseline intact ({changes} changes) | hooks and routing active')
        return
    patch, digest = reviewed_patch(base, tip, args.paths)
    if op == 'review':
        sys.stdout.buffer.write(patch + f'\nApproval SHA-256: {digest}\n'.encode())
        return
    require(args.approve == digest, 'approval does not match; review the exact patch again')
    output = Path(tempfile.mkdtemp(prefix='engine-export-', dir=PRIVATE / 'tmp')) / 'engine.patch'
    output.write_bytes(patch)
    print(output)


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['_commit']:
            commit_guard()
        elif sys.argv[1:] == ['_refs']:
            protect_refs()
        else:
            main()
    except (Refusal, OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f'Engine guard: {error}')
