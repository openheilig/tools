# live — the running process

**Status:** Build-specific diagnostics. Run `sh live/gdb_run.sh --self-test` from the private tools checkout for a live 32-bit GLX control without retail code or data.
**Purpose:** Answer what static tools cannot: whether a mechanism is used, what the engine
really reads, and what it does when a read comes up short.

Use [Graft](../binary/README.md#local-source-graph) to locate a harness or
citation. The shell preflight reports graph freshness, not debugger readiness.
The staged Linux image is i386; search results and possible direct-call
encodings do not establish breakpoint ownership in an installed build.

The shell harnesses use fresh private scratch and profile copies. They still
require separate native authorization. `save_patch.py` and `patch_1002.py` work on files, not a running
game. Use separate private output copies. `altest.c` tests the audio device
through the owned OpenAL library, not through gameplay.

| Tool | What |
|---|---|
| `p6_memscan.py` | Live memory scan and patch against the running retail process. |
| `save_patch.py` | Patch the hero position in a save (`game01.pak`). |
| `patch_1002.py` | Re-derive the install **compatibility** patches (GL capability scan, VRAM cache, launcher dialog) for LGP 1.0.02 by anchor search. |
| `gdb_run.sh` | Synchronously resume the inferior and wait for an actual SIGSTOP before each backtrace. The self-test samples twice and checks the capture library's two-color framebuffer. This does not qualify retail. |
| `tohit_bp.sh` | Breakpoint retail's attack/defence getters and the hit-percentage curve, and print their arguments while the autopilot drives the game. `BPS=<file>` swaps in a different breakpoint block, reusing only the launch environment. |
| `bp-damage.gdb` | A `BPS=` block: every input and output of the four damage channels in `sub_81FAC30`. |
| `shortread_watch.sh` | Report every short read out of the engine's save/world stream. |
| `log_timeline.sh` | Launch once and sample the debug log on an interval. |
| `altest.c` | Can the bundled OpenAL open an output device on this machine? Asks the library directly, outside the engine. |

To run Windows Sacred Gold or the 2001 Armalion prerelease as a reference in a
local VM, see [vm-oracles.md](vm-oracles.md).

`patch_1002.py` ships the compatibility patches only. The activation sites are
kept out of this repository on purpose — see the note at the end of
[../README.md](../README.md).

`altest` is compiled output and untracked. From the tools checkout, with
`SACRED_INSTALL` set to the owned installation and a private output directory:

```sh
gcc -m32 -o /path/to/scratch/altest live/altest.c \
    -I"$SACRED_INSTALL/include" -L"$SACRED_INSTALL/lib/lib1" -lopenal
```

To drive the game while these watch it, see [../drive/](../drive/) and
[../shim/](../shim/).

---
Verified by: Reproduction across runs; single observations of a live process are leads,
not results.
