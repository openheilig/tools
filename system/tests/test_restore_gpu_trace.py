import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / 'restore_gpu_trace.py'
SCRATCH = CLI.resolve().parents[4] / 'evidence/workflow-reference-20261016'


class RestoreTraceTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='gpu-restore-test-', dir=SCRATCH)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.payload = b'authored trace storage fixture\x00\xff'
        self.nas = self.root / 'NAS-walk.trace'
        self.nas.write_bytes(self.payload)
        self.target = self.root / 'walk.trace'
        self.record = {'source': str(self.target), 'NAS_path': str(self.nas),
                       'bytes': len(self.payload), 'sha256': hashlib.sha256(self.payload).hexdigest(),
                       'mode': 0o640, 'mtime_ns': 1700000000123456789}
        self.manifest = self.root / 'manifest.json'
        self.manifest.write_text(json.dumps({'files': {'walk.trace': self.record}}))

    def restore(self):
        return subprocess.run(['/usr/bin/python3', '-B', str(CLI), str(self.manifest), 'walk.trace'],
                              capture_output=True, text=True)

    def test_missing_trace_restores_exact_bytes_and_nanosecond_metadata(self):
        result = self.restore()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.target.read_bytes(), b'authored trace storage fixture\x00\xff')
        self.assertEqual(self.target.stat().st_mtime_ns, 1700000000123456789)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o640)

    def test_valid_existing_trace_remains_same_inode_when_NAS_is_unavailable(self):
        self.assertEqual(self.restore().returncode, 0)
        inode = self.target.stat().st_ino
        self.nas.unlink()
        self.assertEqual(self.restore().returncode, 0)
        self.assertEqual(self.target.stat().st_ino, inode)

    def test_changed_trace_is_refused_without_overwriting_user_bytes(self):
        self.target.write_bytes(b'user changes')
        self.assertNotEqual(self.restore().returncode, 0)
        self.assertEqual(self.target.read_bytes(), b'user changes')

    def test_wrong_NAS_bytes_are_refused_without_publishing_a_trace(self):
        self.nas.write_bytes(b'x' * len(self.payload))
        self.assertNotEqual(self.restore().returncode, 0)
        self.assertFalse(self.target.exists())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['NAS-walk.trace', 'manifest.json'])

    def test_manifest_cannot_restore_under_a_different_trace_name(self):
        other = self.root / 'startscene.trace'
        self.record['source'] = str(other)
        self.manifest.write_text(json.dumps({'files': {'walk.trace': self.record}}))
        self.assertNotEqual(self.restore().returncode, 0)
        self.assertFalse(other.exists())

    def test_existing_trace_symlink_is_refused_without_following_it(self):
        self.target.symlink_to(self.nas)
        self.assertNotEqual(self.restore().returncode, 0)
        self.assertTrue(self.target.is_symlink())
        self.assertEqual(self.nas.read_bytes(), self.payload)


    def test_trace_outside_evidence_root_is_refused(self):
        bound = self.root / 'bounded'
        bound.mkdir()
        result = subprocess.run(['/usr/bin/python3', '-B', str(CLI), str(self.manifest), 'walk.trace',
                                 '--evidence-root', str(bound)], capture_output=True, text=True)
        self.assertIn('trace destination outside', result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.target.exists())


if __name__ == '__main__':
    unittest.main()
