"""Owned debugger cleanup: the witness must survive its own teardown.

Authored fixtures only - real child processes, no retail code, no game launch.
Guards the actual112 regression: the process group was stopped, so the debugger
never finalized writer-watch.json and the bounded tail was lost.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "native_writer_watch.py"
spec = importlib.util.spec_from_file_location("native_writer_watch", MODULE)
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)

ROOT = watch.ROOT          # the module owns the boundary; do not recompute it
SCRATCH = ROOT / "tmp/test-writer-watch-cleanup"
INFERIOR = "/bin/sleep"
INFERIOR_SHA = hashlib.sha256(Path(INFERIOR).read_bytes()).hexdigest()

# A debugger stand-in: own an inferior, publish its identity, finalize on exit.
DEBUGGER = """
import json, os, subprocess, sys, time
from pathlib import Path
out, child_sleep, mode = sys.argv[1], sys.argv[2], sys.argv[3]
child = subprocess.Popen(['/bin/sleep', child_sleep])
out = Path(out)
out.mkdir(parents=True, exist_ok=True)
tail = Path(f'/proc/{child.pid}/stat').read_text().rsplit(') ', 1)[1].split()
(out / 'writer-inferior.json').write_text(json.dumps({
    'debugger_pid': os.getpid(), 'parent_pid': os.getpid(),
    'executable': {'file': 'x', 'sha256': sys.argv[4]},
    'pid': child.pid, 'start_ticks': int(tail[19])}))
if mode == 'natural':
    child.wait()                     # returns once cleanup signals the inferior
else:
    time.sleep(30)                   # never notices: forces the parent stop
(out / 'finalized.json').write_text('{"tail": 64}')
"""


class CleanupTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(SCRATCH, ignore_errors=True)
        SCRATCH.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, SCRATCH, True)

    def _debugger(self, case, mode, executable=None):
        out = SCRATCH / case
        out.mkdir()
        process = subprocess.Popen(
            [sys.executable, "-c", DEBUGGER, str(out), "30", mode, INFERIOR_SHA])
        self.addCleanup(lambda: process.poll() is None and process.kill())
        identity = out / "writer-inferior.json"
        for _ in range(200):
            if identity.is_file():
                break
            process.poll()
            import time
            time.sleep(0.02)
        self.assertTrue(identity.is_file(), "debugger did not publish its inferior")
        config = {"output": str((ROOT / "tmp/test-writer-watch-cleanup" / case).relative_to(ROOT)),
                  "executable": executable or {"file": "x", "sha256": INFERIOR_SHA}}
        return process, out, config

    def test_natural_exit_lets_the_debugger_finalize(self):
        process, out, config = self._debugger("natural", "natural")
        calls = []
        code = watch.cleanup(process, config, stop_parent=lambda p: calls.append(p) or -9)
        self.assertEqual(code, 0)
        self.assertEqual(calls, [])
        self.assertTrue((out / "finalized.json").is_file())
        inferior = json.loads((out / "writer-inferior.json").read_text())["pid"]
        self.assertFalse(Path(f"/proc/{inferior}").exists())

    def test_forced_stop_reports_its_own_code(self):
        process, out, config = self._debugger("forced", "forced")
        calls = []
        code = watch.cleanup(process, config, stop_parent=lambda p: calls.append(p) or process.kill() or -9)
        self.assertEqual(len(calls), 1)
        self.assertEqual(code, -9)
        self.assertFalse((out / "finalized.json").is_file())

    def test_missing_identity_uses_the_parent_stop(self):
        process = subprocess.Popen(["/bin/sleep", "5"])
        self.addCleanup(lambda: process.poll() is None and process.kill())
        config = {"output": str((ROOT / "tmp/test-writer-watch-cleanup/no-identity").relative_to(ROOT)),
                  "executable": {"file": "x", "sha256": INFERIOR_SHA}}
        calls = []
        code = watch.cleanup(process, config, stop_parent=lambda p: calls.append(p) or process.kill() or -15)
        self.assertEqual(len(calls), 1)
        self.assertEqual(code, -15)

    def test_foreign_inferior_is_refused_and_still_cleaned_up(self):
        process, out, config = self._debugger(
            "foreign", "natural", executable={"file": "x", "sha256": "0" * 64})
        calls = []
        with self.assertRaises(ValueError):
            watch.cleanup(process, config, stop_parent=lambda p: calls.append(p) or process.kill() or -9)
        self.assertEqual(len(calls), 1, "a refused identity must still stop the owned debugger")

    def test_no_process_is_a_no_op(self):
        self.assertIsNone(watch.cleanup(None, {}, stop_parent=lambda p: -1))


if __name__ == "__main__":
    unittest.main()
