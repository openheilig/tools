import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cold_reference as cold
import storage_inventory as inventory
import restore_cold_unit as units


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=cold.ROOT/'evidence/workflow-reference-20261016')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root/'references/video.mkv'
        self.source.parent.mkdir()
        self.source.write_bytes(b'authored media')
        (self.root/'evidence/workflow-reference-20261016').mkdir(parents=True)
        override = patch.multiple(cold, ROOT=self.root, STORE=self.root/'archive')
        override.start()
        self.addCleanup(override.stop)

    def test_gvfs_route_fails_closed(self):
        import nas_projects_session as session
        with patch.object(Path, 'is_symlink', return_value=True), \
                patch.object(Path, 'lstat', return_value=os.stat('/')), \
                patch.object(Path, 'readlink', return_value=Path('/other')):
            with self.assertRaisesRegex(ValueError, 'unexpected NAS alias'):
                units.storage_path(units.STORE/'test')
            with patch.object(Path, 'readlink', return_value=Path(session.PROJECT_PATH)), \
                    patch('builtins.open', unittest.mock.mock_open(read_data='')):
                with self.assertRaisesRegex(ValueError, 'GVfs not mounted'):
                    units.storage_path(units.STORE/'test')
            mount = f'/run/user/{os.getuid()}/gvfs'
            line = f'1 2 0:1 / {mount} rw - fuse.gvfsd-fuse gvfsd-fuse rw\n'
            with patch.object(Path, 'readlink', return_value=Path(session.PROJECT_PATH)), \
                    patch('builtins.open', unittest.mock.mock_open(read_data=line)), \
                    patch.object(session, 'project_ready', return_value=False):
                with self.assertRaisesRegex(ValueError,'SMB share unavailable'):
                    units.storage_path(units.STORE/'test')
        with self.assertRaises(ValueError):
            units.storage_path(units.STORE/'..'/'outside')
        with self.assertRaises(ValueError):
            units.storage_path(units.NAS/'unrelated')
        linked = self.root/'linked'
        linked.symlink_to(self.source)
        with self.assertRaises(ValueError): units.require_storage(linked)

    def test_legacy_capture_receipt_uses_local_evidence_offline(self):
        capture = self.root/'evidence/renderdoc-baseline-Zsaaf1/frame.rdc'
        capture.parent.mkdir()
        capture.write_bytes(b'local capture')
        row = cold.plan(capture)
        row['source'] = str(self.root/'tmp/renderdoc-baseline-Zsaaf1/frame.rdc')
        with patch.object(cold, 'require_storage', side_effect=AssertionError('unexpected NAS probe')):
            self.assertEqual(cold.readback(row, publish=True), 'original verified offline')

    def test_readback_offline_and_no_overwrite(self):
        row = cold.plan(self.source)
        archive = Path(row['NAS_path'])
        with self.assertRaises(ValueError): cold.readback(row)
        archive.parent.mkdir(parents=True)
        shutil.copyfile(self.source,archive)
        self.assertIn('verified',cold.readback(row))
        self.source.unlink()
        archive.write_bytes(b'x'*row['bytes'])
        with self.assertRaisesRegex(ValueError,'SHA-256'): cold.readback(row,True)
        self.assertFalse(self.source.exists())
        archive.write_bytes(b'authored media')
        with self.assertRaises(ValueError): cold.readback(dict(row,source=str(self.root/'other.mkv')),True)
        cold.readback(row,True)
        self.assertEqual(self.source.read_bytes(),b'authored media')
        self.assertEqual(self.source.stat().st_mtime_ns,row['mtime_ns'])
        archive.unlink()
        self.assertIn('offline',cold.readback(row,True))
        self.source.write_bytes(b'cannot replace')
        with self.assertRaises(ValueError): cold.readback(row,True)
        self.assertEqual(self.source.read_bytes(),b'cannot replace')

    def test_census_growth_links_mount_and_duplicates(self):
        first = self.root/'sample.apk'
        with first.open('wb') as f: f.truncate(8<<20)
        second = self.root/'.hidden.apk'
        shutil.copyfile(first,second)
        os.link(first,self.root/'hard.apk')
        (self.root/'alias').symlink_to(self.root)
        baseline = inventory.scan(self.root,compare=True)
        counts = baseline['groups']['dir:.']
        self.assertEqual(counts['logical']-counts['inode_bytes'],8<<20)
        self.assertEqual(counts['symlinks'],1)
        self.assertEqual(len(baseline['duplicates']),1)
        with patch.object(inventory,'mounts',return_value={str(self.source.parent)}):
            self.assertIn(['references','mount skipped'],inventory.scan(self.root)['errors'])
        report = self.root/'previous.json'
        report.write_text(json.dumps(baseline))
        second.write_bytes(b'changed')
        result = subprocess.check_output([sys.executable,'-B',inventory.__file__,self.root,'--previous',report])
        self.assertEqual(json.loads(result)['logical_delta']['family:packages'],7-(8<<20))

    def test_frame_budget_and_manifest(self):
        extractor = Path(__file__).resolve().parents[2]/'drive/extract_video_frames.py'
        video = self.root/'authored.mkv'
        subprocess.run(['/usr/bin/ffmpeg','-loglevel','error','-f','lavfi','-i',
                        'color=red:s=64x64:r=2:d=2','-c:v','ffv1',video],check=True)
        output = self.root/'frames'
        cmd = [sys.executable,'-B',extractor,video,output]
        refused = subprocess.run(cmd+['--max-frames','1'],capture_output=True)
        self.assertNotEqual(refused.returncode,0)
        self.assertFalse(output.exists())
        subprocess.run(cmd,check=True,capture_output=True)
        self.assertEqual(len((output/'authored.tsv').read_text().splitlines()),3)
        frames = {p:p.stat().st_mtime_ns for p in output.glob('*.png')}
        self.assertEqual(len(frames),2)
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
        self.assertTrue(all(p.stat().st_mtime_ns==stamp for p,stamp in frames.items()))

    def test_legacy_capture_guard_without_launch(self):
        drive = self.root/'work/m001-oracle/tools/drive'
        drive.mkdir(parents=True)
        script = Path(__file__).resolve().parents[2]/'drive/capture_output.sh'
        profile = self.root/'fixture'
        profile.mkdir()
        (profile/'save').write_text('fixture')
        (profile/'debug.log').write_text('prior')
        command = ['sh','-c','. "$1"; new_capture "$2" "$3"; private_home; printf updated >"$HOME/.lgp/sacred/save"',
                   drive/'shot.sh',script]
        env = dict(os.environ,SACRED_PROFILE_SOURCE=str(profile))
        def capture(label,times):
            return subprocess.run(command+[label,times],env=env,capture_output=True).returncode
        self.assertNotEqual(capture('../escape','1'),0)
        self.assertNotEqual(capture('a',','.join(map(str,range(65)))),0)
        self.assertEqual(capture('a','1,2'),0)
        self.assertNotEqual(capture('a','1,2'),0)
        self.assertEqual((profile/'save').read_text(),'fixture')
        self.assertEqual((profile/'debug.log').read_text(),'prior')
        self.assertEqual((self.root/'evidence/runs/captures/a/home/.lgp/sacred/save').read_text(),'updated')
