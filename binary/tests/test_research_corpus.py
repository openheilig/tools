import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research_corpus as corpus


class CorpusTests(unittest.TestCase):
    def test_log_corrections_and_negative_results_survive(self):
        before = corpus.signals('refuted', 'This was not verified. Movement failed.')
        self.assertIn('negative', before)
        self.assertNotIn('verification', before)
        self.assertIn('correction', corpus.signals('correction', 'The old reading was wrong.'))
        self.assertIn('empty', corpus.signals('heading', ''))

    def test_table_keeps_headerless_rows_and_distinguishes_appended_names(self):
        rows = list(corpus.table('gold-linux-resource-comparison.tsv', 'IDENTICAL\ta\tb\tc\td\n'))
        self.assertEqual(len(rows), 1)
        text = 'opcode\tname\ttable\tindex\n1\tSpawn\tB\t0\nopcode\tname\ttable\tindex\n27\tLater\tA\t-\n'
        self.assertEqual([(i, kind) for i, key, kind, value in corpus.table('script-opcode-names.tsv', text)],
                         [(2, 'compiler keyword'), (4, 'later reading')])

    def test_address_forms_and_false_joins(self):
        references = corpus.addresses('sub_81B59EE FUN_081b59ee 0x081b59ee LGP81B59EE 81b59ee')
        self.assertEqual(references, {0x81b59ee})
        self.assertFalse(corpus.addresses('0x00000000 0x181b59ee deadbeef81b59ee 8123456 records'))
        self.assertEqual(corpus.addresses('Build64 `08249872`'), {0x8249872})

    def test_markdown_preserves_sections_lists_and_fenced_headings(self):
        text = '# Title\n\n- one\n  continued\n- two\n\n```sh\n# comment\n```\n## End\nLast.'
        blocks = list(corpus.blocks(text))
        self.assertEqual([start for start, _, _ in blocks], [1, 3, 5, 7, 10])
        self.assertIn('continued', blocks[1][2])
        self.assertEqual(blocks[3][1], 'Title')
        self.assertEqual(blocks[-1][1], 'End')

    def test_legacy_empty_and_correction_are_not_successes(self):
        self.assertEqual(corpus.conclusion('verified', ''), 'missing body')
        self.assertEqual(corpus.conclusion('correction', 'Previous result verified the wrong branch.'), 'correction')
        self.assertEqual(corpus.conclusion('refuted', 'The probe passed.'), 'negative result')
        self.assertEqual(corpus.conclusion('verified', '0 failed'), 'measurement')
        self.assertEqual(corpus.conclusion('integrated-route', 'Now reaches the stable'), 'implementation')

    def test_compiler_names_are_not_physical_handlers(self):
        rows = corpus.opcodes(Path(__file__).resolve().parents[3] / 'research')
        self.assertEqual(rows[42], (42, 4950, None, None, None))
        self.assertEqual(rows[27][2:4], (None, 'MaxOffen'))
        self.assertEqual(sum(bool(r[1]) for r in rows), 113)

    def test_unknown_offset_is_not_zero_or_a_duplicate_key(self):
        rows = corpus.balance(Path(__file__).resolve().parents[3] / 'research')
        keys = {key: (offset, address) for key, offset, address, _ in rows}
        self.assertEqual(keys['NewSkill'], (None, 0x08b8d950))
        self.assertEqual(keys['BalanceDmg'], (4, 0x08b8d2a0))
        self.assertEqual(len(keys), 366)

    def test_bad_rows_do_not_disappear(self):
        with self.assertRaises(ValueError):
            list(corpus.table('balance-keymap.tsv', 'key\toffset\nbroken\n'))
        with self.assertRaises(ValueError):
            list(corpus.table('autoresearch-results.tsv', '1\t2026-01-01\tresult\tA\n1\t2026-01-02\tresult\tB'))
