"""Authored controls for the bounded chapel comparison; never launch retail."""
import importlib.util
import tempfile
from pathlib import Path
import unittest
from concurrent.futures import ThreadPoolExecutor

source = Path(__file__).resolve().parents[1] / 'chest_pickup_capture.py'
spec = importlib.util.spec_from_file_location('chest_pickup_capture', source)
chest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chest)


class ChestComparisonTests(unittest.TestCase):
    def test_only_a_review_of_the_current_chest_frame_can_click(self):
        review = {'role': 'chest', 'frame_sha256': 'a' * 64, 'action': ['click', 280, 300]}
        self.assertEqual(chest.review_input('chest', 'a' * 64, review), '0 click 280 300')
        for invalid in ({**review, 'frame_sha256': 'b' * 64}, {**review, 'role': 'item'},
                        {**review, 'action': ['key', 27, 9]}, {**review, 'action': ['click', 15, 700]},
                        {**review, 'action': ['click', True, 300]}, {**review, 'extra': False}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                chest.review_input('chest', 'a' * 64, invalid)

    def test_optional_help_is_only_available_after_dream(self):
        review = {'role': 'post_dream', 'frame_sha256': 'a' * 64, 'action': ['help', 512, 650]}
        self.assertEqual(chest.review_input('post_dream', 'a' * 64, review), '0 click 512 650')
        with self.assertRaises(ValueError):
            chest.review_input('chest', 'a' * 64, {**review, 'role': 'chest'})

    def test_unrelated_ground_rows_and_old_inventory_are_not_chest_loot(self):
        def item(ref, cell, ground, owner=0):
            return {'ref': ref, 'type': 2149, 'ground_candidate': ground, 'inventory_owner480': owner,
                    'position': dict(zip(('cell_x', 'cell_y'), cell))}
        rows = [item(10, (3232, 2512), True), item(11, (3234, 2512), True),
                item(12, (3300, 2570), True), item(13, (0, 0), False, 1)]
        state = {'item_census': {'complete': True, 'items': rows}}
        self.assertEqual(chest.new_chapel_loot(state, {10}), {11})
        state['item_census']['complete'] = False
        with self.assertRaises(ValueError):
            chest.new_chapel_loot(state, {10})

    def test_one_claim_only_in_concurrent_hosts(self):
        with tempfile.TemporaryDirectory(dir=chest.ROOT / 'tmp') as tmp:
            path = Path(tmp) / 'claim.json'
            def claim(i):
                try:
                    chest.claim_once(path, {'fixture': i})
                    return i
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=8) as pool:
                observed = [row for row in pool.map(claim, range(8)) if row is not None]
            self.assertEqual(len(observed), 1)
            with self.assertRaises(FileExistsError):
                chest.claim_once(path, {'fixture': 'no retry'})
