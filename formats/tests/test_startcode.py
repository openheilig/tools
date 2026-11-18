import importlib.util
from pathlib import Path
import struct
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'startcode.py'
spec = importlib.util.spec_from_file_location('startcode_under_test', SCRIPT)
startcode = importlib.util.module_from_spec(spec)
spec.loader.exec_module(startcode)


class LevelOperandTest(unittest.TestCase):
    def test_literal_dword_preserves_following_body(self):
        for value in [0, 1000, 0x12345678, 0xFFFFFFFF]:
            with self.subTest(value=value):
                body = b'\x1f' + struct.pack('<I', value) + b'\x02' + struct.pack('<I', 336)
                record = struct.pack('<HH', 1, len(body) + 4) + body
                rows = list(startcode.parse(record, with_tags=True))
                self.assertEqual(rows, [(0, 1, len(record), [value, 336], True, (31, 2))])

    def test_scoped_numeric_variable_refuses_without_owner(self):
        body = b'\x1f\x9f\xef\xbe\xed\xfeLEVEL\0\x02' + struct.pack('<I', 336)
        record = struct.pack('<HH', 1, len(body) + 4) + body
        row = next(startcode.parse(record, with_tags=True))
        self.assertFalse(row[4], 'unbound numeric variable must not become a literal level')


if __name__ == '__main__':
    unittest.main()
