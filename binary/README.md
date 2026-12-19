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
| `decompile_dump.py` | Bulk Hex-Rays export via idalib, with truthful text admission, separate unavailable/error/timeout/warning counts and nonzero exit for incomplete admission; closes the database unsaved. |
| `decompile_audit.py` | Pure-Python, read-only manifest/chunk/summary integrity and text-availability gate; JSON counts and binary-address repair queue, never pseudocode or semantic qualification. |
| `extract_vftables_idalib.py` | Export MSVC `??_7` vftable layouts (class, slot, target) from an IDA-analyzed PE — the Windows counterpart of `vtables.py`. |
| `identity_join.py` | Merge every recovered identity for one binary (assert names, RTTI methods, IDA names, doc-derived roles) into one annotated `names.tsv`. |
| `reference_source.py` | Private SQLite build/binary/address index, exact function-owned source quotes, availability labels, supplement variants and bounded lexical/graph navigation; never semantic admission. |
| `godot_lsp.py` | Stdio bridge to the private recovery-mode Godot editor language server; no gameplay. |
| `workflow_capabilities.py` | Cached installed/mapped/usable facts; explicit local-metadata refresh only, no installations or model/game probes. |
| `openheilig-main.sh` | Optional single-session project profile. Inherits model selection; no global settings save. |

