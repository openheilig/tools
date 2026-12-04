#!/usr/bin/env python3
"""Private, offline bootstrap lifecycle/byte verifier; never launches a target.

CLI: bootstrap_trace_verify.py TRACE [--snapshot STATE ...] [--binary ELF]
                                  [--out REPORT]
Import validate_bootstrap_trace(rows), validate_bootstrap_snapshot(state, summary).
Invalid/incomplete evidence raises ValueError. A bounded pass is NOT RE3/R0 admission.
"""
import argparse
import hashlib
import importlib.util
import io
import json
from pathlib import Path

SITES = [0x08624508, 0x086250E6]
LENGTHS = [6, 5]
CONTINUATIONS = [0x0862450E, 0x086250EB]
FALSE_SCOPE = ("current_frame_authority", "native_getter_calls", "extra_SDK_queries",
               "game_state_writes", "original_file_mutated", "source_gate_qualified",
               "native_route_qualified", "R0")
ENTRY_KEYS = ("invocation_id", "tid", "entry_esp", "entry_eax", "entry_edx", "stack_glu",
              "caller_pc", "resolver_path", "entry_read", "caller_match")
CALLERS = {0x0862634E: "SDL_GL_GetProcAddress", 0x0862645E: "dlsym"}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def uint(value):
    return type(value) is int and 0 <= value <= 0xFFFFFFFF


def scope(row):
    need(isinstance(row, dict) and type(row.get("schema")) is int and row["schema"] == 1,
         "bootstrap schema is not 1")
    need(type(row.get("source_frame")) is int and row["source_frame"] == 0,
         "bootstrap source epoch is not startup frame 0")
    for key in FALSE_SCOPE:
        need(row.get(key) is False, "bootstrap scope is absent or widened: " + key)


def entry_valid(row):
    need(type(row.get("invocation_id")) is int and row["invocation_id"] > 0,
         "bootstrap invocation ID unavailable")
    for key in ("tid", "entry_esp", "entry_eax", "entry_edx", "stack_glu", "caller_pc"):
        need(uint(row.get(key)), "invalid bootstrap entry word: " + key)
    need(row["tid"] > 0 and row["entry_esp"] > 0, "bootstrap entry context is null")
    need(row.get("entry_read") is True and row.get("caller_match") is True,
         "bootstrap entry operands/caller unqualified")
    need(row["caller_pc"] in CALLERS and row.get("resolver_path") == CALLERS[row["caller_pc"]],
         "bootstrap caller does not bind the resolver path")
    if row["resolver_path"] == "SDL_GL_GetProcAddress":
        need(row["entry_eax"] != 0 and row["entry_edx"] == 0 and row["stack_glu"] == 0,
             "SDL caller register/stack operands differ")
    else:
        need(row["entry_eax"] == 0 and row["entry_edx"] != 0,
             "dlsym caller register operands differ")


def result_valid(row):
    entry_valid(row)
    need(uint(row.get("return_eax")) and row["return_eax"] == 0,
         "selected common epilogue EAX differs; zero is the observed source result, not a synthetic failure")
    need(row.get("epilogue_pc") == SITES[1] and row.get("frame_match") is True,
         "bootstrap result does not join the original entry stack")
    need(row.get("outputs_read") is True and row.get("context_read") is True,
         "bootstrap result outputs or resolver context unreadable")
    for key, size in (("outputs_words", 7), ("resolver_slots", 3)):
        need(isinstance(row.get(key), list) and len(row[key]) == size and all(uint(v) for v in row[key]),
             "bootstrap result word vector differs: " + key)
    if row["resolver_path"] == "dlsym":
        need(row["resolver_slots"][1:] == [row["entry_edx"], row["stack_glu"]],
             "dlsym entry handles do not match the result context")


