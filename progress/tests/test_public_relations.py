import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import public_relations as public


class PublicRelationsTests(unittest.TestCase):
    def test_annotation_keeps_verdict_not_evidence(self):
        db = sqlite3.connect(':memory:')
        db.execute("ATTACH ':memory:' AS native")
        db.execute('CREATE TABLE native.annotations(build,address,data)')
        db.execute('INSERT INTO native.annotations VALUES (?,?,?)', ('linux1002', 17,
            '{"reasons":["literal_none","status_body_mismatch"],"source_path":"/example/private",'
            '"observation":{"classification":"import_thunk","body_available":false,'
            '"source_hash_verified":true,"evidence":{"bytes":"deadbeef"}}}'))
        public.project(db, 'annotations', public.NATIVE['annotations'])
        public.project(db, 'annotation_reason', public.NATIVE['annotation_reason'])
        self.assertEqual(db.execute('SELECT * FROM annotations').fetchone(),
                         ('linux1002', 17, 'import_thunk', 0, 1))
        self.assertEqual(db.execute('SELECT reason FROM annotation_reason ORDER BY reason').fetchall(),
                         [('literal_none',), ('status_body_mismatch',)])
        self.assertNotIn(b'deadbeef', db.serialize())
        self.assertNotIn(b'/example/private', db.serialize())
        db.close()

    def test_rejects_text_in_numeric_or_controlled_fields(self):
        with sqlite3.connect(':memory:') as db:
            for i, (column, value) in enumerate([('address', 'dialogue'), ('address', b'raw'),
                    ('variant', '/example/private'), ('classification', 'unreviewed'), ('sha256', 'x'*64)]):
                with self.subTest(column=column), self.assertRaises((ValueError, sqlite3.IntegrityError)):
                    literal = db.execute('SELECT quote(?)', (value,)).fetchone()[0]
                    public.project(db, f'bad{i}', f'SELECT {literal} AS {column}')

    def test_existing_destination_survives(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'existing.sqlite'
            path.write_bytes(b'preserve')
            with self.assertRaises(FileExistsError):
                public.export(path, path, path)
            self.assertEqual(path.read_bytes(), b'preserve')
