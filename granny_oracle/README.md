# granny_oracle — calling RAD's Granny runtime

**Status:** Historical Granny2 converter is blocked. Separate native1 export-only
observation succeeded on 2026-10-12 in private scratch; it is not a new public probe.
**Purpose:** Record the converter investigation and its scope separately from
bounded native1 control witnesses.

Clean-room posture: this harness only **calls exported functions and reads
their output**. Nothing here is decompiled, disassembled, or derived from
RAD's SDK source.

**No third-party binaries are stored in this repo.** `granny2.dll`,
`grn2gr2.dll`, `gr2_viewer.exe` and `SacredMdlExtr.exe` come from SonicMouse's
`SacredMdlExtr.rar` (sacred-tribute.com community archive) and are kept in a
scratch directory only.

| File | What |
|---|---|
| `granny_probe.c` | Loads the DLL, reports version, installs the log callback. |
| `granny_dump_geometry.c` | Single-argument convert call — the first tracer. |
| `granny_dump_skeleton.c` | The general harness: `conv` / `dump` / `control` modes, one hypothesis per process because a crash takes the process down. `conv` truncates its destination first and checks the file grew, so a stale leftover cannot read as success. |
| `grn_extract.py` | Extracts a `models.pak` entry with a checked identity — size plus md5, output deleted on mismatch. |
| `kernel32.def` | Import definitions; must carry stdcall decorations (`Name@N == Name`) or `lld-link` cannot resolve `_GetProcAddress@8`. |

## Build (no mingw required)

The original host lacked 32-bit Wine development libraries. This historical
recipe builds the version and read probe, not the converter. Use an isolated
scratch directory with the sources, trusted DLL and your own test file. Set
`WINEPREFIX` to a dedicated absolute path before either Wine command.

```sh
llvm-dlltool -m i386 -d kernel32.def -l kernel32.lib
clang --target=i686-pc-windows-msvc -c -O1 -ffreestanding \
      -fno-stack-protector -o gp.obj granny_probe.c
lld-link -subsystem:console -entry:mainCRTStartup -nodefaultlib \
      -out:gp.exe gp.obj kernel32.lib
WINEDEBUG=-all wine gp.exe FILE.GRN
```

Disable WineDbg's crash dialog first, or `wine` blocks on an interactive
debugger prompt instead of exiting:

```sh
wine reg add "HKEY_CURRENT_USER\Software\Wine\WineDbg" \
     /v ShowCrashDialog /t REG_DWORD /d 0 /f
```

## Before you run it again

The converter **crashes on every real Sacred `.GRN`**, at one instruction,
insensitive to pairing, ordering, slicing or flags — and returns cleanly on
nonexistent paths, which is what proves the fault is content-triggered. The
full investigation, its two corrections and the control that closed it are in
[research/engine/granny-runtime-oracle.md](https://github.com/openheilig/research/blob/main/engine/granny-runtime-oracle.md).
Read that before opening a new hypothesis; three were tried and closed.

## Native1 distinction — 2026-10-12

The identity-bound native1 DLL opens the selected Seraphim body/idle and creates
a control through exports without Granny2 conversion. Query/error output
preservation, rate/lifetime and one installed bone-transform effect are observed.
Source-matched zero-time refresh also changes bone output at an unchanged clock.
An isolated incoming envelope converges to full, but same-clock repetition during
fade can change output again. A subsequent bounded paired walk/idle API handoff
matches its incoming reference at the transition deadline; early promotion does
not finish the fade. A subsequent real retail actor witness binds talk→idle and
fresh-control idle→idle presented-frame promotions, clips and rate. Startup
motion0/no-control samples, internal timing, finished pose and GPU parity remain
unqualified; getters alone do not establish effective weight or future-state
noninterference.
A separate raw-only retail control reproduces startup7/2/motion0 without SDK
calls. That refutes getters as a necessary cause, not all future-state effects;
actual hardware entry/return and state-writer evidence now binds the later2→6.
Passive clock controls expose a scheduling gate. A subsequent complete passive
timer capture reproduces one stuck path and binds it to retail float32 pause-
baseline loss placing its actor timer deadline ahead. No forced-animation,
engine or oracle-clock fix follows from these observations.
A subsequent explicitly corrected private oracle replaces only game-owned pause
precision in process memory. The same formerly failing natural clock phase has
zero inactive7/2 frames, with ordinary idle/walk and unchanged epoch/input/files.
This is corrected-oracle context, not an SDK fix or unmodified-retail measurement.
The native1 probe, DLL and extracted fixtures are not shipped in this directory.
The [native route runner](../drive/README.md#native-001-observation) exposes a
separate opt-in clock correction. It does not convert `.GRN` files or unblock
this Granny2 harness.
See the research link above for evidence and the separate historical verdict.


---
Verified by: nothing — this harness produced no converted file. Its value is
the negative result written up in research.
