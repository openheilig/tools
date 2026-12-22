"""Actual-autopilot synthetic controls; integration owner builds/runs artifacts.

Required OPENHEILIG_SAVE_BOUNDARY_PRELOAD_DIR contains autopilot.so plus
save_boundary_sdl_probe, save_boundary_sdl_probe_no_phase (-DOMIT_CAPTURE_PHASE),
and save_boundary_sdl_probe_no_snapshot (-DOMIT_ROUTE_SNAPSHOT). Compile fixture
executables with -rdynamic -ldl in the same ABI as the authored preload. No
retail/SDK code is linked or executed. The fixture drives time and ownership,
not the production scheduler, wire ACKs, request storage, input queue or pixels.
"""
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import tempfile
import unittest

MAGIC = 0x4F48524C
HEADER = struct.Struct("<6I")
STEP = struct.Struct("<Iiii")
REPLY = struct.Struct("<8I")


def packet(identifier, operation, argument=0, *, mask=0, steps=()):
    count = mask if operation == 4 else len(steps)
    return HEADER.pack(MAGIC, 1, identifier, operation, argument, count) + b"".join(
        STEP.pack(*step) for step in steps)


class CaptureProcess:
    def __init__(self, case, *, mask=0, variant="", relay=True, shots="", observers=None,
                 deadline=100, phase=0):
        self.case = case
        self.temp = tempfile.TemporaryDirectory(
            prefix="save-boundary-authored-", dir=Path(__file__).resolve().parents[4])
        case.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = self.root / "providers.jsonl"
        artifacts = Path(os.environ["OPENHEILIG_SAVE_BOUNDARY_PRELOAD_DIR"])
        request_read, self.request = os.pipe2(os.O_NONBLOCK)
        self.reply_fd, reply_write = os.pipe2(os.O_NONBLOCK)
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(("SACRED_", "BRIDGE_")) and key != "LD_PRELOAD"}
        environment.update(SACRED_SHOT_DIR=str(self.root), SACRED_SHOT=shots)
        if observers is not None:
            environment["SACRED_SHOT_OBSERVERS"] = observers
        if mask & 1:
            environment["SACRED_ROUTE_FONT_TRACE"] = "1"
        if mask & 2:
            environment.update(BRIDGE_SCENE="1", BRIDGE_SCENE_AFTER_MS="0")
        inherited = ()
        if relay:
            environment.update(SACRED_RELAY_FD=str(request_read),
                               SACRED_RELAY_ACK_FD=str(reply_write),
                               SACRED_RELAY_DEADLINE_MS=str(deadline))
            inherited = (request_read, reply_write)
        self.errors = tempfile.TemporaryFile(dir=self.root)
        case.addCleanup(self.errors.close)
        try:
            self.process = subprocess.Popen(
                [str(artifacts / ("save_boundary_sdl_probe" + variant)),
                 str(artifacts / "autopilot.so"), str(self.log)],
                env=environment, pass_fds=inherited, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=self.errors)
        finally:
            os.close(request_read)
            os.close(reply_write)
        case.addCleanup(self.close)
        self.buffer = bytearray()
        self.initial_alive = self.frame(0, phase, drain=False, may_exit=True)
        if relay and self.initial_alive:
            ready = self.reply()
            case.assertEqual(ready[:4], (MAGIC, 1, 0, 0))
            case.assertEqual(ready[5:], (1024, 64, 64))

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        self.process.communicate(timeout=3)
        os.close(self.request)
        os.close(self.reply_fd)

    def frame(self, ms, phase=1, *, drain=True, may_exit=False):
        self.process.stdin.write(f"F {ms} {phase} {int(drain)}\n".encode())
        self.process.stdin.flush()
        self.case.assertTrue(select.select([self.process.stdout], [], [], 3)[0],
                             "authored frame did not complete or refuse")
        line = self.process.stdout.readline()
        if not line and may_exit:
            return False
        self.case.assertEqual(line, b"frame_end\n", self.diagnostics())
        return True

    def diagnostics(self):
        self.errors.seek(0)
        return self.errors.read().decode()

    def send(self, data):
        self.case.assertEqual(os.write(self.request, data), len(data))

    def reply(self):
        while len(self.buffer) < REPLY.size:
            self.case.assertTrue(select.select([self.reply_fd], [], [], 3)[0],
                                 "actual autopilot did not emit its ACK")
            chunk = os.read(self.reply_fd, 4096)
            self.case.assertTrue(chunk, self.diagnostics())
            self.buffer.extend(chunk)
        result = REPLY.unpack(self.buffer[:REPLY.size])
        del self.buffer[:REPLY.size]
        self.case.assertEqual(result[:2], (MAGIC, 1))
        return result

    def rows(self, kind):
        return [row for line in self.log.read_text().splitlines()
                if (row := json.loads(line))["event"] == kind]

    def no_capture(self):
        self.case.assertEqual(self.rows("snapshot"), [])
        self.case.assertEqual(self.rows("pixels"), [])
        self.case.assertEqual(list(self.root.glob("sacred-*.ppm")), [])

    def refused(self, reason, *, identifier=None):
        reply = self.reply()
        self.case.assertEqual((reply[3], reply[5]), (4, reason))
        if identifier is not None:
            self.case.assertEqual(reply[2], identifier)
        self.process.wait(timeout=3)
        self.case.assertEqual(self.process.returncode, 2, self.diagnostics())
        self.no_capture()
        return reply


