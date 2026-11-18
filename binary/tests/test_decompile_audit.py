"""Authored fixtures only; no IDA or retail corpus dependency."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "decompile_audit.py"
spec = importlib.util.spec_from_file_location("decompile_audit", MODULE)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.binary = self.root / "authored.bin"
        self.binary.write_bytes(b"authored identity fixture\n")
        self.corpus = self.root / "corpus"
        (self.corpus / "chunks").mkdir(parents=True)

    def fixture(self, bodies, statuses=None, sizes=None, demangled=None):
        statuses = statuses or ["ok"] * len(bodies)
        sizes = sizes or [16] * len(bodies)
        demangled = demangled or [""] * len(bodies)
        rows = ["addr\tend\tsize\tname\tdemangled\tstatus\tchunk\n"]
        chunks = []
        for i, body in enumerate(bodies):
            addr = 0x1000 + 32 * i
            rows.append(f"0x{addr:08x}\t0x{addr + sizes[i]:08x}\t{sizes[i]}\tfixture_{i}\t{demangled[i]}\t{statuses[i]}\t00001\n")
            chunks.append(f"// ==== addr=0x{addr:08x} end=0x{addr + sizes[i]:08x} size={sizes[i]} name=fixture_{i} status={statuses[i]}\n")
            if demangled[i]:
                chunks.append(f"// ==== demangled={demangled[i]}\n")
            chunks.append(body + "\n\n")
        (self.corpus / "functions.tsv").write_text("".join(rows), encoding="utf-8")
        (self.corpus / "chunks/00001.c").write_text("".join(chunks), encoding="utf-8")
        summary = {
            "target": str(self.binary),
            "binary_sha256": hashlib.sha256(self.binary.read_bytes()).hexdigest(),
            "functions": len(bodies), "decompiled": statuses.count("ok"),
            "failed": statuses.count("fail"), "timeout": statuses.count("timeout"),
            "unavailable": statuses.count("unavailable"),
            "warnings": statuses.count("warning"), "chunks": 1, "chunk_funcs": 200,
        }
        (self.corpus / "summary.json").write_text(json.dumps(summary), encoding="utf-8")

    def report(self):
        return audit.audit_corpus(self.corpus, "authored", self.binary)

    def test_complete_text_passes_availability_but_never_semantic_qualification(self):
        self.fixture(["int fixture() { return 1; }"])
        result = self.report()
        self.assertTrue(result["availability_pass"])
        self.assertEqual(result["counts"]["joined"], 1)
        self.assertEqual(result["counts"]["nonempty_text"], 1)
        self.assertEqual(result["repair_queue"], [])
        self.assertEqual(result["correctness"], "unqualified")

    def test_null_empty_and_demangled_null_cannot_false_pass_or_omit_short_rows(self):
        self.fixture(["None", "None", " \n\t"], sizes=[6, 16, 16], demangled=["", "Fixture::method()", ""])
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertEqual(result["counts"]["literal_none"], 2)
        self.assertEqual(result["counts"]["short_null"], 1)
        self.assertEqual(result["counts"]["substantive_null"], 1)
        self.assertEqual(result["counts"]["empty"], 1)
        self.assertEqual(result["counts"]["false_success"], 3)
        self.assertEqual(len(result["repair_queue"]), 3)
        self.assertTrue(all(row["build"] == "authored" and row["binary_sha256"] for row in result["repair_queue"]))
        self.assertTrue(all(not row["excluded"] for row in result["repair_queue"]))

    def test_failed_status_with_real_text_is_not_admitted(self):
        self.fixture(["int fixture() { return 1; }"], statuses=["fail"])
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertEqual(result["counts"]["nonempty_text"], 1)
        self.assertEqual(result["counts"]["status_body_mismatch"], 1)

    def test_warning_comment_blocks_gate_but_warning_string_does_not(self):
        self.fixture(["// WARNING: authored diagnostic\nint fixture() { return 1; }", 'void fixture() { puts("WARNING: not a diagnostic"); }'])
        result = self.report()
        self.assertEqual(result["counts"]["warned_text"], 1)
        self.assertEqual(len(result["repair_queue"]), 1)
        self.assertFalse(result["availability_pass"])
        self.assertNotIn("puts", json.dumps(result))
        self.assertNotIn("authored diagnostic", json.dumps(result))

    def test_quoted_cpp_identifier_is_not_a_brace_or_literal_failure(self):
        self.fixture(["void Fixture::`scalar deleting destructor'(void) { puts(\"}\"); /* { */ }"])
        self.assertTrue(self.report()["availability_pass"])

    def test_duplicate_manifest_and_header_are_rejected(self):
        self.fixture(["int fixture() { return 1; }"])
        path = self.corpus / "functions.tsv"
        path.write_text(path.read_text() + path.read_text().splitlines(keepends=True)[1])
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertGreater(result["counts"]["join_errors"], 0)
        self.assertEqual(result["counts"]["admitted"], 0)
        self.assertEqual(len(result["repair_queue"]), 1)
        self.fixture(["int fixture() { return 1; }"])
        path = self.corpus / "chunks/00001.c"
        path.write_text(path.read_text() * 2)
        result = self.report()
        self.assertGreater(result["counts"]["join_errors"], 0)
        self.assertEqual(result["counts"]["admitted"], 0)
        self.assertEqual(len(result["repair_queue"]), 1)

    def test_missing_and_extra_chunk_records_cannot_be_omitted(self):
        self.fixture(["int fixture() { return 1; }"])
        (self.corpus / "chunks/00001.c").rename(self.corpus / "chunks/00002.c")
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertGreater(result["counts"]["join_errors"], 0)
        self.assertTrue(result["repair_queue"])

    def test_every_header_join_field_is_checked(self):
        for old, new in [("addr=0x00001000", "addr=0x00002000"), ("end=0x00001010", "end=0x00001011"), ("size=16", "size=15"), ("name=fixture_0", "name=other"), ("status=ok", "status=fail")]:
            with self.subTest(field=old):
                self.fixture(["int fixture() { return 1; }"])
                path = self.corpus / "chunks/00001.c"
                path.write_text(path.read_text().replace(old, new))
                self.assertFalse(self.report()["availability_pass"])
                self.assertGreater(self.report()["counts"]["join_errors"], 0)

    def test_demangled_header_mismatch_is_rejected(self):
        self.fixture(["int fixture() { return 1; }"], demangled=["Fixture::method()"])
        path = self.corpus / "chunks/00001.c"
        path.write_text(path.read_text().replace("demangled=Fixture::method()", "demangled=Other::method()"))
        self.assertGreater(self.report()["counts"]["join_errors"], 0)

    def test_summary_omission_and_wrong_identity_fail(self):
        self.fixture(["int fixture() { return 1; }"])
        path = self.corpus / "summary.json"
        summary = json.loads(path.read_text())
        summary["functions"] = 0
        summary["binary_sha256"] = "0" * 64
        path.write_text(json.dumps(summary))
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertGreater(result["counts"]["summary_errors"], 0)
        self.assertFalse(result["identity"]["hash_bound"])

    def test_legacy_summary_cannot_claim_hash_bound_provenance(self):
        self.fixture(["int fixture() { return 1; }"])
        path = self.corpus / "summary.json"
        summary = json.loads(path.read_text())
        del summary["binary_sha256"]
        path.write_text(json.dumps(summary))
        self.assertFalse(self.report()["identity"]["hash_bound"])
        self.assertEqual(self.report()["correctness"], "unqualified")

    def test_export_classifier_refuses_actual_none_and_empty_and_separates_warning(self):
        for value in [None, "", " \n", "None", "// DECOMPILE FAILED: authored diagnostic"]:
            with self.subTest(value=value):
                self.assertEqual(audit.classify_export(value)[0], "unavailable")
        self.assertEqual(audit.classify_export("int fixture() { return 1; }")[0], "ok")
        self.assertEqual(audit.classify_export("// WARNING: authored\nint fixture() { return 1; }")[0], "warning")

    def test_cli_null_returns_nonzero_and_private_outputs_contain_no_body(self):
        self.fixture(["None"])
        report_path = self.root / "private-report.json"
        queue_path = self.root / "private-queue.json"
        code = audit.main(["--corpus", f"authored={self.corpus}", "--binary", f"authored={self.binary}", "--output", str(report_path), "--repair-queue", str(queue_path)])
        self.assertEqual(code, 1)
        report = json.loads(report_path.read_text())
        self.assertEqual(report["totals"]["literal_none"], 1)
        self.assertEqual(len(json.loads(queue_path.read_text())), 1)

    def test_cli_missing_inputs_emits_json_failure(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            code = audit.main(["--corpus", f"missing={self.root / 'missing'}"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(stream.getvalue())["availability_pass"])

    def test_missing_chunk_file_cannot_pass_by_summary_alone(self):
        self.fixture(["int fixture() { return 1; }"])
        (self.corpus / "chunks/00001.c").unlink()
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertEqual(result["counts"]["joined"], 0)
        self.assertEqual(len(result["repair_queue"]), 1)

    def test_unknown_status_and_invalid_address_are_integrity_errors(self):
        for old, new in [("\tok\t", "\tsuccess\t"), ("0x00001000", "1000"), ("\t00001\n", "\t../outside\n")]:
            with self.subTest(field=old):
                self.fixture(["int fixture() { return 1; }"])
                path = self.corpus / "functions.tsv"
                path.write_text(path.read_text().replace(old, new))
                self.assertFalse(self.report()["availability_pass"])
                self.assertGreater(self.report()["counts"]["join_errors"], 0)

    def test_all_census_warning_phrases_are_unadmitted(self):
        for diagnostic in ["output may be wrong", "positive sp value", "bad sp value", "stack pointer", "Warning: authored"]:
            with self.subTest(diagnostic=diagnostic):
                self.fixture([f"// {diagnostic}\nint fixture() {{ return 1; }}"])
                result = self.report()
                self.assertEqual(result["counts"]["warned_text"], 1)
                self.assertFalse(result["availability_pass"])

    def test_character_literal_and_quoted_cpp_name_do_not_hide_later_warning(self):
        self.fixture(["void Fixture::`scalar deleting destructor'(void) { char c = '\\''; }\n// warning: authored diagnostic"])
        self.assertEqual(self.report()["counts"]["warned_text"], 1)

    def test_matching_hash_does_not_hide_wrong_summary_source(self):
        self.fixture(["int fixture() { return 1; }"])
        other = self.root / "other.bin"
        other.write_bytes(b"different authored fixture")
        path = self.corpus / "summary.json"
        summary = json.loads(path.read_text())
        summary["target"] = str(other)
        path.write_text(json.dumps(summary))
        result = self.report()
        self.assertFalse(result["availability_pass"])
        self.assertFalse(result["identity"]["hash_bound"])

    def test_limit_marker_cannot_admit_a_complete_looking_subset(self):
        self.fixture(["int fixture() { return 1; }"])
        path = self.corpus / "summary.json"
        summary = json.loads(path.read_text())
        summary["limited"] = True
        path.write_text(json.dumps(summary))
        self.assertFalse(self.report()["availability_pass"])

    def test_cli_refuses_overwriting_implicitly_resolved_binary(self):
        self.fixture(["int fixture() { return 1; }"])
        before = self.binary.read_bytes()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            audit.main(["--corpus", f"authored={self.corpus}", "--output", str(self.binary)])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(self.binary.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
