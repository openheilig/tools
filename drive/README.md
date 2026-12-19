# drive — playing the game headlessly

**Status:** Guarded native capture and historical comparison scripts. Neither certifies a route.
**Purpose:** Play the retail game from a script and capture what it drew, so runs can be
compared against each other rather than against memory.

The retail input comes from `autopilot.so` in [../shim/](../shim/).
The historical `session.sh` harness sends a shared subset of the script
grammar to retail and the port. The native runner has its own stricter
input contract; do not pass it a port action name.

| Tool | What |
|---|---|
| `session.sh` | Run ONE script against BOTH engines and report what each drew at the same milliseconds. |
| `native_route.py` | Hash-pinned LGP frame/state capture with owned profile, event-drain evidence and process lifetime; capture completeness is not route acceptance. |
| `shot.sh` | Drive retail with a script, capture the framebuffer at given milliseconds. |
| `look.sh` | See what either engine is drawing, without stealing your display. |
| `menu.sh` | Emit the script that walks retail's main menu into a world. |
| `probe_ui.sh` | Fire an autopilot script at the menu blind and report back. |
| `extract_video_frames.py` | Pull frames out of a captured video. |
| `chest_pickup_capture.py`, `menu_selector_capture.py`, `provider_metadata_capture.py` | Guarded capture wrappers with separate local prerequisites. |
| `native_bootstrap.py` | Offline bootstrap trace and byte validation; does not launch a target. |
| `native_provider_metadata.py`, `native_writer_watch.py` | Stopped-child metadata reader and GDB writer observer, not standalone launchers. |

The examples immediately below assume the old `analysis/tools/` layout.
`session.sh` and `look.sh` call through it even with path overrides.
`shot.sh` deletes shared `/tmp/sacred-*` images and uses `pkill -x sacred`.
Do not use these scripts as a health check or alongside another session.

```sh
sh analysis/tools/drive/session.sh chapel "1000 key iso_right 1500" 0,2000,4000
sh analysis/tools/drive/shot.sh "<label>" "<SACRED_AUTO>" "<ms,ms,...>" [seconds]
sh analysis/tools/drive/look.sh port     # or: retail
```

The frames these produce are what the pixel gates in [../parity/](../parity/)
consume.

## Native 0.0.1 observation

Run these examples from the tools checkout. `native_route.py` is the
explicit-input path for the owned LGP 1.0.02 oracle,
not a replacement retail install. It requires the measured executable SHA256,
the user's working `play.sh` launcher, Python3.11+/Pillow, Xvfb and privately rebuilt
32-bit `autopilot.so`/`native_route.so`. A different executable is refused;
Gold ENG/RUS cross-checks do not make these live addresses portable.

```sh
mkdir -p /private/oracle-bin
gcc -m32 -shared -fPIC -O2 -std=gnu99 -o /private/oracle-bin/autopilot.so shim/autopilot.c -ldl
gcc -m32 -shared -fPIC -O2 -std=gnu99 -o /private/oracle-bin/native_route.so shim/native_route.c -ldl
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /private/oracle-bin \
  --output /private/unique-native-run --input-file /private/authored-input.txt \
  --shots 24000,56000,68000 --duration 72
```

Add `--frame-clock` to retain `frame-clock.tsv` beside the private capture.
Each row records presented frame, elapsed wall milliseconds, native update
counter, native millisecond stamp and interval, and completed/queued/drained
input counts. `run.json` binds its digest and joins the sampled frames to
their checkpoint receipts. Counter resets, unobserved updates, and missing
presented frames are recorded separately. The observer does not invoke or
override the native clock in this mode. `--correct-clock-precision` is a
**separate intervention** that changes game-owned pause handling in memory.
Report those captures as corrected, never as unmodified retail. The optional
`--trace-*` hooks also need their own evidence; a frame clock alone does not
establish event order or equivalent gameplay.

