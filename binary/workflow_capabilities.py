#!/usr/bin/env python3
"""Cached workflow capability facts. Refresh never installs or starts a model/game."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="local capability cache")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--session-observations", type=Path, help="local observation JSON required for refresh")
    args = parser.parse_args(argv)
    destination = args.out
    if not args.refresh:
        if not destination.exists():
            parser.error("No cached capability record; use --refresh with current session observations")
        print(destination.read_text(), end="")
        return 0
    if args.session_observations is None:
        parser.error("--refresh requires --session-observations")
    observations_path = args.session_observations
    if destination.resolve() == observations_path.resolve():
        parser.error("cache cannot overwrite session observations")
    observations = json.loads(observations_path.read_text())
    routes = observations["mounted_routes"]
    versions = {}
    for name, arguments in [("r2", ["-v"]), ("graft", ["--version"]), ("rea", ["--version"]), ("godot", ["--version"]), ("java", ["-version"])]:
        executable = shutil.which(name)
        if executable:
            result = subprocess.run([executable, *arguments], capture_output=True, text=True, timeout=15)
            versions[name] = {"executable": executable, "exit_code": result.returncode, "version_output": (result.stdout or result.stderr).strip()}
        else:
            versions[name] = {"executable": None, "qualified": False}
    optional = {name: shutil.which(name) for name in ["rabin2", "rasm2", "rax2", "clangd", "rizin", "r2mcp", "renderdoccmd", "cli-anything-renderdoc", "perf", "strace", "valgrind", "hyperfine", "py-spy"]}
    modules = {name: importlib.util.find_spec(name) is not None for name in ["r2pipe", "renderdoc", "hypothesis", "pyghidra"]}
    current = []
    stale = []
    for proof in observations.get("proofs", []):
        bindings = proof.get("input_hashes", {})
        matches = bool(bindings)
        for path, digest in bindings.items():
            candidate = Path(path)
            if not candidate.is_absolute():
                candidate = observations_path.parent / candidate
            if not candidate.is_file():
                matches = False
                break
            with candidate.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                    matches = False
                    break
        (current if matches else stale).append(proof)
    scopes = {proof["capability"]: proof["scope"] for proof in current}
    ghidra = observations["host_tools"]["ghidra"]
    result = {
        "schema": 1, "captured_at": datetime.now(timezone.utc).isoformat(),
        "refresh_scope": "local versions/PATH/module metadata and existing proof identity only; no install, inference, game or database opening",
        "session_observation_source": str(observations_path.resolve()),
        "mounted_tool_count": len(routes),
        "Main": observations["Main"],
        "capabilities": {
            "ida": {"installed": None, "mapped": any("mcp__idalib_" in path for path in routes), "usable_scope": scopes.get("ida", "not currently qualified")},
            "ghidra": {"installed": Path(ghidra["headless_launcher"]).is_file(), "executable": ghidra["headless_launcher"], "version_from_retained_metadata": ghidra["version"], "mapped_as": "headless CLI; no active MCP", "usable_scope": scopes.get("ghidra", "metadata stale or unqualified")},
            "radare2": {"installed": bool(versions["r2"]["executable"]), "mapped_as": "read-only CLI JSON; no MCP", "usable_scope": scopes.get("radare2", "metadata only; no retained smoke proof")},
            "graft": {"installed": bool(versions["graft"]["executable"]), "mapped_as": "CLI; private per-build graph directories", "usable_scope": scopes.get("graft", "consult reference coverage report"), "deep_LLM_pass_allowed": False},
            "godot": {"installed": bool(versions["godot"]["executable"]), "mapped_as": "project-only mounted GDScript LSP bridge", "usable_scope": scopes.get("godot-lsp", "not currently qualified"), "gameplay_qualification": False},
            "rea": {"installed": bool(versions["rea"]["executable"]), "mapped_as": "CLI; not an active MCP in this snapshot", "native_backend_scope": "qualify only when selected; CLI availability is not native-provider admission"},
            "renderdoc": {"cli_on_PATH": optional["cli-anything-renderdoc"], "bindings_in_probe_python": modules["renderdoc"], "usable_scope": "unqualified unless a separate actual capture-analysis proof is supplied"},
        },
        "probe_python": sys.executable,
        "versions": versions, "optional_executables": optional, "modules_in_probe_python": modules,
        "current_proofs": current, "stale_proofs": stale,
        "semantic_or_release_admission": False,
    }
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