@unittest.skipUnless(os.environ.get("OPENHEILIG_SAVE_BOUNDARY_PRELOAD_DIR"),
                     "integration owner supplies freshly built authored artifacts")
class SaveBoundaryTransportTests(unittest.TestCase):
    def test_completed_slot_can_wrap_while_other_checkpoints_are_pending(self):
        # Reuse the first slot with a different producer. Its old frame must
        # not leak into the new request or let it jump the remaining queue.
        native = CaptureProcess(self, mask=3, shots=",".join(map(str, range(1, 65))),
                                observers="1" + ",0" * 63)
        native.frame(1)
        native.frame(2)
        self.assertEqual(native.reply()[2:6], (0, 3, 2, 1))
        native.send(packet(1, 4, 61, mask=2))
        native.frame(3)
        self.assertEqual(native.reply()[2:], (1, 2, 3, 65, 65, 2))
        for wanted in range(2, 65):
            if wanted != 2:
                native.frame(wanted + 1)
            done = native.reply()
            self.assertEqual((done[2], done[3], done[5]), (0, 3, wanted))
        native.frame(66)
        native.frame(67)
        self.assertEqual(native.reply()[2:6], (1, 3, 67, 65))
        snapshots = native.rows("snapshot")
        self.assertEqual([s["mask"] for s in snapshots], [1] + [0] * 63 + [2])
        self.assertEqual(native.rows("scene_request")[0]["target"], snapshots[-1]["frame"])
        native.send(packet(2, 3))
        native.frame(68)
        self.assertEqual(native.reply()[2:], (2, 5, 68, 0, 65, 0))

    def test_busy_owner_defers_original_requests_and_windows_until_ready(self):
        # Removing the phase check captures/writes pixels (or arms a window)
        # while the authored Save owner is busy. Every assertion observes the
        # real autopilot's callbacks, PPM output or binary pipe ACKs.
        for mask in (0, 1, 2, 3):
            with self.subTest(mask=mask):
                native = CaptureProcess(self, mask=mask)
                self.assertTrue(native.initial_alive)
                native.send(packet(1, 1, steps=[(0, 6, 105, 31)]))
                native.frame(1, 0, drain=False)
                self.assertEqual(native.reply()[2:4], (1, 1))
                operation = 4 if mask else 2
                native.send(packet(2, operation, 5, mask=mask))
                native.frame(2, 0, drain=False)
                first = native.reply()
                self.assertEqual((first[2], first[3], *first[5:]), (2, 2, 8, 1, mask))
                native.send(packet(3, operation, 6, mask=mask))
                native.frame(3, 0, drain=False)
                second = native.reply()
                self.assertEqual((second[2], second[3], *second[5:]), (3, 2, 10, 2, mask))
                native.frame(10, 0, drain=False)
                native.no_capture()
                native.frame(20, 0)
                native.no_capture()
                self.assertEqual(native.rows("font_request"), [])
                self.assertEqual(native.rows("scene_request"), [])
                self.assertEqual([row["type"] for row in native.rows("input")], [2, 3])
                for ms in (30, 31, 32, 33):
                    native.frame(ms)
                receipts = [native.reply(), native.reply()]
                self.assertEqual([(r[2], r[3], r[5], r[7]) for r in receipts],
                                 [(2, 3, 8, 1), (3, 3, 10, 1)])
                self.assertLess(receipts[0][6], receipts[1][6])
                snapshots = native.rows("snapshot")
                self.assertEqual([r["wanted"] for r in snapshots], [8, 10])
                self.assertEqual([r["frame"] for r in snapshots], [r[6] for r in receipts])
                self.assertEqual([(r["completed"], r["queued"], r["delivered"], r["mask"], r["phase"])
                                  for r in snapshots], [(1, 2, 2, mask, 1)] * 2)
                self.assertEqual([r["frame"] for r in native.rows("pixels")],
                                 [r["frame"] for r in snapshots])
                for wanted, snapshot in zip((8, 10), snapshots):
                    ppm = (native.root / f"sacred-{wanted}.ppm").read_bytes()
                    header = b"P6\n1024 768\n255\n"
                    self.assertTrue(ppm.startswith(header))
                    self.assertEqual(ppm[len(header):], bytes([snapshot["frame"]]) * (1024 * 768 * 3))
                for kind in ("font_request", "scene_request"):
                    requests = native.rows(kind)
                    enabled = mask & (1 if kind == "font_request" else 2)
                    self.assertEqual(len(requests), 2 if enabled else 0)
                    for request, snapshot in zip(requests, snapshots):
                        self.assertEqual(request["phase"], 1)
                        self.assertEqual(request["target"], request["frame"] + 1)
                        self.assertEqual(request["target"], snapshot["frame"])
                if mask & 2:
                    self.assertEqual([(r["sequence"], r["wanted"], r["token"])
                                      for r in native.rows("scene_request")],
                                     [(1, 8, "shot-8"), (2, 10, "shot-10")])
                    self.assertEqual([r["frame"] for r in native.rows("scene_end")],
                                     [r["frame"] for r in snapshots])
                if mask & 1:
                    self.assertEqual(native.rows("font_window")[0],
                                     {"event": "font_window", "frame": 1, "cold": 1, "phase": 0})
                native.send(packet(4, 3))
                native.frame(34)
                self.assertEqual(native.reply()[2:4], (4, 5))

    def test_ready_window_still_waits_for_actual_input_queue_drain(self):
        native = CaptureProcess(self, mask=3, phase=1)
        native.send(packet(1, 1, steps=[(0, 6, 105, 31)]) + packet(2, 4, 2, mask=3))
        native.frame(1, drain=False)
        self.assertEqual(native.reply()[3], 1)
        accepted = native.reply()
        self.assertEqual(accepted[5], 4)
        native.frame(10, drain=False)
        native.no_capture()
        self.assertEqual(native.rows("font_request"), [])
        self.assertEqual(native.rows("scene_request"), [])
        native.frame(11)
        native.no_capture()
        native.frame(12)
        receipt = native.reply()
        self.assertEqual((receipt[2], receipt[3], receipt[5]), (2, 3, 4))
        self.assertEqual(native.rows("snapshot")[0]["delivered"], 2)

    def test_permanently_busy_owner_hits_unchanged_finite_deadline(self):
        native = CaptureProcess(self, mask=3, deadline=40)
        native.send(packet(1, 4, 2, mask=3))
        native.frame(1, 0)
        self.assertEqual(native.reply()[3], 2)
        for ms in (10, 20, 39):
            native.frame(ms, 0)
            native.no_capture()
        self.assertEqual(native.rows("font_request"), [])
        self.assertEqual(native.rows("scene_request"), [])
        self.assertFalse(native.frame(40, 0, may_exit=True))
        refusal = native.refused(6)
        self.assertEqual(refusal[4], 40)

    def test_negative_readiness_refuses_without_window_or_receipt(self):
        for mask in (0, 3):
            with self.subTest(mask=mask):
                native = CaptureProcess(self, mask=mask)
                native.send(packet(1, 4 if mask else 2, 2, mask=mask))
                native.frame(1, 0)
                self.assertEqual(native.reply()[3], 2)
                self.assertFalse(native.frame(10, -1, may_exit=True))
                native.refused(8, identifier=1)
                self.assertEqual(native.rows("font_request"), [])
                self.assertEqual(native.rows("scene_request"), [])

    def test_missing_readiness_provider_is_fail_closed_not_ordinary_capture(self):
        native = CaptureProcess(self, variant="_no_phase", relay=False, shots="0", phase=1)
        self.assertFalse(native.initial_alive)
        native.process.wait(timeout=3)
        self.assertEqual(native.process.returncode, 2)
        native.no_capture()

    def test_renderer_without_snapshot_provider_keeps_ordinary_pixel_capture(self):
        native = CaptureProcess(self, variant="_no_snapshot", relay=False, shots="0", phase=1)
        self.assertTrue(native.initial_alive)
        self.assertEqual(native.rows("snapshot"), [])
        self.assertEqual(len(native.rows("pixels")), 1)
        self.assertTrue((native.root / "sacred-0.ppm").exists())

    def test_armed_exact_window_refuses_busy_or_negative_frame_without_rearming(self):
        for phase in (0, -1):
            for mask in (1, 2, 3):
                with self.subTest(phase=phase, mask=mask):
                    native = CaptureProcess(self, mask=mask, phase=1)
                    native.send(packet(1, 4, 2, mask=mask))
                    native.frame(1)
                    self.assertEqual(native.reply()[3], 2)
                    native.frame(10)
                    native.no_capture()
                    self.assertFalse(native.frame(11, phase, may_exit=True))
                    native.refused(8, identifier=1)
                    for kind, bit in (("font_request", 1), ("scene_request", 2)):
                        requests = native.rows(kind)
                        self.assertEqual(len(requests), 1 if mask & bit else 0)
                        if requests:
                            self.assertEqual((requests[0]["frame"], requests[0]["target"]), (3, 4))

    def test_cold_font_frame_one_and_first_exact_future_window_are_preserved(self):
        native = CaptureProcess(self, mask=1, relay=False, shots="0,1", observers="0,1", phase=1)
        native.no_capture()
        self.assertEqual([r["frame"] for r in native.rows("font_window")], [1])
        native.frame(1)
        self.assertEqual([(r["wanted"], r["frame"], r["mask"]) for r in native.rows("snapshot")], [(0, 2, 0)])
        native.frame(2)
        self.assertEqual([(r["frame"], r["target"]) for r in native.rows("font_request")], [(3, 4)])
        native.frame(3)
        self.assertEqual([(r["wanted"], r["frame"], r["mask"]) for r in native.rows("snapshot")],
                         [(0, 2, 0), (1, 4, 1)])
        self.assertEqual([r["frame"] for r in native.rows("font_window")], [1, 4])

    def test_busy_wait_does_not_reclaim_or_expand_capture_budget(self):
        native = CaptureProcess(self, deadline=1000)
        for identifier in range(1, 65):
            native.send(packet(identifier, 2, 100))
            native.frame(identifier, 0)
            accepted = native.reply()
            self.assertEqual((accepted[2], accepted[3], accepted[6]), (identifier, 2, identifier))
        native.frame(200, 0)
        native.no_capture()
        native.send(packet(65, 2, 101))
        self.assertFalse(native.frame(201, 0, may_exit=True))
        native.refused(4, identifier=65)

    def test_unknown_or_disabled_mask_still_refuses_before_provider_requests(self):
        for mask, reason in ((4, 3), (1, 8), (2, 8)):
            with self.subTest(mask=mask):
                native = CaptureProcess(self)
                native.send(packet(1, 4, 2, mask=mask))
                self.assertFalse(native.frame(1, 0, may_exit=True))
                native.refused(reason, identifier=1)
                self.assertEqual(native.rows("font_request"), [])
                self.assertEqual(native.rows("scene_request"), [])


if __name__ == "__main__":
    unittest.main()