def validate_bootstrap_trace(rows):
    need(isinstance(rows, list) and len(rows) >= 4, "bootstrap lifecycle trace incomplete")
    for row in rows:
        scope(row)
    installed, end = rows[0], rows[-1]
    need(installed.get("event") == "trace_installed" and end.get("event") == "trace_end",
         "bootstrap installation/shutdown evidence absent")
    need(installed.get("sites") == SITES and installed.get("lengths") == LENGTHS and
         installed.get("continuations") == CONTINUATIONS, "bootstrap patch ownership descriptors differ")
    need(installed.get("startup_lifecycle_only") is True and installed.get("forced_data_state") is False,
         "bootstrap installer scope differs")
    need(installed.get("output_base") == 0x0952FB60 and installed.get("output_words") == 7,
         "bootstrap output span differs")
    pending, stacks, results = {}, {}, {}
    completion_order = []
    entries = 0
    for row in rows[1:-1]:
        event = row.get("event")
        need(event in ("bootstrap_entry", "bootstrap_result"),
             "bootstrap lifecycle refusal or unexpected event: " + str(event))
        if event == "bootstrap_entry":
            entry_valid(row)
            entries += 1
            serial = row["invocation_id"]
            need(serial == entries, "bootstrap entry serial discontinuity")
            pending[serial] = row
            stacks.setdefault(row["tid"], []).append(serial)
        else:
            result_valid(row)
            serial = row["invocation_id"]
            need(serial in pending and serial not in results, "bootstrap result duplicate/unbound")
            original = pending.pop(serial)
            need(all(row.get(key) == original.get(key) for key in ENTRY_KEYS),
                 "bootstrap result entry context differs")
            stack = stacks.get(row["tid"], [])
            need(stack and stack.pop() == serial, "bootstrap invocation nesting/thread join differs")
            results[serial] = row
            completion_order.append(row)
    need(entries > 0 and not pending and all(not stack for stack in stacks.values()),
         "bootstrap normal-entry invocation missing or unfinished")
    for key in ("entries", "results", "completed"):
        need(type(end.get(key)) is int and end[key] == entries, "bootstrap shutdown count differs: " + key)
    need(type(end.get("refusals")) is int and end["refusals"] == 0 and
         type(end.get("unfinished")) is int and end["unfinished"] == 0 and
         end.get("shutdown_restored") is True, "bootstrap shutdown refusal, unfinished path, or unrestored patch")
    return {"schema": 1, "bounded_bootstrap_lifecycle": True, "source_frame": 0,
            "startup_lifecycle_only": True, "current_frame_authority": False,
            "invocations": entries, "results": completion_order,
            "shutdown_restored": True, "source_gate_qualified": False,
            "native_route_qualified": False, "RE3_qualified": False, "R0": False}


def validate_bootstrap_snapshot(state, summary):
    need(isinstance(state, dict), "bootstrap snapshot is not an object")
    context, capture = state.get("bootstrap_trace"), state.get("bootstrap")
    scope(context)
    scope(capture)
    need(context.get("forced_data_state") is False,
         "bootstrap snapshot passive scope is absent or forced")
    need(context.get("requested") is True and context.get("installed") is True and
         context.get("startup_lifecycle_only") is True and capture.get("startup_lifecycle_only") is True,
         "bootstrap snapshot observer not active or epoch widened")
    need(uint(state.get("frame")) and type(capture.get("capture_frame")) is int and
         capture["capture_frame"] == state["frame"], "bootstrap capture label differs from snapshot frame")
    count = capture.get("completed")
    need(type(count) is int and 0 < count <= summary["invocations"], "bootstrap snapshot completed count differs")
    for key in ("entries", "results"):
        need(type(context.get(key)) is int and context[key] == count,
             "bootstrap snapshot counter does not bind captured invocation")
    need(type(context.get("refusals")) is int and context["refusals"] == 0 and
         type(context.get("unfinished")) is int and context["unfinished"] == 0,
         "bootstrap snapshot contains refusals or unfinished invocations")
    invocation = capture.get("invocation")
    need(isinstance(invocation, dict), "bootstrap snapshot result missing")
    result_valid(invocation)
    result = summary["results"][count - 1]
    need(all(invocation.get(key) == value for key, value in result.items()
             if key not in ("schema", "event", "source_frame", *FALSE_SCOPE)),
         "bootstrap snapshot result does not equal same-invocation trace result")
    return {"capture_frame": capture["capture_frame"], "source_frame": 0,
            "invocation_id": invocation["invocation_id"], "current_frame_authority": False,
            "startup_lifecycle_only": True}


