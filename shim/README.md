# shim — LD_PRELOAD interposers

**Status:** Build-specific observers and historical preload helpers.
**Purpose:** Supply input, capture presented frames and trace selected calls
in an owned retail process. Some optional modes install hooks in memory.

32-bit shims loaded into the retail `sacred` process. Most mechanisms use
dynamic-import interposition. The native-route observer also reads hash-pinned
game-owned state; its explicitly requested clock correction installs two
guarded in-process jumps, never patches an original file or SDK implementation.

| Source | What |
|---|---|
| `autopilot.c` | Scripted input, so the game can be driven headlessly and reproducibly. |
| `native_route.c` | Presented-frame state samples and profile isolation. The runner checks the hash; the library alone does not establish identity. |
| `native_*_trace.c` | Included trace sources for selected startup, talk, draw, navigation, gameplay, balance, cursor and font observations. |
| `oracle_clock_precision.c` | Included opt-in pause correction. Changes the running process; not unmodified retail evidence. |
| `native_font_trace_smoke.py` | Offline consumer of private font observations, not a capture driver. |
| `xshim.c` | X11 interposition. |
| `filetrace.c` | Trace file I/O — answers "is this mechanism actually used?" by measurement rather than by grep. |
| `localetrace.c` | Same, for locale calls. |
| `sacredtrace.c` | `sem`/`thread`/`io` tracing, for the async-load race hypothesis. |

## Building

```sh
shim_dir=$(sh shim/build.sh)
```

Run from the integrated tools checkout. [build.sh](build.sh) creates a fresh
private directory for autopilot, xshim, filetrace and localetrace and prints
its path. It never replaces installed libraries. The old installed observer
does not honor `SACRED_SHOT_DIR`. For a separately qualified run, bind
`OPENHEILIG_CAPTURE_SHIM` to the reviewed absolute `autopilot.so` path.
A staged build or the GLX self-test is not a retail launch authorization.

The native-route path builds only the two observation libraries into a caller's
private directory, without overwriting the install's allocator/runtime stack:

```sh
mkdir -p /private/oracle-bin
gcc -m32 -shared -fPIC -O2 -std=gnu99 -o /private/oracle-bin/autopilot.so shim/autopilot.c -ldl
gcc -m32 -shared -fPIC -O2 -std=gnu99 -mfpmath=387 -o /private/oracle-bin/native_route.so shim/native_route.c -ldl
```

