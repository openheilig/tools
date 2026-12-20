# OpenHeilig — tools

**Purpose:** The programs this project runs against a Sacred Gold install:
parsers, binary-analysis helpers, parity gates, harnesses and shims.

The project uses the `LD_PRELOAD` shims to drive the retail game.

Retail readers need files from an install you own. Synthetic tests and the
recovery tools can run without launching the game. No game data is bundled.

**Private workspace, 2026-12-20:** Run `./doctor graft` at the workspace
root for live [file coverage](binary/README.md#local-source-graph).
The totals include documentation, screenshots and metadata as well as code.
The [evidence refresh](binary/README.md#evidence-inventory-maintenance)
records a separate dated count in the dashboard and relations database.

This checkout also holds private operational tooling. Check the
[public tools repository](https://github.com/openheilig/tools) for what ships.
Machine-specific NAS settings and raw evidence stay here; a public tool with
the same name can require different inputs.

From the workspace root, `./doctor nas` prints `/mnt/nas-projects/Code/openheilig`
even offline. Startup and harness checks show the same configured path without
contacting the NAS. Only `./doctor nas --check` probes the mounted cold store.
Neither command mounts it. Keep working in `work/m001-oracle/` and save runs
under `evidence/runs/`. If a required archive is remote-only, reconnect before
restoring it. Never create a local substitute at the mountpoint.

Public development tools, not a bundled retail runtime or a completed 1:1
verification system. The [source update notes](SOURCE-UPDATE.md) distinguish
reusable explicit-input tools from private capture infrastructure excluded from
this update. The engine's [current status](https://github.com/openheilig/engine/blob/main/docs/development-status.md)
describes the playable source snapshot and its remaining limits.

**Local source snapshot, 2026-12-19:** The December 14 addition is the
[RE progress generator](binary/README.md#re-progress-dashboard) for
`progress.md` in the sibling research checkout. The generator and dashboard
are in the local snapshots, not yet on the respective `main` branches on GitHub.
It compares four static measurements and a binary hash with recorded values.
It does not measure port completion or rerun the full decompilation census.

See [drive/](drive/) for the capture relay and guarded wrappers, [system/](system/)
for hash-checked recovery, and the [November 18 inventory](SOURCE-UPDATE.md)
for earlier additions. Run inputs, captures and storage settings stay private.
The [findings-log checker](parity/log_check.py) validates new research entries and
reports the pinned legacy exceptions.

Historical capture/patch/profiling drivers can launch, terminate or mutate local
processes/files. Read their headers first; this source update does not
authorize or qualify their execution.

## Portable relations database

Launch **OpenHeilig Research Explorer** from the tools checkout with Python
3.11 or newer. No packages, network access or game installation are needed.

```sh
python3 progress/explorer.py
```

It opens the [committed snapshot](../research/README.md#portable-relations-database)
from the sibling research checkout. For a standalone copy, download
[explorer.py](progress/explorer.py) and the compressed database together,
then run `python3 explorer.py openheilig-relations.sqlite.gz`. The viewer
checks the unpacked SHA-256, uses a temporary read-only copy and listens
only on `127.0.0.1`. Use `--no-open` to print the URL without opening a
tab, `--port 8778` to choose a port, and Ctrl-C to stop.

Use **Names** to search by label or ID across heroes, creatures, equipment,
skills, locations, scripts and research findings. Labels retain their source
language. A location can be a destination identifier rather than a town
name. Unknown entries keep their IDs. Procedure vectors are local to a
tree, and a branch finding does not describe the entire function.

Technical labels are searchable, not translations. For example, item 599
has the type key `TYPE_NATURE_WOLF_VAMP2` and model `WOLF.GRN`. An untitled
quest can show its entry hook. A placeholder procedure shows its region
and spawn slot. In **Names**, `portal_source` identifies the calling script;
`position_match` is a unique same-tree XY match, not a layer or place name.
A `vtable_slot` identifies a structural position, not a verified purpose.

Open **Heroes** to follow a campaign tree or animation body. Select a
quest, item or motion to see its map. Each branch opens a related record
or filtered list. The center jumps to the tables, which retain every link
even when the map previews only six per side. On small screens the branches
stack beneath the center.

Start with **Stair command remapping** on the overview to compare the
three documented addresses. Follow callers and callees by clicking their
addresses. Function search accepts addresses, builds, source hash fragments
and identified names or documented purposes. Under **Quests**, choose
tree 20 and search for 32, then follow 824 → 678 → 677. Select an item set
or an animation ID to find other items or motion slots that share it.

### Rebuild the snapshot

Run `python3 -B progress/public_relations.py NATIVE CATALOGUE OUTPUT` from
the tools checkout beside the matching engine checkout. Supply read-only
snapshots of the native index and schema 29 catalogue. Use a new output
path outside the repositories. Neither source database is a release file.

The export keeps numerical IDs and offsets, source hashes, classification
reasons, grades, scoped names and research titles. It omits paths,
dialogue, book text, raw annotations, code, search indexes and save data.
It is a selection of relations, not a backup or a replacement for the
private tools. Review the output separately before distribution.

```sql
-- Which procedures does the Dwarf pirate quest call?
SELECT caller, callee, file, offset FROM procedure_edge
WHERE tree = 20 AND file = 'funkcode' AND offset IN (74493, 57827);

-- How many eligible Linux functions reach each documented threshold?
SELECT count(*) AS eligible, sum(level >= 1) AS identified,
       sum(level >= 4) AS verified FROM progress_owner
WHERE build = 'linux1002' AND excluded IS NULL;
```

Join native functions to outgoing edges on build, address = caller and
variant. An edge is a text reference, not proof of execution. Join a
script site to its catalogue source by source ID and keep tree, file and
offset together. Behaviour links refer to the engine's behaviour catalogue.

## Private lookups · 2026-12-19

- [Native owners](binary/README.md#private-relations): binary SHA, address and variant. Use this for the NPCstate branch and its helpers.
- [Retail catalogue](formats/README.md#offline-retail-catalogue): build, tree, file and offset. Use this for the Dwarf quest's named calls; it cannot tell which operand the port rejected.
- [Engine result](../engine/docs/development-status.md): the integrated Godot 4.8 check now exercises the pirate stable through the Quest 37 reload. The 4.7.2 refusal is historical.
- Run the [dashboard generator](progress/progress_report.py) on `integration/tools`; it writes to `integration/research`, never the frozen public checkout. Its live measurements do not grade quest execution.

## Role in the port

The engine is a playable early alpha. The December 5 mounted Q37 result
covers a bounded Seraphim opening loop. It is not a new run on the Godot 4.8
stable checkout or a claim of retail parity. Passing a component check is not
whole-game acceptance.

| Tooling | What a passing result can show | Remaining limit |
|---|---|---|
| Explicit-input readers and synthetic tests | Decoding, refusal and ownership behavior for specified inputs | Not campaign/class breadth or a native runtime comparison |
| Independent decoder/parity gates | Agreement between named decoders on the same owned data | Not complete gameplay, UI, chronology or audio parity |
| Replay and route harnesses | Recorded state/interaction regression within a declared route | Not an exhaustive campaign playthrough; legacy drivers need separate review |
| Image/audio comparisons | Reported pixel or signal differences for matched supplied inputs | No automatic proof of visual equivalence, audible playback or correct timing |

Start with the [synthetic test entrypoints](SOURCE-UPDATE.md#local-test-entrypoints)
and explicit-input readers. The engine's
[development status](https://github.com/openheilig/engine/blob/main/docs/development-status.md)
owns component results, playable coverage and performance limits; the
[research findings](https://github.com/openheilig/research) own provenance.
Use the [engine's next priorities](https://github.com/openheilig/engine#next-priorities)
for work order. A successful tool run establishes only the result it measured.

Full-campaign coverage, platform support and native qualification remain separate
work. Tool and test counts do not imply an overall completion percentage.

## Start here

| I want to… | Read |
|---|---|
| read a `.pak`, a save, or the script bytecode | [formats/](formats/) |
| pull something out of a stripped binary | [binary/](binary/) |
| interpret or check the RE dashboard | [generator and provenance](binary/README.md#re-progress-dashboard) |
| restore a scene unit or GPU trace from a trusted manifest | [scene restore](system/restore_cold_unit.py), [trace restore](system/restore_gpu_trace.py) |
| understand the historical community survey | [vk/](vk/) |
| watch, patch or trace the running game | [live/](live/) |
| prove a decoder is right | [parity/](parity/) |
| play the game headlessly and capture it | [drive/](drive/) |
| interpose on the retail process | [shim/](shim/) |
| ground-truth `.GRN` against the retail runtime | [granny_oracle/](granny_oracle/) — **blocked**, read its README first |

Nothing here forms a verdict on its own. What the tools *found* is written up
in [research](https://github.com/openheilig/research); the rule that decides when a finding counts is
[research/method/discipline.md](https://github.com/openheilig/research/blob/main/method/discipline.md).

The tools READMEs describe what to run; the investigations belong in research.
For the restore utilities, read each script's header and `--help`. They copy
evidence without replacing existing files; they do not replay a trace.

## Layout

```
formats/         one parser per file format the game ships
binary/          static recovery and native corpus navigation
progress/        research corpus classification, evidence history and dashboard
workspace/       checkout guards, workflow helpers and retention checks
live/            the running process, and the machine it runs on
parity/          decoder comparisons, regression gates and findings-log validation
drive/           front-ends that play the game and capture what it drew
shim/            32-bit LD_PRELOAD interposers
granny_oracle/   historical Granny2 converter probes
system/          manifest-bound scene and GPU trace recovery
vk/              community corpus tools; no corpus or credentials included
```

## Running them from a fresh clone — read this first

Some scripts honor these variables; they are not universal overrides:

```sh
export SACRED_INSTALL=/path/to/your/sacred/install
export SACRED_PORT=/path/to/the/engine/checkout   # only the tools that drive it
```

**Correction, 2026-10-05:** the earlier promise that these two variables made
every fresh-clone script work was false. Several drivers still call through
the private `analysis/tools` layout; binary/corpus helpers can retain fixed
workspace paths. The engine itself uses `--install=PATH`, then remembered
configuration, not `SACRED_INSTALL`. Check both the entrypoint and its invoked
helpers before running a tool outside the private workspace.

Start with explicit-input readers such as `formats/pak.py`,
`formats/startcode.py`, `formats/parse_trg.py`, `binary/vtables.py`,
`binary/ehframe_funcs.py` and `binary/xrefs.py`; read each usage/header and
supply your own files. Do not copy our private install, launcher, captures or
databases to make a corpus-specific recipe run.

Shell wrappers using `harness.sh` run the offline branch and routing
preflight. They report Graft freshness without rebuilding or requiring
a graph. The native release check remains independent.

The integrated harness isolates new outputs in `evidence/runs/` and
refuses the old fixed-path capture observer. Do not use manual legacy
preloads as a health check or to bypass native launch controls.

`parity/start_scene_gate.sh` is a world-only regression ratchet that can
update its baseline. It is not zero-difference retail equality and does not
gate the HUD. Independent decoder checks, simulation replay and actual
visible/audio/player-route acceptance remain separate proof channels.

## Not here

Third-party binaries (Ghidra, innoextract) are **not** in this repo. Compiled
output (`live/altest`, `shim/*.so`) is regenerable and untracked.

## Related

This is one of three repositories:

- [engine](https://github.com/openheilig/engine) — the reimplementation: an open Sacred Gold engine on
  Godot that reads your own retail install. Use the private 4.8 integration branch for development.
- [research](https://github.com/openheilig/research) — what the formats are, and how each finding was
  established.

See [where work belongs](https://github.com/openheilig/research#where-work-belongs)
for the publication workflow and what stays in local evidence storage.

## Licence

MIT — see [LICENSE](LICENSE). Covers this source only; it grants no rights in
Sacred or Sacred Gold.

## A deliberate omission in `live/patch_1002.py`

The LGP Linux build needs two unrelated kinds of patch to run today. This
repository carries only one of them.

**Included — compatibility.** A 2005 binary against modern glvnd, Wayland and
X: the GL extension block, the eighteen capability-check sites that read a
now-NULL `glGetString`, the failure branch that follows, the VRAM cache that
parses an `Xorg.0.log` Wayland does not produce, and the launcher dialog.

**Not included — activation.** The sites that defeat a technological
protection measure are kept outside this repository. Distributing a tool
primarily designed to circumvent such a measure is prohibited in its own
right, separately from copyright — US DMCA §1201(a)(2)/(b)(1), EU InfoSoc
Directive Art. 6(2) — and the interoperability carve-outs do not clearly
reach access-control bypass.

`live/patch_1002.py` loads those sites from a private module if it is present
and prints `(activation sites not present -- compatibility patches only)` if it
is not. On an already-activated install the compatibility patches alone produce
a working binary.
