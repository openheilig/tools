import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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
        with patch.object(cold, 'REVERSE', self.work), patch.object(cold, 'REPLICA', self.work / 'index.zst'):
            self.restore()
            self.assertEqual(self.path.read_bytes(), self.body)

    def test_last_reader_evicts_even_after_consumer_exception(self):
        key = 'RE3/run-01/gameplay-trace.jsonl'
        with self.assertRaisesRegex(RuntimeError, 'consumer'):
            with cold.borrow(self.work, self.data, key):
                with cold.borrow(self.work, self.data, key):
                    self.assertEqual(self.path.read_bytes(), self.body)
                self.assertTrue(self.path.exists())
                raise RuntimeError('consumer')
        self.assertFalse(self.path.exists())

    def test_pin_changed_file_and_open_descriptor_are_retained(self):
        key = 'RE3/run-01/gameplay-trace.jsonl'
        with cold.borrow(self.work, self.data, key):
            reader = self.path.open('rb')
        self.assertTrue(self.path.exists())
        reader.close()
        pin = self.path.parent / '.keep'
        pin.touch()
        self.assertFalse(cold.evict(self.work, self.data, key))
        pin.unlink()
        self.assertTrue(cold.evict(self.work, self.data, key))
        with cold.borrow(self.work, self.data, key):
            self.path.write_bytes(b'changed')
        self.assertEqual(self.path.read_bytes(), b'changed')
        self.assertFalse(cold.evict(self.work, self.data, key))

    def test_preexisting_copy_not_adopted(self):
        self.restore()
        key = 'RE3/run-01/gameplay-trace.jsonl'
        with cold.borrow(self.work, self.data, key):
            self.assertEqual(self.path.read_bytes(), self.body)
        self.assertTrue(self.path.exists())
        self.assertFalse(cold.evict(self.work, self.data, key))

    def test_tampered_archive_does_not_evict_only_good_copy(self):
        with cold.borrow(self.work, self.data, 'RE3/run-01/gameplay-trace.jsonl'):
            self.archive.write_bytes(bytes(self.data['size']))
        self.assertEqual(self.path.read_bytes(), self.body)

    def test_trace_or_run_selection_is_exact(self):
        key = 'RE3/run-01/gameplay-trace.jsonl'
        self.assertEqual(cold.select(self.data, ['RE3/run-01', key]), [key])
        with self.assertRaises(ValueError):
            cold.select(self.data, ['RE3/run-0'])

    def test_replaced_index_cannot_authorize_restoration(self):
        from unittest.mock import patch
        index = self.work / 'changed.json'
        index.write_text(json.dumps(self.data))
        with patch.object(cold, 'INDEX', index), self.assertRaisesRegex(ValueError, 'unreviewed'):
            cold.load()

    def test_duplicate_trace_uses_canonical_frame_with_own_metadata(self):
        alias = 'integrated-preloads-111/source/current-target-path/012345abcdef-gameplay-trace.jsonl'
        path = self.work / alias
        path.parent.mkdir(parents=True)
        self.data['files'][alias] = dict(self.row, mode=0o640)
        with cold.borrow(self.work, self.data, alias):
            self.assertEqual(path.read_bytes(), self.body)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
        self.assertFalse(path.exists())

    def test_record_cannot_exceed_archive(self):
        self.row['packed'] = self.data['size']
        with self.assertRaises(ValueError):
            self.restore()
        self.assertFalse(self.path.exists())