Use [the explicit native runner](../drive/README.md#native-001-observation);
the live offset layout is accepted only for its measured executable hash.
Do not load this observer into a different binary or call native allocating/
repairing getters from it. `getpwuid` redirection applies only under explicit
`SACRED_ORACLE_HOME`, isolating this process's profile rather than game mechanics.

### Clock correction: private, explicit opt-in only

`oracle_clock_precision.c` is included **after** `native_route.c` defines
`read_exact` and `bytes_json`; do not build it as a second translation unit.
It adds no duplicate profile interposer or snapshot export. Compile with
`-m32 -mfpmath=387` as above: the game-owned calls use 32-bit cdecl and the
getter returns a float through x87.

Only exact `SACRED_ORACLE_CLOCK_PRECISION=1` enables the runtime. Prefer
`drive/native_route.py --correct-clock-precision`, which removes inherited
switches and refuses missing/incomplete correction evidence. With no flag the
runner leaves the variable absent; no clock signatures, page permissions or
methods are touched, and sidecars explicitly report unmodified context.

Enabled installation verifies both original eight-byte signatures, then
writes only five-byte jumps at getter `0x83d03d0` and setter `0x83d03fc`.
The target page is temporarily read/write (not executable) and restored to
read/execute. Calls guard the singleton at `0x94bdf78` and refuse an unexpected
instance. The core preserves the original epoch and 80-byte object layout,
paused flag, baseline/cache writes, getter's pre-reset cached return, reset
while paused, and negative-duration clamp. Only the subtraction reference
is retained in double precision outside the native object.

The correction log's installed/event/end format is unchanged from the private
native22 hooks. Installation uses an exclusive new log and records exact
targets, jump bytes and no file/epoch mutation. Sidecars add explicit
`oracle_context` for both modes; the Python consumer requires the installation
and active final singleton/counters before admitting corrected context.
Old `.so` files lacking this evidence or sidecar context are not accepted.

Provenance is the private native22 core and game-owned hooks in
`tmp/workflow-qa/clock-correction/`, with hash-bound qualification under
`plans/workflow/clock-correction-qualification/`. The core header is promoted
unchanged; no SDK/RAD implementation was inspected or copied. Earlier private
probes/evidence are not rewritten. A maintained-pair build and owned-process
smoke remain the integration owner's responsibility: this promotion makes
no new passing, C0–C5, release/GPU, or engine parity claim.

See [the driver opt-in and behavioral checks](../drive/README.md#explicit-private-clock-precision-correction)
for exact invocation and regression commands. Build outputs, profiles, logs,
frames and reports remain private.


`autopilot.c` accepts `SACRED_SHOT_DIR` for owned capture paths. Ordinary
`rclick` supplies button3 events and held polling state; observer-required mode
refuses missing callbacks and queue overflow. Its six-argument presentation
callback carries requested/actual time, frame and input completion/enqueue/drain
counts. `native_route.c` writes schema2 sidecars at that exact capture point.
Incomplete census, unsupported layout, read/identity instability or undrained
input remains unqualified, never a native-route PASS.

The bounded actor witness also records native requested and live-action
destinations/layers, physical movement mode, movement percentage/rate and
the existing path index/count/points. Path storage is bounded to15 points;
`path_qualified:false` is not a complete path witness. The guarded same-process
novice chronology observes an altered action endpoint while the authored
request remains unchanged. IDLE is not evidence of arrival at the original
request, and these LGP observations do not qualify full path-search/tie timing.
Native state sampling writes/calls no source coordinate, actor state or native
getter. Only explicit clock opt-in makes the two method patches described above.

`native_task` and `native_control` extend that same guarded/revalidated
1236-byte actor snapshot with raw primary/secondary task payload, pending
control tuple/selector, deadline/rate words and ownership flags. They call no
getter and traverse no additional queue. Deadline/rate values remain raw
words so unset/nonfinite source bits are not synthesized into usable time.
Offsets have state-dependent meanings; native control deadlines are not
wall-time capture timestamps. Generic capture completeness does not admit
TALK UI ownership, replacement/cancellation or evaluated animation lifetime.

The separate driver `--trace-talk` flag enables five exact-byte observation
detours in game-owned request82D81DE, promotion82D8116 and secondary82EF858.
Original code is replayed with GPR/flags/x87/SSE/errno preservation; original
files and SDK implementation remain untouched. Clock values come from the
already executed source calls, with no additional query or clock injection.
Known-clock read failure, source-signature mismatch, partial shutdown,
cleanup nesting refusal or malformed capture scope refuses host admission.
The mode is opt-in; generic raw-field/default observation adds no detours.

The driver's opt-in `--relay` adds a bounded live ordinary-input/checkpoint
channel to `autopilot.c`. Parent-owned nonblocking pipe descriptors arrive
through `SACRED_RELAY_FD`/`SACRED_RELAY_ACK_FD`; a finite
`SACRED_RELAY_DEADLINE_MS` is required. READY waits for initial shot setup.
Complete batches are validated atomically before they enter the same
`run_due`/SDL/polled-state path. Fragmented input, queue/step/shot limits,
sequence and timeline guards fail explicitly; there is no actor/RNG/item write.
The existing six-argument observer callback remains unchanged.

Capture notifications follow state/pixel output attempts; the host still
validates actual matching files and final clock context. FINISH requires
drained inputs/captures and a final checkpoint; EOF and IO failures never
become an implicit successful finish. Without relay descriptors, static
behavior is retained. See [live relay invocation](../drive/README.md#opt-in-live-inputcheckpoint-relay).

### Bounded native movement-source observation

`SACRED_ROUTE_NAV_TRACE=1` installs five guarded game-owned detours: existing
post-pan/post-goal sites `0x08249964`/`0x082499b3`, actual producer press-store
postsite `0x080c650d`, and native helper entry/result `0x080c6172`/`0x080c62ce`.
Replay lengths are respectively 6/6/6/5/5 bytes. Entry replays the original
prologue before observing the actual native helper EBP; result observes the
original recipient virtual-call return before replaying the common epilogue.
All preserve GPRs, flags, x87/SSE and errno, and issue no extra native/SDK query.

`movement_source` replaces the unrelated ALT-only modifier-poll observation.
Positive held evidence requires original sender CALL `0x080c750b` or the exact
ordinary held-poll sender `0x080b9a15`, message4 selector2/mode1 and a paired
native helper invocation. At helper entry/result, the poll sender additionally
binds controller+316's selected ref to the actual hero ref1; this is invocation
evidence, not a requirement on later presentation-time selection. Its source condition is
double-now minus native poll stamp greater than 0.4 seconds, independent of the
producer's float press-age condition greater than 0.5 seconds. Positive ordinary
Stop requires original sender CALL `0x080c7372` and its zero-action message4.
Producer held construction does not query Ctrl; reaching the ordinary Stop branch
proves that source branch's no-Ctrl logical-use condition, not a raw SDL
modifier snapshot. Neither source arguments nor helper EAX prove acceptance:
records retain both 68-byte messages (before/after normalization) and both
364-byte recipient request/action snapshots for consumer-side validation.

The current presentation frame and actual source-origin frame are separate.
Latest paired evidence may be retained as explicitly `lineage_only` across
updates only while controller, actual hero ref1/type1, game/manager/ref-vector,
clock root, native float press bits and actual press-observation serial match.
Every `0x080c650d` observation invalidates older lineage even when float bits
repeat; this serial is an observer counter, not a native global or invented
epoch. Unknown messages for the selected controller/hero invalidate ordinary
source evidence. Root, read, pairing and lifetime failures never use a fallback.

Source events have their own 64-entry static ring and 65536-record bound;
the existing steering ring/bounds and refusal/drop ledger remain independent.
Shutdown records source-entry, paired-record and press counters plus an
unfinished-helper flag. Source observation alone admits neither route nor
endpoint: consumers must validate actual first-held and Stop consumption,
exact-cell arrival, native idle and two stable updates, without an 8-distance gate.

All serialized instance/source bytes, profiles, logs, frames, saves and
compiled libraries stay private. Rebuild to a new private binary directory
instead of overwriting a library mapped by a running oracle.


Rebuild both libraries together for relay and frame-clock capture. Transport
receipts show which inputs were delivered, not whether an objective succeeded.

Front-ends that aim `autopilot.so` are in [../drive/](../drive/).

---
Verification: compare observations with and without instrumentation. Label
corrected-clock runs separately; they cannot serve as the unmodified control.
