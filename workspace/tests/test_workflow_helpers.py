import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

WORKSPACE = Path(__file__).resolve().parents[1]


class WorkflowHelpersTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def cli(self, name, *args, env=None):
        return subprocess.run([sys.executable, '-B', str(WORKSPACE / name), *map(str, args)],
                              cwd=self.root, env=env, capture_output=True, text=True)

    def test_worklist_accepts_only_bound_evidence_inside_workspace(self):
        evidence = self.root / 'proof'
        evidence.write_bytes(b'authored fixture')
        exit_text = 'Fixture passes'
        digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
        binding = {'file': 'proof', 'sha256': digest}
        state = {'replan': {'preserved_packet_ids': ['P1'], 'new_packet_ids': [],
                            'execution_order': ['P1']},
                 'tasks': [{'id': 'P1', 'title': 'Fixture', 'exit': exit_text, 'depends': [],
                            'acceptance': {'reviewed_by': 'Main', 'scope': 'synthetic',
                                           'exit_sha256': hashlib.sha256(exit_text.encode()).hexdigest(),
                                           'evidence': [binding]}}],
                 'next_execution_packet': None, 'current_action': None}
        worklist = self.root / 'worklist.json'
        def check():
            worklist.write_text(json.dumps(state))
            return self.cli('phase_workflow.py', '--workspace', self.root, '--state', worklist)
        result = check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['accepted_packets'], [{'id': 'P1', 'scope': 'synthetic'}])
        evidence.write_bytes(b'changed')
        self.assertIn('missing or changed', check().stderr)
        binding['file'] = '../proof'
        self.assertIn('stay inside the workspace', check().stderr)

    def test_refresh_qualifies_bound_proofs_and_cache_read_needs_no_observations(self):
        evidence = self.root / 'proof'
        evidence.write_bytes(b'proof')
        observations = self.root / 'observations.json'
        observations.write_text(json.dumps({'mounted_routes': [], 'Main': {},
            'host_tools': {'ghidra': {'headless_launcher': '/nonexistent', 'version': 'fixture'}},
            'proofs': [{'capability': 'ida', 'scope': 'bound', 'input_hashes':
                        {'proof': hashlib.sha256(evidence.read_bytes()).hexdigest()}},
                       {'capability': 'graft', 'scope': 'unbound'}]}))
        cache = self.root / 'cache.json'
        env = dict(os.environ, PATH='')
        result = self.cli('workflow_capabilities.py', '--refresh', '--out', cache,
                          '--session-observations', observations, env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(cache.read_text())
        self.assertEqual([p['scope'] for p in report['current_proofs']], ['bound'])
        self.assertEqual([p['scope'] for p in report['stale_proofs']], ['unbound'])
        self.assertFalse(report['semantic_or_release_admission'])
        observations.unlink()
        cached = self.cli('workflow_capabilities.py', '--out', cache, env=env)
        self.assertEqual(cached.returncode, 0, cached.stderr)
        self.assertEqual(json.loads(cached.stdout), report)

    def test_launcher_resolves_workspace_and_passes_arguments(self):
        workspace = self.root / 'work space'
        workspace.mkdir()
        profile = workspace / 'my profile.json'
        profile.write_text('{}')
        fake = self.root / 'omp'
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
        fake.chmod(0o700)
        # Exercise profile forwarding in isolation. Real Git/remote admission is
        # covered by test_engine_guard, never against the developer's checkout.
        launcher = self.root / 'openheilig-main.sh'
        launcher.write_bytes((WORKSPACE / launcher.name).read_bytes())
        (self.root / 'engine_guard.py').write_text('import sys; assert sys.argv[1:] == ["startup"]')
        command = ['/bin/sh', str(launcher), str(workspace), profile.name, 'two words']
        result = subprocess.run(command, cwd=self.root, env=dict(os.environ, PATH=str(self.root)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(workspace), '--no-title', '--config', str(profile), 'two words'])
        profile.unlink()
        refused = subprocess.run(command, cwd=self.root, env=dict(os.environ, PATH=str(self.root)),
                                 capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(refused.stdout, '')
