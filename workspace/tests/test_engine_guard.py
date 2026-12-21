"""Exercise real hooks, refs, aliases and patch transfer in disposable local repositories."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

WORKSPACE = Path(__file__).resolve().parents[1]
DEV = 'integration/engine-4.8'
BACKUP = 'refs/backup/engine-20261219/'


class EngineGuardTests(unittest.TestCase):
    def command(self, cwd, *args, ok=True, data=None):
        proc = subprocess.run(args, cwd=cwd, env=self.env, input=data, capture_output=True, timeout=15)
        if (proc.returncode == 0) != ok:
            self.fail(f'{args}: {proc.returncode}: {proc.stdout!r} {proc.stderr!r}')
        return proc.stdout

    def git(self, cwd, *args, **kwargs):
        return self.command(cwd, 'git', *args, **kwargs).strip().decode()

    def record(self, repo, message, **kwargs):
        # These are disposable hook consumers, never the developer's checkout.
        self.git(repo, 'commit', '-qm', message, '--allow-empty', **kwargs)

    def doctor(self, *args, **kwargs):
        return self.command(self.root, self.root / 'doctor', *args, **kwargs)

    def test_retention_reports_new_and_replaced_roots_without_adopting_them(self):
        target = self.private / 'tmp/work'
        target.mkdir()
        (target / 'save').write_text('keep')
        (self.private / 'tmp/alias').symlink_to(target)
        self.doctor('retention', '--refresh')
        self.assertIn(b'unlisted=0', self.doctor())
        target.rename(target.with_name('original'))
        target.mkdir()
        report = self.doctor('retention', ok=False)
        self.assertIn(b'unlisted=1', report)
        self.assertIn(b'replaced=1', report)
        self.assertEqual((self.private / 'tmp/original/save').read_text(), 'keep')

    def test_stale_evidence_blocks_doctor(self):
        self.progress.with_suffix('.stale').touch()
        self.doctor('progress', ok=False)
        self.doctor(ok=False)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=WORKSPACE.parents[3] / 'tmp', prefix='guard-test-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'workspace with spaces'
        self.private = self.root / 'donotpublish'
        (self.private / 'tmp').mkdir(parents=True)
        oracle = self.private / 'work/m001-oracle'
        workspace = oracle / 'tools/workspace'
        oracle.mkdir(parents=True)
        (self.private / 'analysis/vendor').mkdir(parents=True)
        self.env = dict(PATH=os.environ['PATH'], HOME=tmp.name, GIT_CONFIG_NOSYSTEM='1',
                        GIT_AUTHOR_NAME='Fixture', GIT_AUTHOR_EMAIL='test@example.invalid',
                        GIT_COMMITTER_NAME='Fixture', GIT_COMMITTER_EMAIL='test@example.invalid')
        self.public = self.root / 'engine'
        self.dev = oracle / 'engine'
        self.upstream = self.root / 'upstream.git'
        self.guard = workspace / 'engine_guard.py'
        self.launcher = workspace / 'openheilig-main.sh'
        for name, file in [('research', 'formats/example.md'), ('tools', 'binary/example.py')]:
            public = self.root / name
            dev = oracle / name
            self.git(self.root, 'init', '-q', '-b', 'main', public)
            (public / file).parent.mkdir()
            (public / file).write_text('original\\n')
            self.git(public, 'add', file)
            self.record(public, 'published')
            upstream = self.root / (name + '.git')
            self.git(self.root, 'clone', '-q', '--bare', public, upstream)
            self.git(public, 'remote', 'add', 'origin', upstream)
            self.git(public, 'fetch', '-q', 'origin')
            self.git(public, 'worktree', 'add', '-q', '-b', 'integration/' + name, dev)
            (dev / file).write_text('reviewed\\n')
            self.git(dev, 'add', file)
            self.record(dev, 'snapshot')
            for state in ('main', 'candidate'):
                self.git(dev, 'update-ref', f'refs/backup/{name}-20261219/{state}-working-state', 'HEAD')
        # The disposable checkout exercises branch policy without an owned corpus.
        workspace.mkdir()
        self.progress = workspace.parent / 'progress/evidence_progress.py'
        self.progress.parent.mkdir()
        self.progress.write_text(
            "import sys\nfrom pathlib import Path\n"
            "sys.exit(sys.argv[1:] != ['check'] or Path(__file__).with_suffix('.stale').exists())\n")
        shutil.copy2(WORKSPACE / 'retention.py', workspace)
        shutil.copy2(WORKSPACE / 'publication.py', workspace)
        system = workspace.parent / 'system'
        system.mkdir()
        shutil.copy2(WORKSPACE.parent / 'system/restore_cold_unit.py', system)
        for path in (self.guard, self.launcher):
            shutil.copy2(WORKSPACE / path.name, path)
        self.git(oracle / 'tools', 'add', 'workspace', 'progress', 'system')
        self.record(oracle / 'tools', 'private guard')
        (self.root / 'tools/.git/info/exclude').write_text('/vendor')
        (self.private / 'analysis/tools').symlink_to('../../tools')
        (self.private / 'shim').symlink_to('../tools/shim')
        self.git(self.root, 'init', '-q', '-b', 'main', self.public)
        (self.public / 'main.gd').write_text('extends Node\n')
        self.git(self.public, 'add', 'main.gd')
        self.record(self.public, 'published')
        self.git(self.root, 'clone', '-q', '--bare', self.public, self.upstream)
        self.git(self.public, 'remote', 'add', 'origin', self.upstream)
        self.git(self.public, 'fetch', '-q', 'origin')
        self.record(self.public, 'local main')
        self.git(self.public, 'worktree', 'add', '-q', '-b', DEV, self.dev)
        (self.dev / 'main.gd').write_text('extends Node2D\n')
        (self.dev / 'draft.md').write_text('saved local work\n')
        self.git(self.dev, 'add', 'main.gd', 'draft.md')
        self.record(self.dev, 'saved public worktree')
        self.git(self.dev, 'update-ref', BACKUP + 'main-working-state', 'HEAD')
        self.git(self.dev, 'update-ref', BACKUP + 'candidate-working-state', 'HEAD^')
        self.git(self.dev, 'branch', 'legacy', 'HEAD')
        self.alias = self.private / 'godot-port'
        self.alias.symlink_to('../engine')
        (self.private / '.omp').mkdir()
        (self.private / '.omp/main-workflow.json').write_text('{}')
        self.command(self.root, self.guard, 'install')

    def test_research_and_tools_have_independent_guards_and_exports(self):
        for name, file in [('research', 'formats/example.md'), ('tools', 'binary/example.py')]:
            public = self.root / name
            dev = self.private / 'work/m001-oracle' / name
            self.record(public, 'forbidden', ok=False)
            self.record(dev, 'allowed')
            self.git(dev, 'push', 'origin', 'HEAD:refs/heads/export', ok=False)
            self.git(dev, 'branch', 'split', ok=False)
            (public / file).write_text('drift\\n')
            self.doctor(ok=False)
            self.record(dev, 'public drift', ok=False)
            self.git(public, 'restore', file)
            digest = self.doctor('--repo', name, 'review', file).split()[-1].decode()
            patch = self.doctor('--repo', name, 'export', '--approve', digest, file)
            self.assertEqual(Path(patch.decode().strip()).name, name + '.patch')
        self.assertEqual((self.private / 'analysis/tools').resolve(), self.guard.parents[1])
        self.assertEqual((self.private / 'analysis/formats').resolve(), self.private / 'work/m001-oracle/research/formats')
        self.doctor('--repo', 'tools', 'review', 'workspace/engine_guard.py', ok=False)
        self.doctor('--repo', 'research', 'review', 'log/autoresearch-results.tsv', ok=False)

    def test_only_integration_checkout_can_commit(self):
        self.doctor()
        old = self.git(self.public, 'rev-parse', 'main')
        self.record(self.public, 'forbidden', ok=False)
        self.git(self.public, 'commit', '--allow-empty', '--no-verify', '-qm', 'still forbidden', ok=False)
        self.assertEqual(self.git(self.public, 'rev-parse', 'main'), old)
        self.git(self.dev, 'branch', 'second-line', ok=False)
        self.git(self.dev, 'update-ref', 'refs/heads/legacy', 'HEAD^', ok=False)
        self.git(self.dev, 'switch', '-q', 'legacy')
        self.record(self.dev, 'wrong branch', ok=False)
        self.doctor(ok=False)
        self.git(self.dev, 'switch', '-q', DEV)
        (self.dev / 'main.gd').write_text('extends Node3D\n')
        self.git(self.dev, 'add', 'main.gd')
        self.doctor(ok=False)
        self.record(self.dev, 'normal development')
        self.doctor()
        self.assertEqual(self.git(self.dev, 'log', '-1', '--format=%s'), 'normal development')

    def test_baseline_untracked_content_index_and_alias_drift(self):
        self.command(self.root, self.guard, 'install')
        self.assertEqual(self.alias.resolve(), self.dev)
        self.assertFalse((self.public / 'draft.md').exists())
        shutil.copy2(self.dev / 'draft.md', self.public / 'draft.md')
        self.doctor(ok=False)
        self.command(self.root, self.guard, 'install', ok=False)
        self.record(self.dev, 'untracked public file', ok=False)
        (self.public / 'draft.md').unlink()
        (self.public / 'main.gd').write_text('extends Node2D\n')
        self.doctor(ok=False)
        self.git(self.public, 'add', 'main.gd')
        self.doctor(ok=False)
        self.git(self.public, 'restore', '--staged', '--worktree', 'main.gd')
        self.alias.unlink()
        self.alias.symlink_to('../engine')
        self.doctor(ok=False)
        self.command(self.root, self.guard, 'install')
        self.doctor()

    def test_push_refusals_include_tags_main_and_disguised_private_refs(self):
        before = self.git(self.upstream, 'show-ref')
        for repo, ref in [(self.public, 'main'), (self.dev, 'HEAD:refs/heads/clean'),
                          (self.dev, 'HEAD:refs/tags/release'), (self.dev, ':refs/heads/main')]:
            self.git(repo, 'push', 'origin', ref, ok=False)
        self.assertEqual(self.git(self.upstream, 'show-ref'), before)

    def test_hook_tampering_is_not_silently_overwritten(self):
        hook = self.public / '.git/hooks/pre-push'
        hook.write_text('#!/bin/sh\nexit 0\n')
        self.doctor(ok=False)
        self.command(self.root, self.guard, 'install', ok=False)
        self.assertIn('exit 0', hook.read_text())

    def test_graft_distinguishes_unindexed_documents_from_source_drift(self):
        repo = self.guard.parents[1]
        self.doctor('--repo', 'tools', 'graft', ok=False)
        graph = repo / 'graft/.graph/wiring.json'
        graph.parent.mkdir(parents=True)
        files = [p for p in repo.rglob('*') if p.suffix in ('.py', '.sh')]
        graph.write_text(json.dumps({'nodes': [
            dict(kind='file', path=str(p.relative_to(repo)), body_hash=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in files]}))
        (repo / 'note.md').write_text('not code')
        self.assertIn(b'.md=1', self.doctor('--repo', 'tools', 'graft'))
        for name in ('counter.gd', 'Counter.kt'):
            script = repo / name
            script.write_text('class Counter {}\n')
            self.assertIn(name.encode(), self.doctor('--repo', 'tools', 'graft', ok=False))
            script.unlink()
        source = repo / 'binary/example.py'
        source.write_text('modified')
        self.assertIn(b'stale', self.doctor('--repo', 'tools', 'graft', ok=False))
        self.doctor('startup')
        source.unlink()
        self.doctor('--repo', 'tools', 'graft', ok=False)

    def test_harness_warns_without_requiring_fork_or_rebuilding(self):
        self.assertIn(b'Graft', self.doctor('harness'))
        self.assertFalse((self.root.parent / 'graft-gdscript').exists())

    def test_missing_local_fork_warns_on_startup_but_fails_explicit_refresh(self):
        self.assertIn(b'Graft research: unavailable', self.doctor('startup'))
        self.doctor('graft', '--refresh', ok=False)

    def test_offline_nas_discovery_never_probes_or_creates_the_share(self):
        module = self.guard.parent.parent / 'system/restore_cold_unit.py'
        missing = self.root / 'absent-share'
        module.write_text(module.read_text().replace('/mnt/nas-projects', str(missing)))
        project = str(missing / 'Code/openheilig').encode()
        self.assertEqual(self.doctor('nas').strip(), project)
        for command in ('startup', 'harness'):
            self.assertIn(project, self.doctor(command))
        self.doctor('nas', '--check', ok=False)
        self.assertFalse(missing.exists())

    def test_startup_routes_to_candidate_and_detects_external_contributions(self):
        omp = self.root / 'omp'
        omp.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$SACRED_PORT" "$@"\n')
        omp.chmod(0o700)
        self.env['PATH'] = str(self.root) + ':' + self.env['PATH']
        self.env['SACRED_PORT'] = str(self.public)
        args = self.command(self.public, self.root / 'openheilig-main', 'one argument').decode().splitlines()
        self.assertEqual(args[:2], [str(self.private), str(self.dev)])
        self.assertEqual(args[-1], 'one argument')
        (self.dev / 'in-progress.gd').touch()
        self.doctor(ok=False)
        self.command(self.root, self.launcher)
        (self.dev / 'in-progress.gd').unlink()
        other = self.root / 'independent'
        self.git(self.root, 'clone', '-q', self.upstream, other)
        self.record(other, 'incoming')
        self.git(other, 'push', '-q', 'origin', 'main')
        self.command(self.root, self.launcher, ok=False)
        self.git(self.dev, 'fetch', '-q', 'origin')
        self.doctor(ok=False)
        self.record(self.dev, 'ignore incoming', ok=False)
        self.git(self.dev, 'merge', '-q', '--no-edit', 'origin/main')
        self.doctor('--remote')

    def test_export_is_review_bound_and_applies_to_clean_public_base(self):
        review = self.doctor('review', 'main.gd')
        digest = review.splitlines()[-1].decode().split()[-1]
        self.doctor('export', '--approve', '0' * 64, 'main.gd', ok=False)
        (self.dev / 'main.gd').write_text('extends Control\n')
        self.doctor('export', '--approve', digest, 'main.gd', ok=False)
        self.git(self.dev, 'add', 'main.gd')
        self.record(self.dev, 'new content')
        self.doctor('export', '--approve', digest, 'main.gd', ok=False)
        digest = self.doctor('review', 'main.gd').splitlines()[-1].decode().split()[-1]
        patch = Path(self.doctor('export', '--approve', digest, 'main.gd').decode().strip())
        target = self.root / 'clean'
        self.git(self.root, 'clone', '-q', self.upstream, target)
        self.git(target, 'apply', '--index', patch)
        self.assertEqual(self.git(target, 'diff', '--cached', '--name-only'), 'main.gd')
        self.assertEqual((target / 'main.gd').read_text(), 'extends Control\n')
        self.assertFalse((target / 'draft.md').exists())
        self.assertEqual(self.git(target, 'rev-list', '--count', 'HEAD'), '1')

    def test_retired_plans_are_deletion_only(self):
        plans = self.dev / 'docs/superpowers/plans'
        plans.mkdir(parents=True)
        old = plans / 'old.md'
        old.write_text('former plan\n')
        self.git(self.dev, 'add', 'docs')
        self.record(self.dev, 'previously published plan')
        self.git(self.dev, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        old.unlink()
        (plans / 'next.md').write_text('private draft\n')
        (self.dev / 'docs/behaviours.json').write_text('"engine/donotpublish/stale-plans/docs/development-status.md"\n')
        self.git(self.dev, 'add', 'docs')
        self.record(self.dev, 'retire plan')
        review = self.doctor('review', '--current')
        self.assertIn(b'-former plan', review)
        self.assertIn(b'Private archive', review)
        self.assertNotIn(b'private draft', review)
        self.assertNotIn(b'donotpublish/stale-plans', review)

    def test_current_review_pairs_moves_and_preserves_nonrelease_files(self):
        old = self.dev / 'checks'
        old.mkdir()
        (old / 'walk_check.gd').write_text('extends Node\n')
        (old / 'source_probe.gd').write_text('extends Node\n')
        (old / 'source_probe.gd.uid').write_text('uid://original\n')
        self.git(self.dev, 'add', 'checks')
        self.record(self.dev, 'old check')
        self.git(self.dev, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        (old / 'ui').mkdir()
        (old / 'walk_check.gd').rename(old / 'ui/walk_check.gd')
        probes = self.dev / 'probes/armalion'
        probes.mkdir(parents=True)
        for file in ('source_probe.gd', 'source_probe.gd.uid'):
            (old / file).rename(probes / file)
        self.git(self.dev, 'add', 'probes')
        (self.dev / 'README.md').write_text('Godot 4.8 stable\n')
        (self.dev / 'draft.md').write_text('internal working notes\n')
        self.git(self.dev, 'add', 'checks', 'README.md', 'draft.md')
        self.record(self.dev, 'move and document')
        review = self.doctor('review', '--current')
        self.assertIn(b'checks/ui/walk_check.gd', review)
        self.assertIn(b'checks/walk_check.gd', review)
        self.assertIn(b'probes/armalion/source_probe.gd.uid', review)
        self.assertIn(b'Godot 4.8 stable', review)
        self.assertNotIn(b'internal working notes', review)
        self.doctor('review', '--current', 'README.md', ok=False)
        self.doctor('export', '--current', '--approve', review.split()[-1], ok=False)
        (old / 'ui/walk_check.gd').unlink()
        self.git(self.dev, 'add', 'checks')
        self.record(self.dev, 'unpaired deletion')
        self.doctor('review', '--current', ok=False)

    def test_current_review_refuses_sensitive_content_and_unapproved_binaries(self):
        for text in ('/home/person/private', 'token="sensitive"', 'Godot 4.' + '7.2 stable'):
            (self.dev / 'README.md').write_text(text)
            self.git(self.dev, 'add', 'README.md')
            self.record(self.dev, 'unsafe documentation')
            self.doctor('review', '--current', ok=False)
        (self.dev / 'README.md').write_text('safe\n')
        image = self.dev / 'docs/screenshots/engine-banner.jpg'
        image.parent.mkdir(parents=True)
        image.write_bytes(b'not approved')
        self.git(self.dev, 'add', 'docs', 'README.md')
        self.record(self.dev, 'unreviewed media')
        self.doctor('review', '--current', ok=False)

    def test_current_release_contains_explorer_but_not_private_helpers(self):
        tools = self.guard.parents[1]
        (tools / 'progress/explorer.py').write_text('print("read only")\n')
        self.git(tools, 'add', 'progress')
        self.record(tools, 'portable viewer')
        review = self.doctor('--repo', 'tools', 'review', '--current')
        report, diff = review.split(b'\ndiff --git ', 1)
        self.assertIn('workspace/engine_guard.py', json.loads(report)['held'])
        self.assertNotIn(b'engine_guard.py', diff)
        self.assertIn(b'progress/explorer.py', diff)
        digest = review.split()[-1]
        patch = self.doctor('--repo', 'tools', 'export', '--current', '--approve', digest)
        target = self.root / 'clean'
        self.git(self.root, 'clone', '-q', self.root / 'tools.git', target)
        self.git(target, 'apply', '--index', Path(patch.decode().strip()))
        self.assertEqual((target / 'progress/explorer.py').read_text(), 'print("read only")\n')
        self.assertFalse((target / 'workspace').exists())

    def test_current_review_pins_media_and_refuses_a_replacement(self):
        image = self.dev / 'docs/screenshots/engine-banner.jpg'
        image.parent.mkdir(parents=True)
        image.write_bytes(b'approved\0image')
        pins = self.private / 'audit/public-assets.sha256'
        pins.parent.mkdir(exist_ok=True)
        pins.write_text(hashlib.sha256(image.read_bytes()).hexdigest() + '  engine/docs/screenshots/engine-banner.jpg\n')
        self.git(self.dev, 'add', 'docs')
        self.record(self.dev, 'reviewed banner')
        digest = self.doctor('review', '--current').split()[-1]
        self.doctor('export', '--current', '--approve', '0'*64, ok=False)
        path = self.doctor('export', '--current', '--approve', digest).decode().strip()
        clone = self.root / 'release'
        self.git(self.root, 'clone', '-q', self.upstream, clone)
        self.git(clone, 'apply', '--index', path)
        self.assertEqual((clone / image.relative_to(self.dev)).read_bytes(), image.read_bytes())
        image.write_bytes(b'changed\0image')
        self.git(self.dev, 'add', 'docs')
        self.record(self.dev, 'changed image')
        self.doctor('review', '--current', ok=False)

    def test_grouped_check_review_does_not_admit_fixtures_or_probes(self):
        group = self.dev / 'checks/ui'
        group.mkdir(parents=True)
        for name in ('panel_check.gd', 'panel_fixture.gd', 'panel_probe.gd'):
            (group / name).write_text('extends Node\n')
        self.git(self.dev, 'add', 'checks')
        self.record(self.dev, 'grouped checks')
        self.assertIn(b'checks/ui/panel_check.gd', self.doctor('review', 'checks/ui/panel_check.gd'))
        for name in ('panel_fixture.gd', 'panel_probe.gd'):
            self.doctor('review', 'checks/ui/' + name, ok=False)

    def test_unsafe_exports_are_refused_before_review(self):
        for bad in ['../main.gd', '.', ':(glob)**', 'draft.md', 'save.pax', 'private.sqlite', 'world']:
            self.doctor('review', bad, ok=False)
        (self.dev / 'world').mkdir()
        (self.dev / 'world/link.gd').symlink_to('../main.gd')
        (self.dev / 'world/secret.gd').write_text('const TOKEN = "do-not-export"\n')
        (self.dev / 'world/trace.gd').write_bytes(b'\x00\x01binary')
        (self.dev / 'world/path.gd').write_text('/home/person/donotpublish/private\n')
        self.git(self.dev, 'add', 'world')
        self.record(self.dev, 'private fixtures')
        for path in (self.dev / 'world').iterdir():
            result = self.doctor('review', 'main.gd', 'world/' + path.name, ok=False)
            self.assertEqual(result, b'')
        self.assertFalse(list((self.private / 'evidence/exports').glob('engine-export-*')))
