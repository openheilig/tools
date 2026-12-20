"""Legacy ingestion exceptions must not conceal newly corrupted records."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import log_check


LEGACY_EMPTY = '1172\t2026-08-27\thp-ring-source-eased-hp-0x4d0-static-evidence-only\t'


class LogBoundaryTests(unittest.TestCase):
    def check_rows(self, *rows):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'findings.tsv'
            path.write_text('\n'.join(rows) + '\n', encoding='utf-8')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                accepted = log_check.check(path)
            return accepted, output.getvalue()

    def test_known_empty_record_is_reported_not_hidden(self):
        accepted, output = self.check_rows(LEGACY_EMPTY)
        self.assertTrue(accepted)
        self.assertIn('id 1172 legacy empty', output)

    def test_modified_legacy_slug_is_not_grandfathered(self):
        accepted, output = self.check_rows(LEGACY_EMPTY.replace('hp-ring', 'Different-ring'))
        self.assertFalse(accepted)
        self.assertIn('differs from its original record', output)
        self.assertIn('is not kebab-case', output)

    def test_historical_empty_paragraph_cannot_be_silently_filled(self):
        accepted, output = self.check_rows(LEGACY_EMPTY + 'Reconstructed text')
        self.assertFalse(accepted)
        self.assertIn('differs from its original record', output)

    def test_new_rows_keep_the_full_contract(self):
        self.assertTrue(self.check_rows('1682\t2026-11-18\tvalid-result\tEvidence.')[0])
        for row in ('1682\t2026-11-18\tBad-Slug\tEvidence.',
                    '1682\t2026-11-18\tvalid-result\t',
                    '1682\tunknown\tvalid-result\tEvidence.',
                    '1682\t2026-11-18\tvalid-result\tEvidence.\textra'):
            with self.subTest(row=row):
                self.assertFalse(self.check_rows(row)[0])

    def test_unlisted_older_defects_also_fail(self):
        self.assertFalse(self.check_rows('1300\t2026-10-01\tNew-Defect\tEvidence.')[0])

    def test_duplicate_and_reversed_ids_fail(self):
        first = '1682\t2026-11-18\tfirst-result\tEvidence.'
        second = '1683\t2026-11-18\tsecond-result\tEvidence.'
        self.assertFalse(self.check_rows(first, first)[0])
        self.assertFalse(self.check_rows(second, first)[0])


if __name__ == '__main__':
    unittest.main()
