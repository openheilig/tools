# ![OpenHeilig Tools](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/tools-banner.jpg)

[Engine](https://github.com/openheilig/engine) · [Research](https://github.com/openheilig/research) · **Tools**

**Explore Sacred Gold data, run independent decoders and compare the results.**
Start with the browser-based Research Explorer or use the command-line readers
against a copy of the game you own. No game data is bundled.

[Status](#status) · [Explorer screenshots](#screenshots) · [Start here](#start-here) · [Run Explorer](#portable-relations-database) · [Coverage](#coverage) · [Layout](#layout)

## Status

| Task | What you need |
|---|---|
| [Browse online](https://oh.rlinev.ru/relationsdb/) | A browser |
| [Run Explorer offline](#portable-relations-database) | Python 3.11+ and the [research snapshot](https://github.com/openheilig/research#portable-relations-database) |
| [Decode game files](formats/) | Your own install and the reader’s listed dependencies |
| [Compare engine output](parity/) | Godot 4.8 stable for engine runs and matching reference inputs |

## Screenshots

**Research Explorer** connects game data to the scripts and models that use it.
Pick a hero to compare campaigns. The Vampiress has different animation slots
for her day and night forms.

![Hero 6 linked to both campaigns and the motion slots of two bodies](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-heroes.png)

<details>
<summary><strong>Quests and NPCs</strong> — follow a script call or look up a character’s name.</summary>

The Dwarf’s pirate camp calls a regional setup routine, which calls the horse
trader’s script. [Run the same query in SQLite](https://github.com/openheilig/research#query-with-sqlite).

![Quest call chain from procedure 824 through 678 to 677](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-quest.png)

Two NPCs can share a creature type but have different names in the script.

![Type 146 appears as both Ice Elf and Captain of the Ice Elves](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-npcs.png)

See [how placement names are resolved](https://github.com/openheilig/research#portable-relations-database)
before joining records by type alone.

</details>

<details>
<summary><strong>Models, materials and textures</strong> — trace the Gladiator’s equipment to its artwork.</summary>

![Gladiator model relationships](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-models.png)

![Gladiator legs material and texture node](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-materials.png)

![Gladiator body texture references](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-textures.png)

</details>

<details>
<summary><strong>Creatures and equipment</strong> — compare skin overrides and item bindings.</summary>

![Fading Spirit linked to its model and skin override](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-creatures.png)

![Feac’s Torso and its asset bindings](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-equipment.png)

</details>

<details>
<summary><strong>Native code</strong> — compare coverage and follow references across builds.</summary>

![Dashboard separating native source recovery from engine behavior tests](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-overview.png)

![Stair command references and corresponding Windows addresses](https://raw.githubusercontent.com/openheilig/engine/main/docs/screenshots/explorer-references.png)

</details>

### Before running local tools

See [drive/](drive/) for the capture relay and guarded wrappers, [system/](system/)
for hash-checked recovery, and the [November 18 inventory](SOURCE-UPDATE.md)
for earlier additions. Run inputs, captures and storage settings stay private.
The [findings-log checker](parity/log_check.py) validates new research entries and
reports the pinned legacy exceptions.

Historical capture/patch/profiling drivers can launch, terminate or mutate local
processes/files. Read their headers first; this source update does not
authorize or qualify their execution.

## Portable relations database

[Open Research Explorer online](https://oh.rlinev.ru/relationsdb/) to browse the
public snapshot without installing anything.

**Run offline** from the tools checkout with Python 3.11 or newer. No packages,
network access or game installation are needed.

```sh
python3 progress/explorer.py
```

It opens the [committed snapshot](https://github.com/openheilig/research#portable-relations-database)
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

**Creatures**, **NPCs** and **Equipment** use version 5’s `entity` table.
The same type can have several roles. Join `entity.type` to `npc.type` for
individual script sites and `armour_switch.mesh` for armour variants. For
hero bodies, `entity.type` is the body ID and `hero_type` is the character.
Models without a skin override use the texture nodes on `entity.model`.
A replaced default remains visible for comparison but is not an active skin.

**Models**, **Materials** and **Textures** search the snapshot by
name or ID. Material numbers are local to a model: join `draw_group` to
`material` on `(model, material)`, then to `model_texture` on `(model, node)`.
A nonzero `item_model.skin` overrides the model default. `npc_usage` counts
references by item type and tree, not live spawns. Missing links do not imply
unused assets. Use the matching version of the viewer and archive.

### Rebuild the snapshot

Run `python3 -B progress/public_relations.py NATIVE CATALOGUE OUTPUT GLOBAL_RES` from
the tools checkout beside the matching engine checkout. Supply read-only
snapshots of the native index and schema 29 catalogue. Use a new output
path outside the repositories. Neither source database is a release file.
For version 6, `GLOBAL_RES` is the matching English `scripts/us/global.res`
from your installation. The exporter checks both the file and the allowed
placement name set. It stores only the name and resource hash per script
site, never the resource file. Search `placement` in the Names kind filter
to see aliases. German `ä`, `ö`, `ü` and `ß` match `ae`, `oe`, `ue` and
`ss` without changing the displayed spelling.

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

## Coverage

The Dwarf collected all three Quest 34 amulet pieces through gameplay
inputs. A separate prepared Godot 4.8 check reached Quest 51. Neither
result proves a complete campaign or a match with the original game.

| Tooling | What a passing result can show | Remaining limit |
|---|---|---|
| Explicit-input readers and synthetic tests | Decoding, refusal and ownership behavior for specified inputs | Not campaign/class breadth or a native runtime comparison |
| Independent decoder/parity gates | Agreement between named decoders on the same owned data | Not complete gameplay, UI, chronology or audio parity |
| Replay and route harnesses | Recorded state/interaction regression within a declared route | Not an exhaustive campaign playthrough; legacy drivers need separate review |
| Image/audio comparisons | Reported pixel or signal differences for matched supplied inputs | No automatic proof of visual equivalence, audible playback or correct timing |

Start with the [synthetic test entrypoints](SOURCE-UPDATE.md#local-test-entrypoints)
and explicit-input readers. The engine's
[development status](https://github.com/openheilig/engine)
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
| inspect research coverage and follow references | [Research Explorer](#portable-relations-database) |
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
progress/        portable database export and offline Research Explorer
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
export OPENHEILIG_EVIDENCE=/absolute/private/output   # outside both repositories and game data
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

Workspace-only capture, retention and publication controls are not prerequisites
for the portable viewer. Do not run native capture scripts as a health check.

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
  Godot 4.8 stable that reads your own retail install.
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
