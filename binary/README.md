# binary — static recovery

**Status:** Working
**Purpose:** Recover structure the linker could not strip: unwind tables, vtables,
relocations, opcode tables.

The shipped binaries are stripped: no symbols, no debug info. These tools
recover structure from what the linker could not remove — exception-unwind
tables, vtable layout, relocations, and the strings the code itself passes to
its handlers.

| Tool | What |
|---|---|
| `vtables.py` | Recover C++ vtables and the class hierarchy from the stripped LGP Linux binary. |
| `ehframe_funcs.py` | Recover function boundaries from `.eh_frame` in that same stripped binary. |
| `xrefs.py` | Every `call`/`jmp rel32` in `.text` targeting a given address. |
| `opcodes.py` | Map script opcodes to their engine handlers, and name them from handler strings. |
| `opsem.py` | Name opcodes from *behaviour* instead — what the shipped scripts do with them. |
| `opcode_names.py` | Name opcodes from the script **compiler's** own keyword tables — a pointer array into a string run plus a parallel opcode array, so the binding is retail's rather than inferred. Names 120 of 141; re-checks the seven opcodes named by unrelated routes first, and exits 1 if one disagrees. |
| `tagwidths.py` | Derive script tag widths by following control flow in the interpreter. |
| `balance_keymap.py` | Recover the `balance.bin` field map from `Sacred.exe`. |
| `skillmap.py` | Map each `balance.bin` family prefix (`AK`, `FK`, `W`, …) to the skill it tunes, via `resource id = skill type + 9399` and `FUN_081f686a`'s type-indexed jump table. Self-checks against thirteen ids the case bodies push themselves; exits 1 on a mismatch. |
| `assert_names.py` | Name retail functions from their own assert strings, scanning any `ident::ident` rather than `c[A-Z]` — with a run-on guard, ambiguity/alias separation, and an address-level cross-check against the RTTI vtable walk (18 agree, 0 disagree). |
| `armasource.py` | Recover Sacred's original source tree (76 files, 259 methods, 80 classes) from the Armalion debug build's assert strings; `--rtti` reports the overlap with retail's class names. |
| `armalog.py` | Read the Armalion debug build's `DEBUG.LOG`: 22 class `sizeof`s and every container's version and entry count, with `--check` comparing them to retail. |
| `eiphist.py` | Resolve the autopilot EIP sampler's output against the same run's memory maps. |
| [`ghidra/`](ghidra/) | Headless decompilation of the same binaries: read a handler as C, dump a jump table, seed a program with the vtable names. |
| `decompile_dump.py` | Bulk Hex-Rays decompilation of one binary via idalib: per-function pseudocode chunks + a manifest, per-function watchdog, database closed unsaved. Produced the `analysis/decomp/` corpus. |
| `extract_vftables_idalib.py` | Export MSVC `??_7` vftable layouts (class, slot, target) from an IDA-analyzed PE — the Windows counterpart of `vtables.py`. |
| `identity_join.py` | Merge every recovered identity for one binary (assert names, RTTI methods, IDA names, doc-derived roles) into one annotated `names.tsv`. |

Three of these are deliberately redundant: `opcodes.py` names an opcode from
the handler it dispatches to, `opsem.py` from what the shipped scripts do with
it, and `opcode_names.py` from what the compiler that emitted them called
Agreement between the three is evidence; disagreement is a finding. For
example, `opcode_names.py` refuted `opcodes.py`'s
`atmo_rg` on opcodes 67, 75 and 76 (they are `SetVar`, `IncVar`, `DecVar`;
`atmo_rg` is a frequent operand, which is the failure mode of naming a thing
after its payload).
Naming rules are in
[research/method/naming-oracle.md](https://github.com/openheilig/research/blob/main/method/naming-oracle.md).

## Which binary — read this before trusting an address

There are **three** LGP Linux binaries in this workspace and they are *not*
interchangeable. Every address in `research/` is meaningless without knowing
which one it came from.

| File | md5 prefix | Used by |
|---|---|---|
| `install/sacred_orig` | `1e888a38` | `opcodes.py`, `tagwidths.py`, **and every address in `research/`** |
| `install/sacred` = `lgp-2010/sacred-1.0.02-patched` | `a1230334` | `vtables.py`'s default argument |
| `lgp-2010/sacred-1.0.02-final` | `952920ab` | the Ghidra project `sacred-re` |

`sacred_orig`'s `.rodata` sits exactly **`0x6ca0` higher** than the other two,
so a `.rodata` address copied between builds can land on plausible-looking data
and fail silently. For example, `0x086f4298` is the opcode jump table in
`sacred_orig` and 88 sane-looking entries of nothing in the other two.
`.text` is **not** a uniform shift, so there is no mechanical translation at
all: the same handler is `0x0826de28` in `sacred_orig` and `0x0826cf35` in
`-final`.

`analysis/rtti/lgp_linux_vmethods.tsv` carries no binary in its name and is for
`install/sacred`: 2413 of 2413 of its addresses are exact function entries
there and 29 of 2413 are in `sacred_orig`. **`sacred_orig` is the citation
standard.** Verify a finding there before writing it down, whatever tool found
it.

## Local workflow helpers

- `openheilig-main.sh WORKSPACE PROFILE [OMP_ARGS...]` starts `omp` only
  when called explicitly. Relative profile paths resolve from `WORKSPACE`.
- `phase_workflow.py --workspace ROOT --state WORKLIST` validates packet
  order and acceptance evidence without granting launch authority.
- `workflow_capabilities.py --out CACHE` reads a local cache. Add
  `--refresh --session-observations OBSERVATIONS` to refresh it using tool
  version probes and existing proof hashes. Relative proof paths resolve
  from the observations file's directory.

Keep profiles, worklists, observations, and generated caches local.

## Running them

They are cwd-relative: run from the workspace root, where `install/` is
visible.

```sh
python3 analysis/tools/binary/vtables.py install/sacred
python3 analysis/tools/binary/ehframe_funcs.py install/sacred 0x8210b91
```

`opcodes.py` shells out to `ehframe_funcs.py` beside it and imports
`startcode.py` from [`../formats/`](../formats/).

---
Verified by: Its output is checked against a second binary before any claim is made --
see `research/method/naming-oracle.md`.
