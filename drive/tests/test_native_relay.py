"""Host admission/lifecycle controls; native transport is tested separately."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("relay_driver", Path(__file__).parents[1] / "native_route.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class RelayHostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.session = driver.RelaySession(Path(self.temp.name), [{"ms": 0, "action": "move", "args": [1, 2]}], [1], 2000, False)
        self.session.ready = True
        self.session.completed_shots.add(1)

    def tearDown(self):
        self.session.close()
        self.temp.cleanup()

    def reply(self, request, status, now=100, value=0, detail=0, extra=0):
        os.write(self.session.ack_write, struct.pack("<8I", 0x4f48524c, 1, request, status, now, value, detail, extra))
        self.session.read_replies()

    def test_invalid_records_never_reach_pipe(self):
        for record in ('{"checkpoint":true}', '{"finish":false}', '{"input":"0 move 1 2","finish":true}', '{"unknown":1}', '{"input":2}', '{"input":"0 wheel 4 65"}', '{"input":"0 up 512"}', '{"checkpoint":2147483648}', '[]', 'not json'):
            with self.subTest(record=record):
                with self.assertRaises(ValueError):
                    self.session.command(record.encode())
                self.assertFalse(select.select([self.session.request_read], [], [], 0)[0])
        with self.assertRaises(ValueError):
            self.session.command(b' ' * (driver.RELAY_LINE_LIMIT + 1))
        self.assertFalse(select.select([self.session.request_read], [], [], 0)[0])


    def test_more_than_batch_limit_is_refused_without_transmission(self):
        with self.assertRaises(ValueError):
            self.session.command(json.dumps({'input': ';'.join(f'{i} move 0 0' for i in range(65))}).encode())
        self.assertFalse(select.select([self.session.request_read], [], [], 0)[0])

    def test_partial_reply_does_not_admit_until_complete(self):
        self.session.ready = False
        data = struct.pack('<8I', 0x4f48524c, 1, 0, 0, 10, 1024, 64, 64)
        os.write(self.session.ack_write, data[:7])
        self.session.read_replies()
        self.assertFalse(self.session.ready)
        os.write(self.session.ack_write, data[7:])
        self.session.read_replies()
        self.assertTrue(self.session.ready)

    def test_unsolicited_or_native_refusal_stops_admission(self):
        with self.assertRaises(ValueError):
            self.reply(99, 1, value=1, detail=1, extra=2)
        self.session.command(b'{"input":"0 move 4 5"}')
        with self.assertRaises(ValueError):
            self.reply(1, 4, value=5)
        self.assertEqual(self.session.commands[-1]['status'], 'rejected')
        self.assertEqual(len(self.session.steps), 1)


    def test_native_done_without_real_files_never_publishes_checkpoint(self):
        self.session.completed_shots.clear()
        with self.assertRaises(OSError):
            self.reply(0, 3, value=1, detail=1, extra=1)
        self.assertFalse(self.session.completed_shots)
        self.assertFalse(self.session.captures)

    def capture_state(self):
        state = {"schema": 2, "valid": True, "stable_roots": True, "qualified": True,
            "wanted_ms": 151, "actual_ms": 155, "frame": 9,
            "observation_request": {"font": False, "scene": False},
            "oracle_context": {"mode": "unmodified", "clock_precision_requested": False,
                "corrected_oracle": False, "original_file_mutated": False,
                "clock_epoch_changed": False, "game_owned_targets": []},
            "item_census": {"complete": True},
            "hero": {"position": {"world_x": 123, "world_y": 456, "cell_x": 1, "cell_y": 2}},
            "hero_raw_stats": {"level": 1, "xp": 0, "currency": 0, "hp_cached": 20,
                "hp_max": 20, "hp_live": 19, "alive_predicate": True},
            "input": {"completed_steps": 1, "queued_events": 1, "delivered_events": 1}}
        return state

    def write_pair(self, state):
        (Path(self.temp.name) / 'state-151.json').write_text(json.dumps(state))
        driver.Image.new('RGB', (1024, 768), (123, 45, 67)).save(Path(self.temp.name) / 'sacred-151.ppm')

    def test_first_dynamic_checkpoint_does_not_require_an_initial_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            session = driver.RelaySession(Path(directory),
                [{"ms": 0, "action": "move", "args": [1, 2]}], [], 2000, False)
            try:
                session.ready = True
                session.command(b'{"checkpoint":50}')
                session.flush()
                os.write(session.ack_write, struct.pack("<8I",
                    driver.RELAY_MAGIC, 1, 1, 2, 100, 151, 1, 0))
                session.read_replies()
                self.assertEqual(session.shot_ids, {151: 1})
                self.assertFalse(session.completed_shots)
                self.assertFalse(session.captures)
            finally:
                session.close()

    def test_finish_without_any_guarded_capture_is_never_transmitted(self):
        with tempfile.TemporaryDirectory() as directory:
            session = driver.RelaySession(Path(directory),
                [{"ms": 0, "action": "move", "args": [1, 2]}], [], 2000, False)
            try:
                session.ready = True
                with self.assertRaises(ValueError):
                    session.command(b'{"finish":true}')
                self.assertFalse(session.outgoing)
                self.assertFalse(session.finished)
            finally:
                session.close()

    def test_on_demand_checkpoint_validates_real_pair_and_keeps_provisional_proof(self):
        self.session.command(b'{"checkpoint":50}')
        self.session.flush()
        self.reply(1, 2, now=100, value=151, detail=2)
        self.write_pair(self.capture_state())
        self.reply(1, 3, now=155, value=151, detail=9, extra=1)
        self.assertTrue((Path(self.temp.name) / 'sacred-151.png').is_file())
        self.assertIn(151, self.session.completed_shots)
        self.assertEqual(self.session.captures[-1]["observers"], [])
        self.assertEqual(self.session.events[-1]['context'], 'provisional')
        with self.assertRaises(ValueError):
            self.reply(1, 3, now=156, value=151, detail=9, extra=1)


    def test_selective_wire_uses_operation_four_and_exact_channel_mask(self):
        self.session.enabled_observers = ("font", "scene")
        self.session.command(b'{"observe":{"delay_ms":50,"channels":["scene","font"]}}')
        self.session.flush()
        self.assertEqual(os.read(self.session.request_read, 4096),
            struct.pack("<6I", driver.RELAY_MAGIC, 1, 1, 4, 50, 3))
        self.reply(1, 2, now=100, value=151, detail=2, extra=3)
        self.assertEqual(self.session.shot_observers[151], ["font", "scene"])
        self.assertEqual(self.session.commands[-1]["observers"], ["font", "scene"])

    def test_ordinary_wire_never_inherits_enabled_heavy_channels(self):
        self.session.enabled_observers = ("font", "scene")
        self.session.command(b'{"checkpoint":50}')
        self.session.flush()
        self.assertEqual(os.read(self.session.request_read, 4096),
            struct.pack("<6I", driver.RELAY_MAGIC, 1, 1, 2, 50, 0))
        self.reply(1, 2, now=100, value=151, detail=2)
        self.assertEqual(self.session.shot_observers[151], [])

    def test_malformed_or_disabled_observation_never_mutates_shots_or_wire(self):
        records = ('{"observe":{"delay_ms":0,"channels":["font"]}}',
            '{"observe":{"delay_ms":0,"channels":["scene"]}}',
            '{"observe":{"delay_ms":true,"channels":["scene"]}}',
            '{"observe":{"delay_ms":-1,"channels":["scene"]}}',
            '{"observe":{"delay_ms":2147483648,"channels":["scene"]}}',
            '{"observe":{"delay_ms":0,"channels":[]}}',
            '{"observe":{"delay_ms":0,"channels":["scene","scene"]}}',
            '{"observe":{"delay_ms":0,"channels":["cursor"]}}',
            '{"observe":{"delay_ms":0,"channels":"scene"}}',
            '{"observe":{"delay_ms":0,"channels":["scene"],"extra":0}}',
            '{"observe":{"delay_ms":0,"delay_ms":1,"channels":["scene"]}}')
        for record in records:
            with self.subTest(record=record), self.assertRaises(ValueError):
                self.session.command(record.encode())
            self.assertEqual(self.session.shots, [1])
            self.assertFalse(self.session.outgoing)
            self.assertIsNone(self.session.pending)
        self.session.enabled_observers = ("scene",)
        with self.assertRaises(ValueError):
            self.session.command(records[0].encode())

    def test_forged_mask_ack_does_not_admit_selective_shot(self):
        self.session.enabled_observers = ("font",)
        self.session.command(b'{"observe":{"delay_ms":50,"channels":["font"]}}')
        for status, mask in ((2, 0), (2, 2), (2, 3), (1, 1)):
            with self.subTest(status=status, mask=mask), self.assertRaises(ValueError):
                self.reply(1, status, now=100, value=151, detail=2, extra=mask)
            self.assertEqual(self.session.shots, [1])
            self.assertNotIn(151, self.session.shot_ids)

    def test_scene_ack_binds_mask_two_and_declared_phase(self):
        self.session.enabled_observers = ("scene",)
        self.session.bridge_after_ms = 152
        self.session.command(b'{"observe":{"delay_ms":50,"channels":["scene"]}}')
        self.session.flush()
        self.assertEqual(os.read(self.session.request_read, 4096),
            struct.pack("<6I", driver.RELAY_MAGIC, 1, 1, 4, 50, 2))
        with self.assertRaises(ValueError):
            self.reply(1, 2, now=100, value=151, detail=2, extra=2)
        self.assertEqual(self.session.shots, [1])

    def test_ordinary_ack_cannot_smuggle_heavy_mask(self):
        self.session.command(b'{"checkpoint":50}')
        with self.assertRaises(ValueError):
            self.reply(1, 2, now=100, value=151, detail=2, extra=1)
        self.assertEqual(self.session.shots, [1])

    def test_native_budget_refusal_never_installs_observer_selection(self):
        self.session.enabled_observers = ("font",)
        self.session.command(b'{"observe":{"delay_ms":50,"channels":["font"]}}')
        with self.assertRaises(ValueError):
            self.reply(1, 4, value=5)
        self.assertEqual(self.session.shots, [1])
        self.assertNotIn(151, self.session.shot_observers)
        self.assertEqual(self.session.commands[-1]["status"], "rejected")

    def test_done_time_may_follow_snapshot_by_capture_latency(self):
        self.session.command(b'{"checkpoint":50}')
        self.session.flush()
        self.reply(1, 2, now=100, value=151, detail=2)
        self.write_pair(self.capture_state())
        self.reply(1, 3, now=160, value=151, detail=9, extra=1)
        self.assertIn(151, self.session.completed_shots)
        self.assertEqual(self.session.captures[-1]["actual_ms"], 155)

    def test_done_selection_forgery_and_clock_mismatch_never_publish_capture(self):
        self.session.command(b'{"checkpoint":50}')
        self.session.flush()
        self.reply(1, 2, now=100, value=151, detail=2)
        for mutation in ("font", "scene", "missing", "future", "older", "ref", "frame", "input"):
            state = self.capture_state()
            if mutation in ("font", "scene"):
                state["observation_request"][mutation] = True
            elif mutation == "missing":
                del state["observation_request"]
            elif mutation in ("future", "older"):
                state["actual_ms"] = 156 if mutation == "future" else 150
            self.write_pair(state)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                self.reply(2 if mutation == "ref" else 1, 3, now=155, value=151,
                    detail=8 if mutation == "frame" else 9, extra=0 if mutation == "input" else 1)
            self.assertNotIn(151, self.session.completed_shots)
            self.assertFalse(self.session.captures)

    def test_historical_pair_does_not_acquire_selective_metadata(self):
        state = self.capture_state()
        del state["observation_request"]
        self.write_pair(state)
        capture, _ = driver.validate_capture(Path(self.temp.name), 151, self.session.steps,
            0, state["oracle_context"])
        self.assertNotIn("observers", capture)
        with self.assertRaises(ValueError):
            driver.validate_capture(Path(self.temp.name), 151, self.session.steps,
                0, state["oracle_context"], observers=[])

    def test_selective_font_done_requires_accepted_current_window(self):
        self.session.enabled_observers = ("font",)
        self.session.command(b'{"observe":{"delay_ms":50,"channels":["font"]}}')
        self.session.flush()
        self.reply(1, 2, now=100, value=151, detail=2, extra=1)
        state = self.capture_state()
        state["observation_request"]["font"] = True
        scope = {"requested": True, "installed": True, "disabled": False,
            "native_getter_calls": False, "game_state_writes": False,
            "source_gate_qualified": False, "native_route_qualified": False,
            "extra_SDK_queries": False, "RNG_calls": False,
            "library_implementation_decoded": False, "frame_callback_bound": True,
            "records": 4, "logged": 4, "dropped": 0, "refusals": 0}
        state.update(font_trace=scope, font={"scope": scope, "frame": 8,
            "exactframe": True, "capture_requested": True, "capture_fulfilled": True,
            "window_available": True, "first_serial": 1, "last_serial": 4, "pending_records": 0})
        self.write_pair(state)
        with self.assertRaises(ValueError):
            self.reply(1, 3, now=155, value=151, detail=9, extra=1)
        self.assertFalse(self.session.captures)
        state["font"]["frame"] = 9
        self.write_pair(state)
        self.reply(1, 3, now=155, value=151, detail=9, extra=1)
        self.assertEqual(self.session.captures[-1]["observers"], ["font"])

    def test_initial_selection_mismatch_refuses_before_creating_transport(self):
        for selection, enabled in (({2: []}, ()), ({1: ["font"]}, ()),
                ({1: ["font", "font"]}, ("font",)), ({1: ["cursor"]}, ())):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                driver.RelaySession(Path(self.temp.name), self.session.steps, [1], 2000, False,
                    enabled_observers=enabled, shot_observers=selection)

    def test_selected_font_budget_refuses_before_queue_or_identifier_mutation(self):
        self.session.enabled_observers = ("font",)
        self.session.shot_observers = {ms: ["font"] for ms in range(1, 32)}
        with self.assertRaises(ValueError):
            self.session.command(b'{"observe":{"delay_ms":50,"channels":["font"]}}')
        self.assertEqual(self.session.next_id, 1)
        self.assertFalse(self.session.outgoing)
        self.assertIsNone(self.session.pending)
        self.assertEqual(self.session.shots, [1])

    def test_eof_stops_owned_subprocess_and_keeps_reason(self):
        stdin_read, stdin_write = os.pipe()
        os.close(stdin_write)
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], start_new_session=True)
        try:
            reason, deadline = self.session.run(process, stdin_read)
            self.assertIsNotNone(reason)
            self.assertFalse(deadline)
            driver.stop_owned(process)
            self.assertIsNotNone(process.poll())
        finally:
            os.close(stdin_read)
            driver.stop_owned(process)

    def test_stale_library_times_out_without_fallback(self):
        self.session.ready = False
        self.session.hello_timeout = 0.02
        stdin_read, stdin_write = os.pipe()
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], start_new_session=True)
        try:
            reason, deadline = self.session.run(process, stdin_read)
            self.assertIsNotNone(reason)
            self.assertFalse(deadline)
            self.assertFalse(self.session.ready)
        finally:
            driver.stop_owned(process)
            os.close(stdin_read)
            os.close(stdin_write)

    def test_closed_channel_refused_and_descriptors_closed(self):
        os.close(self.session.request_read)
        self.session.request_read = None
        self.session.command(b'{"input":"0 move 4 5"}')
        with self.assertRaises(BrokenPipeError):
            self.session.flush()
        descriptors = [self.session.request_write, self.session.ack_read, self.session.ack_write]
        self.session.close()
        for fd in descriptors:
            with self.assertRaises(OSError):
                os.fstat(fd)

class ObservationLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        selections = [{"shot_ms": 10, "observers": []},
            {"shot_ms": 101, "observers": ["font"]}, {"shot_ms": 202, "observers": []}]
        captures = [{"shot_ms": item["shot_ms"], "observers": item["observers"],
            "actual_ms": item["shot_ms"] + 1, "frame": index + 1}
            for index, item in enumerate(selections)]
        for capture in captures:
            self.snapshot(capture, 0)
        commands = [{"request_id": 1, "raw": '{"observe":{"delay_ms":0,"channels":["font"]}}',
                "status": "accepted", "operation": 4, "argument": 0, "observer_mask": 1,
                "observers": ["font"], "wanted_ms": 101},
            {"request_id": 2, "raw": '{"checkpoint":0}', "status": "accepted",
                "operation": 2, "argument": 0, "observer_mask": 0, "observers": [],
                "wanted_ms": 202}]
        events = [{"event": "prefix", "input": [], "shots_ms": [10],
            "observation_protocol": "selective-v1", "initial_observers": copy.deepcopy(selections[:1])},
            self.native(0, 0, 1, 1024, 64, 64),
            self.native(0, 3, 11, 10, 1, 0),
            {"event": "checkpoint_validated", "request_id": 0, "context": "provisional",
                "capture": copy.deepcopy(captures[0])}]
        for index, command in enumerate(commands):
            events.extend([{"event": "requested", "request_id": None,
                    "raw": command["raw"], "status": "requested"},
                {"event": "transmission_queued", **{key: command[key] for key in
                    ("request_id", "operation", "argument", "observer_mask")}},
                self.native(command["request_id"], 2, command["wanted_ms"] - 1,
                    command["wanted_ms"], index + 2, command["observer_mask"]),
                {"event": "accepted", **copy.deepcopy(command)},
                self.native(command["request_id"], 3, captures[index + 1]["actual_ms"],
                    command["wanted_ms"], index + 2, 0),
                {"event": "checkpoint_validated", "request_id": command["request_id"],
                    "context": "provisional", "capture": copy.deepcopy(captures[index + 1])}])
        self.run = {"complete": True, "observation_protocol": "selective-v1",
            "font_trace_requested": True, "bridge_trace_requested": False, "bridge_after_ms": 0,
            "shots_ms": [10, 101, 202], "initial_observers": copy.deepcopy(selections[:1]),
            "accepted_observers": selections, "captures": copy.deepcopy(captures), "relay": True,
            "input": [], "relay_commands": commands, "relay_events": events}
        self.bind(self.run)

    @staticmethod
    def native(request, status, now, value, detail, extra):
        return {"event": "native_reply", "request_id": request, "status": status,
            "native_now_ms": now, "value": value, "detail": detail, "extra": extra}

    def snapshot(self, capture, completed):
        ms = capture["shot_ms"]
        state = {"wanted_ms": ms, "actual_ms": capture["actual_ms"], "frame": capture["frame"],
            "observation_request": {name: name in capture["observers"] for name in ("font", "scene")},
            "input": {"completed_steps": completed}}
        path = self.directory / f"state-{ms}.json"
        path.write_text(json.dumps(state))
        capture.update(state=path.name, state_sha256=driver.sha256(path))

    def bind(self, run):
        path = self.directory / "relay.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in run["relay_events"]))
        run["relay_trace_sha256"] = driver.sha256(path)

    def test_hash_bound_initial_selective_and_ordinary_ledger_is_admitted(self):
        self.assertEqual(driver.validate_observation_ledger(self.run, directory=self.directory),
            {10: [], 101: ["font"], 202: []})

    def test_finalized_source_driven_capture_keeps_empty_initial_prefix(self):
        run = copy.deepcopy(self.run)
        run["initial_observers"] = []
        run["shots_ms"] = run["shots_ms"][1:]
        run["accepted_observers"] = run["accepted_observers"][1:]
        run["captures"] = run["captures"][1:]
        events = []
        for event in run["relay_events"]:
            if event["event"] == "prefix":
                event.update(shots_ms=[], initial_observers=[])
            if event.get("request_id") == 0 and (
                    event["event"] == "checkpoint_validated" or
                    (event["event"] == "native_reply" and event["status"] == 3)):
                continue
            if event["event"] == "native_reply" and event["status"] == 2:
                event["detail"] -= 1
            events.append(event)
        run["relay_events"] = events
        self.bind(run)
        self.assertEqual(driver.validate_observation_ledger(run, directory=self.directory),
                         {101: ["font"], 202: []})

    def test_completed_checkpoints_free_capacity_but_pending_ones_do_not(self):
        run = self.run
        events = run["relay_events"]
        # Expand the prefix to 64 captures, retaining both later relay requests.
        prefix, ready, *dynamic = events
        dynamic = dynamic[2:]  # Replace the original prefix DONE and validation.
        completed = []
        initial = [{"shot_ms": ms, "observers": []} for ms in range(10, 74)]
        run["initial_observers"] = initial
        run["accepted_observers"][:1] = initial
        run["shots_ms"][:1] = [s["shot_ms"] for s in initial]
        prefix.update(shots_ms=run["shots_ms"][:64], initial_observers=initial)
        captures = []
        for frame, row in enumerate(initial, 1):
            ms = row["shot_ms"]
            capture = dict(row, actual_ms=ms + 1, frame=frame)
            self.snapshot(capture, 0)
            captures.append(capture)
            completed.extend([self.native(0, 3, ms + 1, ms, frame, 0),
                {"event": "checkpoint_validated", "request_id": 0, "context": "provisional",
                 "capture": capture}])
        run["captures"][:1] = captures
        for event in dynamic:
            if event["event"] == "native_reply":
                event["detail"] += 63
            elif event["event"] == "checkpoint_validated":
                capture = run["captures"][63 + event["request_id"]]
                capture["frame"] += 63
                self.snapshot(capture, 0)
                event["capture"] = capture
        events[:] = [prefix, ready, *completed, *dynamic]
        self.bind(run)
        accepted = driver.validate_observation_ledger(run, directory=self.directory)
        self.assertEqual(list(accepted), run["shots_ms"])

        # A journal claiming admission before any of the 64 slots drained is invalid.
        for reply in completed[::2]:
            reply["native_now_ms"] = 100
        events[:] = [prefix, ready, *dynamic[:4], *completed, *dynamic[4:]]
        self.bind(run)
        with self.assertRaisesRegex(ValueError, "pending"):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_empty_final_capture_set_is_not_a_complete_ledger(self):
        run = copy.deepcopy(self.run)
        run.update(initial_observers=[], accepted_observers=[], shots_ms=[], captures=[])
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_accepted_selection_cannot_be_rewritten_independently_of_owner(self):
        for index, observers in ((0, ["font"]), (1, []), (2, ["font"])):
            run = copy.deepcopy(self.run)
            run["accepted_observers"][index]["observers"] = observers
            with self.subTest(index=index), self.assertRaises(ValueError):
                driver.validate_observation_ledger(run, directory=self.directory)

    def test_initial_selection_cannot_disagree_with_hash_bound_prefix(self):
        run = copy.deepcopy(self.run)
        run["initial_observers"][0]["observers"] = ["font"]
        run["accepted_observers"][0]["observers"] = ["font"]
        run["captures"][0]["observers"] = ["font"]
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_selective_opcode_or_raw_request_cannot_be_relabelled_ordinary(self):
        for raw in (False, True):
            run = copy.deepcopy(self.run)
            command = run["relay_commands"][0]
            command.update(operation=2, observer_mask=0)
            if raw:
                command["raw"] = '{"checkpoint":0}'
            for event in run["relay_events"]:
                if event.get("request_id") == 1 and event["event"] in ("accepted", "transmission_queued"):
                    event.update(operation=2, observer_mask=0)
                    if event["event"] == "accepted" and raw:
                        event["raw"] = command["raw"]
            self.bind(run)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                driver.validate_observation_ledger(run, directory=self.directory)

    def test_parent_capture_annotations_do_not_change_owned_capture_identity(self):
        self.run["captures"][1]["bridge_goal"] = {"authored_route": True}
        self.assertEqual(driver.validate_observation_ledger(self.run, directory=self.directory),
            {10: [], 101: ["font"], 202: []})

    def test_raw_request_must_precede_its_native_transmission(self):
        run = copy.deepcopy(self.run)
        requested = run["relay_events"].pop(4)
        run["relay_events"].insert(7, requested)
        self.bind(run)
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_input_ack_base_may_be_one_ms_ahead_of_next_checkpoint_receipt(self):
        run = copy.deepcopy(self.run)
        for command in run["relay_commands"]:
            command["request_id"] += 1
        for event in run["relay_events"]:
            if type(event.get("request_id")) is int and event["request_id"] > 0:
                event["request_id"] += 1
        step = {"ms": 0, "action": "move", "args": [1, 2]}
        command = {"request_id": 1, "raw": '{"input":"0 move 1 2"}', "status": "accepted",
            "operation": 1, "argument": 0, "observer_mask": 0, "relative_input": [step],
            "absolute_input": [{**step, "ms": 101}], "native_base_ms": 101}
        run["input"] = command["absolute_input"]
        run["relay_commands"].insert(0, command)
        run["relay_events"][4:4] = [
            {"event": "requested", "request_id": None, "raw": command["raw"], "status": "requested"},
            {"event": "transmission_queued", "request_id": 1, "operation": 1,
                "argument": 0, "observer_mask": 0},
            self.native(1, 1, 101, 0, 1, 1),
            {"event": "accepted", **copy.deepcopy(command)}]
        run["shots_ms"][1] = 134
        run["accepted_observers"][1]["shot_ms"] = 134
        run["captures"][1].update(shot_ms=134, actual_ms=135)
        observe = run["relay_commands"][1]
        old_raw = observe["raw"]
        observe.update(raw='{"observe":{"delay_ms":33,"channels":["font"]}}',
            argument=33, wanted_ms=134)
        for event in run["relay_events"]:
            if event.get("raw") == old_raw:
                event["raw"] = observe["raw"]
            if event.get("request_id") == 2:
                if event["event"] == "accepted":
                    event.update(observe)
                elif event["event"] == "transmission_queued":
                    event["argument"] = 33
                elif event["event"] == "native_reply":
                    event["value"] = 134
                    if event["status"] == 3:
                        event["native_now_ms"] = 135
        for capture in run["captures"][1:]:
            self.snapshot(capture, 1)
        for event in run["relay_events"]:
            if event["event"] == "native_reply" and event["status"] == 3 and event["request_id"] > 0:
                event["extra"] = 1
            elif event["event"] == "checkpoint_validated" and event["request_id"] > 0:
                event["capture"] = copy.deepcopy(run["captures"][event["request_id"] - 1])
        self.bind(run)
        self.assertEqual(driver.validate_observation_ledger(run, directory=self.directory),
            {10: [], 134: ["font"], 202: []})

    def test_dynamic_checkpoint_cannot_precede_or_equal_accepted_input(self):
        run = copy.deepcopy(self.run)
        step = {"ms": 101, "action": "move", "args": [1, 2]}
        run["input"] = [step]
        run["relay_events"][0]["input"] = [copy.deepcopy(step)]
        self.bind(run)
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_done_completed_steps_must_match_hash_bound_owning_snapshot(self):
        run = copy.deepcopy(self.run)
        done = next(row for row in run["relay_events"] if row["event"] == "native_reply"
            and row["status"] == 3 and row["request_id"] == 1)
        done["extra"] = 1
        self.bind(run)
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)

    def test_ack_mask_status_and_request_identity_forgery_refuse_even_when_hash_bound(self):
        for key, value in (("extra", 0), ("extra", True), ("status", 1), ("request_id", 2)):
            run = copy.deepcopy(self.run)
            ack = next(row for row in run["relay_events"]
                if row["event"] == "native_reply" and row["status"] == 2 and row["request_id"] == 1)
            ack[key] = value
            self.bind(run)
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                driver.validate_observation_ledger(run, directory=self.directory)

    def test_missing_duplicate_or_wrong_owner_capture_refuses(self):
        for mutation in ("missing", "duplicate", "owner"):
            run = copy.deepcopy(self.run)
            if mutation == "missing":
                run["captures"].pop()
            elif mutation == "duplicate":
                run["captures"][2] = copy.deepcopy(run["captures"][1])
            else:
                done = next(row for row in run["relay_events"] if row["event"] == "native_reply"
                    and row["status"] == 3 and row["request_id"] == 1)
                done["request_id"] = 0
            self.bind(run)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                driver.validate_observation_ledger(run, directory=self.directory)

    def test_missing_directory_changed_trace_or_hash_cannot_authorize_ledger(self):
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(self.run)
        run = copy.deepcopy(self.run)
        run["relay_trace_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(run, directory=self.directory)
        self.bind(self.run)
        with (self.directory / "relay.jsonl").open("a") as stream:
            stream.write("{}\n")
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger(self.run, directory=self.directory)

    def test_historical_protocol_absence_keeps_historical_validation(self):
        self.assertIsNone(driver.validate_observation_ledger({"complete": True}))
        with self.assertRaises(ValueError):
            driver.validate_observation_ledger({"observation_protocol": "selective-v2"})



if __name__ == '__main__':
    unittest.main()
