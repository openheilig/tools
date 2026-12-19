# shim — LD_PRELOAD interposers

**Status:** Build-specific observers and historical preload helpers.
**Purpose:** Supply input, capture presented frames and trace selected calls
in an owned retail process. Some optional modes install hooks in memory.

These 32-bit shims load into the retail `sacred` process. The binary is
stripped and closed, but the shims use symbol interposition on dynamic imports.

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
sh shim/build.sh          # autopilot, xshim, filetrace, localetrace -> install/shim/
```

Run from the tools checkout. [build.sh](build.sh) expects `install/shim/`
**under that checkout** to exist and overwrites its four outputs. It does
not consult `SACRED_INSTALL`, create the directory or build `sacredtrace.c`
or `native_route.c`. The install and launcher are not supplied.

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


Rebuild both libraries together for relay and frame-clock capture. Transport
receipts show which inputs were delivered, not whether an objective succeeded.

Front-ends that aim `autopilot.so` are in [../drive/](../drive/).

---
Verification: compare observations with and without instrumentation. Label
corrected-clock runs separately; they cannot serve as the unmodified control.
