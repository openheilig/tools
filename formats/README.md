# formats — the parsers

**Status:** Working
**Purpose:** Inspect owned archives, scripts and executable tables, export
selected assets privately and compare supplied audio.

The parsers contain no game data.

Some readers share helpers. For example, `grn_bonenames.py` and
`grn_motion.py` import `grn_tagwalk.py`. See [parity](../parity/) for
comparisons with independent implementations.

| Tool | What |
|---|---|
| `pak.py` | Sacred `.pak` reader, both container shapes. |
| `parse_trg.py` | `TRG v1` resource parser (what `Triggers.PAK` actually is). |
| `startcode.py` | `Start/FunkCode.bin` script bytecode parser. |
| `armascript.py` | Armalion `ACS` compiled scripts, checked call-for-call against the `.txt` source shipped beside them — 58 of 59 functions, plus the branch condition codes against the source's own `!`. The only source↔bytecode pair in any Sacred build. |
| `globalres.py` | `scripts/<lang>/global.res`, both ways: `res:N` by slot, and the engine's own by-name hash so a numeric resource id resolves to its English text. |
| `grn_tagwalk.py` | Independent tag walker for Granny 1.x `.GRN` entries in `models.pak`. |
| `grn_bonenames.py` | Bone index → bone name resolution across `.GRN` entries. |
| `grn_motion.py` | `kind=65` motion-entry probe — the animation data. |
| `opengrn_sweep.py` | Compare the tag walk with an external decoder supplied via `OPENGRN_TOOLS`. That code runs locally and is not bundled. |
| `grn_shoes.py` | Historical prototype mesh export, not the current renderer. |
| `artcoeffs.py`, `uinames.py` | Read combat-art coefficients and UI names from an owned executable; both offer `--check`. |
| `export_terrain.py` | Export one world region for the Godot terrain viewer. |
| `preview_terrain.py` | Composite exported cells into a PPM — validates the pipeline without Godot. |
| `compare_world_resources.py` | Read-only census and comparison of world trigger/resource archives. |
| `script_content_census.py` | W0 baseline-hash-bound exact script file/span/content identities across 16 campaign/class trees; not semantic equivalence. |
| `script_opcode_inventory.py` | Record-framing inventory over exact-content representatives; not reachability or runtime frequency. |
| `script_actor_item_census.py` | Creature/item definitions and tolerant research-decoder operand candidates; production VM joins supersede candidate interpretation. |
| `retail_catalogue.py` | Private SQLite metadata index of the installed Linux oracle, its script trees and a separately bound retained native observation. No execution or extraction of asset payloads. |
| `class2_life_reference.py` | Authored source-derived class2 life cases with selected machine constants/input identities; not native observations or R0 admission. |
| `art_skill_reference.py` | Skills20/25 source-equation controls and owned template/art-coefficient joins; saved totals are not unreduced inputs, no native/R0 admission. |
| `audio_compare.py` | Bounded PCM16 WAV level/timing/spectral measurements; no cropping, resampling, normalization or parity verdict. |
| `lgp_font_metrics.c` | Generate a private layout and glyph-alpha cache from the owned LGP AntiquaSSK face and its FreeType 2.3.6 library. |