Three of these are deliberately redundant: `opcodes.py` names an opcode from
the handler it dispatches to, `opsem.py` from what the shipped scripts do with
it, and `opcode_names.py` from what the compiler that emitted them called
them. Agreement between them is the evidence; a disagreement is a finding —
and one has already paid off, `opcode_names.py` refuting `opcodes.py`'s
`atmo_rg` on opcodes 67, 75 and 76 (they are `SetVar`, `IncVar`, `DecVar`;
`atmo_rg` is a frequent operand, which is the failure mode of naming a thing
after its payload).
Naming rules are in
[research/method/naming-oracle.md](https://github.com/openheilig/research/blob/main/method/naming-oracle.md).

## Engine branch guard

From the workspace container or `donotpublish`, run `./doctor`. It checks
the active checkout and branch, both recovery refs, the integrated ancestry
of cached `origin/main`, the frozen public files and index, the alias and
the Git hooks. The 59 pre-existing changes in `engine/` are expected **only**
when their contents and executable bits match `main-working-state`.
Ignored caches and machines' private evidence do not form the baseline.

- `./doctor --remote` also checks the advertised `main`. The container's
  `./openheilig-main` runs `doctor startup`, then sets `SACRED_PORT` for
  the session. Startup warns about local work in progress or an unreachable
  remote; normal doctor refuses a dirty integration checkout. No automatic
  fetch, reset, stash or merge occurs.
- For incoming work, fetch `origin` in `tmp/m001-oracle/engine`, inspect
  `origin/main`, then integrate reviewed upstream changes there. A merge
  incorporating that tip is allowed. Re-run doctor before further work.
  Never overwrite unexpected public changes or update the baseline to hide
  them. Preserve them separately and reconcile against the saved snapshot.
- `tmp/m001-oracle/tools/binary/engine_guard.py install` from `donotpublish`
  installs missing local hooks and links. It refuses unrelated hooks or
  link targets. The engine's shared hooks protect branch refs and reject
  pushes, including tags and renamed refs. They are local accident prevention,
  not access control against an administrator or a separate clone.

For a **local source patch**, start from a clean integration checkout:

```sh
./doctor review world/chapter_two.gd world/chapter_two.gd.uid
# Inspect every hunk. Supply the printed digest only if you approve this exact change.
./doctor export --approve \"$DIGEST\" world/chapter_two.gd world/chapter_two.gd.uid
```

The approval binds the cached public base, integrated commit, selected
paths and exact patch. Export also requires matching live `origin/main`.
Only explicitly named regular text sources are eligible. No directories,
private notes, raw data, Git ancestry or automatic publication. A filter
cannot prove authorship or secrecy: review the patch and its dependencies,
then apply and test it only in an independent clean public clone at the
reviewed base. Never push the integrated branch. A later public commit must
be reconciled back into integration before continuing.

## Private relations

Run from `donotpublish`:

```sh
REF=tmp/m001-oracle/tools/binary/reference_source.py
python3 -B "$REF" stats
python3 -B "$REF" show linux1002 0x824f354 --links
```

Select `--variant` from the returned list to see a dated note rather than
the original body. The December 19 index has 35 supplements, not 35 newly
decompiled functions. The mount notes cover `0x826a014` (resource operand),
`0x81b59e0` / `0x81b59ee` (relation 1384), `0x81f4118` (level adjustment)
and `0x824f354` (branch). Keep the [full manifest list](../../engine/docs/workflow.md#canonical-native-reference-source)
on rebuild. An omitted supplement is dropped, not inherited.

## Which binary — read this before trusting an address

There are **three** LGP Linux binaries in this workspace and they are *not*
interchangeable. Every address in `research/` is meaningless without knowing
which one it came from.

| File | md5 prefix | Used by |
|---|---|---|
| `install/sacred_orig` | `1e888a38` | historical `opcodes.py`/`tagwidths.py` convention; not a universal address space |
| `install/sacred` = `lgp-2010/sacred-1.0.02-patched` | `a1230334` | `vtables.py`'s default argument |
| `lgp-2010/sacred-1.0.02-final` | `952920ab` | the Ghidra project `sacred-re` |

`sacred_orig`'s `.rodata` sits exactly **`0x6ca0` higher** than the other two,
so a `.rodata` address transplanted between them lands on plausible-looking
data and fails silently -- `0x086f4298` is the opcode jump table in
`sacred_orig` and 88 sane-looking entries of nothing in the other two.
`.text` is **not** a uniform shift, so there is no mechanical translation at
all: the same handler is `0x0826de28` in `sacred_orig` and `0x0826cf35` in
`-final`.

`analysis/rtti/lgp_linux_vmethods.tsv` is for its recorded `install/sacred`
build, not an interchangeable Linux binary. The older blanket
~~`sacred_orig` is the citation standard~~ is superseded: every new source
claim must carry its exact build/binary SHA/address and code/text fingerprints.
The current source corpus uses staged LGP1.0.02; historical doc roles remain
mixed-provenance leads. See `research/engine/decompilation-corpus.md` and the
private engine `docs/workflow.md`; never mechanically transplant addresses.

## Running them

They are cwd-relative: run from the workspace root, where `install/` is
visible.

```sh
python3 analysis/tools/binary/vtables.py install/sacred
python3 analysis/tools/binary/ehframe_funcs.py install/sacred 0x8210b91
```

`opcodes.py` shells out to `ehframe_funcs.py` beside it and imports
`startcode.py` from [`../formats/`](../formats/).

## Decompilation admission (audit version 1.0, JSON schema 1)

`decompile_audit.py` needs Python 3.8+ and only the standard library; it does
not import IDA or open a database. Each `--corpus BUILD=DIR` reads that
directory's `functions.tsv`, `chunks/*.c` and `summary.json`. Repeat the
option for multiple builds. `--binary BUILD=FILE` selects the exact binary
whose SHA-256 keys the report and repair queue. Without it, the summary's
`binary_path` (new exports) or `target` (legacy exports) is resolved relative
to the current directory, then by basename inside the corpus if absent.
Use explicit binaries for moved corpora or historical IDA input paths.

Run from the workspace root, with `PRIVATE_OUTPUT` set to an existing
private directory **outside** source worktrees and original corpus inputs:

```sh
python3 tmp/m001-oracle/tools/binary/decompile_audit.py \
  --corpus win228eng=analysis/decomp/win228eng \
  --binary win228eng=analysis/decomp/win228eng/Sacred.exe \
  --output "$PRIVATE_OUTPUT/oracle-audit.json" \
  --repair-queue "$PRIVATE_OUTPUT/oracle-repair-queue.json"
```

The report defaults to stdout; `--output` writes JSON instead.
`--repair-queue` optionally writes a JSON array; the same queue is included
per corpus in the report. Rows contain build, binary SHA-256, address, size,
chunk and reason codes, with `excluded: false`. No body text, diagnostic
text or symbol table is copied into either output. Outputs inside a corpus
or overwriting an input binary are refused. Original corpus files are read
only. `--version` prints `1.0`.

The eight-build census can be collected in one invocation:

```sh
python3 tmp/m001-oracle/tools/binary/decompile_audit.py \
  --corpus armalion-dec01=analysis/decomp/armalion-dec01 \
  --corpus armalion-sep01=analysis/decomp/armalion-sep01 \
  --corpus armalion-us01=analysis/decomp/armalion-us01 \
  --corpus demo-usa=analysis/decomp/demo-usa \
  --corpus gold228-rus=analysis/decomp/gold228-rus \
  --corpus linux1002=analysis/decomp/linux1002 \
  --corpus sacredserver=analysis/decomp/sacredserver \
  --corpus win228eng=analysis/decomp/win228eng \
  --output "$PRIVATE_OUTPUT/all-eight-oracle-audit.json" \
  --repair-queue "$PRIVATE_OUTPUT/all-eight-oracle-repair-queue.json"
```

Add the corresponding `--binary BUILD=FILE` arguments when summary targets
cannot resolve. The existing private census is **74,592 joined records,
73,548 nonempty text bodies, 1,044 literal `None` bodies, 54 nulls larger
than six bytes and 38 warned bodies, with zero manifest/header join
errors**. These are historical findings to reproduce, not hard-coded
acceptance values or exclusions. That corpus must return exit **1**.

### What the gate proves, and what it does not

- Addresses are hexadecimal; ends must follow starts; sizes are positive.
  Every address/end/size/name/status/chunk join is exact, including optional
  demangled headers. Sizes are joined as recorded, not assumed equal to
  `end - addr`: IDA functions can have additional chunks.
- Duplicate addresses, missing/extra records, bad columns/headers, wrong
  chunk assignments and inconsistent summary counts are errors. Summary
  `decompiled` is checked against recorded `ok` statuses, **not** trusted
  as actual body availability. `false_success` counts `ok` bodies which
  are empty, literal `None` or decompiler-failure diagnostic text.
- Null, whitespace-only and diagnostic-only results are unavailable.
  Nonempty text under `fail`, `timeout` or `unavailable` remains unadmitted.
  `short_null` (size at most six) and `substantive_null` are descriptive
  bins only: small import/thunk-shaped rows are **not** auto-excluded.
- Warned text is retained as available text but is not admitted. The
  historical diagnostic policy recognizes `//` comments containing
  `output may be wrong`, `positive sp value`, `bad sp value`, `stack pointer`
  or case-insensitive `warning:`. C literals are skipped, and Hex-Rays
  backtick/apostrophe C++ identifier pairs are not mistaken for characters.
  This is a diagnostic/text audit, not a general C++ parser or brace gate.
- SHA-256 is computed from the selected binary. New exports include IDA's
  recorded input hash; a mismatch fails. If the declared source path still
  exists, its hash must also match. Legacy summaries without an input hash
  explicitly report `identity.hash_bound: false`: hashing today's selected
  binary does **not** retroactively prove the old dump came from it.
- `availability_pass` says only that joins, recorded counts, identity checks
  and text-admission conditions pass. `correctness` is always `unqualified`.
  A matching header, nonempty body or matching hash never proves semantic
  correctness, complete executable coverage, correct IDB boundaries or
  source-contract qualification. Legacy unbound provenance needs independent
  binary/address evidence. A `limited` export is never complete admission.

Exit **0** means the availability gate passed; **1** means unavailable,
warned, corrupt or unreadable input; **2** means CLI/output error.

### Export and deterministic checks

```sh
<idalib-python> tmp/m001-oracle/tools/binary/decompile_dump.py \
  <binary-or-i64> "$PRIVATE_OUTPUT/new-dump"
python3 -m unittest discover \
  -s tmp/m001-oracle/tools/binary/tests -p 'test_decompile_audit.py' -v
```

The exporter requires the existing idalib/IDA/Hex-Rays environment; no new
installation is provided. `idapro` remains the first import. It refuses to
overwrite a corpus and closes an opened database **without saving**, including
exceptions during analysis/export. Actual `None`, empty/whitespace and literal
`None` returns are `unavailable`, not successful decompilations. Warning text
has status `warning`; plugin unavailability is recorded per function. Summary
counts separate `decompiled` (admitted `ok` only), `failed`, `timeout`,
`unavailable` and `warnings`. Empty, limited or unadmitted exports return **1**.
`DECOMP_TIMEOUT_SEC` defaults to 120, `DECOMP_CHUNK_FUNCS` to 200;
`DECOMP_LIMIT` defaults to zero and any nonzero limit marks the run incomplete.

Tests use tiny authored files and real parser/CLI boundaries only; they do
not require IDA, a game, proprietary data or a retail corpus. They cover
false-success admission, omitted work, corrupt joins, warnings, quoted C++
names, character literals, identity mismatches and output/input separation.


---
Verified by: Its output is checked against a second binary before any claim is made --
see `research/method/naming-oracle.md`.
