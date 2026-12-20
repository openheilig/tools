# parity — the gates

**Status:** Component checks, historical harnesses and diagnostics.
**Purpose:** Compare independent decoders, replay outcomes or matched images
and check the findings log. A pass applies only to the comparison performed.
Neither a deterministic replay nor an unchanged image-difference baseline
establishes retail parity.

Shell wrappers using [harness.sh](../harness.sh) report the local graph
snapshot during preflight. This is navigation context only. Index coverage
does not qualify a reference run or clear a parity difference.

| Tool | Gate |
|---|---|
| `verify_ref.py` | Python reference output for the engine's `verify.gd` — the two are diffed byte for byte. |
| `grn_parity.sh` | Cross-check of the two independently written `.GRN` tag walkers. |
| `replay_diff.sh` | The record/replay harness's determinism gate. |
| `follow_parity.sh` | Two pixel gates comparing port output against retail. |
| `swap_walk.sh` | Supported-building interior/exterior swap gate. |
| `loggia_sweep.sh` | The roofed-overhang crossing case. |
| `png_delta.py` | Percentage of pixels differing between two PNGs — the primitive under the pixel gates. `--mae` adds the mean absolute error beside it. |
| `start_scene_gate.sh` | Drives a pair or reads an existing pair. Only the **world** band decides: regression above 0.10 percentage points fails. Improvements beyond that tolerance can rewrite [the baseline](start-scene-baseline.tsv) for any band, even with supplied frames. Taskbar and full-frame differences are reported, not gated. |
| `p6_classify.py` | Translation-vs-content verdict for a pair of frames. |
| `p6_cells.py` | Dump region cell classes in world coordinates around a point. |
| `pax_diff.py` | Census one PAX section type across the eight-hero corpus. |
| `race_sweep.sh` | Measure how reliably the game loads a world. |
| `sheet_match.py` | Which UI sheet rect a block of a retail frame came from. Not a gate — an identification tool, for interface art the gfx table does not lead to. Read the score bands and the three ways it answers confidently and WRONG before trusting it. |
| `static_next_check.py` | Pins `nextStaticId` at `static.pak` `+0x1f` by structure — a linked list has no record targeted twice, and a linked record is never a cell head. Runs against the Armalion prerelease too, whose `Static.PAK` is the same `OBJ v1` record. |

⚠️ `race_sweep.sh` was invalidated four times before being rewritten. Read
[research/method/discipline.md](https://github.com/openheilig/research/blob/main/method/discipline.md) before
trusting a number it produces — the failure mode was the instrument, not the
engine.


| Harness | Verdict | Has its own control |
|---|---|---|
| `verify_parity.sh` | exit 0/1 | yes — fails if the walkable sample degrades to the zero-region sectors |
| `grn_parity.sh` | exit 0/1 | the name digest, added when truncating every name still passed |
| `replay_diff.sh` | exit 0/1 | yes, and the best of them — a perturbation must change the outcome at the exact injected tick, and a missing recording must fail loudly |
| `race_sweep.sh` | prints, no exit code | no — its metric has been invalidated four times; never compare a new sweep to an old table |

Check the control for the specific harness before quoting a result. A tool
that only prints a measurement does not provide a pass/fail gate.

## Running them

Use the private workspace or the integrated tools checkout. `harness.sh`
resolves the physical tools path and checks all three repositories offline.
Replays and sweeps use a fresh directory under private `tmp/`. The scene
gate requires readable 1024×768 frames and complete metrics; a failed world
comparison cannot update any baseline. Review the [capture side effects](../drive/)
before running any harness that launches retail.

```sh
sh analysis/tools/parity/grn_parity.sh          # ~1 min, verdict=PASS/FAIL
sh analysis/tools/parity/replay_diff.sh
```

`verify_ref.py` imports `grn_tagwalk` and `grn_bonenames` from
[`../formats/`](../formats/), and carries a second hand-written walker of its
own besides. The header comment in that file says which half is which; the
independence claim rests on the corpus cross-check, not on the import graph.

## `log_check.py` — the findings log's own shape

[The checker](log_check.py) expects four tab-separated fields: a unique,
increasing finding ID, a `YYYY-MM-DD` date, a kebab-case slug and a nonempty
paragraph. Finding IDs are not physical line numbers. Comments count towards
the printed line total; “conforming” counts four-field records, not all checks.

The original 539 malformed rows among 853 were normalised. A separate set of
19 historical exceptions remains: 16 slugs, two empty paragraphs and ID 1150
following 1151. The checker fingerprints the exact records, including both
sides of the inversion. It reports those defects as `LEGACY`; changed records
and new defects fail. No exceptions apply from finding 1682 onward.

One thing the normalisation could not recover: 492 rows never carried a date,
and the repo's first commit imported the whole log at once, so `git blame`
dates every legacy line to the import. Their dates are inferred from the
nearest dated row. The log's header comment says so; no gate can check it.

From the tools checkout with a sibling research checkout:

```sh
python3 -B parity/log_check.py ../research/log/autoresearch-results.tsv  # 0 pass, 1 fail
```

Mutation-tested: a fifth field, a third, `15-08-2026`, an `UPPERCASE_Slug`, a
duplicate id, an id that goes backwards, and an empty paragraph are each caught.

