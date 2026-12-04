"""Behavioral controls for the actual authored preload and SDL consumer.

The integration owner builds autopilot.so and relay_sdl_probe in the private
OPENHEILIG_RELAY_PRELOAD_DIR before invoking these tests. No retail data needed.
"""
import json
import importlib.util
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile
import time
import unittest

MAGIC = 0x4F48524C
HEADER = struct.Struct("<6I")
STEP = struct.Struct("<Iiii")
REPLY = struct.Struct("<8I")


def packet(identifier, operation, argument=0, steps=(), *, observer_mask=0):
    count = observer_mask if operation == 4 else len(steps)
    return HEADER.pack(MAGIC, 1, identifier, operation, argument, count) + b"".join(
        STEP.pack(*step) for step in steps)


class RelayProcess:
    def __init__(self, testcase, directory, *, static="", static_shots="",
                 deadline=3000, relay=True, invalid_request_fd=False,
                 reply_mode="normal", static_observers=None,
                 consumer="relay_sdl_probe", left_hold_ms=None):
        self.testcase = testcase
        self.root = Path(directory)
        self.input_log = self.root / "input.tsv"
        preload = Path(os.environ["OPENHEILIG_RELAY_PRELOAD_DIR"])
        request_read, self.request_write = os.pipe2(os.O_NONBLOCK)
        self.reply_read, reply_write = os.pipe2(os.O_NONBLOCK)
        if invalid_request_fd:
            os.set_blocking(request_read, True)
        if reply_mode == "closed":
            os.close(self.reply_read)
            self.reply_read = -1
        elif reply_mode == "full":
            while True:
                try:
                    os.write(reply_write, b"x" * 4096)
                except BlockingIOError:
                    break
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("SACRED_") and key != "LD_PRELOAD"}
        environment.update(SACRED_AUTO=static, SACRED_INPUT_LOG=str(self.input_log),
                           SACRED_SHOT_DIR=str(self.root), SACRED_SHOT=static_shots)
        if static_observers is not None:
            environment["SACRED_SHOT_OBSERVERS"] = static_observers
        if left_hold_ms is not None:
            environment["SACRED_MOUSE_HOLD_MAX_MS"] = str(left_hold_ms)
        inherited = ()
        if relay:
            environment.update(SACRED_RELAY_FD=str(request_read),
                               SACRED_RELAY_ACK_FD=str(reply_write),
                               SACRED_RELAY_DEADLINE_MS=str(deadline))
            inherited = (request_read, reply_write)
        self.stdout = tempfile.TemporaryFile(dir=self.root)
        self.stderr = tempfile.TemporaryFile(dir=self.root)
        testcase.addCleanup(self.stdout.close)
        testcase.addCleanup(self.stderr.close)
        try:
            self.process = subprocess.Popen(
                [str(preload / consumer), str(preload / "autopilot.so")],
                env=environment, pass_fds=inherited, stdout=self.stdout,
                stderr=self.stderr)
        finally:
            os.close(request_read)
            os.close(reply_write)
        testcase.addCleanup(self.close)
        self.buffer = bytearray()
        if relay and not invalid_request_fd and reply_mode == "normal":
            ready = self.reply()
            testcase.assertEqual(ready[:4], (MAGIC, 1, 0, 0))
            testcase.assertEqual(ready[5:], (1024, 64, 64))

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.communicate(timeout=3)
        for descriptor in (self.request_write, self.reply_read):
            try:
                os.close(descriptor)
            except OSError:
                pass

    def send(self, data, *, fragmented=False):
        fragments = [data[index:index + 3] for index in range(0, len(data), 3)] if fragmented else [data]
        for fragment in fragments:
            self.testcase.assertEqual(os.write(self.request_write, fragment), len(fragment))
            if fragmented:
                time.sleep(0.002)

    def reply(self, timeout=2):
        deadline = time.monotonic() + timeout
        while len(self.buffer) < REPLY.size:
            remaining = deadline - time.monotonic()
            self.testcase.assertGreater(remaining, 0, "native relay reply timed out")
            self.testcase.assertTrue(select.select([self.reply_read], [], [], remaining)[0],
                                     "native relay reply timed out")
            chunk = os.read(self.reply_read, 4096)
            self.testcase.assertTrue(chunk, "native relay ended without its wire reply")
            self.buffer.extend(chunk)
        result = REPLY.unpack(self.buffer[:REPLY.size])
        del self.buffer[:REPLY.size]
        self.testcase.assertEqual(result[:2], (MAGIC, 1))
        return result

    def outcome(self):
        self.process.communicate(timeout=3)
        self.stdout.seek(0)
        self.stderr.seek(0)
        self.testcase.assertEqual(self.process.returncode, 0, self.stderr.read().decode())
        return json.loads(self.stdout.read())

    def refused(self, data, reason):
        self.send(data)
        reply = self.reply()
        self.testcase.assertEqual((reply[3], reply[5]), (4, reason))
        self.process.communicate(timeout=3)
        self.testcase.assertEqual(self.process.returncode, 2)
        return reply