Use `--relay` to read bounded JSON input, checkpoint and finish commands
from stdin. Rebuild both shims together. With `--frame-clock`, successful
reports require at least one sampled checkpoint and matching input receipts.
Use `--bind-runtime-inputs` only with an owned `OPENHEILIG_CONTENT_MEASURER`
Godot script and a sibling engine checkout. The optional writer probe also
requires an explicit `OPENHEILIG_WRITER_WORKSPACE` containing its bound inputs
and output.

The chest, selector, and provider wrappers default to preflight, not
retail execution. Preflight can load local code; use only trusted inputs.
Run each wrapper with `--help` for its explicit workspace,
local policy and evidence inputs. Chest and provider capture require a trusted
local consolidated gate and the owned content measurer; selector capture
requires an explicit set of comparison files and an SDL probe source.
Requalify inputs against the public drivers before requesting execution;
do not reuse old permits or consumed claims.

The observed bounded reference uses declared routes, not historical Skip Tutorial:

```sh
sh drive/menu.sh m001-new > /private/m001-new-input.txt
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /private/oracle-bin \
  --output /private/m001-new --input-file /private/m001-new-input.txt \
  --shots "$(sh drive/menu.sh m001-new --shots)" \
  --duration "$(sh drive/menu.sh m001-new --duration)"
sh drive/menu.sh m001-load > /private/m001-load-input.txt
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /private/oracle-bin \
  --output /private/m001-restart --profile-source /private/m001-new/home \
  --input-file /private/m001-load-input.txt \
  --shots "$(sh drive/menu.sh m001-load --shots)" \
  --duration "$(sh drive/menu.sh m001-load --duration)"
```

These emit the actual continuous new/save and fresh-load/Continue/walk input
timelines. Native loot, foe level and paths can vary; check the authored role
witnesses, including same-instance equipped ownership and live continuation.
An empty native drop or a missed request remains a failed checkpoint.


The script uses native numeric SDL keysyms and optional physical scancodes,
not the port's Input Map names/held-duration argument. `rclick X Y` delivers
ordinary button3 events and its polled held state for inventory equip/use.
Supported route actions are move/click/rclick/hold/release/key/down/up/wheel;
malformed, unordered, oversized or unsupported input refuses before launch.

Outputs must be new and outside the installation and this source checkout.
Each run owns a private passwd-based LGP home, captured input, logs, settings,
PPM/PNG frames and schema2 state sidecars. `--profile-source /private/old-run/home`
clones only that private `.lgp/sacred` profile for a fresh-process load; it does
not modify the source profile or accept a destination inside it. No captures,
profiles, caches, saves or compiled libraries may be committed or uploaded.

The runner removes inherited alternate executable/runner and mutating observer
switches. It owns an Xvfb display and waits for the actual exec'd game before
stopping its server and copying final logs/preferences, including Ctrl-C/SIGTERM
interruptions. Deadline-exit races retain the actual child exit status.
It never globally kills `sacred` or removes another run's captures.
Profile isolation redirects `getpwuid(geteuid())`, because HOME alone does not isolate this LGP build.

The observer reads existing bounded roots and reference-selected tables, never
allocating/repairing native getters. It records dialogue back-references, quest
metadata/journal, registered `tot1` actors, raw hero HP/XP and joined inventory.
State and image share a presented-frame callback. Schema2 also records completed
input steps and queued/delivered event counts; observer-mode queue overflow is
fatal, and undrained input invalidates the sidecar.