The formats themselves are documented in
[research/formats/](https://github.com/openheilig/research/tree/main/formats/).

## Finding the install

`grn_tagwalk.py`, `grn_bonenames.py`, `grn_motion.py` and `export_terrain.py`
use `SACRED_INSTALL` or fall back to `../../../install` relative to this
directory. The terrain exporter also accepts `--game`; set `--out` to a
private directory rather than relying on its historical `godot-port` default.
`grn_shoes.py` instead takes explicit archive and output paths.

## LGP dialogue metrics and glyphs

Build on Linux i386 or with a 32-bit compiler and FreeType development files.
Use only a trusted owned installation: the generator executes its bundled
FreeType library. The engine reads only the resulting bounded JSON.

```sh
work=$(mktemp -d)
face="$SACRED_INSTALL/font/antqs__.ttf"
cc -m32 -O2 $(pkg-config --cflags freetype2) lgp_font_metrics.c -o "$work/lgp_font_metrics" -lfreetype
cache="${XDG_DATA_HOME:-$HOME/.local/share}/godot/app_userdata/OpenHeilig/retail-font-metrics"
key=$(sha256sum "$face" | cut -d ' ' -f1)
if LD_LIBRARY_PATH="$SACRED_INSTALL/lib/lib1" "$work/lgp_font_metrics" "$face" > "$work/metrics.json"; then
    mkdir -p "$cache"
    mv "$work/metrics.json" "$cache/$key.json"
fi
```

The schema-3 cache retains fitted metrics, glyph alpha, and the rectangle
used to reconstruct RGB padding for filtered edges. Regenerate older caches.
Keep generated caches private. The generator refuses a modern FreeType even
if it loads the same face.

## Offline retail catalogue

**Current retained catalogue: schema 29.** The [catalogue guide](../../../../evidence/workflow-reference-20261016/retail-oracle.75G00UMk/README.md)
covers the schema 22–29 additions: wording, starting gear, teleport and
placement links, book text, build/version/platform and hero relations.
`view_catalogue.py` uses `catalogue_relations.py` to follow those links.
The 845 `hero_animation` slots and 6,316 `hero_quest` declarations are not
counts of unique clips or played quests. For the Dwarf, query `procedure_edge`
in tree 20; `script_site` is selective. Use `native.sqlite` for binary
owners and the engine check log for execution. Keep the retained catalogue
read-only; the example below builds a separate file.

From the private workspace, use the English Linux install, retained chapel
run, Linux1002 analysis image, its `chunks/00036.c` voice selector export
and `tmp/global-order-20260907/asset-glue-20260921`
texture-manager capture. Use a fresh filename inside workflow scratch. The
reader rejects mismatched routine bytes, capture digests or archive headers.
The derived `pak/models.tmp` is optional for generation; keep it available for
the merged-header cross-check and corresponding full retail regression.

```sh
umask 077
export TMPDIR="$PWD/evidence/workflow-reference-20261016"
F=work/m001-oracle/tools/formats
export CATALOGUE_DB="$TMPDIR/retail-catalogue.sqlite"
python3 -B "$F/retail_catalogue.py" --output "$CATALOGUE_DB"
python3 -B -m unittest discover -s "$F/tests" -p 'test_retail*.py'
python3 -B -m unittest discover -s "$F/tests" -p test_startcode.py
sqlite3 -readonly "$CATALOGUE_DB" 'SELECT * FROM provenance'
```

Private derivative, never a game resource or publication input. Keep one
verified index per active oracle identity. Builds refuse existing files. Use
`source` for hashes and paths, `provenance` for source rules, `tree` and
`binding` for campaign-specific script mappings. `coverage` measures framing,
not execution. Preserve tree, file, offset and ordinal in comparisons; repeated
weights, absent callbacks, blank definitions and duplicate names are meaningful.
`item_raw` includes every numbered slot; `item` is the derived lookup.
`models` and `animations` include rejected roots so counts cannot imply usable
geometry or rig binding. `npc` is CreateNPC, not a friendliness test. `enemies`
is the directed faction default toward a hero. `portals` lists instructions,
not guaranteed travel links. `stashes`, `loot`, `spawn_candidates` and `events`
describe script sites, not every possible playthrough. Verify selected operands
against the original source and native witnesses before implementing behavior.
`witness_frame`, `observation`, `observed_equipment` and `observed_animation`
refer to captured runtime state. An observed motion number resolves to a clip
through the selected model header, not a graphics API observation.

Relationship joins (`provenance` and `native_rule` record origins, branch
scope and verified binary spans):

- `npc_animation`, `creature_animation`, `model_animation`: authored motion
  slots; `action_animation` gives the base weapon-mode selector. Script calls
  in `scripted_animation` are candidates, not proof a handle is unique.
- `item_hero` and `exclusive_equipment`: unrolled descriptor class gates,
  not a promise of usability. `armour_variant` maps wearer meshes separately.
- `hero_spell_animation`: the class learn mask plus conditional cast slots.
  `spell_animation` covers other caster bodies without assigning ownership;
  `combat_art_animation` keeps weapon and mount branches separate.
- `model_texture`, `material_texture`, `draw_texture` resolve file nodes,
  materials and groups. `item_texture` and `npc_texture` apply direct overrides.
  `texture_usage` is the reverse lookup. Never substitute a similar filename.

Schema 3 distinguishes verified absence from unknown data. Use
`npc_motion_status` for the whole declaration population, including actors
with no authored motion. `model_motion_status` reports differences from the
merged cache without replacing the authored table. `texture_probe` retains
the replayed final hash bucket, probe length and loose-file check. A zero-byte
embedded image plus an exact lookup miss and absent loose file is not grounds
for fuzzy substitution. In `hero_spell_animation`, a `ride_rejected` row is
an excluded context, not a missing clip. Keep the corresponding on-foot rows.

Schema 4 adds `retail_links.py` and `retail_links.sql`. Keep both beside the
builder. `script_edge` stores selected typed operands once per distinct stream.
Use `script_site` for tree-local owners; consult `shape` before interpreting
NULLs. An expression, unknown operand or missing target is not a default value.

- `npc_dialogue` → `dialogue_effect` by tree and vector; `quest_links`,
  `quest_dependency`, `quest_reward` and `quest_objective` describe possible
  script operations, not a required route through them.
- `rune_hero`, `starting_skill`, `skill_art`, `npc_loadout`, `equipment_set`
  and `scripted_equipment` separate learning, saved state and gear requests.
- `enemy_spawn_band` → `spawn_level` by tree, file and band offset. Keep
  alternatives and repeated weights. `quest_drop_pickup` includes removal
  operations. `shop_candidate` and `pricing_inputs` are not live inventories.
- `animation_marker`, `animation_audio`, `creature_sound`, `script_audio`,
  `spell_visual` and `effect_resource` index conditional media selections.
  Voice cases require the pinned 84D847E span; never join via weapon profiles.
- `npc_geography`, `portal_geography`, `door_control`, `trigger_interior`
  and `terrain_texture` distinguish cell/sector data from static pixel offsets.
  Do not join script trigger names to physical trigger IDs by spelling.

Schema 5: use `retail_miss` for the initial CreateNPC, nonzero rune and
literal audio lookups rejected by the installed Linux build. `lookup_result`
is the conditional native lookup result, not a foreign key or evidence of
execution. `dialogue_registry` retains duplicate declarations; the earliest
matching registration wins. `script_audio` separates tag-22 buffer candidates
from literal keys. `rune_spell.unfiltered_pool` is not a class learn gate.
Never fill these misses from another tree, a nearby ID or a similar filename.

Schema 6 also requires the private `builds/`, `analysis/builds/`,
`analysis/decomp/`, `analysis/lgp-2010/` and `armalion-install/` sources.
`retail_builds.py` fingerprints media in place. `build_inventory` is keyed by
distribution or variant; `binary_sha256` identifies executable bytes, not
installer bytes. Keep package-only rows, servers, local derivatives and
community distributions separate from retail clients. `source_origin` maps every
source path to its build and role. `dataset_origin` identifies the target
of existing lookups; use `build_rule` for the distinct analysis image.

Join `armalion_item` to `build_symbol` on build, type = ident and family
`type`. Never join by numeric ID alone. `build_resource` compares the English
Windows tree against installed Linux content. `build_tree` exposes a Windows
script tree only when every bound input has matching bytes. This does not
transfer execution evidence or prove equivalent interpreters.

Schema 7 adds `retail_windows.py`. Requires `load-opt/russian-retail/data/app`,
the pinned private innoextract 1.9 tool there under `tool/usr/bin` (relative
to `load-opt/russian-retail`), and 7z. Selected package members are read in
private temporary directories, one package at a time. No installer is run.
Use `win_tree` rather than `build_tree` for independently decoded Windows
campaigns. `win_member` and `win_stream` retain container path, member name,
size and hash. Windows script operand interpretations are static candidates.

Schema 8 reads each Windows update's companion `GameServer.exe`, `global.res`
and available AMH7 templates from the same package as its client. Start at
`win_patch_coverage`. `win_patch_member` identifies the package, exact
member and SHA-256. `win_server_type` and `win_server_ability` offsets are in
that server, not the packed client. `win_template_art` offsets are in decoded
C7 sections. Keep server rows out of `win_ability` for the client build key.
A missing anchor means no supported table was read, not an empty table.
No loader or game execution is part of rebuilding this index.

Schema 9 verifies each earlier Windows client's VOB ProtectCD/DVD signature
and build stamp against the matching entry-point fields. `win_patch_coverage`
reports `protected`, not `packed`. `protector_build` and `protector_date`
identify the wrapper, not the game release or a compression algorithm.
`marker_offset` is relative to the extracted client image. A protected image
has no decoded client rows; the companion server stays a separate source.

Schema 10 groups the official Sacred Plus 1.8.2.6 patches and the 2023
Internacional distribution by edition. Keep the pinned private receipt
`plus-compare.NXVFsMhw/comparison.json` under workflow scratch. The builder
checks all six media hashes and patch server and resource identities without
rerunning the installer. Query `plus_comparison` for whole files and
`plus_ability` or `plus_type` for record evidence scoped to member and patch.
A matching server record does not qualify a protected client.

Schema 11 also reads demo audio members, both Gold audio trees, and the US
and German Armalion banks. `audio_coverage` separates source availability
from symbol, clip and loose-track coverage. `speech_cue` is an adjacent
matching script-key candidate, not an observed utterance. Keep build,
campaign, variant and source keys when following `evidence_site` links.

The current build consumes the private `retail-oracle.75G00UMk/plus-media-v16.json.gz` and
`retail-oracle.75G00UMk/speech-windows.json` receipts, original combat logs,
`outlaw-wake.7hxCpb/retail`, the retained LGP runs and copies listed in
`retail_history.SAVES`, `native-genuine-c4-29`, the build53 load report and
its referenced HP chronology, and `c0c1-native-audio.iSknyv/audio.wav`. The
ordinary build neither extracts installers through Wine nor runs a game.
To remeasure on an existing isolated Plus extraction, run
`python3 -B retail_media_evidence.py CATALOGUE EXTRACTED_ROOT NEW_OUTPUT`
from this directory. Use a verified v11 or newer catalogue and a new private
workflow filename. The measurement requires local NumPy, SciPy and FFmpeg.
Review any differences before updating the receipt binding. Preserve the
manifest alongside the receipt. No playable audio or text is exported.
Historical trace hashes are not proof that the original executable was
identical. `history_frame` remains separate from the chapel control.

`retail_media_evidence.speech_windows(db)` remeasures the speech receipt
from a read-only schema 12+ connection. Keep weak windows and partial tails.
`restart_pair.before_hp` comes from the actual save, not the last image.
For these hash-pinned AMS/A0 hero heads only, +439 holds 19 filtered slot
refs, +969/973/977 cache/max/live HP and +997 XP. Byte-checked LGP spans
`creature_save_load` and `stat_save_load` bind the field layout. Check
`initial_observed_hp` against the save; `after_hp` is the first captured
image, which may be later. No change to source-admission or gameplay gates.

Schema 14 also requires the eight complete `retail_history.TRACES` sessions
(manifests and unmodified gameplay JSONL), both mix manifests, the retained
`c0c1-native-pipewire.dpnHCq/native.pcm` and the private `pipewire-evidence.json`
beside `speech-windows.json`. `retail_media_evidence.pipewire(db)` recomputes
the latter PCM measurements from a read-only catalogue. Keep recording IDs separate.
The private catalogue restores missing indexed qualification traces on
demand. `audit/qualification-cold.json` binds one compressed frame to its
exact original path, mode, modification time and SHA-256. An interruption
retains a resumable partial frame. The reader prefers the local compressed
replica `recovery/qualification-cold.zst` and requires mounted NAS Projects if
both the trace and the replica are absent. No missing run can be
substituted, replayed or inferred. The compressed archive is canonical.
The catalogue releases its expansions after the final stability check or
on failure. Other `Inputs` users must call `close()` in `finally`.

Frozen scripts are not edited. Run offline path-based readers through the
scoped launcher, selecting each indexed run or file they need. The command
starts only after restoration. Example from the integrated tools directory:

```sh
/usr/bin/python3 -B system/qualification_cold.py RE3/arrival126-01 --exec \
    /usr/bin/python3 -B ../../milestone-0.0.1-qualification/reverse/analyze_126.py \
    ../../milestone-0.0.1-qualification/reverse/RE3/arrival126-01
```

The last reader evicts unchanged, cache-owned files only. Open, pinned,
replaced or modified files stay local. `--sweep` retries cleanup after a crash.
A bare path without `--exec` explicitly keeps the verified file for manual
inspection. It is not automatically evicted. To do that:

```sh
/usr/bin/python3 -B system/qualification_cold.py RE3/consolidated-gameplay-08/gameplay-trace.jsonl
```

For offline graphics, `system/cold_assets.py RE3/arrival126-01 --exec COMMAND`
restores the original PPMs and bridge scenes for a reader. A whole-run
`qualification_cold.py ... --exec` also stages graphics, while a single
trace selector reads only that stream. Duplicate preload traces can be
selected by their exact relative `integrated-preloads-.../source/...` path.
Without `--exec`, a graphics or experiment restore is persistent. Use the
exact names in the private storage manifest. Never replay a native run to
replace a missing historical file.

`trace_call` stores selected matched pairs, not every trace field;
follow `trace_run.source` and serials for raw evidence. `sound_wording` and
`patch_voice_site` are authored resource lookups, not speech recognition.
No Windows installer or client execution is needed.

Schema 15 adds control promotions, art 1071 target changes, media sample
counts and `menu-windows.json` alongside the speech measurements.
Regenerate the latter with `retail_media_evidence.music_windows(db)` on a
read-only schema 14+ catalogue. `clip_timing` and `track_timing` keep the
measured member and byte offset. Null duration means no matching measured
payload. Do not equate media duration with playback or a requested motion
with a committed control. The original source gates remain unchanged.

Schema 16 measures the five Plus banks and all tracks directly from
verified extraction members. `overdeclared_fact` preserves impossible IMA
lengths separately from complete block capacity. `plus_sound_wording` joins
named audio locales only. `pending_witness` identifies an earlier pending
control in the same actor lifetime, not a call to install that control.

Schema 17 also reads each completed session's `talk-trace.jsonl` through
the offline `drive/native_route.py` validator (requires Pillow). `motion_lineage`
keeps queued follow-ups separate from direct requests and promotion callers.
`motion_caller_site` checks the direct call ending at each recorded return PC
against the installed LGP image within byte-matched source spans.
`english_voice_comparison` and `patch_voice_comparison` compare resources,
not transcriptions. See the private catalogue query guide for the evidence limits.

Schema 18 reads the 31 additional retained sessions bound by
`catalogue-capture-01/decision.json`. Both raw streams and the original
manifests are required. The supplemental views preserve missing caller
and generation fields. `item_activation` is the observed entry/return
pair, not proof of consumption. No capture is launched during rebuild.

Schema 19 also needs the retained `outlaw-x11-first-01` qualification,
permit, claim, launcher, observer libraries, receipt, raw run, state files
and images. Rebuilding the index never reruns that acquisition. Use
`observed_promotion` for the event and `control_snapshot` for actual
sampled handles. `refusal_voice` comes from the original Linux RejectQuest
switch. `patch_sound_text` stores the Windows packages' matching resource
locations only. It does not import a Linux slot or actor assignment.

Schema 20 joins original damage RNG, curve output and pre-hit fields inside
each retained call. This is separate from the historical rounded roll log.
The private `voice-version-v20.json` receipt can be remeasured with
`retail_media_evidence.voice_version_controls(db)` on the read-only catalogue.

Schema 21 follows lethal damage through the enclosing creature receive
call to XP delivery and loot generation. `death_loot_sample` requires the
same run, reference, address, type and finalized instance digest. A zero
generator return is not the same as an unobserved generator.

## Audio comparison

From this directory:

```sh
python3 -B audio_compare.py reference.wav observed.wav
python3 -B -m unittest discover -s tests
```

Uses the already-installed NumPy; do not install it implicitly. Both inputs must
be completed, uncompressed PCM16 mono/stereo WAVs with identical sample rate,
channel count and frame count. Maximum 4,194,304 frames per input; larger inputs
refuse rather than get silently cropped. No recording or native launch occurs.

JSON retains each complete input SHA-256, raw per-channel RMS/peak dBFS, rail
sample counts, observed-minus-reference level dB, unaligned error RMS,
FFT-magnitude relative L2 and signed cross-correlation lag/correlation. Positive
lag means the observed event is later. Timing uses the highest-energy reference
channel rather than cancelling antiphase stereo. Silence returns unknown
timing/spectral ratios, not a fabricated perfect match.

Rail samples do not prove clipping. Correlation is a timing estimator, not a
parity score; polarity can invert while magnitude spectra match. No tolerances
or automatic alignment are applied. Capture/state/device provenance and actual
native-output comparisons remain separate W6 requirements.

---
Verification: [synthetic tests](tests/) cover script decoding and audio
comparisons. Decoder agreement applies only to the inputs and fields compared.
