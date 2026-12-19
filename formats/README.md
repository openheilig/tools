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
