import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cold_assets as cold


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=cold.ROOT/'tmp')
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.key = 'RE3/example'
        self.run = root/self.key
        self.run.mkdir(parents=True)
        self.shot = self.run/'sacred-10.ppm'
        self.folder = self.run/'bridge-scenes'
        self.folder.mkdir()
        (self.folder/'capture.jsonl').write_text('record')
        self.shot.write_text('fixture')
        archive = root/'graphics/a.tar.zst'
        archive.parent.mkdir()
        names = [self.shot.name, self.folder.name]
        subprocess.run(['tar', '--zstd', '-cf', archive, *names], cwd=self.run, check=True)
        self.row = dict(file=archive.name, names=names, bytes=13, count=2,
                        sha256=hashlib.sha256(archive.read_bytes()).hexdigest())
        self.shot.unlink()
        (self.folder/'capture.jsonl').unlink()
        self.folder.rmdir()
        patches = patch.multiple(cold, REVERSE=root, STORE=root, graphics_index=lambda: {self.key:self.row})
        patches.start()
        self.addCleanup(patches.stop)

    def test_manual_restore_and_replacement_refusal(self):
        with cold.graphics(self.key, temporary=False):
            self.assertEqual(self.shot.read_text(), 'fixture')
        self.assertTrue(self.folder.exists())
        self.shot.write_text('replacement')
        with self.assertRaises(subprocess.CalledProcessError):
            with cold.graphics(self.key):
                self.fail('unexpected replacement accepted')
        self.assertEqual(self.shot.read_text(), 'replacement')

    def test_scoped_cleanup_and_preexisting_copy(self):
        self.shot.write_text('fixture')
        archive = cold.STORE/'graphics/a.tar.zst'
        with tempfile.TemporaryDirectory(dir=cold.ROOT/'tmp') as tmp:
            subprocess.run(['tar','--zstd','-xf',archive],cwd=tmp,check=True)
            self.shot.unlink()
            (Path(tmp)/self.shot.name).rename(self.shot)
        with cold.graphics(self.key):
            self.assertEqual((self.folder/'capture.jsonl').read_text(), 'record')
            with self.assertRaises(BlockingIOError):
                with cold.graphics(self.key):
                    self.fail('second owner should not adopt the first expansion')
        self.assertTrue(self.shot.is_file())
        self.assertFalse(self.folder.exists())

    def test_new_reader_output_survives(self):
        extra = self.folder/'new'
        with self.assertRaisesRegex(ValueError, 'keeping expansion'):
            with cold.graphics(self.key):
                extra.write_text('new evidence')
        self.assertEqual(extra.read_text(), 'new evidence')

    def test_invalid_archive_or_key_never_installs(self):
        self.row['sha256'] = '0'*64
        for key in ('../outside', self.key):
            with self.assertRaises(ValueError):
                with cold.graphics(key):
                    self.fail('unverified archive accepted')
        self.assertFalse(self.shot.exists())
