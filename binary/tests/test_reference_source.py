"""Authored source exports only; no retail binaries, IDA or model calls."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "reference_source.py"


class ReferenceSourceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.corpus = self.root / "corpus"
        self.db = self.root / "out/reference.sqlite"

    def fixture(self, build, bodies):
        folder = self.corpus / build
        (folder / "chunks").mkdir(parents=True)
        (folder / "authored.bin").write_bytes(build.encode())
        manifest = ["addr\tend\tsize\tname\tdemangled\tstatus\tchunk\n"]
        text = []
        for address, body in bodies:
            name = f"sub_{address:X}"
            manifest.append(f"0x{address:08x}\t0x{address+32:08x}\t32\t{name}\t\tok\t00001\n")
            text.append(f"// ==== addr=0x{address:08x} end=0x{address+32:08x} size=32 name={name} status=ok\n{body}\n\n")
        (folder / "functions.tsv").write_text("".join(manifest))
        (folder / "chunks/00001.c").write_text("".join(text))
        (folder / "summary.json").write_text(json.dumps({"target": "authored.bin"}))
        return folder

    def run_cli(self, *arguments, ok=True):
        if not TOOL.exists():
            self.fail("Reference-source CLI is not implemented")
        result = subprocess.run([sys.executable, str(TOOL), "--db", str(self.db), *map(str, arguments)], text=True, capture_output=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result

    def build(self, *extra):
        return self.run_cli("build", "--corpus-root", self.corpus, "--workspace", self.root, *extra)

    def test_index_reuse_version_and_source_changes(self):
        import sqlite3
        folder = self.fixture("one", [(0x1000, "int sub_1000() { return 1; }")])
        self.assertFalse(self.build()["cached"])
        self.assertTrue(self.build()["cached"])
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE metadata SET value='{}' WHERE key='options'")
        self.assertFalse(self.build()["cached"])
        source = folder / "chunks/00001.c"
        source.write_text(source.read_text().replace("return 1;", "return 22;"))
        self.assertFalse(self.build()["cached"])
        self.assertIn("return 22;", self.run_cli("show", "one", "0x1000")["source"][1]["text"])
        self.assertFalse(list(self.db.parent.glob("reference-*.sqlite")))

    def test_build_namespace_and_exact_source_quotes_never_admit_semantics(self):
        self.fixture("one", [(0x1000, "int sub_1000() { return 7; }")])
        self.fixture("two", [(0x1000, "int sub_1000() { return 9; }")])
        self.build()
        one = self.run_cli("show", "one", "0x1000")
        two = self.run_cli("show", "two", "0x1000")
        self.assertNotEqual(one["binary_sha256"], two["binary_sha256"])
        self.assertIn("return 7", one["source"][1]["text"])
        self.assertIn("return 9", two["source"][1]["text"])
        self.assertEqual(one["source"][0]["line"], 1)
        self.assertFalse(one["semantic_admission"])
        self.assertFalse(one["native_cfg_admission"])

    def test_null_warning_and_legacy_false_success_are_visible(self):
        self.fixture("one", [(0x1000, "None"), (0x2000, "// WARNING: output may be wrong\nint sub_2000(){return 2;}")])
        stats = self.build()
        self.assertEqual(stats["counts"]["unavailable"], 1)
        self.assertEqual(stats["counts"]["warned"], 1)
        self.assertEqual(stats["counts"]["legacy_false_success"], 2)
        self.assertEqual(self.run_cli("show", "one", "0x1000")["availability"], "unavailable")

    def test_terminal_truncation_is_distinct_from_a_quoted_marker(self):
        self.fixture("one", [(0x1000, 'int sub_1000(){puts("... [12 chars total]");return 0;}'),
                             (0x2000, "int sub_2000(){return ... [99 chars total]")])
        self.build()
        self.assertEqual(self.run_cli("show", "one", "0x1000")["availability"], "available_unwarned_unqualified")
        self.assertEqual(self.run_cli("show", "one", "0x2000")["availability"], "truncated")

    def test_changed_source_is_refused_instead_of_serving_a_stale_quote(self):
        folder = self.fixture("one", [(0x1000, "int sub_1000(){return 7;}")])
        self.build()
        path = folder / "chunks/00001.c"
        path.write_text(path.read_text().replace("return 7", "return 8"))
        error = self.run_cli("show", "one", "0x1000", ok=False)
        self.assertIn("changed", error.stderr.lower())

    def test_bad_join_does_not_replace_existing_index(self):
        folder = self.fixture("one", [(0x1000, "int sub_1000(){return 7;}")])
        self.build()
        before = self.db.read_bytes()
        path = folder / "functions.tsv"
        path.write_text(path.read_text().replace("\t32\t", "\t31\t"))
        error = self.run_cli("build", "--corpus-root", self.corpus, "--workspace", self.root, ok=False)
        self.assertIn("join", error.stderr.lower())
        self.assertEqual(self.db.read_bytes(), before)

    def test_scoped_lines_cannot_escape_function_owner(self):
        self.fixture("one", [(0x1000, "int sub_1000(){return 7;}"), (0x2000, "int sub_2000(){return 2;}")])
        self.build()
        result = self.run_cli("show", "one", "0x1000", "--lines", "1-2")
        self.assertEqual([r["line"] for r in result["source"]], [1, 2])
        self.run_cli("show", "one", "0x1000", "--lines", "1-5", ok=False)

    def test_textual_callees_do_not_treat_strings_as_native_edges(self):
        self.fixture("one", [(0x1000, 'int sub_1000(){ puts("sub_3000()"); return sub_2000(); }'),
                             (0x2000, "int sub_2000(){return 2;}"), (0x3000, "int sub_3000(){return 3;}")])
        self.build()
        result = self.run_cli("callees", "one", "0x1000")
        self.assertEqual([r["target"] for r in result["edges"]], ["0x00002000"])
        self.assertEqual(result["edge_kind"], "textual_call_reference_not_native_cfg")
        self.assertFalse(result["native_cfg_admission"])

    def test_supplement_hash_and_binary_identity_are_required(self):
        folder = self.fixture("one", [(0x1000, "None")])
        source = self.root / "recovered.c"
        source.write_bytes(b"int sub_1000(){return 17;}\r\n")
        binding = {"build": "one", "address": "0x1000", "binarysha": hashlib.sha256((folder / "authored.bin").read_bytes()).hexdigest(),
                   "recoveredfile": str(source), "recoveredsha": hashlib.sha256(source.read_bytes()).hexdigest()}
        overlay = self.root / "overlay.json"
        overlay.write_text(json.dumps({"recovered": binding}))
        self.build("--supplement", overlay)
        effective = self.run_cli("show", "one", "0x1000", "--variant", "effective")
        self.assertIn("return 17", effective["source"][0]["text"])
        self.assertNotEqual(effective["variant"], "original")
        self.assertFalse(effective["semantic_admission"])
        binding["binarysha"] = "0" * 64
        overlay.write_text(json.dumps({"recovered": binding}))
        self.run_cli("build", "--corpus-root", self.corpus, "--workspace", self.root, "--supplement", overlay, ok=False)

    def test_relocated_supplement_retains_its_variant_link(self):
        self.fixture("one", [(0x1000, "None")])
        folder = self.root / "notes"
        folder.mkdir()
        source = folder / "owner.txt"
        source.write_text("authored observation")
        overlay = self.root / "overlay.json"
        overlay.write_text(json.dumps({"recovered": {
            "build": "one", "address": "0x1000", "binarysha": hashlib.sha256(b"one").hexdigest(),
            "recoveredfile": "notes/owner.txt", "recoveredsha": hashlib.sha256(source.read_bytes()).hexdigest()}}))
        self.build("--supplement", overlay)
        variant = self.run_cli("show", "one", "0x1000", "--variant", "effective")["variant"]
        folder.rename(self.root / "moved")
        folder.symlink_to("moved", target_is_directory=True)
        self.db.unlink()
        self.build("--supplement", overlay)
        record = self.run_cli("show", "one", "0x1000", "--variant", variant)
        self.assertEqual(record["source"][0]["text"], "authored observation")

    def test_views_preserve_original_bytes_and_record_source_mapping(self):
        folder = self.fixture("one", [(0x1000, "int sub_1000(){return 7;}"), (0x2000, "None")])
        original = (folder / "chunks/00001.c").read_bytes()
        self.build()
        result = self.run_cli("views", "--out", self.root / "views")
        self.assertEqual(result["functions"], 1)
        self.assertEqual((folder / "chunks/00001.c").read_bytes(), original)
        mapping = json.loads((self.root / "views/source-map.json").read_text())
        self.assertEqual(mapping["functions"][0]["address"], "0x00001000")
        self.assertIn("return 7", (self.root / "views" / mapping["functions"][0]["view"]).read_text())

    def test_root_recovery_envelope_returns_actual_json_text(self):
        folder = self.fixture("one", [(0x1000, "None")])
        evidence = self.root / "evidence.json"
        evidence.write_text(json.dumps({"address": "0x1000", "decompile": "int sub_1000(){return 23;}\n"}))
        ledger = self.root / "ledger.json"
        ledger.write_text(json.dumps({"rows": [{"build": "one", "address": "0x1000",
            "binary_sha256": hashlib.sha256((folder / "authored.bin").read_bytes()).hexdigest(),
            "observation": {"body_available": True, "source_hash_verified": True,
                            "evidence": {"path": str(evidence)}}}]}))
        self.build("--ledger", ledger)
        result = self.run_cli("show", "one", "0x1000", "--variant", "effective")
        self.assertEqual(result["line_kind"], "decoded_json_text_line")
        self.assertEqual(result["source"][0]["text"], "int sub_1000(){return 23;}")
        self.assertFalse(result["semantic_admission"])

    def test_parser_span_crossing_owner_is_not_counted_as_covered(self):
        self.fixture("one", [(0x1000, "int sub_1000(){return 7;}")])
        self.build()
        views = self.root / "views"
        self.run_cli("views", "--out", views)
        view_name = Path(json.loads((views / "source-map.json").read_text())["functions"][0]["view"]).name
        graph = self.root / "graphs/one/.graph"
        graph.mkdir(parents=True)
        payload = {"nodes": [{"kind": "function", "name": "sub_1000",
                              "path": view_name, "span": "L2-L999"}]}
        (graph / "wiring.json").write_text(json.dumps(payload))
        result = self.run_cli("coverage", "--views", views, "--graphs", self.root / "graphs")
        self.assertEqual(result["builds"][0]["covered_functions"], 0)
        payload["nodes"][0]["span"] = "L2-L2"
        (graph / "wiring.json").write_text(json.dumps(payload))
        result = self.run_cli("coverage", "--views", views, "--graphs", self.root / "graphs")
        self.assertEqual(result["builds"][0]["covered_functions"], 1)

    def test_view_hit_resolves_to_canonical_source_and_refuses_modified_view(self):
        folder = self.fixture("one", [(0x1000, "int sub_1000(){return 7;}")])
        raw_source = folder / "chunks/00001.c"
        raw_source.write_bytes(raw_source.read_bytes().replace(b"\n", b"\r\n"))
        self.build()
        views = self.root / "views"
        self.run_cli("views", "--out", views)
        item = json.loads((views / "source-map.json").read_text())["functions"][0]
        view_name = Path(item["view"]).name
        result = self.run_cli("resolve-view", "one", view_name, "2", "--views", views)
        self.assertEqual(result["address"], "0x00001000")
        self.assertEqual(result["source"][0]["line"], 2)
        self.assertEqual(result["source"][0]["text"], "int sub_1000(){return 7;}")
        path = views / item["view"]
        path.write_text(path.read_text().replace("return 7", "return 8"))
        self.run_cli("resolve-view", "one", view_name, "2", "--views", views, ok=False)

    def test_unknown_export_status_is_rejected_even_when_header_matches(self):
        folder = self.fixture("one", [(0x1000, "int sub_1000(){return 7;}")])
        manifest = folder / "functions.tsv"
        manifest.write_text(manifest.read_text().replace("\tok\t", "\tunknown\t"))
        source = folder / "chunks/00001.c"
        source.write_text(source.read_text().replace("status=ok", "status=unknown"))
        self.run_cli("build", "--corpus-root", self.corpus, "--workspace", self.root, ok=False)
        self.assertFalse(self.db.exists())




if __name__ == "__main__":
    unittest.main()