Missing observer/sidecars, input loss, wrong identity/timeline, invalid roots,
wrong-sized/corrupt images or incomplete shutdown refuse nonzero and retain
incomplete private diagnosis. `complete:true` means the requested observation
set is intact, **not** that its inputs reached the correct location, the hero
survived, loot was acquired, C0–C5 passed or engine pixels match retail. Native
route roles and unmet witnesses are in the authored
[Seraphim route research](https://github.com/openheilig/research/blob/main/engine/seraphim-native-route.md).

## The script grammar

`ms verb args`, semicolon-separated, defined by `autopilot.c` and implemented
a second time by `drive.gd`:

| Verb | Retail | Port |
|---|---|---|
| `move X Y` | yes | yes |
| `click X Y` | yes | yes |
| `hold X Y` / `release` | yes | yes |
| `wheel 4\|5 N` | yes | yes (4 = up, 5 = down) |
| `key NAME [MS]` | press+release, SDL keysym | Input Map action or key name; `MS` **holds** it |
| `text CHARS` | yes | refused — the port takes no typed input |

⚠️ **`key iso_*` looks like it does nothing in a default run.** The camera
follows the player every frame, so a pan is applied and then overwritten
before it is drawn — measured, 1200ms of `iso_right` moved 0.27% of pixels.
That is the port behaving correctly, not the driver failing. Pass `--noplayer`
to pan (it stops the follow; `--hideplayer` does not). Under `--noplayer` the
same script moves 95.24%, and `wheel 5 1` moves 93.64% with the follow left
on, which is how the input path was confirmed live rather than assumed.

`key` diverges because the port reads panning through `Input.get_vector`,
which samples *held* state: a press and release inside one frame pans by
nothing. The port takes Input Map action names (`iso_left`, `iso_right`,
`iso_up`, `iso_down`) rather than keycodes, so a rebind in `project.godot`
cannot make a script go stale.

## Two things `session.sh` refuses to paper over

**One size only.** Retail's grab is hard-coded to 1024×768 (`autopilot.c`
`shot_w`/`shot_h`), so the port is launched at `--resolution 1024x768` and
`drive.gd` **exits 1** rather than capture `--shots=` at any other size. Every
pair is re-measured with `magick identify` before comparison; a pair that is
not 1024×768 on both sides is reported as `NOT COMPARED` instead of being
handed to `png_delta.py`.

**Two clocks, one origin each.** The port's `t=0` is the first *settled*
frame. Retail's `t=0` is process start. `DRIVE_RETAIL_OFFSET` (default 8000)
shifts every retail timestamp for that reason. The two columns share the script
and elapsed time, but the game state can differ. Use [../parity/](../parity/)
for verdicts.

⚠️ **At the default offset retail is still on the main menu, so the delta is
~100% and means nothing.** `menu.sh` is the way past that: it writes the
`click` walk that gets retail into a world, and `--ready` gives the offset
that lands after the load. `session.sh` prepends the walk verbatim (never
shifted) when `DRIVE_RETAIL_PRELUDE` is set:

```sh
DRIVE_RETAIL_PRELUDE="$(sh analysis/tools/drive/menu.sh new)" \
DRIVE_RETAIL_OFFSET=$(sh analysis/tools/drive/menu.sh new --ready) \
sh analysis/tools/drive/session.sh sera "" 0,4000 20
```

Two routes, both measured 2026-08-16 at 1024×768:

| Route | Where it lands | Ready |
|---|---|---|
| `new` | Ancaria → **Seraphim** → Start Game, tutorial skipped: Silver Creek cathedral, 0 `CalcResults FAILED`. | 34000 |
| `load` | `./SAVE/GAME01.PAK` → Valor's Fortress. Faster (world at 20 s) but its state is a savegame, not a fresh world. | 60000 |

These are historical driver routes. `new` deliberately skips the tutorial;
it does not prove 0.0.1's ordinary `exit01` acknowledgement, fought robber
objective or subsequent item/save consequences.


`new` was the fresh-world comparison route, not a guarantee of matching
state. Its first use found the camera bug: the port and
retail were drawing the *same* room and `png_delta.py` still called it an 85.8%
mismatch, because the port's view sat one world unit off (row 975, fixed in
`iso_camera.gd`'s `VIEW_ORIGIN`). **Run `../parity/p6_classify.py` on a pair
before believing a delta** — it separates a translation from a content
difference, and a one-pixel translation reads exactly like total disagreement.

**Retail cannot be launched into a world directly.** Its argv parser
(`0x809302A`) accepts exactly `-h -v -w -f -s -n -d -g` and refuses to start
on anything else, and no key in the `Settings.cfg` table names a savegame or
a map. The menu walk is not a convenience; it is the only door.

---
Verified by: The captures themselves; a run that cannot be repeated is not evidence.
