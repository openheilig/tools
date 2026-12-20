import hashlib
import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evidence_progress as ep


class EvidenceTests(unittest.TestCase):
    def test_cumulative_weight_and_review(self):
        rows = [(4, 'reviewed', 17), (3, 'inferred', 3), (None, 'inferred', 80)]
        self.assertEqual(ep.coverage(rows), {'total': 100, 'unknown': 80,
            'supported': [20, 20, 20, 20, 17, 0], 'reviewed': [17, 17, 17, 17, 17, 0]})
        self.assertEqual(ep.percent(0, 0), '—')
        self.assertEqual(ep.percent(0, 25), '0%')
        self.assertNotEqual(ep.percent(1, 15000), '0%')

    def test_graph_snapshot_is_weighted_and_never_rounds_a_gap_to_full(self):
        counts = {'engine': {'current': 1998, 'total': 1999}, 'tools': {'current': 1, 'total': 1},
                  'research': {'current': 2, 'total': 2}}
        note = ep.graft_summary(counts)
        self.assertIn('2,001/2,002', note)
        self.assertNotIn('100%', note)
        counts['engine']['current'] = 1999
        self.assertIn('2,002/2,002 (100%)', ep.graft_summary(counts))
        counts['tools']['total'] = 0
        with self.assertRaises(ValueError):
            ep.graft_summary(counts)

    def test_source_rows_keep_measurement_date_and_require_complete_categories(self):
        graft = dict(date='2026-12-17')
        self.assertEqual(ep.source_rows(graft), [])
        graft.update(source={'verified': 2, 'missing': 1}, source_categories={'document': 3})
        self.assertEqual(ep.source_rows(graft), [
            ('category', 'document', 3, '2026-12-17'),
            ('status', 'missing', 1, '2026-12-17'),
            ('status', 'verified', 2, '2026-12-17')])
        graft['source_categories']['document'] = 1
        with self.assertRaises(ValueError):
            ep.source_rows(graft)
        graft['source'] = {'verified': 2, 'missing': -1}
        with self.assertRaises(ValueError):
            ep.source_rows(graft)

    def test_ordinary_and_qualified_are_not_inferred_from_files(self):
        row = dict(id='arrival', level=3, review='inferred', implementation='engine/a.gd',
                   evidence='engine/results.md', mode='fixture', test='engine/tools/movement_input_check.gd',
                   parity=None, difference=False)
        with self.assertRaises(ValueError):
            ep.admit(row)
        row.update(mode='ordinary', level=4)
        ep.admit(row)
        row.update(level=5, parity='engine/results.md')
        with self.assertRaises(ValueError):
            ep.admit(row)
        row.update(level=None, parity=None)
        ep.admit(row)

    def test_aliases_and_scaffolding_do_not_hide_ordinary_owners(self):
        self.assertEqual(ep.exclusion('x', 30, 'interior_alias'), 'aliases')
        self.assertEqual(ep.exclusion('.open', 6, 'owner'), 'imports/PLT')
        self.assertEqual(ep.exclusion('ctor_003', 17, 'owner'), 'runtime')
        self.assertIsNone(ep.exclusion('sub_8000000', 6, 'owner'))

    def test_reconstruction_keeps_original_and_checks_bound_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / 'evidence/runs/test'
            run.mkdir(parents=True)
            result = run / 'results.json'
            original = 'tmp/lost/report.txt'
            result.write_text(json.dumps([dict(original=original, verdict='partial', limits='no runtime proof',
                                               evidence={'records': 7})]))
            receipt = dict(file='evidence/runs/test/results.json', **{'class': 'armalion-recheck'},
                           sha256=hashlib.sha256(result.read_bytes()).hexdigest())
            queue = {'units': [dict(evidence=[dict(file=original), receipt])]}
            rows = ep.rechecks(root, queue)
            self.assertEqual(rows[0][:2], (original, 'partial'))
            with self.assertRaises(ValueError):
                ep.rechecks(root, {'units': [dict(evidence=[receipt])]})
            result.write_text('[]')
            with self.assertRaises(ValueError):
                ep.rechecks(root, queue)

    def test_port_control_refuses_changed_second_capture(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            run = root / 'evidence/runs/control'
            for repeat in ('a', 'b'):
                frame = run / 'pair' / repeat / 'pose.png'
                frame.parent.mkdir(parents=True)
                frame.write_bytes(b'frame')
                (frame.parent / 'samples.json').write_bytes(b'[]')
            data = json.dumps(dict(scope='port-only', pair='pair', runs=2, paired_frames=1,
                                   commands=1, orientations=1, mesh_directories=1,
                                   hashes={'pose.png': hashlib.sha256(b'frame').hexdigest(),
                                           'samples.json': hashlib.sha256(b'[]').hexdigest()})).encode()
            (run / 'result.json').write_bytes(data)
            item = {'file': 'evidence/runs/control/result.json', 'class': 'armalion-port-control',
                    'sha256': hashlib.sha256(data).hexdigest()}
            queue = {'units': [{'evidence': [item]}]}
            self.assertEqual(ep.port_control(root, queue)['paired_frames'], 1)
            frame.write_bytes(b'drift')
            with self.assertRaisesRegex(ValueError, 'repeat drift'):
                ep.port_control(root, queue)

    def test_original_pointer_keeps_the_mismatch_and_rejects_replaced_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            run = root / 'evidence/runs/comparison'
            claims = root / 'evidence/workflow-reference-20261016/native-launch-claims'
            claims.mkdir(parents=True)
            run.mkdir(parents=True)
            claim = claims / 'start.json'
            claim.write_bytes(b'one-use')
            capture = run / 'walked.png'
            capture.write_bytes(b'original')
            receipt = run / 'comparison.json'
            record = dict(scope='armalion-original-pointer-v1', viewport=[1024, 768], click=[660, 395],
                          hashes={capture.name: hashlib.sha256(capture.read_bytes()).hexdigest()},
                          claims={claim.name: hashlib.sha256(claim.read_bytes()).hexdigest()},
                          observations=[dict(build='december', original_px=[-154, -9], port_px=[-135, -12])])
            def measure(kind='armalion-original-pointer'):
                receipt.write_text(json.dumps(record))
                item = {'class': kind, 'file': str(receipt.relative_to(root)),
                        'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}
                return ep.original_pointer(root, {'units': [{'evidence': [item]}]}, kind)
            self.assertEqual(measure()['observations'][0]['original_px'], [-154, -9])
            capture.write_bytes(b'replaced')
            with self.assertRaisesRegex(ValueError, 'observation drift'):
                measure()
            capture.write_bytes(b'original')
            claim.write_bytes(b'reopened')
            with self.assertRaisesRegex(ValueError, 'observation drift'):
                measure()
            record['hashes'] = {'../walked.png': record['hashes'][capture.name]}
            with self.assertRaisesRegex(ValueError, 'unsafe'):
                measure()
            record['scope'] = 'armalion-held-pointer-v1'
            record['observations'][0]['held_view_dx'] = 0
            with self.assertRaisesRegex(ValueError, 'missing original release'):
                measure('armalion-held-pointer')
            record['scope'] = 'armalion-timed-trajectory-v1'
            with self.assertRaisesRegex(ValueError, 'incomplete trajectory builds or claims'):
                measure('armalion-timed-trajectory')
            record['claims'] = dict.fromkeys(('a', 'b', 'c', 'd'), '0' * 64)
            record['observations'] = [dict(build=b, frames=60, clock_steps=59) for b in ('september', 'december')]
            with self.assertRaisesRegex(ValueError, 'incomplete elapsed trajectory'):
                measure('armalion-timed-trajectory')

    def test_followup_replaces_only_a_partial_verdict_in_totals(self):
        first = [('tmp/a', 'partial'), ('tmp/b', 'open'), ('tmp/c', 'reproduced')]
        updated = ep.recheck_counts(first, [('tmp/a', 'reproduced')])
        self.assertEqual(updated, {'reproduced': 2, 'open': 1})
        for path in ('tmp/b', 'tmp/c', 'tmp/unknown'):
            with self.assertRaises(ValueError):
                ep.recheck_counts(first, [(path, 'reproduced')])

    def test_queue_counts_do_not_inflate_status_totals(self):
        graft = dict(date='2026-12-20', source={'historical': 2}, source_categories={'document': 2},
                     queue=dict(paths=1, review=0, projections=2))
        rows = ep.source_rows(graft)
        self.assertIn(('queue', 'projections', 2, '2026-12-20'), rows)
        self.assertEqual(sum(r[2] for r in rows if r[0] == 'status'), 2)
        graft['queue']['review'] = 2
        with self.assertRaises(ValueError):
            ep.source_rows(graft)

    def test_trend_reports_changed_denominator_and_unknown(self):
        def snapshot(n):
            group = dict(S=ep.coverage([]), bytes=ep.coverage([]),
                         I=ep.coverage([(2, 'inferred', 1), (None, 'inferred', n)]))
            return dict(version=[1, 1+n], date='2026-12-19', digest='abc', topics={}, modes={},
                        links=0, leads=0, branches={}, differences=0, contexts={}, exclusions={},
                        groups=dict.fromkeys(['all', 'unmapped', *ep.SYSTEMS], group))
        report = ep.dashboard([snapshot(0), snapshot(1)])
        self.assertIn('1/2 (50.0%)', report)
        self.assertIn('| all | +0 | +0 | +0 | +0 | +1 | +0 |', report)
        self.assertIn('First baseline', ep.dashboard([snapshot(0)]))
        current = snapshot(1)
        current['graft'] = dict(date='2026-12-17', source={'historical': 3},
                                source_categories={'document': 3}, references=['private-reference'],
                                repositories=dict.fromkeys(('engine', 'tools', 'research'), dict(current=1, total=1)))
        report = ep.dashboard([current])
        self.assertIn('3 source mentions', report)
        self.assertIn('unresolved 0', report)
        self.assertIn('historical 3', report)
        self.assertIn('document 3', report)
        self.assertNotIn('private-reference', report)

    def test_overlapping_studies_count_an_owner_once(self):
        branch = dict(scope='branch', level=5, review='reviewed')
        function = dict(scope='function', level=2, review='reviewed')
        claims = [(1, 'a', branch), (1, 'b', function), (2, 'c', branch)]
        self.assertEqual(ep.primary_claims(claims), {1: function, 2: branch})
        self.assertEqual(ep.primary_claims(reversed(claims)), {1: function, 2: branch})

    def test_identity_credit_is_cumulative_and_deduplicated(self):
        rows = [ep.identity('sub_1', 'cCreature__vf27', 'rtti=cCreature__vf27', False, False),
                ep.identity('sub_2', 'cCreature__pickupItem', 'assert=cCreature__pickupItem; rtti=cCreature__vf01', True, False),
                ep.identity('sub_3', 'sub_3', '', False, True),
                ep.identity('sub_4', 'sub_4', '', False, False)]
        self.assertEqual([r[0] for r in rows], ['S1a', 'S1b', 'S1b', 'S0'])
        self.assertEqual(rows[1][1], ['RTTI', 'assert', 'documented'])
        self.assertEqual(ep.identity('cCreature::pickupItem', 'cCreature::pickupItem', '', False, False)[0], 'S1b')
        self.assertEqual(ep.identity('handler', 'handler', '', False, False)[0], 'S1a')
        self.assertEqual(ep.identity('sub_5', 'sub_5', 'docs=provenance only', False, False)[0], 'S0')

    def test_structural_byte_weight_does_not_imply_purpose(self):
        rows = [('S1a', 100), ('S1b', 8), ('S0', 2)]
        self.assertEqual(ep.identity_counts(rows), {'S1a': 108, 'S1b': 8})
        self.assertEqual(ep.identity_counts([]), {'S1a': 0, 'S1b': 0})

    def test_denominator_change_requires_version(self):
        first = dict(version=[1, 1], cohort=['functions', 'behaviours'], digest='old')
        changed = dict(first, cohort=['functions', 'new'], digest='new')
        with self.assertRaises(ValueError):
            ep.advance([first], changed)
        self.assertEqual(ep.advance([first], first), [first])
        changed['version'] = [1, 2]
        self.assertEqual(ep.advance([first], changed), [first, changed])
        with self.assertRaises(ValueError):
            ep.advance([changed], first)
