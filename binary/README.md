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
| `workspace/workflow_capabilities.py` | Cached installed/mapped/usable facts; explicit local-metadata refresh only, no installations or model/game probes. |
| `workspace/openheilig-main.sh` | Optional single-session project profile. Inherits model selection; no global settings save. |
| `decompile_audit.py` | Audit text availability and diagnostics in a supplied corpus, not the correctness of the pseudocode. |
| [`progress_report.py`](../progress/progress_report.py) | Render the research dashboard or check the recorded Linux expectations without writing a report. |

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

## Engine branch guard

`./doctor` checks all three repositories. Use `--repo engine`, `--repo research`
or `--repo tools` before a command to scope it. The only development branches
are `integration/engine-4.8`, `integration/research` and `integration/tools`.
All three shared repositories reject direct pushes. To update the public
repositories, review each **current** profile from the workspace root:

```sh
./doctor --repo engine review --current
./doctor --repo research review --current
./doctor --repo tools review --current
```

Review the diff, changed binary identities and held paths before approval.
For each repository substitute its own digest and name:

```sh
./doctor --repo engine export --current --approve "$DIGEST"
```

The output is a Git binary patch and a **private** JSON receipt. Check the
patch SHA-256 against the receipt. In a separate fresh clone of that public
repository, verify a clean tree and that `HEAD` equals the receipt's `base`,
then use `git apply --check --index` and `git apply --index` with the patch
path. Test the three sibling clones together before committing. Publish
only that reviewed change from the independent clone after explicit owner
approval of the destination and branch. Never publish an integration
commit, its ancestors, the receipt, recovery files or workspace tooling.

The current profiles include authored source, component checks, paired
moves, public documentation, Explorer and its portable snapshot. Review
media independently and pin only approved files in the private
`audit/public-assets.sha256` inventory (`SHA256`, two spaces, `repo/path`).
An unapproved or changed image, chart or database blocks export. Review
the viewer's archive digest and its schema before renewing a snapshot pin.
A new file outside the profile stays private. Unpaired deletions of selected
source files are refused. No operation here changes a remote.

For a narrower **explicit-path** patch, research and tools still require
existing public text paths, not private-only files or the findings ledger:

```sh
./doctor --repo research review formats/footprints.md
./doctor --repo tools review formats/globalres.py
./doctor --repo tools export --approve "$DIGEST" formats/globalres.py
```

From the workspace container or `donotpublish`, run `./doctor`. It checks
the active checkout and branch, both recovery refs, the integrated ancestry
of cached `origin/main`, the frozen public files and index, the aliases and
the Git hooks. All public checkouts must match their pinned local `main`
commits, including paths, bytes and executable bits. Staged edits and
non-ignored untracked files also block integration commits. The old 59 engine,
20 research and 12 tools changes survive in `main-working-state` backup refs
and integration history, not in the live public worktrees.
Ignored caches and machines' private evidence do not form the baseline.

- `./doctor --remote` also checks the advertised `main`. The container's
  `./openheilig-main` runs `doctor startup`, then sets `SACRED_PORT` for
  the session. Startup warns about local work in progress or an unreachable
  remote; normal doctor refuses a dirty integration checkout. No automatic
  fetch, reset, stash or merge occurs.
- For incoming work, fetch `origin` in `work/m001-oracle/engine`, inspect
  `origin/main`, then integrate reviewed upstream changes there. A merge
  incorporating that tip is allowed. Re-run doctor before further work.
  Never overwrite unexpected public changes or update the baseline to hide
  them. Preserve them separately and reconcile against the saved snapshot.
- `work/m001-oracle/tools/workspace/engine_guard.py install` from `donotpublish`
  installs missing local hooks and links. It refuses unrelated hooks or
  link targets. The engine's shared hooks protect branch refs and reject
  pushes, including tags and renamed refs. They are local accident prevention,
  not access control against an administrator or a separate clone.

For a **local source patch**, start from a clean integration checkout:

```sh
./doctor review world/chapter_two.gd world/chapter_two.gd.uid
# Inspect every hunk. Supply the printed digest only if you approve this exact change.
./doctor export --approve "$DIGEST" world/chapter_two.gd world/chapter_two.gd.uid
```

The approval binds the cached public base, integrated commit, selected
paths and exact patch. Export also requires matching live `origin/main`.
In explicit-path mode only named regular text sources are eligible. No directories,
private notes, raw data, Git ancestry or automatic publication. A filter
cannot prove authorship or secrecy: review the patch and its dependencies,
then apply and test it only in an independent clean public clone at the
reviewed base. Never push the integrated branch. A later public commit must
be reconciled back into integration before continuing.