def verify_binary(path):
    """Optional static original-byte audit. Reads ELF only; no IDB/provider access."""
    from elftools.elf.elffile import ELFFile
    import capstone
    data = Path(path).read_bytes()
    need(hashlib.sha256(data).hexdigest() ==
         "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4",
         "live original ELF identity differs")
    elf = ELFFile(io.BytesIO(data))
    need(elf.elfclass == 32 and elf.little_endian and elf["e_machine"] == "EM_386",
         "bootstrap ELF ABI differs")

    def at(start, size):
        for segment in elf.iter_segments():
            if segment["p_type"] == "PT_LOAD" and segment["p_vaddr"] <= start and \
                    start + size <= segment["p_vaddr"] + segment["p_filesz"]:
                offset = segment["p_offset"] + start - segment["p_vaddr"]
                return data[offset:offset + size]
        raise ValueError("bootstrap expected file-backed span unavailable")

    for address, expected in ((SITES[0], "5589e5575653"),
                              (0x086250E0, "9090909090908d65f45b5e5fc9c3"),
                              (0x08626343, "31d26a00b001e8bae1ffff"),
                              (0x08626455, "89c231c0e8aae0ffff")):
        wanted = bytes.fromhex(expected)
        need(at(address, len(wanted)) == wanted, "bootstrap guard bytes differ: " + hex(address))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    owner = list(md.disasm(at(0x08624508, 0x1DD4), 0x08624508))
    need(sum(i.size for i in owner) == 0x1DD4, "bootstrap owner decode incomplete")
    heads = {i.address: i for i in owner}
    reached, todo = set(), [SITES[0]]
    while todo:
        pc = todo.pop()
        if pc in reached:
            continue
        need(pc in heads, "bootstrap CFG escaped decoded owner")
        reached.add(pc)
        instruction = heads[pc]
        if instruction.group(capstone.CS_GRP_RET):
            need(pc == 0x086250ED, "normal entry reached an unobserved return")
            continue
        if instruction.group(capstone.CS_GRP_JUMP):
            need(instruction.operands[0].type == capstone.x86.X86_OP_IMM,
                 "bootstrap CFG has unresolved indirect successor")
            todo.append(instruction.operands[0].imm)
            if instruction.mnemonic == "jmp":
                continue
        todo.append(pc + instruction.size)
    need(0x08625D6C not in reached and SITES[1] in reached,
         "bootstrap selected normal-entry exclusion/common epilogue differs")
    # Scan all executable file-backed sections, including padding, for direct
    # branch/call targets. Unknown/padding bytes are skipped, never used as CFG.
    md.skipdata = True
    calls = []
    for section in elf.iter_sections():
        if not section["sh_flags"] & 4 or section["sh_type"] == "SHT_NOBITS":
            continue
        for instruction in md.disasm(section.data(), section["sh_addr"]):
            if not instruction.id or not (instruction.group(capstone.CS_GRP_JUMP) or
                                           instruction.group(capstone.CS_GRP_CALL)):
                continue
            if instruction.operands[0].type != capstone.x86.X86_OP_IMM:
                continue
            target = instruction.operands[0].imm
            for site, length in zip(SITES, LENGTHS):
                need(not site < target < site + length,
                     "direct successor enters an overwritten instruction interior")
            if instruction.group(capstone.CS_GRP_CALL) and target == SITES[0]:
                calls.append(instruction.address)
    need(sorted(calls) == [0x08626349, 0x08626459], "bootstrap direct-call inventory differs")
    return {"original_bytes_match": True, "normal_entry_reachable_instructions": len(reached),
            "normal_entry_return_pc": 0x086250ED, "direct_callers": sorted(calls),
            "direct_successor_patch_interiors": [], "indirect_entry_exclusion_proven": False,
            "provider_implementation_inspected": False}


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate JSON key: " + key)
        result[key] = value
    return result


