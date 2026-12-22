# drive — playing the game headlessly

**Status:** Guarded native capture and historical comparison scripts. Neither certifies a route.
**Purpose:** Play the retail game from a script and capture what it drew, so runs can be
compared against each other rather than against memory.

The shared shell [preflight](../harness.sh) reports current repository
file coverage offline. A missing or stale graph is advisory, not a capture
failure. Keep new runs in `evidence/runs/`. The private native launch pause
is separate: neither complete indexing nor the prepared Quest 37 reload
authorizes a retail run.

### Private Lumine2 playtests

From the integrated tools directory, `sh drive/lumine.sh --target openheilig`
runs the local Lumine2-EN player on the Bronze Seraphim opening. It uses
a private display and an external observer, not a shipping engine feature.
`--target retail` plays the owned Linux build. `--target compare` plays both
games once, using independent displays, model histories and saves. Add
`--retail-run DIR` to either command to audit retained retail evidence instead
of launching retail. Live runs require standing private playtest authorization.
This does not release the separate native qualification workflow. No run
publishes data or grants parity.

The printed directory contains `events.jsonl` (model proposals, input origins
and observed results), paired images and state, and `report.json`. Missing
milestones and differences are not passes. Movement samples do not imply
a collision cause, and nearby ground items alone do not prove a rewarded drop.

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

