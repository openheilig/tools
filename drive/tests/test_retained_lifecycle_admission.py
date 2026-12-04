"""Synthetic lifetime/source records; no retail assets or native execution."""
import copy
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from PIL import Image

MODULE = Path(__file__).resolve().parents[1] / 'native_route.py'
spec = importlib.util.spec_from_file_location('retained_lifecycle_route', MODULE)
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)
MANAGER, VECTOR, ADDRESS, REF, TYPE, GENERATION = 0x30001000, 0x30002000, 0x30004000, 2, 313, 7


def fixture_state():
    proof = {'manager': MANAGER, 'ref': REF, 'address': ADDRESS, 'type': TYPE,
             'generation_byte56': GENERATION, 'lookup_call_id': 10, 'lookup_enter_serial': 10,
             'd0_call_id': 20, 'd0_enter_serial': 20, 'd0_return_serial': 21,
             'lookup_return_serial': 30, 'frame': 5, 'lookup_source_pc': 0x8112776,
             'd0_source_pc': 0x816c05c, 'lookup_return_pc': 0x81127b1,
             'd0_return_pc': 0x816c0ed, 'lookup_caller_pc': 0x8111942,
             'd0_caller_pc': 0x81127ae, 'slot_address': VECTOR + REF * 4, 'slot_value': 0}
    retained = {'ref': REF, 'bound_address': ADDRESS, 'bound_type': TYPE,
                'bound_generation': GENERATION, 'first_seen_ms': 0, 'first_seen_frame': 1,
                'identity_match': False, 'actor': None, 'retired': True, 'retirement': proof,
                'current_slot_address': VECTOR + REF * 4, 'current_slot_value': 0}
    context = {'mode': 'unmodified', 'clock_precision_requested': False,
               'corrected_oracle': False, 'original_file_mutated': False,
               'clock_epoch_changed': False, 'game_owned_targets': []}
    return {'schema': 2, 'valid': True, 'qualified': True, 'stable_roots': True,
            'wanted_ms': 1, 'actual_ms': 2, 'frame': 10, 'manager': MANAGER, 'object_count': 4,
            'oracle_context': context, 'item_census': {'complete': True},
            'hero_raw_stats': {'level': 1, 'xp': 0, 'currency': 0, 'hp_cached': 20,
                               'hp_max': 20, 'hp_live': 19, 'alive_predicate': True},
            'input': {'completed_steps': 0, 'queued_events': 0, 'delivered_events': 0},
            'death_callbacks': [],
            'tot1_actors': {'lifecycle_schema': 1, 'manager': MANAGER,
                            'ref_vector': [VECTOR, VECTOR + 16, VECTOR + 16],
                            'source_serial': 40, 'capture_cap': 64, 'overflow': False,
                            'origin_completeness': 'unknown', 'actors': [retained]}}


def source_rows():
    raw = bytearray(1280)
    struct.pack_into('<II', raw, 12, REF, TYPE)
    raw[56] = GENERATION
    before = {'available': True, 'issues': 0, 'address': ADDRESS, 'ref': REF, 'type': TYPE,
              'generation_byte56': GENERATION, 'raw_length': 1280, 'raw_hex': raw.hex(),
              'identity_basis': 'live_manager_roundtrip'}
    dying = {**before, 'identity_basis': 'deleting_entry_pointer_header'}
    unavailable = {'available': False, 'issues': 8, 'address': ADDRESS, 'ref': REF, 'type': TYPE}
    rows = []
    for kind, phase, serial, call, parent, pc, caller, args, obj in (
        ('lookup_retire', 'enter', 10, 10, 0, 0x8112776, 0x8111942, [MANAGER, REF], before),
        ('creature_D0', 'enter', 20, 20, 10, 0x816c05c, 0x81127ae, [ADDRESS], dying),
        ('creature_D0', 'return', 21, 20, 10, 0x816c0ed, 0x81127ae, [ADDRESS], unavailable),
        ('lookup_retire', 'return', 30, 10, 0, 0x81127b1, 0x8111942, [MANAGER, REF], {})):
        rows.append({'event': 'gameplay_observation', 'kind': kind, 'phase': phase,
                     'serial': serial, 'call_id': call, 'parent_call_id': parent,
                     'source_pc': pc, 'caller_pc': caller, 'args_u32': args, 'frame': 5,
                     'exactframe': True, 'issues': 0, 'objects': [copy.deepcopy(obj)]})
    return rows


class RetainedCaptureAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=MODULE.parents[3], prefix='authored-retained-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        Image.new('RGB', (1024, 768)).save(self.root / 'sacred-1.ppm')

    def capture(self, state):
        (self.root / 'sacred-1.png').unlink(missing_ok=True)
        (self.root / 'state-1.json').write_text(json.dumps(state))
        return route.validate_capture(self.root, 1, [], 0, state['oracle_context'])

    def reject(self, state):
        with self.assertRaises(ValueError):
            self.capture(state)
        self.assertFalse((self.root / 'sacred-1.png').exists(), 'invalid lifetime must not publish a guarded image')

    def test_retired_actor_is_historical_not_a_live_target(self):
        capture, state = self.capture(fixture_state())
        self.assertEqual(capture['frame'], 10)
        actor = state['tot1_actors']['actors'][0]
        self.assertIs(actor['identity_match'], False)
        self.assertIsNone(actor['actor'])

    def test_missing_retirement_proof_cannot_authorize_disappearance(self):
        state = fixture_state()
        del state['tot1_actors']['actors'][0]['retirement']
        self.reject(state)

    def test_proof_cannot_be_rebound_to_another_lifetime(self):
        for field, value in (('manager', MANAGER + 4), ('ref', 3), ('address', ADDRESS + 4),
                             ('type', TYPE + 1), ('generation_byte56', GENERATION + 1)):
            with self.subTest(field=field):
                state = fixture_state()
                state['tot1_actors']['actors'][0]['retirement'][field] = value
                self.reject(state)

    def test_reused_or_unrelated_slot_still_refuses(self):
        for field, value in (('current_slot_value', ADDRESS), ('current_slot_address', VECTOR + 12)):
            with self.subTest(field=field):
                state = fixture_state()
                state['tot1_actors']['actors'][0][field] = value
                self.reject(state)

    def test_retirement_cannot_masquerade_as_a_current_actor(self):
        state = fixture_state()
        actor = state['tot1_actors']['actors'][0]
        actor.update(identity_match=True, actor={'address': ADDRESS, 'ref': REF, 'type': TYPE})
        self.reject(state)
        state = fixture_state()
        state['death_callbacks'] = [{'ref': REF}]
        self.reject(state)

    def test_incomplete_or_wrong_original_return_is_refused(self):
        for field, value in (('d0_return_serial', 20), ('lookup_return_serial', 21),
                             ('d0_caller_pc', 0x81127aa), ('lookup_return_pc', 0x81127b2)):
            with self.subTest(field=field):
                state = fixture_state()
                state['tot1_actors']['actors'][0]['retirement'][field] = value
                self.reject(state)

    def test_future_or_untyped_proof_has_no_current_authority(self):
        for field, value in (('frame', 11), ('lookup_return_serial', 41), ('generation_byte56', True)):
            with self.subTest(field=field):
                state = fixture_state()
                state['tot1_actors']['actors'][0]['retirement'][field] = value
                self.reject(state)

    def test_schema_and_duplicate_ref_forgery_are_refused(self):
        state = fixture_state()
        del state['tot1_actors']['lifecycle_schema']
        self.reject(state)
        state = fixture_state()
        state['tot1_actors']['actors'] *= 2
        self.reject(state)


class RetainedSourceJoinTests(unittest.TestCase):
    def test_complete_original_ancestry_and_predelete_header_are_joined(self):
        proofs = route.validate_retirement_source_joins([fixture_state()], source_rows())
        self.assertEqual([(p['ref'], p['lookup_call_id'], p['d0_call_id']) for p in proofs], [(2, 10, 20)])

    def test_missing_crossed_or_refused_source_never_becomes_retirement(self):
        for change in ('missing_return', 'wrong_parent', 'wrong_generation', 'source_issue', 'unframed'):
            with self.subTest(change=change):
                rows = source_rows()
                if change == 'missing_return':
                    del rows[2]
                elif change == 'wrong_parent':
                    rows[1]['parent_call_id'] = 9
                elif change == 'wrong_generation':
                    rows[1]['objects'][0]['generation_byte56'] = 8
                elif change == 'source_issue':
                    rows[2]['issues'] = 2
                else:
                    rows[3]['exactframe'] = False
                with self.assertRaises(ValueError):
                    route.validate_retirement_source_joins([fixture_state()], rows)


if __name__ == '__main__':
    unittest.main()
