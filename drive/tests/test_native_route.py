import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "native_route.py"
spec = importlib.util.spec_from_file_location("native_route", MODULE)
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdpyinfo"), "requires Xvfb and xdpyinfo")
class OwnedDisplayTests(unittest.TestCase):
    def test_real_owned_display_rejects_clients_without_its_cookie(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            install = root / "fixture-install"
            install.mkdir()
            executable = install / "sacred"
            executable.write_text("identity fixture only; never executed\n")
            launcher = install / "play.sh"
            launcher.write_text(f"#!{sys.executable}\n" + """\
import json, os, stat, subprocess
from pathlib import Path
home = Path(os.environ['HOME'])
auth = Path(os.environ['XAUTHORITY']) if 'XAUTHORITY' in os.environ else None
trusted = subprocess.run(['xdpyinfo'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
untrusted = subprocess.run(['xdpyinfo'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    env={**os.environ, 'XAUTHORITY': str(home / 'foreign-authority')})
report = {'trusted': trusted.returncode, 'untrusted': untrusted.returncode,
          'mode': stat.S_IMODE(auth.stat().st_mode) if auth and auth.is_file() else None,
          'auth_filename': str(auth) if auth else None}
(home / 'display-fixture.json').write_text(json.dumps(report))
""")
            launcher.chmod(0o700)
            preloads = root / "fixture-shims"
            preloads.mkdir()
            for name in ("autopilot.so", "native_route.so"):
                (preloads / name).touch()
            input_file = root / "input"
            input_file.write_text("0 move 0 0")
            out = root / "output"
            argv = [str(MODULE), "--install", str(install), "--preload-dir", str(preloads),
                    "--output", str(out), "--input-file", str(input_file), "--shots", "1", "--duration", "3"]
            with patch.object(route, "LIVE_SHA256", route.sha256(executable)), \
                    patch.object(sys, "argv", argv), patch.dict(os.environ, {"XAUTHORITY": str(root / "foreign")}):
                with self.assertRaisesRegex(ValueError, "incomplete private native observation"):
                    route.main()
            fixture = json.loads((out / "home" / "display-fixture.json").read_text())
            self.assertEqual(fixture["trusted"], 0, "the route child must connect to its display")
            self.assertNotEqual(fixture["untrusted"], 0, "foreign X clients must not reach the route display")
            self.assertEqual(fixture["mode"], 0o600)
            self.assertFalse(Path(fixture["auth_filename"]).exists(), "remove the cookie after the session")


class PresentedFrameClockTests(unittest.TestCase):
    def test_samples_must_match_checkpoint_receipts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frame-clock.tsv"
            path.write_text("4\t100\t8\t1000\t16\t1\t2\t2\n5\t116\t9\t1016\t16\t2\t3\t3\n")
            receipts = {4: (100, 1, 2, 2), 5: (116, 2, 3, 3)}
            self.assertEqual(route.frame_clock_summary(path, receipts)["rows"], 2)
            receipts[5] = (116, 2, 3, 2)
            with self.assertRaisesRegex(ValueError, "does not join its checkpoint input receipt"):
                route.frame_clock_summary(path, receipts)


class ClockContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rows = [
            {"event": "correction_installed", "corrected_oracle": True,
             "original_file_mutated": False, "clock_epoch_changed": False,
             "game_owned_targets": ["0x83d03d0", "0x83d03fc"],
             "getter_jump_hex": "e901000000", "setter_jump_hex": "e902000000"},
            {"event": "pause_set", "clock": 123456, "flag": 1, "clock_byte0": 1,
             "now_bits": "0x41c1103c0b000000", "baseline_before_bits": "0x0000000000000000",
             "baseline_after_bits": "0x41c1103c0b000000", "returned_or_cached_duration_bits": "0x00000000"},
            {"event": "pause_get", "clock": 123456, "flag": 1, "clock_byte0": 1,
             "now_bits": "0x41c1103c0b800000", "baseline_before_bits": "0x41c1103c0b000000",
             "baseline_after_bits": "0x41c1103c0b800000", "returned_or_cached_duration_bits": "0x00000000"},
            {"event": "correction_end", "sets": 1, "gets": 10, "clock": 123456},
        ]

    def write_log(self, rows):
        (self.root / "clock-correction.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows))

    def test_unmodified_default_cannot_become_corrected(self):
        context = route.oracle_context(self.root, False)
        self.assertFalse(context["corrected_oracle"])
        self.assertFalse(context["clock_precision_requested"])
        self.assertEqual(context["mode"], "unmodified")
        self.write_log(self.rows)
        with self.assertRaises(ValueError):
            route.oracle_context(self.root, False)

    def test_stale_preload_without_installation_is_refused(self):
        with self.assertRaises(ValueError):
            route.oracle_context(self.root, True)
        self.write_log(self.rows[1:])
        with self.assertRaises(ValueError):
            route.oracle_context(self.root, True)

    def test_incomplete_shutdown_is_refused(self):
        self.write_log(self.rows[:-1])
        with self.assertRaises(ValueError):
            route.oracle_context(self.root, True)

    def test_only_complete_scoped_active_correction_is_admitted(self):
        self.write_log(self.rows)
        context = route.oracle_context(self.root, True)
        self.assertTrue(context["corrected_oracle"])
        self.assertTrue(context["clock_precision_requested"])
        self.assertEqual(context["mode"], "corrected-clock-precision")
        self.assertFalse(context["original_file_mutated"])
        self.assertFalse(context["clock_epoch_changed"])
        self.assertEqual(context["game_owned_targets"], ["0x83d03d0", "0x83d03fc"])

    def test_wrong_scope_instance_or_inactive_counters_are_refused(self):
        changes = ((0, "game_owned_targets", ["0x83d0401"]),
                   (0, "original_file_mutated", True), (0, "clock_epoch_changed", True),
                   (0, "corrected_oracle", False), (0, "getter_jump_hex", "9001000000"),
                   (1, "clock", 123457), (3, "sets", 0), (3, "gets", 0))
        for index, key, value in changes:
            with self.subTest(key=key, value=value):
                rows = copy.deepcopy(self.rows)
                rows[index][key] = value
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.oracle_context(self.root, True)

    def test_malformed_log_is_refused(self):
        (self.root / "clock-correction.jsonl").write_text("{unfinished\n")
        with self.assertRaises(ValueError):
            route.oracle_context(self.root, True)