The shell harnesses resolve the integrated engine from either `analysis/tools/`
or the canonical tools path. They run `doctor harness` offline, accept an
explicit `SACRED_INSTALL`, and refuse a different `SACRED_PORT`. Use fresh
capture labels. Missing or invalid comparison frames fail `session.sh`.
The doctor checks checkout ownership, not authority to launch retail.
Fresh labelled captures go under `evidence/runs/captures/`; debugger and
parity logs use unique directories under `evidence/runs/harness/`. Never
reuse a label or use `tmp/` as a destination for durable results.
The retail scripts also refuse a paused launch gate. `shot.sh` rejects the
legacy fixed-output observer; see [private shim staging](../shim/README.md#building)
and the [non-retail GLX control](../live/README.md).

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
gcc -m32 -shared -fPIC -O2 -std=gnu99 -mfpmath=387 -o /private/oracle-bin/native_route.so shim/native_route.c -ldl
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /private/oracle-bin \
  --output /private/unique-native-run --input-file /private/authored-input.txt \
  --shots 24000,56000,68000 --duration 72
```

### Explicit private clock-precision correction

The default remains the **unmodified** oracle. To opt in, rebuild the maintained
pair into a new private directory using the commands above, then add exactly
`--correct-clock-precision` to the same authored-input invocation:

```sh
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /private/oracle-bin \
  --output /private/unique-corrected-run --input-file /private/authored-input.txt \
  --shots 24000,56000,68000 --duration 72 --correct-clock-precision
```

The runner strips inherited `SACRED_*` switches, including
`SACRED_ORACLE_CLOCK_PRECISION`, and sets that variable to `1` only for this
explicit flag. The maintained shim is otherwise passive. In corrected mode it
replaces only the game-owned pause getter `0x83d03d0` and setter `0x83d03fc` in
this owned process, retaining a double pause reference before interval
subtraction. It does not change the clock epoch, object layout, original file,
input timeline, player defaults, or any SDK implementation.

`run.json` and every schema2 state contain `oracle_context`: mode,
`clock_precision_requested`, `corrected_oracle`, `original_file_mutated`,
`clock_epoch_changed`, and `game_owned_targets`. Default mode is `unmodified`
with `corrected_oracle:false` and no targets. Corrected context is admitted
only with this run's valid `clock-correction.jsonl` installation, exact targets
and mutation scope, consistent singleton events, and active final counters.
The report hash-binds this log; every sidecar must match its context. Missing
logs/end records, stale preloads, wrong targets or sidecar context refuse
nonzero, retaining an incomplete report with `corrected_oracle:false`.
An opted-in refusal is labelled `unqualified-clock-precision`, not a successful
corrected observation. A correction log without the flag is also refused.

Provenance: the core is copied unchanged from the private native22 precision
qualification (`tmp/workflow-qa/clock-correction/oracle_clock_precision.h`);
the include-only runtime promotes its guarded hooks, adding only opt-in and
context integration. Private qualification evidence is under
`plans/workflow/clock-correction-qualification/`. Those earlier sources and
hash-bound runs remain immutable. Their result is **not** a passing claim for
this newly rebuilt maintained pair; the owning maintainer must run its smoke.
Capture completeness still does not establish C0–C5 or engine/retail parity.

Consumer regressions (run by the integration owner, with outputs kept private):

```sh
python3 -m unittest discover -s drive/tests -p 'test_native_route.py'
gcc -m32 -O2 -std=gnu99 -mfpmath=387 -o /private/oracle-bin/clock_precision_check shim/tests/clock_precision_check.c
/private/oracle-bin/clock_precision_check
```

These exercise epoch-scale precision, float cache consumption and reset
(including while paused), negative-duration clamp, and admission/refusal of
correction evidence. They neither inspect source wiring nor replace the owned
process smoke.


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
from stdin. Rebuild both shims together. The 64 capture slots limit the initial
schedule and outstanding requests, not the total number of captures. Each
completed capture frees its slot; keep its files for the final audit.
The process deadline and 1,024-input limit still apply. With `--frame-clock`, successful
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
allocating/repairing native state getters. The optional clock correction
replaces the two game-owned pause methods described above. It records dialogue back-references, quest
metadata/journal, registered `tot1` actors, raw hero HP/XP and joined inventory.
State and image share a presented-frame callback. Schema2 also records completed
input steps and queued/delivered event counts; observer-mode queue overflow is
fatal, and undrained input invalidates the sidecar.

Actor sidecars additionally retain bounded read-only movement witnesses:
authored request versus live action destination/layer, physical mode,
percentage/rate and current path points/index/count. Inspect `path_qualified`
separately from root/capture completeness. A stationary actor can have completed
a revised action endpoint without reaching its original request; no wrapper
may label that as full native path-search or arrival parity.

The same guarded actor span also supplies `native_task` and `native_control`.
Task words256..284 and340..368 retain primary/secondary payloads, including
the dialogue owner's definition/procedure/window fields; counter380 and
flags512 are state-dependent, not unconditional movement coordinates.
Control evidence retains model/sequence64/68, pending565/569/573, selector577,
queue532..552, flags176 and raw deadline557/rate713 words. Bit-preserving words avoid
invented clocks or invalid JSON floats. The deadline uses the native control
clock domain: do not compare it directly with `actual_ms`. The ordinary
hero can own TALK177 while the bound NPC owns the dialogue UI and a different
fallback control. No SDK getter, native state write, queue walk or callback
ABI change is added by these fields.


### Explicit game-owned TALK lifecycle observation

`--trace-talk` separately opts into source-bound in-process observation
detours in the request82D81DE, promotion82D8116 and secondary82EF858 paths.
The observer validates all five original instruction signatures before
installation; it preserves GPRs, flags, x87/SSE state and errno, replays the
original instructions and leaves original files unchanged. It records clock
outputs from existing game-owned calls, not extra SDK queries, forced
evaluation, animation reseeks or actor/RNG/HP/item state feeds.

`talk-trace.jsonl` contains an exact installation manifest, ordered guarded
request/promotion/cleanup records and a final count/refusal/nesting ledger.
Source-clock words are authoritative only at the original request output
or the qualified normal promotion callers. Other callers retain null clock
evidence, not a synthesized epoch; a failed authoritative read refuses the
final observation. The host also requires actual boolean scope fields in
every current capture. Tracing remains off by default and is independently
declared from `--correct-clock-precision`.

Trace/capture completeness does not certify accepted conversation,
canonical pose samples, cancellation branches, C0–C5 or engine equality.
Use a new private preload/output directory and retain failed witnesses;
never add a success-reroll or native state mutation to this mode.

### Explicit source-owned navigation observation

`--trace-navigation` enables `SACRED_ROUTE_NAV_TRACE=1` independently of
TALK and body-sample tracing. Three exact-byte detours observe existing
pointer/pan/goal arithmetic and an already executed SDL modifier query.
They do not call additional getters or change actor/command coordinates.
`autopilot.c` supplies the same presented-frame authority used by body samples;
the snapshot ABI retains its existing explicit observer-mask argument.

`navigation-trace.jsonl` retains bounded source observations, steering pairs,
explicit missing-root/refusal records and cumulative shutdown counters.
Snapshots contain `navigation_trace` and `navigation`; requested captures
must join stable pointer/pan/clock bytes to their exact frame and hero
identity/position. A stopped frame may have no steering pair. Source-clock
double words are not process elapsed milliseconds.

The ordinary TALK prefix did not enter ground-steering hooks. A later declared
ordinary ground click entered both post-pan and post-goal sites; preserve those
as distinct coverage results. The host validates post-goal kind, same-frame
actor/root identity, consumed pointer/pan words and signed/truncating arithmetic.
Clock-root replacement or rewind must remain unavailable in captures as well as
the periodic ledger. Menu startup refusals are retained; none of these bounded
observations prove complete navigation, bridge ordering, R0 or engine parity.

### Explicit game-owned gameplay observation

`--trace-gameplay` enables `SACRED_ROUTE_GAMEPLAY_TRACE=1`. The include-only
producer observes byte-bound original art, healing, damage, reward, item and
save/retirement calls. It invokes no extra game/SDK getters, RNG calls or
gameplay setters. The input controls still use ordinary native keyboard/mouse
events; missing source operands and invalid identities remain explicit.

Event storage is mapped only when requested. Copied records drain at the
presentation boundary or, under bounded pressure, an accepted owner-thread
completed return. The latter is necessary during ordinary shutdown, where no
future presentation may occur. Refused foreign-thread returns cannot drain
owner storage. I/O can perturb wall-clock scheduling; future-state
noninterference and exact gesture latency are not claimed.

The host requires typed scope, exact frame authority, zero dropped records and
complete accounted shutdown in `gameplay-trace.jsonl`. It retains unavailable
operands rather than treating a complete ledger as source admission.
Callback C-string observations stop at their first NUL within the declared cap;
fixed-width callback-table fields remain separately bounded.

`--trace-gameplay` also observes the original balance file-open/import/read
lineage in `balance-trace.jsonl`. Startup records carry file-object lifetimes,
actual filenames, original read results and coefficient output words; later
snapshots retain live words separately. Equal coefficients alone do not prove
the loaded file or the final text-config override winner.

### Explicit font and cursor observation

`--trace-cursor` records original cursor/image, grid and tooltip calls.
`--trace-font` requires `--trace-cursor`: cursor owns the two shared texture
detours and forwards their saved-register observations to font tracing without
duplicating the original call. Both modes are off by default.

Autopilot binds each requested producer's frame callback and invokes it on
every presented frame before snapshots. The host requires typed scope,
exact-frame capture ownership, ordered cursor snapshots and complete shutdown
accounting. Refused, disabled, dropped or unfinished observations are not
source admission. Traces and all native artifacts remain private.

### Explicit startup resolver observation

`--trace-bootstrap` opts into the original game-owned resolver entry and common
return. It records caller/register/stack identity, literal capability output
words and resolver slots without calling an additional native/provider getter.
Startup source epoch stays zero; a later capture frame labels the snapshot,
not the time the outputs were produced.

The host requires complete paired invocations, zero refusals/unfinished calls,
exact scope and owned-patch restoration. `bootstrap-trace.jsonl` is hash-bound
by `run.json`. Standalone `native_bootstrap.py TRACE` additionally requires its
completed owning run, original executable identity, registered state/image
hashes and matching oracle context. Missing or forced passive scope is refused.
This is bounded source evidence, not renderer, GPU or release qualification.

### Independent measured runtime inputs

`--bind-runtime-inputs` reuses the existing whole-file-data/settings measurement
without requesting bridge scenes. It requires the retained profile, measures
mounted data before and after the owned run, preserves the original input
settings and binds `runtime_content`, its hashes and each snapshot's
`runtime_provenance` to the same run ID. Changed inputs or mismatched snapshot
provenance refuse completion. `--trace-bridge` continues to imply this binding.

The shared private verifier is
`RE3/verify_mapping.py::validate_runtime_inputs(root, run)`; bridge and cursor
source consumers use that same contract. Ordinary captures lacking the opt-in
retain explicit missing input provenance; later measurements cannot upgrade
them retrospectively. This does not admit source semantics, R0 or engine parity.

### Strict cursor and item context evidence

`--trace-cursor` retains the original cursor tuple/image, current WORLD/DRAW
call, signed hotspots, native inventory grid and equipment geometry, and
original item/tooltip selections. Equipment headers are explicitly available;
an old snapshot without the header cannot prove current window visibility.
Actor/item aiming uses the original game's hit rectangles, not the movement
goal inverse or a guessed body offset. Observing an already-entered native
accessor adds no getter invocation.

The private RE2 controller journals prior source, accepted/delivered ordinary
input and finalized capture ownership. Its independent reader binds each run
to its own frozen observer tables and source maps. A semantic source PC may
differ from a branch-safe patch start, but exact compiled patch bytes and
width must agree. Positive zero-reference native lookup is distinct from a
picker skipped by a modal window or attached item.

Generated acquisition requires actual generator/create membership, current
ground selection and native pickup into carried or directly equipped state.
The generator's last returned reference is not its entire output set. Observed
type remapping needs its original paired source transition. Starter gear can
exercise a declared non-use/equipment control, never replace generated loot.
Missing contexts and unexercised negative controls remain explicit; neither
capture completion nor these source joins qualify R0, raster or engine parity.





The private controller can select `--case world`, `--case carried`, or
`--case equipment`. Each case reuses the unchanged authored prefix and keeps
the 128 MiB font log, 32 font-frame, 31 selected-capture and 96 relay-request
caps. This separates source questions rather than dropping required records
from one run or splicing a continuous journey. A failed combined capture stays
failed; every contributing case still needs its own completed owning run.

### Explicit game-owned body draw sample observation

`--trace-samples` independently opts into `SACRED_ROUTE_SAMPLE_TRACE=1`.
The exact-byte hook at `0x80fc959` observes the return from the original
game-owned body draw, before its existing buffer unlock. It reads only the
vertex pointer, count and stride already consumed by that draw; it does not
inspect SDK implementation, issue SDK getters, force evaluation/poses,
reseek animation, change gameplay state or mutate the original executable.
Tracing is off by default and does not change `--trace-talk` or raw capture.

`sample-trace.jsonl` records installation, serial-numbered samples, ordered
snapshot observations and final emitted-record/refusal counts. The bounded
layout accepts 3–64 float words per vertex and 1–65536 vertices, retaining
only the first three raw coordinate words of the first `min(2,count)`
vertices. Unsupported layouts and failed identity reads are refusals,
not silently truncated success. `run.json` retains the requested flag,
admitted boolean observation scope and trace SHA256.

When enabled, each `sample_evaluation` sidecar retains that scope, its positive
presentation frame, cumulative counts and at most one body sample each for the hero/type1
and bound dialogue/type679 actor. An opt-in per-SwapBuffers notification
publishes the current frame before capture; each draw is tagged for the next
presentation frame. The cache is consumed at each snapshot, and admission
requires sample frame = evaluation frame = capture frame. An older frame's
draw is refused even if actor/control fields are unchanged. Host admission
also requires the exact logged snapshot payload, strictly increasing logged
capture frames, zero refusals, actual boolean scope bits, bounded finite coordinate words
and an actor-specific same-frame join of address/reference/type, all four
state words, motion, model/sequence, active/pending controls, selector and
raw deadline words. Type679 must round-trip through the current dialogue
definition and actor's dialogue index; a nearby actor/name/ROI is not an
identity substitute.

The boundary is explicitly `after_game_owned_draw_before_unlock`;
`sample_time_argument` remains null because **no evaluated local-time
argument is observed**. These body-buffer words do not establish canonical
pose samples, GPU upload/render parity, pixel equality or SDK parity.
A zero-sample snapshot means no admitted body draw was observed, not a pose
PASS. Generic capture completeness may retain that absence; a route-specific
control-to-sample gate must require its declared actors and controls at its
declared checkpoints rather than infer them from `complete:true`.

Missing observer/sidecars, input loss, wrong identity/timeline, invalid roots,
wrong-sized/corrupt images or incomplete shutdown refuse nonzero and retain
incomplete private diagnosis. `complete:true` means the requested observation
set is intact, **not** that its inputs reached the correct location, the hero
survived, loot was acquired, C0–C5 passed or engine pixels match retail. Native
route roles and unmet witnesses are in the authored
[Seraphim route research](https://github.com/openheilig/research/blob/main/engine/seraphim-native-route.md).

### Opt-in live input/checkpoint relay

`--relay` keeps the same owned process, private profile and observer. Static
mode remains the default. The driver gives the game two inherited anonymous
nonblocking pipes; no TCP listener, global input device or native state write
is added. Live input uses the existing SDL event and polled-state path.

```sh
python3 drive/native_route.py \
  --install /path/to/owned/lgp-install --preload-dir /path/to/donotpublish/tmp/oracle-bin \
  --output /path/to/donotpublish/evidence/runs/unique-live-run \
  --input-file /path/to/private/paused-prefix.txt \
  --shots 19100,20400,25250,30800 --duration 180 \
  --profile-source /path/to/private/previous-run/home \
  --correct-clock-precision --relay
```

Keep stdin open; send one JSON object per line:

| Command | Contract |
|---|---|
| `{"input":"0 key 105 31"}` | Ordinary input batch; offsets are relative to the native receipt base reported in its acceptance |
| `{"checkpoint":500}` | Ordinary paired state/frame after the delay; no font/scene request merely because an observer is installed |
| `{"observe":{"delay_ms":500,"channels":["font","scene"]}}` | Explicit heavy observation on one exact next native frame; enabled channels only, with accepted mask and frame bound to the capture |
| `{"finish":true}` | Finish only after input drain and a complete final checkpoint; the driver stops its owned processes and audits final provenance |

The input batch limit is64, cumulative steps1024, captures64 and whole-batch
event budget511. Unknown/mixed/duplicate operations, invalid arguments,
reordered/overflowed times, busy batches, malformed/truncated channels and
capacity overruns refuse without partial input admission or fallback.
EOF before accepted finish retains an incomplete report and stops the owned
processes. The required finite deadline remains a separate shutdown path.

Initial heavy windows are explicit subsets of `--shots`: use `--font-shots`
and `--scene-shots` with the required timestamp lists. Omitted lists request
no heavy windows; installed font tracing still retains its one cold-provenance
frame. Ordinary and heavy snapshots stay ordered on distinct presented frames.
Scene requests before `--bridge-after-ms` refuse rather than silently skip.

Selective runs carry `observation_protocol=selective-v1`, per-capture observer
selection and typed `state.observation_request` fields. Final verification binds
these to initial selections, accepted relay requests, ACK masks and the hashed
relay ledger. An unrequested channel is not a fulfilled source window, and an
installed but budget-disabled producer remains a refusal. Historical artifacts
without this protocol retain their original validation, not selective claims.

Source-driven relay sessions may use `--shots ''`: no capture is scheduled until
an accepted dynamic checkpoint/observe request. FINISH still requires at least
one complete guarded capture, and final validation binds the empty initial prefix
to the hashed native ACK ledger.

Consolidated controllers retain the mixed `host-goals.jsonl` and independently
mirror actual live authored/accepted actions into `authored-actions.jsonl`.
`run.authored_action_journal` binds its exact hash and `canonical-action-v1`
format. Acceptance IDs come from the actual native receipt; unrelated context
and budget events are not rewritten into action authorship. Immutable historical
canonical journals remain unchanged.

`--scene-config PATH` freezes ordered `route-checkpoints-v1` entries before
instrumentation. Each entry contains a unique `role` and an inclusive
`roi_world_xyxy` rectangle no larger than27x22; at most12 entries are accepted.
Each selected scene consumes exactly the next role/ROI, binding its actual
frame/time/token and canonical configuration SHA256. Ordinary snapshots do not
consume a scene entry. Manifest schema2, run, request, sample and state must
agree; a route sample cannot fall back to historical bridge mode.

Offline build41 qualification is recorded in
`donotpublish/evidence/milestone-0.0.1-qualification/reverse/consolidated-offline-preflight-41.json`:
97 authored transport tests,407 compiled detour cases and471 nonoverlapping
source patch spans. New copied damage/generation/save operands and conditional
appearance/recovery inputs remain runtime-unexercised. The immutable bridge12
proof retains only its historical scope; it does not gain these new fields.
The complete build42 offline launch gate,70-consumer worksheet and frozen
gameplay/fresh-Load card are recorded in `reverse/consolidated-offline-preflight-42.json`
under that same private qualification root. The planned pair retains the31/4
per-process snapshot bounds and128MiB font limit. New actual route evidence is
still required; offline readiness does not qualify RE2–RE4, R0 or engine parity.

The sole build42 attempt failed before READY: a scene whole-code guard rejected
registered font/cursor detours. Its card and failed artifacts remain immutable.
`reverse/consolidated-offline-repair-43.json` records the offline correction:
the scene normalizes only exact installed authored font/cursor patches after
full live-span and copied-overlap checks. The original ELF/range/cache and
foreign-byte guards remain enforced; static preflight now inventories all40
guarded ranges and their four route-owned intersections.

Both consolidated controllers retain the exact first driver reply in
`<output>-host-initial-reply.jsonl`. On refusal they close stdin and allow the
driver's normal journal/report cleanup, draining stdout before bounded TERM/KILL
escalation. An error reply remains a failed attempt, never a substitute READY or
manufactured `run.json`. Further retail launches remain paused; offline repair
does not authorize an automatic retry or fresh Load without this run's save.

The authorized build43 replacement reached READY and recorded startup/travel,
but failed before a Save: the hero was dead at the first live interaction, and
the cursor stream later ended mid-row at i386 stdio's `INT32_MAX` boundary.
`reverse/replacement-disposition-build43.json` retains that failure unchanged.

`reverse/re2-capture-prerequisites-repair-44.json` records the offline fixes.
Owned cursor/gameplay logs now use one exclusive `fopen64(..., "wx")` helper;
this removes an implicit implementation limit, not the declared byte ceilings.
The real i386 sparse-file control reproduces old `EFBIG`/partial output and
retains complete rows/footer through the actual helper.

Sources are decoded incrementally during existing prefix waits and transferred
without replay/reopen at precombat. The retained-data semantic digest and stream
barriers match the prior reader. Earlier labels cannot cite final-frame rows.
Host Save-input waits also check the same byte ceilings while idle, before
reading ready input and across partial input; the finite deadline still applies.
Offline timing does not prove a future living route or authorize another launch.

The later authorized build44 run `RE3/consolidated-gameplay-03` reached live
art/combat/healing and ordinary Save. It produced its own `game02.pak`; the
existing AMS27 parser verifies the checksum/index/sections, and original writer,
host path/FILE, write/header/index and close observations join the actual file.
This is not fresh-load eligibility: checkpoint296662 landed inside Save's
progress renderer before writer return, after preflush retired two retained
corpse identities. The snapshot correctly refused qualification and no accepted
postsave fingerprint or owned FINISH exists. `build44-native-result.json`,
`build44-produced-save-offline.json` and
`build44-snapshot-refusal-diagnosis.json` retain the distinct evidence boundaries.

`build44-finalizer-consumer-repair45.json` records a separate offline correction:
the actual final member has registered type2876 and inline first word4069.
Original75 final placement does not make those fields universally equal.
Only the reached changed-type original74 remap branch requires its copied inline
store and remap-call identity. All generic finalizer/pickup callers retain
manager/generation, explicit payload, ancestry and placement checks without that
unsupported surrogate. Six new behavior cases and all20 focused regressions pass;
the actual eight-row finalizer witness replays successfully. This does not invent
the missing ground-UI/pickup/equip path or qualify the incomplete owning session.

### Retirement-aware Save capture

The approved offline repair46 retains ended `tot1` lifetimes as historical
identities, not live targets. A tombstone requires the complete guarded original
lookup-retire → deleting-creature entry/return → lookup-return chain, matching
manager/ref/address/type/generation and a separately read/revalidated empty
manager slot. Unknown disappearance, ref reuse, a current callback or an
unavailable census still refuses qualification. Deleted receivers are not read.
`tot1_actors.lifecycle_schema=1` identifies this envelope; old raw captures are
unchanged. Completed consumers also join the proof to the owning raw source rows.

Autopilot requires `sacred_route_capture_phase_ready()` beside a snapshot
provider. Its pure authored query returns ready/busy/refusal; it makes no native
getter or memory read. An unarmed shot waits through an active original Save/Load
without changing its wanted timestamp, request ID, mask or capture budget.
It cannot snapshot, write pixels or arm a font/scene window while busy. A window
already bound to an exact frame refuses if ownership becomes unsafe; it is never
moved or reused. The existing deadline and cold font frame1 remain unchanged.

`reverse/save-boundary-repair46/` retains the failing-before controls, actual
authored C/transport smoke and source-consumer checks. Nested listener refusals
remain disclosed; only the four clean required source records authorize a
historical retirement. This repair does not promote gameplay03, provide a
postsave fingerprint, authorize a new launch or make its Save eligible for Load.

Any future native attempt still needs separate authorization and a new complete
frozen card. Offline repair is not a post-writer runtime witness or permission
to load gameplay03's Save. Do not raise caps, drop identity checks, change old
qualification flags or retry the game to conceal the failure.


READY and checkpoint JSON progress stream immediately, including the current
image path, hero position and liveHP. Live context is explicitly provisional;
final `oracle_context` admission still requires the complete shutdown log.
`relay.jsonl` records requests/receipts/refusals; `run.json` records exact
accepted absolute input times and all paired captures.

Input receipt is **not** proof that the game accepted the intended action.
After Continue, inspect a post-draw world checkpoint before sending I; inspect
the actual inventory before selecting a carried item. A click and key100ms
apart can overlap the existing150ms held state. Do not borrow combat pixels
from another run or replace a missed action/absent drop with PASS.

Build the authored SDL input consumer next to the new preload, then run the
owner's regressions with all artifacts under the private workspace:

```sh
gcc -m32 -O2 -o /path/to/donotpublish/tmp/oracle-bin/relay_sdl_probe \
  drive/tests/relay_sdl_probe.c -ldl
OPENHEILIG_RELAY_PRELOAD_DIR=/path/to/donotpublish/tmp/oracle-bin \
  TMPDIR=/path/to/donotpublish/tmp/test-runtime \
  python3 -m unittest discover -s drive/tests -p 'test_*.py'
```

The real paired native/UI smoke remains separate from these consumer controls.
No relay success is C3/C4, frozen C0–C5, engine/retail equality or release proof.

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

## Passive persistence-origin observations — 2026-10-16

The approved local continuation adds eight exact source spans for seven
normal-Load/default-slot/dialogue roles. It observes81AB664 entry/return,
the original81AC6A4 slot write, actual8254A02 definition counts and selected
direct/remap branches, and one paired creature-bound old/new80-byte transfer.
The shared loop continuation is not itself evidence of a copy: it must
consume a same-owner token, revalidate vectors/indices/actor identity and
emit once. An unfinished token on serializer return remains a refusal.

The six new source-point roles emit all ten copied words; the old four-word
menu/file-point and three-word legacy contracts remain unchanged. The
independent semantic-table reader admits each exact width by role, not by
trusting mutable metadata alone. Default factory calls retain generator
causality0 and can never replace genuine generated C4 equipment.

Private `integrated-preloads-50` passes the actual authored-memory/JSON
consumer,415 compiled gameplay/font/cursor replay cases and479 composed
source-patch ownership spans. `prove_source_detours.py LIBRARY PRODUCER`
now puts its report beside that exact library, preserving older RE2 proof
files. These offline controls do not admit native source behavior or R0.
The complete finite execution card subsequently bound its owned profile,
source, inputs, limits and Save/fresh-Load path; actual results are below.

The user approved bounded native workflows, necessary private metadata
repairs and conditional local integration/package/tag. No GitHub
push/publication/upload or changed acceptance requirement is authorized.


The final pressure-safe continuation is `integrated-preloads-51`: the
unchanged512-record ring retains600 actual C-produced copy records in the
authored stress consumer. It drains only after a token-qualified completed
copy, without raising capacity or hiding overflow. Its415 replay cases and
479 source-patch spans pass separately. Offline49/50 builds and their
refusals remain preserved; no native process used those builds.

The first native build51 source-witness gameplay retained20 guarded pairs
and seven scenes, then refused Save: liveHP9 at frame7202 reached0 at the
original damage return at7204. Eased/cacheHP stayed9. No Save/fresh Load or
accepted FINISH exists for that consumed card; the source log has0 dropped
records and0 unfinished calls. Its unchanged evidence is not a successful
route or persistence witness.

The controller now uses a still-unused ordinary healing allowance after
inventory closes and before the final presave scene. The retained closed
inventory frame7137 had liveHP8, current carried potion21/type5171 and only
two of the already permitted three healing inputs spent. This policy never
adds a fourth input, borrows a destroyed/ground item, uses cacheHP as life,
weakens Save admission or changes HP directly. Capture/request/Save reserves
remain mandatory. The original41 coordinator controls passed; the later
exact semantic-extension admission repair adds seven cases for48 passing
coordinator controls. Neither test result proves native fallback execution.

The consumed build52 card completed gameplay07 with24 guarded frame/state
pairs/seven scenes and its own2677938-byte Save, followed by fresh07 with
four living stages/two scenes and1234 actual registered slots. Both native
processes ended through owned FINISH/exit0. SavedHP91/119,level1,XP70,currency0
restored; ordinary Continue movement occurred without an observed duplicate
reward. Three permitted ordinary potion inputs were used during combat;
the new presave fallback did not execute. Its positive native effect is
therefore unproved, not credited for this run's survival.

Fresh admission initially refused the old hardcoded129-kind expectation.
Before any fresh native launch, `extension_scope` was changed to require the
exact compiled kind set: the129-kind base plus explicitly declared contiguous
persistence kinds129–135. It rejects spoofed129 for actual136; all other
native action/controller bytes, frozen libraries, timeline, caps, profile
and owned Save remain unchanged. The consumed card was not rewritten;
`consolidated-preflight-52/fresh-consumer-repair.json` retains this amendment.

`RE4/verify_persistence_origins.py` now verifies actual original default
creation result/caller/slot and saved/current dialogue branch/transfers.
Default reset calls81129EA, not the separately observed8113516 overload.
The original return EAX is unchanged by the intervening EDX-only instruction
before81AC6A4; no fabricated factory-entry event or native getter is needed.
Current manager bounds, actual copied operand addresses, header/generation,
owner frame and committed slot remain mandatory. Actual saved/current counts
2043/1022 select remap and184 paired creature-bound transfers. Ten controls
pass, including four copied-address counterexamples that failed before the
address guards. The raw all-definition comparison remains false.

Current result/frontier: private `reverse/build52-results/{result,remaining-source-witnesses}.json`.
All nine new strict scene source joins pass, but every recovery lifetime is
unentered. Genuine generated equip/UI/restart remains absent. **Correction53:**
ground member1539/type3983/family22 is native arm equipment, not an ineligible
drop. The old5/6/7/8 controller predicate was incomplete and also admitted
non-equipment family7. Native815D5EC's worn-slot predicates define the shared
candidate union; actual generation, manager/lifetime, native UI and worn-result
guards remain mandatory. Fifty coordinator controls and the real retained
finalizer/current-rectangle replay pass; no new native pickup is implied.
No starter/default substitution, extra fight or automatic loot retry follows.
RE2–RE4/C4/C5/R0 and engine/resource runtime gates remain unqualified.

## Unconditional effects-dispatch coverage — continuation53

The new passive point is81610F1, after original81610EE establishes EBP.
Every entered call is recorded without selecting by action or requesting a
native getter: original frame32 supplies all six argument words once, and
game-owned actor180/current manager16/lookup slot4 bind its receiver. The
additional ten-word fields retain EBP, actual caller, EFLAGS and frame-read
availability. An unreadable frame or changed slot remains an explicit refused
record; entered4/5 is never filtered into a false non-requirement.

The original EBX input/override/switch prefix and24-entry jump table are pinned.
Its only pre-switch EBX writes are argument3 and constant22/23 overrides;
therefore raw actions outside4/5/7/8 cannot enter these mesh-overlay cases.
`RE3/verify_route_recovery.py` verifies every entered source row between the
declared C0 and final captured state, with required scene-frame coverage.
An actual4/5/7/8 requires its own entered lifetime/render proof; a zero active
case result is bounded to that owned interval, not global unreachability,
sampled absence, networking terminology or whole-campaign admission.

Code-identity composition also includes exact installed gameplay descriptors.
Like font/cursor patches, the complete live JMP/NOP span and copied overlap
must match before a two-pass original-byte view is produced. Foreign JMP,
tail or caller-copy changes refuse without partially normalizing other owners.
Both direct and actual scene-composed six-span controls pass. The library
retains the known DT_TEXTREL linker warnings; no guard or warning is suppressed.

The completed build53 pair supplies124367 unconditional gameplay calls and1878
fresh calls, all action0, across its declared captured intervals. Both route
verifiers pass with exact original predicate/identity/operand guards. This
resolves that recovery applicability boundary, not a global/GPU/C4 claim.
Natural generation produced only a family9 consumable then0; the repaired
category filter did not invent equipment or issue a loot retry.

## First-Load ready cut — continuation53 offline repair

`wait_loaded_source` stops consuming its scheduling input at the already
validated original normal-reader/file/header/index return. Unrelated buffered
future rows belong to the unchanged final full-log validation, not the first
loaded-state deadline. Four ordinary startup inputs and all ownership/frame/
call/identity/budget guards remain required.

The actual fresh53 trace restores HP69/119/69 at the first manager-qualified
postreader hero tick824. Two later ordinary damage returns precede the late
first image1025/HP46; its raw comparison stays false. Before/after controls
exercise the ready-cut overrun and pre-reader-error refusal; all56 coordinator
checks pass. A real171-row postreturn prefix plus four actual input receipts
exercises the fixed consumer without native execution. Timing after the fix
remains unobserved. Frozen53/current F837 launch inputs are not retagged to the
new consumer2067, and no automatic native rerun is authorized.



## Approved bounded third burst — offline controller cutover

The material decision in
`tmp/milestone-0.0.1-witness-implementation-20261017/approval.json`
permits at most three original-encounter held-left/release bursts, each3300ms.
All31 capture/96 relay/4 actor-hover/3 healing/2 loot-hover and byte/deadline
limits remain unchanged. There is no fourth burst, off-screen chase,
equipment-dependent repetition, starter substitution or automatic retry.

The third post-release checkpoint is also `A-C3-outcome`; shorter paths retain
one separate outcome scene. Final-burst accounting reserves the14-capture
equipment/Save tail, while earlier bursts reserve its separate outcome as well.
All seven gameplay scenes and four ordinary Save stages remain required.
Re-entering the encounter refuses before any additional input.

Fresh Load now requires the gameplay producer's actual generated-equipment
result and the same current worn item/owner/slot in both live Save-side states.
A capture-complete missing-C4 run is not eligible. The normal writer/file/profile
and source/lifetime/remap guards still apply. The first-reader ready-cut repair
is retained; no post-fix native timing or successful new equipment witness is
claimed by these offline checks.

The default-dry card reader also validates every listed controller binding:
stale source hashes now refuse before output creation rather than being silently
ignored. Actual dry CLI rejection and68 passing consolidated tests are recorded
under the private implementation directory above. Historical build53 cards,
libraries, inputs and raw comparisons stay immutable. A fresh complete-card/source
preflight and presentation remain required before any native process.
