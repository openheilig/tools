import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qualification_cold as cold


class QualificationColdTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=cold.ROOT / 'tmp')
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.path = self.work / 'RE3/run-01/gameplay-trace.jsonl'
        self.path.parent.mkdir(parents=True)
        self.body = b'{"fixture":1}\n' * 700
        self.frame = subprocess.check_output(['zstd', '-qc'], input=self.body)
        self.archive = self.work / 'qualification.zst'
        self.archive.write_bytes(b'prefix' + self.frame + b'tail')
        self.row = dict(bytes=len(self.body), mtime_ns=1700000000123456789, mode=0o600,
                        offset=6, packed=len(self.frame), sha256=hashlib.sha256(self.body).hexdigest(),
                        compressed_sha256=hashlib.sha256(self.frame).hexdigest())
        self.data = dict(schema=1, archive=str(self.archive), size=self.archive.stat().st_size,
                         sha256=hashlib.sha256(self.archive.read_bytes()).hexdigest(),
                         files={'RE3/run-01/gameplay-trace.jsonl': self.row})

    def restore(self):
        cold.restore(self.work, self.data, 'RE3/run-01/gameplay-trace.jsonl')

    def test_resume_exact_frame_and_reuse_offline(self):
        partial = self.path.parent / ('.' + self.row['compressed_sha256'] + '.part')
        partial.write_bytes(self.frame[:8])
        self.restore()
        self.assertEqual(self.path.read_bytes(), self.body)
        self.assertEqual(self.path.stat().st_mtime_ns, self.row['mtime_ns'])
        self.assertFalse(partial.exists())
        self.archive.unlink()
        self.restore()
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_corrupted_segment_and_wrong_original_digest_are_refused(self):
        self.archive.write_bytes(b'prefix' + bytes(len(self.frame)) + b'tail')
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.path.exists())
        self.archive.write_bytes(b'prefix' + self.frame + b'tail')
        self.row['sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.path.exists())

    def test_changed_original_never_overwritten(self):
        self.path.write_bytes(b'new')
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual(self.path.read_bytes(), b'new')

    def test_unsafe_inputs_are_not_recovered(self):
        for invalid in ('../gameplay-trace.jsonl', 'RE3/run-01/save.pak', 'RE3/../gameplay-trace.jsonl'):
            with self.assertRaises(ValueError):
                cold.restore(self.work, self.data, invalid)
        self.path.symlink_to(self.work / 'unknown')
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse((self.work / 'unknown').exists())

    def test_offline_replica_uses_the_same_frame_bindings(self):
        from unittest.mock import patch
        self.archive.rename(self.work / 'index.zst')
        with patch.object(cold, 'REVERSE', self.work), patch.object(cold, 'INDEX', self.work / 'index.json'):
            self.restore()
            self.assertEqual(self.path.read_bytes(), self.body)

    def test_record_cannot_exceed_archive(self):
        self.row['packed'] = self.data['size']
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.path.exists())