def read_json(path):
    return json.loads(Path(path).read_text(), object_pairs_hook=no_duplicate_keys)

def validate_owned_run(trace, summary, snapshots):
    """Bind lifecycle evidence to the completed driver run, not a new hash alone."""
    directory = trace.resolve().parent
    run_path = directory / "run.json"
    need(not trace.is_symlink() and trace.name == "bootstrap-trace.jsonl",
         "bootstrap trace must be the owning run artifact")
    run = read_json(run_path)
    need(type(run.get("schema")) is int and run["schema"] == 1 and
         run.get("complete") is True and type(run.get("exit_code")) is int and
         run["exit_code"] == 0 and run.get("bootstrap_trace_requested") is True,
         "bootstrap requires a completed successful requesting run")
    live_sha = "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4"
    executable = Path(run["executable_file"])
    need(not executable.is_symlink() and executable.is_file() and
         run.get("executable_sha256") == live_sha and
         hashlib.sha256(executable.read_bytes()).hexdigest() == live_sha,
         "bootstrap owning original executable identity differs")
    need(run.get("bootstrap_trace_sha256") == hashlib.sha256(trace.read_bytes()).hexdigest() and
         run.get("bootstrap_trace_summary") == summary,
         "bootstrap trace differs from completed owning run")
    # Reuse the driver's complete clock-log admission rather than duplicating it.
    spec = importlib.util.spec_from_file_location(
        "bootstrap_owned_route", Path(__file__).with_name("native_route.py"))
    route = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(route)
    requested = run.get("oracle_context", {}).get("clock_precision_requested")
    need(type(requested) is bool, "bootstrap owning oracle request is untyped")
    context = route.oracle_context(directory, requested)
    need(run.get("oracle_context") == context, "bootstrap owning oracle context differs")
    captures = run.get("captures")
    need(isinstance(captures, list) and captures, "bootstrap owning captures missing")

    def artifact(name, digest):
        need(type(name) is str, "bootstrap artifact name missing")
        path = directory / name
        need(not path.is_symlink() and path.resolve().is_relative_to(directory) and
             path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest,
             "bootstrap owned artifact path/hash differs")
        return path.resolve()

    owned = {}
    for capture in captures:
        state_path = artifact(capture["state"], capture["state_sha256"])
        artifact(capture["image"], capture["image_sha256"])
        state = read_json(state_path)
        need(state.get("valid") is True and state.get("qualified") is True and
             state.get("oracle_context") == context and
             type(state.get("frame")) is int and state["frame"] == capture["frame"] and
             state.get("wanted_ms") == capture["shot_ms"] and state_path not in owned,
             "bootstrap snapshot ownership/frame/oracle context differs")
        owned[state_path] = state
    selected = [path.resolve() for path in snapshots] if snapshots else list(owned)
    need(len(set(selected)) == len(selected) and all(path in owned for path in selected),
         "bootstrap selected snapshot is not an owning run capture")
    return {
        "owning_run": {"file": str(run_path), "sha256": hashlib.sha256(run_path.read_bytes()).hexdigest(),
                      "run_id": run["run_id"], "executable_sha256": live_sha},
        "snapshots": [validate_bootstrap_snapshot(owned[path], summary) for path in selected],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--snapshot", type=Path, action="append", default=[])
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = [json.loads(line, object_pairs_hook=no_duplicate_keys)
            for line in args.trace.read_text().splitlines() if line.strip()]
    report = validate_bootstrap_trace(rows)
    report.update(validate_owned_run(args.trace, report, args.snapshot))
    report["trace_sha256"] = hashlib.sha256(args.trace.read_bytes()).hexdigest()
    if args.binary:
        report["static_original_bytes"] = verify_binary(args.binary)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        with args.out.open("x") as output:
            output.write(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit("bootstrap_trace_verify: " + str(error)) from error
