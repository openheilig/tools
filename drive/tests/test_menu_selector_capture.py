"""Menu witness guards; these tests never start the retail executable."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('menu_selector_capture', Path(__file__).resolve().parents[1] / 'menu_selector_capture.py')
menu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(menu)


class MenuCaptureTests(unittest.TestCase):
    def test_only_the_reviewed_next_menu_action_is_accepted(self):
        expected = {'reviewed_by': 'Main', 'next': 'underworld-selected', 'prior_frame_sha256': 'a' * 64}
        self.assertTrue(menu.approve(expected, 'underworld-selected', 'a' * 64))
        for change in ({'next': 'start-game'}, {'next': 'underworld-hover'},
                       {'prior_frame_sha256': 'b' * 64}, {'x': 605, 'y': 715}):
            with self.assertRaisesRegex(ValueError, 'menu approval'):
                menu.approve(expected | change, 'underworld-selected', 'a' * 64)
        with self.assertRaisesRegex(ValueError, 'reviewed selector state'):
            menu.series({}, Path('/nonexistent'), 'start-game')

    def test_lost_or_widened_approval_cannot_consume_a_claim(self):
        qual = {'kind': menu.KIND, 'executed': False, 'offline_controls': True}
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / 'qualification.json'
            a.write_text(json.dumps(qual))
            digest = menu.sha(a)
            review = {'kind': menu.KIND, 'reviewed_by': 'Main',
                      'qualification_sha256': digest, 'scope': menu.SCOPE}
            menu.verify_review(review, digest)
            for change in ({'scope': 'full-game'}, {'qualification_sha256': 'b' * 64}):
                with self.assertRaisesRegex(ValueError, 'menu-only review'):
                    menu.verify_review(review | change, digest)
            claim = Path(tmp) / 'claim.json'
            menu.claim_once(claim, digest)
            with self.assertRaises(FileExistsError):
                menu.claim_once(claim, 'b' * 64)
            self.assertEqual(json.loads(claim.read_text())['qualification_sha256'], digest)

    def test_admission_rejects_live_gameplay_release_and_other_permits(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / 'state.json'
            ok = {'native_launches_paused': True, 'release': None,
                  'source_writer_acquisition': None, 'provider_metadata_acquisition': None}
            with patch.object(menu, 'WORKLIST', state):
                state.write_text(json.dumps({'workflow_control': ok}))
                menu.current_pause()
                for change in ({'native_launches_paused': False}, {'release': {}},
                               {'provider_metadata_acquisition': {}}):
                    state.write_text(json.dumps({'workflow_control': ok | change}))
                    with self.assertRaisesRegex(ValueError, 'separate from gameplay'):
                        menu.current_pause()


if __name__ == '__main__':
    unittest.main()
