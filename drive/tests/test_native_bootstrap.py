"""Reject passive-scope contradictions and unowned startup evidence."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / "native_bootstrap.py"
spec = importlib.util.spec_from_file_location("bootstrap_admission", MODULE)
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


def lifecycle():
    scope = {"schema": 1, "source_frame": 0,
        **{key: False for key in bootstrap.FALSE_SCOPE}}
    entry = {**scope, "event": "bootstrap_entry", "invocation_id": 1,
        "tid": 1, "entry_esp": 0x30001000, "entry_eax": 1, "entry_edx": 0,
        "stack_glu": 0, "caller_pc": 0x0862634E,
        "resolver_path": "SDL_GL_GetProcAddress", "entry_read": True, "caller_match": True}
    result = {**entry, "event": "bootstrap_result", "return_eax": 0,
        "epilogue_pc": 0x086250E6, "frame_match": True, "outputs_read": True,
        "context_read": True, "outputs_words": [0] * 7, "resolver_slots": [0] * 3}
    rows = [{**scope, "event": "trace_installed", "sites": bootstrap.SITES,
        "lengths": bootstrap.LENGTHS, "continuations": bootstrap.CONTINUATIONS,
        "startup_lifecycle_only": True, "forced_data_state": False,
        "output_base": 0x0952FB60, "output_words": 7}, entry, result,
        {**scope, "event": "trace_end", "entries": 1, "results": 1, "completed": 1,
         "refusals": 0, "unfinished": 0, "shutdown_restored": True}]
    state = {"frame": 10, "bootstrap_trace": {**scope, "requested": True,
        "installed": True, "startup_lifecycle_only": True, "forced_data_state": False,
        "entries": 1, "results": 1, "refusals": 0, "unfinished": 0},
        "bootstrap": {**scope, "capture_frame": 10, "startup_lifecycle_only": True,
            "completed": 1, "invocation": {k: v for k, v in result.items()
                if k not in ("schema", "event", "source_frame", *bootstrap.FALSE_SCOPE)}}}
    return rows, state


class BootstrapAdmissionTests(unittest.TestCase):
    def test_forced_or_missing_passive_scope_cannot_supply_snapshot_evidence(self):
        rows, state = lifecycle()
        summary = bootstrap.validate_bootstrap_trace(rows)
        bootstrap.validate_bootstrap_snapshot(state, summary)
        for value in (True, None, 0):
            with self.subTest(value=value):
                changed = copy.deepcopy(state)
                changed["bootstrap_trace"]["forced_data_state"] = value
                with self.assertRaises(ValueError):
                    bootstrap.validate_bootstrap_snapshot(changed, summary)

    def test_standalone_verifier_rejects_trace_without_completed_owning_run(self):
        rows, _ = lifecycle()
        with tempfile.TemporaryDirectory() as directory:
            trace = Path(directory) / "bootstrap-trace.jsonl"
            trace.write_text("".join(json.dumps(row) + "\n" for row in rows))
            result = subprocess.run([sys.executable, str(MODULE), str(trace)],
                capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0, result.stdout)


if __name__ == "__main__":
    unittest.main()
