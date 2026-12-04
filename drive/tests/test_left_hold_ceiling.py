"""Real authored preload/SDL transport, never a retail or SDK execution."""
import os
from pathlib import Path
import tempfile
import time
import unittest

from test_relay_transport import RelayProcess, packet


@unittest.skipUnless(os.environ.get('OPENHEILIG_RELAY_PRELOAD_DIR'),
                     'integration owner must provide freshly compiled private relay artifacts')
class LeftHoldCeilingTests(unittest.TestCase):
    def setUp(self):
        root = Path(os.environ['OPENHEILIG_RELAY_PRELOAD_DIR']).resolve().parent
        self.temporary = tempfile.TemporaryDirectory(prefix='left-hold-', dir=root)
        self.addCleanup(self.temporary.cleanup)

    def test_one_hold_can_reaim_then_expires_without_a_future_release_blocking_the_relay(self):
        native = RelayProcess(self, self.temporary.name, consumer='left_hold_probe', left_hold_ms=200)
        native.send(packet(1, 1, steps=[(0, 4, 500, 400)]))
        self.assertEqual(native.reply()[3], 1)
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            if native.input_log.is_file() and 'type=5' in native.input_log.read_text():
                break
            time.sleep(0.002)
        else:
            self.fail('the original ordinary mouse-down was not delivered')
        native.send(packet(2, 1, steps=[(0, 1, 620, 300)]))
        self.assertEqual(native.reply()[3], 1)
        self.assertEqual(native.outcome(), {'mouse_was_down': 1,
                         'mouse_released': 1, 'reaimed_while_down': 1, 'release_events': 0})

    def test_existing_explicit_release_still_ends_a_capped_hold(self):
        native = RelayProcess(self, self.temporary.name, consumer='left_hold_probe', left_hold_ms=1000)
        native.send(packet(1, 1, steps=[(0, 4, 620, 300), (100, 5, 0, 0)]))
        self.assertEqual(native.reply()[3], 1)
        self.assertEqual(native.outcome(), {'mouse_was_down': 1,
                         'mouse_released': 1, 'reaimed_while_down': 1, 'release_events': 1})


if __name__ == '__main__':
    unittest.main()
