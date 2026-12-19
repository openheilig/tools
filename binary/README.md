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
| `decompile_audit.py` | Audit text availability and diagnostics in a supplied corpus, not the correctness of the pseudocode. |
| `reference_source.py` | Navigate a build-qualified local corpus database. Textual call references are not native control-flow edges. |
| [`progress_report.py`](progress_report.py) | Render the research dashboard or check the recorded Linux expectations without writing a report. |

Three of these are deliberately redundant: `opcodes.py` names an opcode from
the handler it dispatches to, `opsem.py` from what the shipped scripts do with
it, and `opcode_names.py` from what the compiler that emitted them called them.
Agreement between the three is evidence; disagreement is a finding. For
example, `opcode_names.py` refuted `opcodes.py`'s
`atmo_rg` on opcodes 67, 75 and 76 (they are `SetVar`, `IncVar`, `DecVar`;
`atmo_rg` is a frequent operand, which is the failure mode of naming a thing
after its payload).
Naming rules are in
[research/method/naming-oracle.md](https://github.com/openheilig/research/blob/main/method/naming-oracle.md).

## Which binary — read this before trusting an address

The tools refer to three distinct LGP Linux binaries. None is bundled.
Check the build named in each finding before using an address.

| File | md5 prefix | Used by |
|---|---|---|
| `install/sacred_orig` | `1e888a38` | `opcodes.py`, `tagwidths.py`, original-build citations and `sacred-re` |
| `install/sacred` = `lgp-2010/sacred-1.0.02-patched` | `a1230334` | `vtables.py` default; the dashboard and native route check a full SHA-256 |
| `lgp-2010/sacred-1.0.02-final` | `952920ab` | second program in the Ghidra project `sacred-re` |

`sacred_orig`'s `.rodata` sits exactly **`0x6ca0` higher** than the other two,
so a `.rodata` address copied between builds can land on plausible-looking data
and fail silently. For example, `0x086f4298` is the opcode jump table in
`sacred_orig` and 88 sane-looking entries of nothing in the other two.
`.text` is **not** a uniform shift, so there is no mechanical translation at
all: the same handler is `0x0826de28` in `sacred_orig` and `0x0826cf35` in
`-final`.

`analysis/rtti/lgp_linux_vmethods.tsv` carries no binary in its name and is for
`install/sacred`: 2413 of 2413 of its addresses are exact function entries
there and 29 of 2413 are in `sacred_orig`. Verify original-build citations on
`sacred_orig`; keep patched-build results labelled separately.

## RE progress dashboard

The sibling checkout's `research/progress.md` combines two kinds of evidence:

- `SNAPSHOT` in [progress_report.py](progress_report.py) records the
  [August 15 identity census](https://github.com/openheilig/research/blob/main/engine/decompilation-coverage.md)
  and [August 29 corpus measurements, audited October 12](https://github.com/openheilig/research/blob/main/engine/decompilation-corpus.md).
  The 2,413 identified addresses out of 13,716 callables (17.6%) measure
  recovered identities, not decompilation quality, confirmed behaviour or
  game completion. The call-target scan is not included. Regeneration does
  not repeat it, read the corpus or extract new numbers from those documents.
- With a binary, the generator hashes the file and runs `ehframe_funcs.py`,
  `vtables.py` and `assert_names.py` (requires `strings`). The December 14
  expectations for patched Linux 1.0.02 are SHA-256 `8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4`,
  8,530 unwind frames, 318 vtable classes, 3,136 raw slots and 130 assert
  names. Raw slots can share a target. These checks read the file, not a
  running game.

From the tools checkout, check an owned binary without writing the dashboard,
charts or history. `--check` exits 1 on a missing file or drift, including a
hash mismatch.

```sh
python3 -B binary/progress_report.py --binary /path/to/owned/sacred --check
```

For a private preview, use an existing output directory and disable history:

```sh
python3 -B binary/progress_report.py --binary /path/to/owned/sacred \
  --out /path/to/scratch/progress.md --no-history
```

Without `--check`, a missing binary produces a snapshot-only report and
drift is a warning, not a failing exit. The generation date is not a new
census date. With Matplotlib, the generator also writes snapshot charts
`progress.png` and `progress.svg` beside the Markdown. Without it, the PNG
link remains but no chart is refreshed.

The defaults target `progress.md` and `progress-history.json` in a sibling
`research/` checkout. `--out` **does not redirect history**. Unless disabled,
history is read even in snapshot-only mode; a measured run writes it, replacing
any entry with the same date and SHA-256. Use `--history PATH` to redirect it.
The report links assume the research layout and may include the binary's
relative path. Review generated content before sharing.

## Local workflow helpers

- `godot_lsp.py` bridges stdio to a loopback recovery-mode editor, not a
  gameplay session. Supply the project and runtime directories explicitly.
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

From the tools checkout, give these readers an explicit path:

```sh
python3 binary/vtables.py /path/to/owned/sacred
python3 binary/ehframe_funcs.py /path/to/owned/sacred 0x8210b91
```

Legacy helpers are not all relocatable. `opcodes.py` invokes
`analysis/tools/binary/ehframe_funcs.py` relative to the working directory;
the [Ghidra wrapper](ghidra/) also assumes the historical workspace layout.

---
Verified by: Its output is checked against a second binary before any claim is made --
see `research/method/naming-oracle.md`.
