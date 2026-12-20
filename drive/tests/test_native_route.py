"""Authored correction-log fixtures; no oracle process or retail corpus needed."""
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
from PIL import Image

MODULE = Path(__file__).resolve().parents[1] / "native_route.py"
SCRATCH = MODULE.parents[4] / "evidence/workflow-reference-20261016"
spec = importlib.util.spec_from_file_location("native_route", MODULE)
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdpyinfo"), "requires Xvfb and xdpyinfo")
class OwnedDisplayTests(unittest.TestCase):
    def test_real_owned_display_rejects_clients_without_its_cookie(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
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
            original = root / "source/.lgp/sacred"
            original.mkdir(parents=True)
            (original / "settings.cfg").write_text("authored fixture")
            argv = [str(MODULE), "--install", str(install), "--preload-dir", str(preloads),
                    "--output", str(out), "--input-file", str(input_file), "--shots", "1", "--duration", "3",
                    "--profile-source", str(root / "source")]
            with patch.object(route, "LIVE_SHA256", route.sha256(executable)), \
                    patch.object(sys, "argv", argv), patch.dict(os.environ, {"XAUTHORITY": str(root / "foreign")}):
                with self.assertRaisesRegex(ValueError, "incomplete private native observation"):
                    route.main()
            copied = out / "home/.lgp/sacred/settings.cfg"
            self.assertEqual(copied.read_text(), "authored fixture")
            copied.write_text("changed")
            self.assertEqual((original / "settings.cfg").read_text(), "authored fixture")
            fixture = json.loads((out / "home" / "display-fixture.json").read_text())
            self.assertEqual(fixture["trusted"], 0, "the route child must connect to its display")
            self.assertNotEqual(fixture["untrusted"], 0, "foreign X clients must not reach the route display")
            self.assertEqual(fixture["mode"], 0o600)
            self.assertFalse(Path(fixture["auth_filename"]).exists(), "remove the cookie after the session")


class CaptureBudgetTests(unittest.TestCase):
    def test_estimate_refuses_before_creating_output(self):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            out = Path(tmp) / "capture"
            with patch.object(route.shutil, "disk_usage", return_value=shutil.disk_usage(tmp)._replace(free=5<<30)):
                route.check_capture_space(out, 30, 64, False, False)
                with self.assertRaisesRegex(ValueError, "space"):
                    route.check_capture_space(out, 30, 64, True, True)
            self.assertFalse(out.exists())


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
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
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


class TalkTraceContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rows = [
            {"event": "trace_installed", "extra_SDK_queries": False,
             "forced_data_state": False, "original_file_mutated": False,
             "sites": ["0x82d830e", "0x82d811d", "0x82d81d8", "0x82f2205", "0x82f2aa1"]},
            {"event": "request_clock", "serial": 1, "actor_address": 0x200100,
             "ref": 1, "type": 1, "caller_pc": 0, "state": [10, 2, 7, 1],
             "motion": 41, "active": [10, 20, 30], "pending": [0, 0, 0],
             "pending_selector": 0, "deadline_words": [0, 0], "flags176": 0,
             "flags512": 144, "task340": [694, 0, 0, 0xffffffff, 0xffffffff, 0, 0, 0],
             "clock_authoritative": True, "clock_words": [0, 1078693888],
             "duration_bits": 1040187392, "requested_selector": 177},
            {"event": "trace_end", "records": 1, "refusals": 0, "unfinished_cleanup": 0}]

    def write_log(self, rows):
        (self.root / "talk-trace.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows))

    def test_boolean_event_or_shutdown_counters_cannot_masquerade_as_integers(self):
        for index, key, value in ((1, "serial", True), (2, "refusals", False),
                                  (2, "unfinished_cleanup", False)):
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                rows[index][key] = value
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.talk_trace_context(self.root, True)

    def test_numeric_capture_scope_cannot_masquerade_as_boolean_authority(self):
        context = {"mode": "unmodified", "clock_precision_requested": False,
            "corrected_oracle": False, "original_file_mutated": False,
            "clock_epoch_changed": False, "game_owned_targets": []}
        scope = {"requested": True, "installed": True, "extra_SDK_queries": False,
            "forced_data_state": False, "original_file_mutated": False}
        state = {"schema": 2, "valid": True, "qualified": True, "stable_roots": True,
            "wanted_ms": 1, "actual_ms": 1, "frame": 1, "oracle_context": context,
            "item_census": {"complete": True},
            "hero_raw_stats": {"level": 1, "xp": 0, "currency": 0,
                "hp_cached": 19, "hp_max": 19, "hp_live": 19, "alive_predicate": True},
            "input": {"completed_steps": 0, "queued_events": 0, "delivered_events": 0}}
        Image.new("RGB", (1024, 768)).save(self.root / "sacred-1.ppm")
        for key in scope:
            with self.subTest(key=key):
                state["talk_trace"] = dict(scope)
                state["talk_trace"][key] = int(scope[key])
                (self.root / "state-1.json").write_text(json.dumps(state))
                with self.assertRaises(ValueError):
                    route.validate_capture(self.root, 1, [], 0, context)

    def test_absent_requested_or_unrequested_trace_is_refused(self):
        with self.assertRaises(ValueError):
            route.talk_trace_context(self.root, True)
        self.write_log(self.rows)
        with self.assertRaises(ValueError):
            route.talk_trace_context(self.root, False)

    def test_wrong_hook_scope_or_incomplete_cleanup_is_refused(self):
        mutations = ((0, "sites", ["0x807b6a6"]), (0, "extra_SDK_queries", True),
                     (0, "forced_data_state", True), (0, "original_file_mutated", True),
                     (2, "records", 0), (2, "refusals", 1), (2, "unfinished_cleanup", 1))
        for index, key, value in mutations:
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                rows[index][key] = value
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.talk_trace_context(self.root, True)

    def test_missing_owned_fields_or_inconsistent_clock_authority_is_refused(self):
        for key, value in (("active", [10, 20]), ("state", [10, 2, 7, 65536]),
                           ("ref", 0), ("type", 107), ("clock_authoritative", False),
                           ("clock_words", [0]), ("duration_bits", -1)):
            with self.subTest(key=key):
                rows = copy.deepcopy(self.rows)
                rows[1][key] = value
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.talk_trace_context(self.root, True)


class SampleTraceTests(unittest.TestCase):
    """Synthetic draw words test admission, not SDK/GPU behavior."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scope = {"requested": True, "installed": True, "extra_SDK_queries": False,
            "forced_data_state": False, "original_file_mutated": False}
        self.sample = {"serial": 1, "frame": 1, "actor_address": 0x200100, "ref": 7, "type": 1,
            "state": [10, 2, 7, 1], "motion": 41, "model_sequence": [30, 40],
            "active": [10, 20, 30], "pending": [0, 0, 0], "pending_selector": 0,
            "deadline_words": [0, 0], "vertex_stride_words": 8, "vertex_count": 3,
            "first_vertices_u32": [[0x3f800000, 0, 0], [0, 0x3f800000, 0]],
            "presentation_boundary": "after_game_owned_draw_before_unlock",
            "sample_time_argument": None}
        self.evaluation = {"scope": self.scope, "frame": 1, "records": 1, "refusals": 0,
            "samples": [self.sample]}
        self.context = {"mode": "unmodified", "clock_precision_requested": False,
            "corrected_oracle": False, "original_file_mutated": False,
            "clock_epoch_changed": False, "game_owned_targets": []}
        self.state = {"schema": 2, "valid": True, "qualified": True, "stable_roots": True,
            "wanted_ms": 1, "actual_ms": 1, "frame": 1, "oracle_context": self.context,
            "item_census": {"complete": True}, "sample_evaluation": self.evaluation,
            "hero": self.actor(self.sample), "dialogues": [],
            "hero_raw_stats": {"level": 1, "xp": 0, "currency": 0,
                "hp_cached": 19, "hp_max": 19, "hp_live": 19, "alive_predicate": True},
            "input": {"completed_steps": 0, "queued_events": 0, "delivered_events": 0}}
        self.rows = [{"event": "trace_installed", "sites": ["0x80fc959"],
            "extra_SDK_queries": False, "forced_data_state": False, "original_file_mutated": False,
            "geometry_caps": {"vertex_stride_words_min": 3, "vertex_stride_words_max": 64,
                "vertex_count_max": 65536, "observed_vertices_max": 2}},
            {"event": "sample", **self.sample},
            {"event": "sample_capture", **self.evaluation},
            {"event": "trace_end", "records": 1, "refusals": 0}]
        Image.new("RGB", (1024, 768)).save(self.root / "sacred-1.ppm")

    def actor(self, sample):
        return {"address": sample["actor_address"], "ref": sample["ref"], "type": sample["type"],
            "motion": sample["motion"], "active": list(sample["active"]),
            "native_state": dict(zip(("state252", "substate254", "state336", "substate338"),
                sample["state"])),
            "native_control": {"model_sequence": list(sample["model_sequence"]),
                "pending565": list(sample["pending"]), "selector577": sample["pending_selector"],
                "deadline557_words": list(sample["deadline_words"])}}

    def write_log(self, rows):
        (self.root / "sample-trace.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows))

    def capture(self, state):
        (self.root / "state-1.json").write_text(json.dumps(state))
        return route.validate_capture(self.root, 1, [], 0, self.context)

    def test_complete_sample_log_and_actor_capture_are_admitted(self):
        self.write_log(self.rows)
        scope, captures = route.sample_trace_context(self.root, True)
        self.assertEqual(scope, self.scope)
        self.assertEqual(captures, [self.evaluation])
        capture, state = self.capture(self.state)
        self.assertEqual(capture["frame"], 1)
        self.assertEqual(state["sample_evaluation"], captures[0])

    def test_unrequested_mode_preserves_raw_captures_and_refuses_trace_log(self):
        scope, captures = route.sample_trace_context(self.root, False)
        self.assertIs(scope["requested"], False)
        self.assertIs(scope["installed"], False)
        self.assertEqual(captures, [])
        state = copy.deepcopy(self.state)
        del state["sample_evaluation"]
        self.capture(state)
        state["sample_evaluation"] = {"scope": scope, "frame": 1, "records": 0, "refusals": 0, "samples": []}
        self.capture(state)
        state["sample_evaluation"]["frame"] = 0
        self.capture(state)
        self.write_log(self.rows)
        with self.assertRaises(ValueError):
            route.sample_trace_context(self.root, False)

    def test_bound_dialogue_actor_is_the_only_supported_npc_join(self):
        state = copy.deepcopy(self.state)
        sample = state["sample_evaluation"]["samples"][0]
        sample.update(actor_address=0x200200, ref=8, type=679)
        actor = self.actor(sample)
        actor["dialogue_index"] = 2
        state["dialogues"] = [{"index": 2, "ref": 8, "round_trip": True, "actor": actor}]
        self.capture(state)
        for key, value in (("round_trip", False), ("round_trip", 1), ("ref", 9), ("index", 3)):
            with self.subTest(key=key, value=value):
                wrong = copy.deepcopy(state)
                wrong["dialogues"][0][key] = value
                with self.assertRaises(ValueError):
                    self.capture(wrong)

    def test_stale_actor_state_control_and_model_sequence_are_refused(self):
        mutations = (("address", 0x200200), ("ref", 8), ("type", 679), ("motion", 42),
            ("active", [11, 20, 30]), ("native_state", {"state252": 11, "substate254": 2,
                "state336": 7, "substate338": 1}))
        for key, value in mutations:
            with self.subTest(key=key):
                state = copy.deepcopy(self.state)
                state["hero"][key] = value
                with self.assertRaises(ValueError):
                    self.capture(state)
        for key, value in (("model_sequence", [30, 41]), ("pending565", [1, 0, 0]),
                ("selector577", 1), ("deadline557_words", [0, 1]), ("model_sequence", [True, 40])):
            with self.subTest(key=key, value=value):
                state = copy.deepcopy(self.state)
                state["hero"]["native_control"][key] = value
                with self.assertRaises(ValueError):
                    self.capture(state)

    def test_scope_bits_are_booleans_not_numeric_impostors(self):
        for key in self.scope:
            with self.subTest(key=key):
                state = copy.deepcopy(self.state)
                state["sample_evaluation"]["scope"][key] = int(self.scope[key])
                with self.assertRaises(ValueError):
                    self.capture(state)
        for key in ("extra_SDK_queries", "forced_data_state", "original_file_mutated"):
            for value in (True, 0):
                with self.subTest(key=key, value=value):
                    rows = copy.deepcopy(self.rows)
                    rows[0][key] = value
                    self.write_log(rows)
                    with self.assertRaises(ValueError):
                        route.sample_trace_context(self.root, True)

    def test_malformed_sample_counts_identity_and_raw_words_are_refused(self):
        mutations = (("serial", True), ("serial", 0), ("ref", 0), ("type", 107),
            ("frame", True), ("frame", 0), ("frame", -1), ("frame", 0x100000000),
            ("actor_address", 0), ("state", [10, 2, 7, 65536]), ("motion", -1),
            ("model_sequence", [30]), ("pending_selector", True),
            ("deadline_words", [0, 0x100000000]), ("vertex_count", 0),
            ("vertex_count", True), ("vertex_stride_words", 2),
            ("vertex_count", 65537), ("vertex_stride_words", 65),
            ("first_vertices_u32", [[0, 0, 0]]),
            ("first_vertices_u32", [[0, 0, 0], [0, False, 0]]),
            ("first_vertices_u32", [[0, 0, 0], [0, 0x100000000, 0]]),
            ("first_vertices_u32", [[0, 0, 0], [0, 0x7f800000, 0]]),
            ("first_vertices_u32", [[0, 0, 0], [0, 0x7fc00000, 0]]),
            ("presentation_boundary", "before_draw"), ("sample_time_argument", 0))
        for key, value in mutations:
            with self.subTest(key=key, value=value):
                state = copy.deepcopy(self.state)
                state["sample_evaluation"]["samples"][0][key] = value
                with self.assertRaises(ValueError):
                    self.capture(state)

    def test_log_rejects_wrong_site_missing_end_and_inconsistent_counters(self):
        with self.assertRaises(ValueError):
            route.sample_trace_context(self.root, True)
        for rows in (self.rows[:-1], self.rows[1:], [*self.rows, self.rows[-1]], [{}]):
            self.write_log(rows)
            with self.assertRaises(ValueError):
                route.sample_trace_context(self.root, True)
        for index, key, value in ((0, "sites", ["0x80fc958"]), (3, "records", True),
                (3, "records", 2), (3, "refusals", False), (3, "refusals", 1),
                (2, "records", 0), (2, "refusals", 1), (2, "samples", []),
                (0, "geometry_caps", {"vertex_stride_words_min": True})):
            with self.subTest(key=key, value=value):
                rows = copy.deepcopy(self.rows)
                rows[index][key] = value
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.sample_trace_context(self.root, True)
        (self.root / "sample-trace.jsonl").write_text("{unfinished\n")
        with self.assertRaises(ValueError):
            route.sample_trace_context(self.root, True)

    def test_capture_rejects_refusals_and_duplicate_or_stale_serials(self):
        for key, value in (("records", True), ("records", 0), ("refusals", False),
                ("refusals", 1), ("samples", [self.sample, self.sample])):
            with self.subTest(key=key, value=value):
                state = copy.deepcopy(self.state)
                state["sample_evaluation"][key] = value
                with self.assertRaises(ValueError):
                    self.capture(state)
        rows = copy.deepcopy(self.rows)
        rows[3:3] = [copy.deepcopy(rows[1]), copy.deepcopy(rows[2])]
        self.write_log(rows)
        with self.assertRaises(ValueError):
            route.sample_trace_context(self.root, True)

    def test_capture_payload_must_match_its_logged_observation(self):
        self.write_log(self.rows)
        _, observations = route.sample_trace_context(self.root, True)
        (self.root / "state-1.json").write_text(json.dumps(self.state))
        route.validate_capture(self.root, 1, [], 0, self.context, observations[0])
        for change in ("missing", "coordinates", "records", "scope"):
            with self.subTest(change=change):
                state = copy.deepcopy(self.state)
                if change == "missing":
                    del state["sample_evaluation"]
                elif change == "coordinates":
                    state["sample_evaluation"]["samples"][0]["first_vertices_u32"][0][0] = 0
                elif change == "records":
                    state["sample_evaluation"]["records"] = 2
                    state["sample_evaluation"]["samples"][0]["serial"] = 2
                else:
                    state["sample_evaluation"] = {"scope": {**self.scope,
                        "requested": False, "installed": False},
                        "frame": 1, "records": 0, "refusals": 0, "samples": []}
                (self.root / "state-1.json").write_text(json.dumps(state))
                with self.assertRaises(ValueError):
                    route.validate_capture(self.root, 1, [], 0, self.context, observations[0])

    def test_zero_draw_capture_is_observation_absence_not_pose_admission(self):
        empty = {"scope": self.scope, "frame": 2, "records": 1, "refusals": 0, "samples": []}
        rows = copy.deepcopy(self.rows)
        rows.insert(-1, {"event": "sample_capture", **empty})
        self.write_log(rows)
        _, observations = route.sample_trace_context(self.root, True)
        self.assertEqual(observations, [self.evaluation, empty])
        state = copy.deepcopy(self.state)
        state["sample_evaluation"] = empty
        state["frame"] = 2
        self.capture(state)

    def test_two_actor_records_keep_independent_body_control_identities(self):
        npc = {**copy.deepcopy(self.sample), "serial": 2, "actor_address": 0x200200,
            "ref": 8, "type": 679, "active": [1, 20, 30]}
        evaluation = {"scope": self.scope, "frame": 1, "records": 2, "refusals": 0,
            "samples": [self.sample, npc]}
        rows = [self.rows[0], self.rows[1], {"event": "sample", **npc},
            {"event": "sample_capture", **evaluation},
            {"event": "trace_end", "records": 2, "refusals": 0}]
        self.write_log(rows)
        _, observations = route.sample_trace_context(self.root, True)
        self.assertEqual(observations, [evaluation])
        state = copy.deepcopy(self.state)
        state["sample_evaluation"] = evaluation
        actor = self.actor(npc)
        actor["dialogue_index"] = 2
        state["dialogues"] = [{"index": 2, "ref": 8, "round_trip": True, "actor": actor}]
        self.capture(state)

    def test_stale_draw_frame_is_refused_even_with_identical_actor_control(self):
        for change in ("sample", "capture", "missing", "numeric_scope_frame"):
            with self.subTest(change=change):
                state = copy.deepcopy(self.state)
                if change == "sample":
                    state["frame"] = state["sample_evaluation"]["frame"] = 2
                elif change == "capture":
                    state["frame"] = 2
                elif change == "missing":
                    del state["sample_evaluation"]["frame"]
                else:
                    state["sample_evaluation"]["frame"] = True
                with self.assertRaises(ValueError):
                    self.capture(state)

    def test_log_requires_fresh_capture_frames_and_matching_sample_frames(self):
        for change in ("stale_sample", "repeated_capture", "regressing_capture"):
            with self.subTest(change=change):
                rows = copy.deepcopy(self.rows)
                if change == "stale_sample":
                    rows[2]["frame"] = 2
                else:
                    empty = {"event": "sample_capture", "scope": self.scope,
                        "frame": 1 if change == "repeated_capture" else 0,
                        "records": 1, "refusals": 0, "samples": []}
                    rows.insert(-1, empty)
                self.write_log(rows)
                with self.assertRaises(ValueError):
                    route.sample_trace_context(self.root, True)


if __name__ == "__main__":
    unittest.main()