## Private relations

Run from `donotpublish`:

```sh
REF=work/m001-oracle/tools/binary/reference_source.py
python3 -B "$REF" stats
python3 -B "$REF" show linux1002 0x824f354 --links
```

Select `--variant` from the returned list to see a dated note rather than
the original body. The December 21 index has 55 supplements, including two
on pirate idle tasks, eight on the Dwarf’s gate and NPC services and ten on the key demon reward.
These are not new functions. The mount notes cover `0x826a014` (resource operand),
`0x81b59e0` / `0x81b59ee` (relation 1384), `0x81f4118` (level adjustment)
and `0x824f354` (branch). Keep the [full manifest list](../../engine/docs/workflow.md#canonical-native-reference-source)
on rebuild. An omitted supplement is dropped, not inherited.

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

`analysis/rtti/lgp_linux_vmethods.tsv` is for its recorded `install/sacred`
build, not an interchangeable Linux binary. The older blanket
~~`sacred_orig` is the citation standard~~ is superseded: every new source
claim must carry its exact build/binary SHA/address and code/text fingerprints.
The current source corpus uses staged LGP1.0.02; historical doc roles remain
mixed-provenance leads. See `research/engine/decompilation-corpus.md` and the
private engine `docs/workflow.md`; never mechanically transplant addresses.

`analysis/rtti/lgp_linux_vmethods.tsv` carries no binary in its name and is for
`install/sacred`: 2413 of 2413 of its addresses are exact function entries
there and 29 of 2413 are in `sacred_orig`. Verify original-build citations on
`sacred_orig`; keep patched-build results labelled separately.

## Local source graph

`./doctor graft` checks the private worktrees against Graft's indexed file
hashes, including local edits. `./doctor --repo tools graft` limits the check
to one repository. Startup refreshes the private indexes using the sibling
`graft-gdscript` checkout. Ordinary doctor reports drift without rebuilding.
Graph failures warn on startup. `./doctor graft --refresh` rebuilds and
fails on errors. No NAS or model is required.

The December 20 combined index covers **1,538/1,538 files**: 1,237 engine,
82 research and 219 tools. Structural Graft covers 586 engine and 197 tools
files. The research graph adds 78 research documents and 677 other records
at file level. Five approved controls, including the ignored queue, are
outside the denominator. The 75-file SQLite research corpus excludes the
generated dashboard and two histories. Counts describe the integrations,
not public siblings, archives, installs or every symbol and reference.

A file is current only if its indexed digest matches the current file.
`workspace report --json` exposes `coverage.inventory.repositories` with
`current` and `total` per repository. The unscoped `./doctor graft` also
checks native document and code bindings, removed files and graph inputs.
A scoped engine or tools check tests structural code only. The shared
shell harness preflight reports drift without requiring a rebuild or
granting permission to launch.

The project launcher and MCP use the local Godot-enabled fork. Source counts
include tracked and non-ignored untracked files. GDScript, scene, resource
and shader files are expected alongside Python, shell, GLSL, C, headers
and Java. The engine includes Kotlin in `android/build/src`. Use `research_query`
for all three repositories' documents, evidence rows, SQL declarations, include
entries, Godot UID owners and selected metadata. Configuration values and image
payloads are not indexed. Use `research_coverage` for classification and drift.

`research_resolution` shows why a source or native citation was classified.
`workspace resolution source --status ambiguous` lists candidate paths;
`workspace resolution citation --status unresolved` includes seven rows at
six i386 `.text` locations without an owner. `rel32_call_candidates` counts
possible E8 encodings in that exact staged image, not decoded instructions
or observed calls. Zero cannot rule out indirect references. Do not apply
ARM branch decoding to this image. Run these from the sibling `graft-gdscript` checkout
with `./workspace`. `./doctor graft --refresh` updates the snapshot.

Use `./workspace resolution source --category stale-anchor` to inspect
unmatched anchors. A historical Git witness records the revision and span
or declaration, not the author's intent. The search covers at most 32
local revisions per path. Armalion debug names identify records, not source
bytes. A run-relative file is inferred unless its cited digest matches.
`missing` means the recorded local location failed, not proof of deletion.
Unbound filenames and artifacts stay unresolved without supporting context.
`./workspace resolution source --explicit --status unresolved` filters
declared queue evidence, including logs, text files and directories.
Mirrored queue and SQLite mentions count once per unit and reference;
both graph edges remain. `progress_graft_source` stores separate queue
counts, not additional statuses. A historical Git path is not a live file.
A run-relative candidate or timestamp alone does not establish identity.

Function-owner matches and address types are separate. A verified data
range does not identify a variable. Inferred strings and unique filenames
are not verified bindings. Historical paths and NAS receipts are not proof
of present availability. Only the private operational allowlist is added to
the repository inventory; no ignore rules are relaxed.

## Private retention reporting

Normal doctor and startup report the last `donotpublish/audit/retention.json`
snapshot and compare immediate `work/`, `evidence/`, `recovery/` and `tmp/` entries
by device, inode and type. Broken or redirected compatibility links also fail.
`./doctor retention` names added, missing or replaced entries and fails on
that drift; ordinary development receives a warning. A replacement inside
an existing directory is not detected by this fast check.

After reviewing drift, `./doctor retention --refresh` inventories all top-level
temporary files, aliases and workspaces, including nested file counts, pins,
managed receipts and access failures. It does not follow directory aliases.
Reported allocated bytes can include hard links and shared Btrfs extents and
are not a prediction of reclaimable space. Refresh replaces the inventory
atomically. It never adopts a legacy profile or deletes data.

## Evidence inventory maintenance

From the integrated tools checkout, refresh in this order:

```sh
~/Projects/graft-gdscript/workspace build
python3 -B progress/evidence_progress.py sync --graft
python3 -B progress/progress_report.py
../../../../doctor graft --refresh
../../../../doctor progress
```

For the Armalion follow-up, `./doctor progress` verifies the digest of each
`armalion-recheck` receipt against the private queue and compares its rows
with `progress_armalion_recheck`. Each row names an existing historical
reference. Reproduced means the stated observation was measured again,
not that the historical file was found. Partial means only some assertions
were checked. Open means no equivalent proof. A native address overlap
is a lookup candidate, not evidence that the build or behavior matches.
Only the aggregate counts enter the dashboard. Keep private receipts and
their scripts with the corresponding run.

`armalion-followup` receipts address only previously partial claims.
`progress_armalion_followup` stores the second measurement separately.
Doctor checks both generations. The dashboard uses the latest result per
original path, not the sum of the two passes. Corrected call sites and
replacement examples do not establish the original runtime observation.

`./doctor progress` checks the paired port captures and movement samples
against their queue-bound receipt. Repeatability is not a native comparison.
The directory reader regression covers both complete non-sentinel mesh
banks; identifying the seven original probe inputs remains a provenance
question, not a prerequisite for the parser test.

The separate `armalion-original-pointer` receipt binds the original and
port images, input reviews, logs, failed observations and one-use claims.
`./doctor progress` checks their hashes. The dashboard compares relative
scenery movement after the same click. It does not infer a world position
or timing from a screenshot. Offline verification never launches an oracle.

`armalion-held-pointer` keeps the later release-view observations separate.
Each build needs its own steering trace. Compare at the last displayed
view while the button was down: identical host delays can span different
numbers of game frames. The original baseline has no such trace.

`armalion-timed-trajectory` compares a separate pair of runs by elapsed
counter ticks. The port receives pre-click clock state and frame intervals,
not expected actor positions. The receipt binds both clock and exit runs,
the private replay, and each original and port series. The dashboard
distinguishes per-frame positions and cameras from active speed samples.
These measurements do not change S/I grades or release authority.

The first build inventories current files. It may show stale native bindings
until sync refreshes the derived `progress_*` tables in `native.sqlite`.
`--graft` records dated file counts in `progress_graft` and source mention
counts by status and category in `progress_graft_source` and the coverage
history. Each breakdown covers the same mentions; do not add them together.
The dashboard shows aggregates only, with no change to S/I credit.
Use `./doctor graft` from the integration root for live counts.
Plain `sync` preserves the last dated measurement
without needing the fork. The dashboard and database are graph inputs, so
rebuild once more after rendering. Never replace the native index with a
bare corpus build. Normal doctor and startup verify the evidence, history
and chart snapshot IDs. Harness preflight remains independent of those gates.

The two versioned inputs are `research/assessments/semantics.json` and
`engine/docs/behaviours.json`. The semantic registry lists filenames relative to
`research/assessments/domains/`; citation decisions live in
`research/assessments/citation-review.tsv`. Increment the corresponding version when changing
the cohort (including subsystem assignments); evidence changes alone make a new
snapshot. Keep `research/progress/coverage-history.json` in version control. Repeating an
unchanged sync adds nothing.

`python3 -B progress/evidence_progress.py gaps` lists missing links, known
differences, functional behaviours without regression links and unresolved
owners by linked behaviour count. Link count is potential impact, not proof
of a blocker. Query `progress_owner` by build/address against `functions`
with `variant='original'`; join `progress_link.behaviour` to
`progress_behaviour.id`. JSON records retain source, implementation, test and
result paths. `progress_file` fingerprints them. `progress_lead` is a textual
finding candidate, never semantic credit. `progress_context` stores queue
evidence and repeat scenarios separately from qualified observations.
`progress_topic` indexes examples, not exhaustive counts.

`python3 -B progress/evidence_progress.py corpus` lists the research inputs
and their unit counts. Use `corpus --finding 1499` for a finding or
`corpus --owner 0x08283856` for candidate source references. In the private
index, join `progress_document` to `progress_unit` by path and to
`progress_citation` by `(path,locator)`. `progress_native` uses `(build,address)`
for all original records. `progress_finding` preserves the ID and inferred
category, `progress_reference` indexes mentions of earlier findings, and
`progress_opcode` joins static record frequencies to compiler names, later
readings and handlers. `progress_balance` joins both key maps and the
global-consumer census, leaving unknown offsets or globals null.
`progress_claim` keeps overlapping studies separate. `progress_disposition`
records the exact-start triage, including withheld credit. For the findings
log its locator is a finding ID, not a physical line.
Join `progress_identity` on `(build,address)` for exclusive `S0`, `S1a`,
`S1b` or `excluded` identity grades, overlapping routes and cross-build
evidence. `progress_owner.level` remains numeric: 1 includes both S1 tiers;
2–5 still require explicit whole-function assessments. `progress_owner.spec`
is null without a scoped study, even for an inferred purpose. Dashboard
thresholds and byte counts are cumulative. See the [classification rules](../../research/engine/progress-method.md#corpus-classification).

## RE progress dashboard

The sibling checkout's `research/progress.md` separates recovery, identity,
semantic understanding, implementation and verified retail parity. It does
not average them into an overall score.

- The generator checks the original count against the October 19 effective
  recovery receipt when present and reads the engine queue for work counts
  and gate status. Without those files it labels the recovery snapshot and
  omits queue counts. Campaign reach and the four opening pairs are dated
  evidence from the engine status, not refreshed gameplay tests.

- `SNAPSHOT` in [progress_report.py](../progress/progress_report.py) records the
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
python3 -B progress/progress_report.py --binary /path/to/owned/sacred --check
```

For a private preview, use an existing output directory and disable history:

```sh
python3 -B progress/progress_report.py --binary /path/to/owned/sacred \
  --out /path/to/scratch/progress.md --no-history
```

Without `--check`, a missing binary produces a snapshot-only report and
drift is a warning, not a failing exit. The generation date is not a new
census date. With Matplotlib, the generator also writes snapshot charts
`progress/progress.png` and `progress/progress.svg` under the Markdown’s directory. Without it, the report
omits the image rather than embedding a stale chart.

The defaults target `progress.md` and `progress/progress-history.json` in a sibling
`research/` checkout. `--out` **does not redirect history**. Unless disabled,
history is read even in snapshot-only mode; a measured run writes it, replacing
any entry with the same date and SHA-256. Use `--history PATH` to redirect it.
The report links assume the research layout and may include the binary's
relative path. Review generated content before sharing.

## Local workflow helpers

- `godot_lsp.py` bridges stdio to a loopback recovery-mode editor, not a
  gameplay session. Supply the project and runtime directories explicitly.
- `workspace/openheilig-main.sh WORKSPACE PROFILE [OMP_ARGS...]` starts `omp` only
  when called explicitly. Relative profile paths resolve from `WORKSPACE`.
- `workspace/phase_workflow.py --workspace ROOT --state WORKLIST` validates packet
  order and acceptance evidence without granting launch authority.
- `workspace/workflow_capabilities.py --out CACHE` reads a local cache. Add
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
python3 work/m001-oracle/tools/binary/decompile_audit.py \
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
python3 work/m001-oracle/tools/binary/decompile_audit.py \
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
<idalib-python> work/m001-oracle/tools/binary/decompile_dump.py \
  <binary-or-i64> "$PRIVATE_OUTPUT/new-dump"
python3 -m unittest discover \
  -s work/m001-oracle/tools/binary/tests -p 'test_decompile_audit.py' -v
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
