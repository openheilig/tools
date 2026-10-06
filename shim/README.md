# shim — LD_PRELOAD interposers

**Status:** Working
**Purpose:** Interpose on the retail process through its dynamic imports, with no
recompilation and no instrumentation a 2005 binary would not survive.

32-bit shims loaded into the retail `sacred` process. The binary is stripped
and closed, but every mechanism these touch is a *dynamic import*, so plain
symbol interposition sees all of it — no recompilation, no instrumentation
that a 2005 binary would not survive.

| Source | What |
|---|---|
| `autopilot.c` | Scripted input, so the game can be driven headlessly and reproducibly. |
| `native_route.c` | Hash-pinned passive native frame/state witness: owned passwd profile, signed cells/support namespace, live HP, quest/bindings and bounded same-instance item census. |
| `xshim.c` | X11 interposition. |
| `filetrace.c` | Trace file I/O — answers "is this mechanism actually used?" by measurement rather than by grep. |
| `localetrace.c` | Same, for locale calls. |
| `sacredtrace.c` | `sem`/`thread`/`io` tracing, for the async-load race hypothesis. |

## Building

```sh
sh shim/build.sh          # autopilot, xshim, filetrace, localetrace -> install/shim/
```

`build.sh` does **not** build `sacredtrace.c`; it is compiled by hand when a
run needs it. The built `.so` files stay in `install/shim/`, where `play.sh`'s
`LD_LIBRARY_PATH` picks them up — they are runtime artefacts and rebuildable
from here, so they are not tracked.

The native-route path builds only the two observation libraries into a caller's
private directory, without overwriting the install's allocator/runtime stack:

```sh
mkdir -p /private/oracle-bin
gcc -m32 -shared -fPIC -O2 -std=gnu99 -o /private/oracle-bin/autopilot.so shim/autopilot.c -ldl
gcc -m32 -shared -fPIC -O2 -std=gnu99 -o /private/oracle-bin/native_route.so shim/native_route.c -ldl
```

Use [the explicit native runner](../drive/README.md#native-001-observation);
the live offset layout is accepted only for its measured executable hash.
Do not load this observer into a different binary or call native allocating/
repairing getters from it. `getpwuid` redirection applies only under explicit
`SACRED_ORACLE_HOME`, isolating this process's profile rather than game mechanics.

`autopilot.c` accepts `SACRED_SHOT_DIR` for owned capture paths. Ordinary
`rclick` supplies button3 events and held polling state; observer-required mode
refuses missing callbacks and queue overflow. Its six-argument presentation
callback carries requested/actual time, frame and input completion/enqueue/drain
counts. `native_route.c` writes schema2 sidecars at that exact capture point.
Incomplete census, unsupported layout, read/identity instability or undrained
input remains unqualified, never a native-route PASS.

All serialized instance/modifier bytes, profiles, logs, frames, saves and
compiled libraries stay private. Rebuild to a new private binary directory
instead of overwriting a library mapped by a running oracle.


The sources live here rather than beside the retail binary because the install
tree is denied wholesale by the workspace `.gitignore` — it holds ~16 GB of
non-redistributable game data. These `.c` files ship nothing of the game's.

Front-ends that aim `autopilot.so` are in [../drive/](../drive/).

---
Verified by: `parity/` sweeps run with and without each shim; a shim that changes the
result it is measuring is a broken instrument.
