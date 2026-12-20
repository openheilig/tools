"""Exercise the shell gates with local frames, never a retail process."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image

TOOLS = Path(__file__).resolve().parents[2]
PRIVATE = TOOLS.parents[2]


class HarnessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=PRIVATE / 'tmp')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tools = self.root / 'work/m001-oracle/tools'
        self.parity = self.tools / 'parity'
        self.parity.mkdir(parents=True)
        (self.tools.parent / 'engine').mkdir()
        (self.root / 'install').mkdir()
        (self.root / 'doctor').symlink_to(PRIVATE / 'doctor')
        (self.root / 'alias').symlink_to(self.tools)
        shutil.copy(TOOLS / 'harness.sh', self.tools)
        for file in ('start_scene_gate.sh', 'start-scene-baseline.tsv', 'bucket_deltas.sh', 'png_delta.py'):
            shutil.copy(TOOLS / 'parity' / file, self.parity)
        self.baseline = self.parity / 'start-scene-baseline.tsv'
        self.original = self.baseline.read_bytes()
        self.a = self.root / 'port-4000.png'
        self.b = self.root / 'retail-4000.png'
        Image.new('RGB', (1024, 768)).save(self.a)

    def run_gate(self, name='start_scene_gate.sh', *, alias=False, port=None):
        env = dict(os.environ)
        env.pop('SACRED_PORT', None)
        if port:
            env['SACRED_PORT'] = str(port)
        path = self.root / 'alias/parity' if alias else self.parity
        return subprocess.run(['sh', path / name, self.root], env=env, capture_output=True, timeout=15)

    def test_bad_pair_cannot_lower_baseline(self):
        for size in (None, (1024, 600)):
            if size:
                Image.new('RGB', size).save(self.b)
            else:
                self.b.write_bytes(b'bad image')
            for name in ('start_scene_gate.sh', 'bucket_deltas.sh'):
                self.assertNotEqual(self.run_gate(name).returncode, 0)
            self.assertEqual(self.baseline.read_bytes(), self.original)

    def test_world_regression_cannot_ratchet_other_bands(self):
        frame = Image.new('RGB', (1024, 768))
        frame.paste('white', (0, 0, 1024, 600))
        frame.save(self.b)
        result = self.run_gate()
        self.assertIn(b'VERDICT: FAIL', result.stdout, result.stderr)
        self.assertEqual(self.baseline.read_bytes(), self.original)

    def test_direct_and_alias_agree_and_override_refuses(self):
        shutil.copy(self.a, self.b)
        self.assertNotEqual(self.run_gate(port=PRIVATE.parent / 'engine').returncode, 0)
        self.assertEqual(self.baseline.read_bytes(), self.original)
        for alias in (True, False):
            result = self.run_gate(alias=alias)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(b'VERDICT: PASS', result.stdout)
            self.assertIn(b'world\t0.00\t0.00', self.baseline.read_bytes())
