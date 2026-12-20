import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import shutil
import unittest
import tarfile

CLI = Path(__file__).resolve().parents[1] / 'restore_cold_unit.py'
SCRATCH = CLI.resolve().parents[4] / 'evidence/workflow-reference-20261016'
UNIT = 'sample-0001-frame-0000000001'


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='restore-test-', dir=SCRATCH)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.original = self.root / 'original' / UNIT
        self.original.mkdir(parents=True)
        self.payload = b'cold evidence\x00\xff\n'
        (self.original / 'payload.bin').write_bytes(self.payload)
        os.chmod(self.original / 'payload.bin', 0o640)
        os.utime(self.original / 'payload.bin', ns=(1700000000123456789, 1700000000123456789))
        self.manifest = {'schema': 1, 'unit': UNIT, 'original_path': str(self.original),
                         'directory_mode': 0o750, 'directory_mtime_ns': 1700000000987654321,
                         'files': {'payload.bin': {'bytes': len(self.payload),
                             'sha256': hashlib.sha256(self.payload).hexdigest(),
                             'mode': 0o640, 'mtime_ns': 1700000000123456789}}}
        self.archive = self.root / 'unit.tar.zst'
        self.manifest_path = self.root / 'manifest.json'
        self.cache = self.root / 'cache'
        self.pack(UNIT + '/payload.bin')

    def pack(self, name, payload=None):
        raw = self.root / 'unit.tar'
        with tarfile.open(raw, 'w', format=tarfile.PAX_FORMAT) as archive:
            entry = tarfile.TarInfo(name)
            data = self.payload if payload is None else payload
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
        with self.archive.open('wb') as output:
            subprocess.run(['/usr/bin/zstd', '-q', '-c', str(raw)], stdout=output, check=True)
        with self.archive.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        self.manifest.update(archive=str(self.archive), archive_bytes=self.archive.stat().st_size,
                             archive_sha256=digest)
        self.manifest_path.write_text(json.dumps(self.manifest))

    def run_restore(self):
        return subprocess.run(['/usr/bin/python3', '-B', str(CLI), str(self.manifest_path),
                               '--cache-root', str(self.cache)], capture_output=True, text=True)

    def test_cache_outside_evidence_root_is_refused(self):
        bound = self.root / 'bounded'
        bound.mkdir()
        result = subprocess.run(['/usr/bin/python3', '-B', str(CLI), str(self.manifest_path),
                                 '--evidence-root', str(bound), '--cache-root', str(self.cache)],
                                capture_output=True, text=True)
        self.assertIn('cache must stay inside', result.stderr)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.cache.exists())

    def run_original_restore(self):
        return subprocess.run(['/usr/bin/python3', '-B', str(CLI), str(self.manifest_path),
                               '--cache-root', str(self.cache), '--original-path'],
                              capture_output=True, text=True)

    def test_missing_original_is_restored_at_its_exact_path(self):
        shutil.rmtree(self.original)
        result = self.run_original_restore()
        self.assertEqual(result.returncode, 0, result.stderr)
        restored = self.original / 'payload.bin'
        self.assertEqual(restored.read_bytes(), b'cold evidence\x00\xff\n')
        self.assertEqual(restored.stat().st_mtime_ns, 1700000000123456789)
        self.assertEqual(stat.S_IMODE(restored.stat().st_mode), 0o640)

    def test_existing_original_is_verified_offline_without_replacement(self):
        inode = self.original.stat().st_ino
        self.archive.unlink()
        result = self.run_original_restore()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.original.stat().st_ino, inode)
        self.assertFalse(self.cache.exists())
        self.assertEqual((self.original / 'payload.bin').read_bytes(), self.payload)

    def test_changed_original_is_refused_not_repaired(self):
        original = self.original / 'payload.bin'
        original.write_bytes(b'user change')
        self.assertNotEqual(self.run_original_restore().returncode, 0)
        self.assertEqual(original.read_bytes(), b'user change')
        self.assertFalse(self.cache.exists())

    def test_original_symlink_is_refused_without_following_it(self):
        elsewhere = self.root / 'elsewhere'
        self.original.rename(elsewhere)
        self.original.symlink_to(elsewhere, target_is_directory=True)
        self.assertNotEqual(self.run_original_restore().returncode, 0)
        self.assertTrue(self.original.is_symlink())
        self.assertEqual((elsewhere / 'payload.bin').read_bytes(), self.payload)

    def test_restore_metadata_and_use_verified_cache_while_archive_is_offline(self):
        result = self.run_restore()
        self.assertEqual(result.returncode, 0, result.stderr)
        restored = self.cache / UNIT / 'payload.bin'
        self.assertEqual(restored.read_bytes(), b'cold evidence\x00\xff\n')
        self.assertEqual(restored.stat().st_mtime_ns, 1700000000123456789)
        self.assertEqual(stat.S_IMODE(restored.stat().st_mode), 0o640)
        self.assertEqual((self.cache / UNIT).stat().st_mtime_ns, 1700000000987654321)
        self.archive.unlink()
        self.assertEqual(self.run_restore().returncode, 0)
        self.assertEqual((self.original / 'payload.bin').read_bytes(), self.payload)

    def test_changed_archive_is_refused_without_publishing_cache(self):
        self.archive.write_bytes(b'corrupt')
        self.assertNotEqual(self.run_restore().returncode, 0)
        self.assertFalse((self.cache / UNIT).exists())

    def test_traversal_member_is_refused_without_writing_outside_cache(self):
        self.pack('../escaped.bin')
        self.assertNotEqual(self.run_restore().returncode, 0)
        self.assertFalse((self.root / 'escaped.bin').exists())
        self.assertFalse((self.cache / UNIT).exists())

    def test_wrong_member_bytes_are_refused_even_with_valid_archive_digest(self):
        self.pack(UNIT + '/payload.bin', b'x' * len(self.payload))
        self.assertNotEqual(self.run_restore().returncode, 0)
        self.assertFalse((self.cache / UNIT).exists())

    def test_changed_existing_cache_is_refused_not_silently_overwritten(self):
        self.assertEqual(self.run_restore().returncode, 0)
        restored = self.cache / UNIT / 'payload.bin'
        restored.write_bytes(b'changed')
        self.assertNotEqual(self.run_restore().returncode, 0)
        self.assertEqual(restored.read_bytes(), b'changed')
        self.assertEqual((self.original / 'payload.bin').read_bytes(), self.payload)


if __name__ == '__main__':
    unittest.main()