@unittest.skipUnless(os.environ.get("OPENHEILIG_RELAY_PRELOAD_DIR"),
                     "integration owner must provide freshly compiled private relay artifacts")
class RelayTransportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="native-relay-")
        self.addCleanup(self.temp.cleanup)

    def launch(self, **options):
        return RelayProcess(self, self.temp.name, **options)

    def test_driver_live_key_batch_reaches_real_sdl_consumer(self):
        spec = importlib.util.spec_from_file_location(
            "relay_producer", Path(__file__).parents[1] / "native_route.py")
        driver = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(driver)
        session = driver.RelaySession(
            Path(self.temp.name), [{"ms": 0, "action": "move", "args": [0, 0]}],
            [2000], 3000, False)
        self.addCleanup(session.close)
        preload = Path(os.environ["OPENHEILIG_RELAY_PRELOAD_DIR"])
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("SACRED_") and key != "LD_PRELOAD"}
        environment.update(session.environment(), SACRED_AUTO="0 move 0 0",
                           SACRED_SHOT="2000", SACRED_SHOT_DIR=self.temp.name)
        process = subprocess.Popen(
            [str(preload / "relay_sdl_probe"), str(preload / "autopilot.so")],
            env=environment, pass_fds=(session.request_read, session.ack_write),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True)
        self.addCleanup(driver.stop_owned, process)
        session.release_game_ends()
        ready_by = time.monotonic() + 2
        while not session.ready and time.monotonic() < ready_by:
            if select.select([session.ack_read], [], [], 0.05)[0]:
                session.read_replies()
        self.assertTrue(session.ready, "live native transport did not become ready")
        session.command(b'{"input":"0 key 105 31"}')
        session.flush()
        accepted_by = time.monotonic() + 2
        while session.pending and time.monotonic() < accepted_by:
            if select.select([session.ack_read], [], [], 0.05)[0]:
                session.read_replies()
        self.assertIsNone(session.pending)
        observed, diagnostics = process.communicate(timeout=3)
        self.assertEqual(process.returncode, 0, diagnostics)
        self.assertEqual(json.loads(observed),
                         {"key_press_polled": 1, "key_release_polled": 1,
                          "keydown_event": 1, "keyup_event": 1})

    def test_fragmented_live_key_reaches_polled_state_and_sdl_events(self):
        native = self.launch()
        native.send(packet(1, 1, steps=[(0, 6, 105, 31)]), fragmented=True)
        accepted = native.reply()
        self.assertEqual((accepted[2], accepted[3], *accepted[5:]), (1, 1, 0, 1, 1))
        self.assertGreater(accepted[4], 0)
        self.assertEqual(native.outcome(), {"key_press_polled": 1, "key_release_polled": 1,
                                            "keydown_event": 1, "keyup_event": 1})

    def test_default_static_key_remains_observable_without_relay(self):
        native = self.launch(relay=False, static="0 key 105 31")
        self.assertEqual(native.outcome(), {"key_press_polled": 1, "key_release_polled": 1,
                                            "keydown_event": 1, "keyup_event": 1})

    def test_malformed_later_step_refuses_entire_batch(self):
        native = self.launch()
        reply = native.refused(packet(1, 1, steps=[(0, 6, 105, 31), (0, 99, 0, 0)]), 3)
        self.assertEqual(reply[6], 1)
        self.assertNotIn("synthetic-", native.input_log.read_text())

    def test_sequence_and_ordering_are_enforced(self):
        for data, reason in [(packet(2, 1, steps=[(0, 6, 105, 31)]), 2),
                             (packet(1, 1, steps=[(20, 6, 105, 31), (10, 1, 2, 3)]), 6)]:
            with self.subTest(reason=reason):
                native = self.launch()
                native.refused(data, reason)
                self.assertNotIn("synthetic-", native.input_log.read_text())

    def test_native_argument_ranges_are_not_weaker_than_script_parser(self):
        for step in [(0, 1, 32768, 0), (0, 6, 512, 31), (0, 7, 105, 256),
                     (0, 8, 105, 1), (0, 5, 0, 1), (0, 9, 3, 1), (0, 9, 4, 65)]:
            with self.subTest(step=step):
                self.launch().refused(packet(1, 1, steps=[step]), 3)

    def test_whole_batch_event_budget_and_batch_capacity(self):
        self.launch().refused(packet(1, 1, steps=[(0, 9, 4, 64)] * 4), 4)
        self.launch().refused(packet(1, 1, steps=[(0, 1, 1, 1)] * 65), 4)

    def test_int32_and_owned_deadline_bound_scheduling(self):
        for delay in (0x7FFFFFFF, 0xFFFFFFFF, 3000):
            with self.subTest(delay=delay):
                self.launch().refused(packet(1, 1, steps=[(delay, 6, 105, 31)]), 6)
        self.launch().refused(packet(1, 2, 0x7FFFFFFF), 6)

    def test_pending_input_blocks_new_batch_and_early_checkpoint(self):
        for operation in (1, 2):
            with self.subTest(operation=operation):
                native = self.launch()
                native.send(packet(1, 1, steps=[(700, 6, 105, 31)]))
                self.assertEqual(native.reply()[3], 1)
                data = packet(2, 1, steps=[(0, 6, 105, 31)]) if operation == 1 else packet(2, 2, 0)
                native.refused(data, 5 if operation == 1 else 6)

    def test_checkpoints_strictly_increase_and_shot_capacity_is_bounded(self):
        native = self.launch()
        native.send(packet(1, 2, 900))
        self.assertEqual(native.reply()[3], 2)
        native.refused(packet(2, 2, 0), 6)
        native = self.launch()
        for identifier in range(1, 65):
            native.send(packet(identifier, 2, 900 + identifier * 5))
            accepted = native.reply()
            self.assertEqual((accepted[3], accepted[6]), (2, identifier))
        native.refused(packet(65, 2, 1250), 4)

    def test_total_step_capacity_survives_multiple_drained_batches(self):
        native = self.launch()
        for identifier in range(1, 17):
            native.send(packet(identifier, 1, steps=[(0, 1, 20, 30)] * 64))
            accepted = native.reply()
            self.assertEqual((accepted[3], accepted[5], accepted[7]),
                             (1, (identifier - 1) * 64, identifier * 64))
            drained_by = time.monotonic() + 0.5
            while native.input_log.read_text().count("\tsynthetic-event\t") < identifier * 64:
                self.assertLess(time.monotonic(), drained_by, "real SDL consumer failed to drain batch")
                time.sleep(0.002)
        native.refused(packet(17, 1, steps=[(0, 6, 105, 31)]), 4)

    def test_finish_requires_completed_final_checkpoint(self):
        self.launch().refused(packet(1, 3), 5)
        native = self.launch()
        native.send(packet(1, 2, 900))
        self.assertEqual(native.reply()[3], 2)
        native.refused(packet(2, 3), 5)

    def test_truncated_channel_has_explicit_error(self):
        native = self.launch()
        native.send(packet(1, 1, steps=[(0, 6, 105, 31)])[:-1])
        os.close(native.request_write)
        native.request_write = -1
        reply = native.reply()
        self.assertEqual((reply[2], reply[3], reply[5]), (1, 4, 7))
        native.process.communicate(timeout=3)
        self.assertEqual(native.process.returncode, 2)
        self.assertNotIn("synthetic-", native.input_log.read_text())

    def test_bad_headers_are_refused_before_input(self):
        for header in [(0, 1, 1, 1, 0, 1), (MAGIC, 2, 1, 1, 0, 1),
                       (MAGIC, 1, 1, 10, 0, 0), (MAGIC, 1, 1, 1, 1, 1)]:
            with self.subTest(header=header):
                self.launch().refused(HEADER.pack(*header), 1)

    def test_ready_accounts_for_preinitialized_static_shots(self):
        native = self.launch(static_shots=",".join(["1000"] * 64))
        native.refused(packet(1, 2, 1200), 4)

    def test_unavailable_capture_reports_failure_not_done(self):
        native = self.launch()
        native.send(packet(1, 2, 10))
        self.assertEqual(native.reply()[3], 2)
        failure = native.reply()
        self.assertEqual((failure[2], failure[3], failure[5]), (1, 4, 8))
        native.process.communicate(timeout=3)
        self.assertEqual(native.process.returncode, 2)
        native = self.launch(static_shots="10")
        failure = native.reply()
        self.assertEqual((failure[2], failure[3], failure[5]), (0, 4, 8))
        native.process.communicate(timeout=3)
        self.assertEqual(native.process.returncode, 2)

    def test_selective_disabled_channels_refuse_before_capture_or_input(self):
        for mask in (1, 2, 3):
            with self.subTest(mask=mask):
                native = self.launch()
                failure = native.refused(packet(1, 4, 100, observer_mask=mask), 8)
                self.assertEqual(failure[6], mask)
                self.assertFalse(list(native.root.glob("sacred-*.ppm")))
                self.assertNotIn("synthetic-", native.input_log.read_text())

    def test_selective_unknown_or_zero_mask_and_ordinary_mask_smuggling_refuse(self):
        for operation, mask in ((4, 0), (4, 4), (4, 0xffffffff), (2, 1)):
            with self.subTest(operation=operation, mask=mask):
                native = self.launch()
                data = HEADER.pack(MAGIC, 1, 1, operation, 100, mask)
                native.send(data)
                failure = native.reply()
                self.assertEqual((failure[2], failure[3]), (1, 4))
                native.process.communicate(timeout=3)
                self.assertEqual(native.process.returncode, 2)
                self.assertFalse(list(native.root.glob("sacred-*.ppm")))
                self.assertNotIn("synthetic-", native.input_log.read_text())

    def test_initial_observer_masks_require_exact_canonical_shot_alignment(self):
        for selection in ("", "0", "0,0,0", "00,0", "0,4", "0,", " 0,0", "1,0"):
            with self.subTest(selection=selection):
                native = self.launch(relay=False, static_shots="2000,2100",
                    static_observers=selection)
                native.process.communicate(timeout=3)
                self.assertEqual(native.process.returncode, 2)
                self.assertFalse(list(native.root.glob("sacred-*.ppm")))

    def test_blocking_descriptor_is_explicitly_refused(self):
        native = self.launch(invalid_request_fd=True)
        failure = native.reply()
        self.assertEqual((failure[2], failure[3], failure[5]), (0, 4, 7))
        native.process.communicate(timeout=3)
        self.assertEqual(native.process.returncode, 2)

    def test_closed_or_full_reply_pipe_cannot_hang(self):
        for mode in ("closed", "full"):
            with self.subTest(mode=mode):
                native = self.launch(reply_mode=mode)
                native.process.communicate(timeout=3)
                self.assertEqual(native.process.returncode, 2)


if __name__ == "__main__":
    unittest.main()
