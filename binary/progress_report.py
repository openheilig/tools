#!/usr/bin/env python3
"""Render the OpenHeilig RE-progress dashboard (research/progress.md).

Two data classes, never mixed:

* SNAPSHOT — dated measurements already published in
  research/engine/decompilation-coverage.md and decompilation-corpus.md.
  Reproducible by the documented routes; re-deriving the 13,716-callable
  census needs the call-target scan described there, which has no committed
  tool, so the census stays a dated snapshot.
* LIVE — what the cheap oracles in this directory produce right now against
  the binary: .eh_frame frames (ehframe_funcs.py), vtable classes/slots
  (vtables.py), assert-string names (assert_names.py). Reported with the
  binary's sha256 and the run date, compared against the snapshot where the
  quantities mean the same thing.

"Identified" means an address recovered an identity (vtable slot, assert
string, IDA name or doc role). It does not mean decompiled, and it certainly
does not mean semantically correct. No name has been confirmed by behaviour.

Usage:
    progress_report.py [--binary PATH] [--out PATH] [--history PATH]
                       [--no-history] [--check]

--check exits 1 when a live oracle disagrees with its recorded expectation,
for use after tool or binary changes.

Also renders research/progress.png (+ .svg) from the same snapshot numbers
when matplotlib is available; the markdown embeds the PNG at the top.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
WORKSPACE = ROOT.parents[1] if ROOT.name == "m001-oracle" else ROOT / "donotpublish"
DEFAULT_BINARY = WORKSPACE / "install" / "sacred"

# --- Snapshot: published measurements, with provenance ---------------------

SNAPSHOT = {
    "binary_label": "linux1002 — LGP Linux 1.0.02 patched (install/sacred)",
    "binary_sha256": "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4",
    "identity_measured": "2026-08-15",
    "corpus_measured": "2026-08-29 (audit 2026-10-12)",
    "identity": {
        "direct_call_targets": 11406,
        "virtual_targets": 2413,
        "callables_union": 13716,
        "identified": 2413,
        "identified_pct": 17.6,
        "unidentified_bytes_pct": 84.1,
        "routes": {
            "vtable_slots": "2,413 virtual targets (deduplicated; raw slots are larger — inherited methods share targets)",
            "assert_names": "130 addresses named by the wider assert-string scan",
            "doc_roles": "251 (address, role) pairs from 31 research docs, 159 distinct addresses (mixed provenance)",
        },
        "assert_route": {
            "strings_in_rodata": 248,
            "referenced_once": 207,
            "distinct_names": 131,
            "classes": 53,
            "frames_reached": 133,
            "bytes_of_code_pct": 7.2,
        },
        "cross_checks": {
            "armalion_catalogue_agreement": "34 of 131 names",
            "rtti_vtable_walk_agreement": "18 of 130 named functions, class agrees in all 18",
            "string_frame_disagreement": "4 of 35 multi-string methods (11%) — inlining and adjacent frames",
        },
        "behavioural_confirmations": 0,
    },
    "opcode_semantics": {
        "opcodes_total": 141,
        "named_by_behaviour_table": 116,
        "named_by_compiler_table": 120,
        "unnamed_with_zero_records": 25,
        "script_records_total": 1360204,
        "records_covered_pct": 100.0,
    },
    "corpus": [
        # label, funcs, nonempty, nulls, warnings, best_named, vftables
        ("linux1002", 16004, 15453, 551, 5, "3,794 (23.7%)", "2,413"),
        ("win228eng", 9642, 9621, 21, 12, "2,246 (23.3%)", "328 (1,988)"),
        ("gold228-rus", 9636, 9615, 21, 15, "2,277 (23.6%)", "328 (2,072)"),
        ("sacredserver", 7653, 7236, 417, 1, "896", "not audited"),
        ("armalion-dec01", 8514, 8509, 5, 0, "957 (11.2%)", "145 (935)"),
        ("armalion-us01", 7401, 7395, 6, 1, "787 (10.6%)", "127 (736)"),
        ("armalion-sep01", 7388, 7384, 4, 0, "786 (10.6%)", "127 (736)"),
        ("demo-usa", 8354, 8335, 19, 5, "1,889 (22.6%)", "200 (1,341)"),
    ],
    "class_matrix": {
        "distinct_classes": 439,
        "builds": 6,
        "linux1002": "386 (383 primary, with MI secondaries)",
        "win228eng": 325,
        "gold228-rus": "325 — byte-identical class set to win228eng",
        "demo_usa": 268,
        "armalion_dec01": 144,
        "armalion_sep01": 126,
        "linux_intersect_win": "323 of 325 — two independent compilers, same class graph",
    },
    # Live-oracle expectations, recorded 2026-12-14 against sha256 8784ae11…
    "live_expectations": {
        "sha256": "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4",
        "ehframe_frames": 8530,
        "vtable_classes": 318,
        "vtable_slots_raw": 3136,
        "assert_names": 130,
    },
}

# --- Live oracles -----------------------------------------------------------


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def run_tool(script, binary):
    proc = subprocess.run(
        [sys.executable, str(HERE / script), str(binary)],
        capture_output=True, text=True, timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{script} exited {proc.returncode}: {proc.stderr.strip()[:200]}")
    return proc.stdout


def measure(binary):
    """Run the cheap oracles; return {name: value} plus the binary hash."""
    out = {"sha256": sha256_of(binary)}

    text = run_tool("ehframe_funcs.py", binary)
    out["ehframe_frames"] = sum(1 for line in text.splitlines() if line.startswith("0x"))

    text = run_tool("vtables.py", binary)
    classes = slots = 0
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        cols = line.split()
        if len(cols) >= 4 and cols[0] != "class":
            classes += 1
            try:
                slots += int(cols[3])
            except ValueError:
                pass
    out["vtable_classes"] = classes
    out["vtable_slots_raw"] = slots

    text = run_tool("assert_names.py", binary)
    out["assert_names"] = sum(1 for line in text.splitlines() if line.strip())
    return out


def check_live(live, expectations):
    """Return list of drift strings; empty means everything agrees."""
    drift = []
    if live["sha256"] != expectations["sha256"]:
        drift.append(f"binary sha256 {live['sha256'][:16]}… ≠ recorded {expectations['sha256'][:16]}…")
    for key in ("ehframe_frames", "vtable_classes", "vtable_slots_raw", "assert_names"):
        if live.get(key) != expectations[key]:
            drift.append(f"{key}: live {live.get(key)} ≠ recorded {expectations[key]}")
    return drift


# --- Chart --------------------------------------------------------------------

INK, MUTED = "#24292f", "#59636e"
NAMED, UNKNOWN, FULL = "#0969da", "#d1d9e0", "#1a7f37"


def _row(ax, y, named, total, pct):
    """One normalized bar: fraction of `total` named, % inside the bar."""
    frac = named / total if total else 0.0
    color = FULL if frac >= 1.0 else NAMED
    ax.barh(y, frac, color=color, height=0.58)
    ax.barh(y, 1.0 - frac, left=frac, color=UNKNOWN, height=0.58)
    ax.text(max(frac - 0.012, 0.03), y, f"{pct:.1f}%", va="center", ha="right",
            fontsize=8.5, fontweight="bold", color="white")


def _labels(ax, entries):
    """Set y ticks once — per-row set_yticklabels would clobber earlier rows."""
    ax.set_yticks([y for y, _ in entries])
    ax.set_yticklabels([t for _, t in entries], fontsize=8.5, color=INK)


def _panel(ax, title):
    ax.set_xlim(0, 1.0)
    ax.set_xticks([])
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.xaxis.grid(True, color="#eaeef2", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", fontsize=10.5, fontweight="bold",
                 color=INK, pad=26)


def render_chart(out_png, out_svg=None):
    """Dashboard figure from SNAPSHOT. Returns None on success, else a note."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch
    except ImportError:
        return "chart skipped: matplotlib not installed"

    s = SNAPSHOT
    ident, ops, ar, cm = (s["identity"], s["opcode_semantics"],
                          s["identity"]["assert_route"], s["class_matrix"])
    unidentified = ident["callables_union"] - ident["identified"]
    op_pct = ops["named_by_behaviour_table"] / ops["opcodes_total"] * 100

    fig = plt.figure(figsize=(12, 8), dpi=130)
    fig.patch.set_facecolor("white")

    # Title + hero stat cards
    fig.text(0.045, 0.975, "RE progress — Sacred / Armalion decompilation",
             fontsize=15, fontweight="bold", color=INK, va="top")
    fig.text(0.045, 0.933, "retail Linux engine linux1002 · living document, "
             "regenerated from live oracles", fontsize=9, color=MUTED, va="top")
    cards = [
        (f"{ident['identified_pct']}%", "callables identified",
         f"{ident['identified']:,} of {ident['callables_union']:,} · vtable + assert + doc routes"),
        (f"{ops['records_covered_pct']:.0f}%", "script records covered",
         f"{ops['script_records_total']:,} records · {ops['opcodes_total']} opcodes"),
        (f"{op_pct:.1f}%", "opcodes named",
         f"{ops['named_by_behaviour_table']} of {ops['opcodes_total']} · unnamed have zero records"),
        (f"{cm['distinct_classes']}", "RTTI class names",
         f"across {cm['builds']} builds · Linux∩Windows agree 323/325"),
    ]
    for i, (big, cap, sub) in enumerate(cards):
        x = 0.045 + i * 0.24
        fig.text(x, 0.845, big, fontsize=22, fontweight="bold",
                 color=NAMED if i < 3 else INK, va="top")
        fig.text(x, 0.762, cap, fontsize=9.5, color=INK, va="top")
        fig.text(x, 0.727, sub, fontsize=7.5, color=MUTED, va="top")

    legend = [Patch(color=NAMED, label="named"),
              Patch(color=UNKNOWN, label="unknown"),
              Patch(color=FULL, label="fully covered")]

    # Left panel: named vs unknown per axis (each bar normalized to its own total)
    ax = fig.add_axes([0.30, 0.26, 0.22, 0.34])
    _panel(ax, "Named vs unknown — linux1002")
    rows = [
        ("Script records", ops["script_records_total"], ops["script_records_total"]),
        ("Script opcodes", ops["named_by_behaviour_table"], ops["opcodes_total"]),
        ("Assert strings", ar["distinct_names"], ar["strings_in_rodata"]),
        ("Callables", ident["identified"], ident["callables_union"]),
    ]
    entries = []
    for i, (label, named, total) in enumerate(rows):
        y = len(rows) - 1 - i
        _row(ax, y, named, total, named / total * 100 if total else 0)
        entries.append((y, f"{label}\n{named:,} / {total:,}"))
    _labels(ax, entries)
    ax.set_ylim(-0.7, len(rows) - 0.3)
    ax.legend(handles=legend, loc="lower right", bbox_to_anchor=(1.0, -0.40),
              ncol=3, frameon=False, fontsize=7.5)

    # Right panel: decompilation corpus, best-named functions per build
    ax2 = fig.add_axes([0.685, 0.26, 0.275, 0.34])
    _panel(ax2, "Corpus — best-named functions per build")
    corpus = sorted(
        ((label, funcs, int(named.split()[0].replace(",", "")))
         for label, funcs, _ne, _nu, _wa, named, _vt in s["corpus"]),
        key=lambda r: r[2], reverse=True)
    entries = []
    for i, (label, funcs, named) in enumerate(corpus):
        y = len(corpus) - 1 - i
        _row(ax2, y, named, funcs, named / funcs * 100)
        entries.append((y, f"{label}\n{named:,} / {funcs:,}"))
    _labels(ax2, entries)
    ax2.set_ylim(-0.7, len(corpus) - 0.3)

    # Agreement strip + caveat footer
    fig.text(0.045, 0.155,
             "Cross-source agreement: symbol catalogue 34/131 names · RTTI walk "
             "18/130 (class agrees 18/18) · string-frame disagreement 4/35",
             fontsize=8, color=MUTED)
    fig.text(0.045, 0.085,
             "identified ≠ decompiled ≠ semantically correct — no recovered name "
             "behaviour-confirmed yet (0).", fontsize=9.5, fontweight="bold", color=INK)
    fig.text(0.045, 0.048,
             "measured 2026-12-14 · linux1002 sha256 8784ae11f876d1c7… · "
             "tools/binary/progress_report.py", fontsize=8, color=MUTED)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, facecolor="white")
    if out_svg:
        fig.savefig(out_svg, facecolor="white")
    plt.close(fig)
    return None


# --- History ----------------------------------------------------------------


def load_history(path):
    if path.is_file():
        try:
            data = json.loads(path.read_text())
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return []


def append_history(path, live, drift):
    today = date.today().isoformat()
    entry = {"date": today, "sha256": live["sha256"], "live": live, "drift": drift}
    history = [e for e in load_history(path)
               if not (e.get("date") == today and e.get("sha256") == live["sha256"])]
    history.append(entry)
    history.sort(key=lambda e: e.get("date", ""))
    path.write_text(json.dumps(history, indent=1) + "\n")
    return history


# --- Markdown rendering -----------------------------------------------------


def render(live, drift, history, binary_path):
    s = SNAPSHOT
    ident = s["identity"]
    ops = s["opcode_semantics"]
    today = date.today().isoformat()
    unidentified = ident["callables_union"] - ident["identified"]

    lines = []
    a = lines.append
    a("# RE progress — Sacred / Armalion decompilation")
    a("")
    a("**Status:** Living document — regenerated by `tools/binary/progress_report.py`.")
    a(f"**Last generated:** {today}"
      + (f" · live oracles run against `{binary_path.name}`" if live else " · snapshot only (binary not available)"))
    a("")
    a("> **How to read this.** *Identified* means an address recovered an identity —")
    a("> a vtable slot, an assert string, an IDA name or a doc-derived role. It does")
    a("> **not** mean decompiled, and not semantically correct. The decompilation")
    a("> corpus makes pseudocode available; availability is not understanding. **No")
    a("> recovered name has been confirmed by behaviour yet.** Details and methods:")
    a("> [decompilation-coverage.md](engine/decompilation-coverage.md) and")
    a("> [decompilation-corpus.md](engine/decompilation-corpus.md).")
    a("")
    a("![RE progress dashboard](progress.png)")
    a("")

    # Identity coverage
    a("## Identity coverage — retail Linux engine")
    a("")
    a(f"Measured against `{s['binary_label']}`, {s['identity_measured']}.")
    a("")
    a("| | Count |")
    a("|---|---:|")
    a(f"| Direct-call targets in `.text`, excluding PLT | {ident['direct_call_targets']:,} |")
    a(f"| Virtual targets (vtable slots, deduplicated) | {ident['virtual_targets']:,} |")
    a(f"| **Callables (union)** | **{ident['callables_union']:,}** |")
    a(f"| **With any recovered identity** | **{ident['identified']:,} — {ident['identified_pct']}%** |")
    a(f"| With none | {unidentified:,} |")
    a("")
    a(f"By code volume the unidentified region is **{ident['unidentified_bytes_pct']}% of the bytes** —")
    a("unidentified frames are larger on average than identified ones.")
    a("")
    a("### Identity routes")
    a("")
    a("| Route | Yield | State |")
    a("|---|---|---|")
    a(f"| Vtable slots (RTTI walk) | {ident['routes']['vtable_slots']} | **Saturated** — `cCreature` exposes 13 slots, the catalogue names 95 methods; the rest are non-virtual |")
    a(f"| Assert strings (`.rodata`) | {ident['routes']['assert_names']} | Open — reaches {s['identity']['assert_route']['distinct_names']} non-virtual names across {s['identity']['assert_route']['classes']} classes |")
    a(f"| Doc-derived roles | {ident['routes']['doc_roles']} | Mixed provenance; a joined role is a lead unless its source doc states `install/sacred`-space provenance |")
    a("")
    ar = s["identity"]["assert_route"]
    a("The assert route's full census: "
      f"{ar['strings_in_rodata']} `class::method` strings in `.rodata`, "
      f"{ar['referenced_once']} referenced exactly once from `.text`, resolving to "
      f"{ar['distinct_names']} distinct names across {ar['classes']} classes — "
      f"{ar['frames_reached']} frames, {ar['bytes_of_code_pct']}% of the code. "
      "It is *non-virtual* code, precisely what the vtable route cannot see.")
    a("")
    cc = s["identity"]["cross_checks"]
    a("**Cross-source agreement** (the measured error rate of inference):")
    a("")
    a(f"- Armalion symbol catalogue: {cc['armalion_catalogue_agreement']}")
    a(f"- RTTI vtable walk at the same address: {cc['rtti_vtable_walk_agreement']}")
    a(f"- String-frame disagreement: {cc['string_frame_disagreement']}")
    a(f"- **Behavioural confirmation: {ident['behavioural_confirmations']}.** "
      "Until a name survives a live observation, this page reports methods and rankings, not established facts.")
    a("")

    # Script semantics
    a("## Script bytecode semantics")
    a("")
    a("| | Count |")
    a("|---|---:|")
    a(f"| Opcodes total | {ops['opcodes_total']} |")
    a(f"| Named by the behaviour table | {ops['named_by_behaviour_table']} |")
    a(f"| Named by the compiler's own keyword table | {ops['named_by_compiler_table']} |")
    a(f"| Unnamed — and with **zero records** in the shipped scripts | {ops['unnamed_with_zero_records']} |")
    a(f"| Script records the game actually runs | {ops['script_records_total']:,} |")
    a(f"| **Records covered by a recovered meaning** | **{ops['records_covered_pct']:.0f}%** |")
    a("")
    a("The three naming oracles (handler dispatch, observed behaviour, compiler keywords)")
    a("are deliberately redundant; agreement between them is evidence. Opcode semantics is")
    a("**not a bottleneck** — every record the shipped scripts execute has a recovered meaning.")
    a("")

    # Corpus
    a("## Decompilation corpus — availability by build")
    a("")
    a(f"Hex-Rays exports, {s['corpus_measured']}. Private (`analysis/decomp/`, never published);")
    a("the counts here are the published audit. *Best-named* includes imports/RTTI-slot")
    a("identities and is not live method-behaviour coverage.")
    a("")
    a("| Build | Funcs | Nonempty text | Nulls | Warned | Best-named | Vtables |")
    a("|---|---:|---:|---:|---:|---:|---:|")
    for label, funcs, nonempty, nulls, warned, named, vft in s["corpus"]:
        a(f"| `{label}` | {funcs:,} | {nonempty:,} | {nulls:,} | {warned} | {named} | {vft} |")
    a("")
    a("Null bodies are import-table/relocation joins or truncated SEH prologues — none is")
    a("counted as successfully decompiled pseudocode. Exported/header-ok is not usable")
    a("pseudocode or semantic recovery.")
    a("")

    # Class matrix
    cm = s["class_matrix"]
    a("## Cross-binary class matrix")
    a("")
    a(f"**{cm['distinct_classes']} distinct class names over {cm['builds']} builds** "
      "(one column each, private `analysis/rtti/class-sets/class-matrix.tsv`):")
    a("")
    a("| Build | Classes |")
    a("|---|---:|")
    a(f"| `linux1002` (Itanium) | {cm['linux1002']} |")
    a(f"| `win228eng` (MSVC `.?AV` scan) | {cm['win228eng']} |")
    a(f"| `gold228-rus` | {cm['gold228-rus']} |")
    a(f"| `demo-usa` | {cm['demo_usa']} |")
    a(f"| `armalion-dec01` | {cm['armalion_dec01']} |")
    a(f"| `armalion-sep01` | {cm['armalion_sep01']} |")
    a("")
    a(f"{cm['linux_intersect_win']}.")
    a("")

    # Live verification
    a("## Live oracle verification")
    a("")
    if live:
        exp = s["live_expectations"]
        shown = binary_path
        try:
            shown = binary_path.resolve().relative_to(WORKSPACE.parent)
        except ValueError:
            shown = binary_path.name
        a(f"Run {today} against `{shown}` (sha256 `{live['sha256'][:16]}…`):")
        a("")
        a("| Oracle | Live | Recorded | Status | Note |")
        a("|---|---:|---:|---|---|")
        rows = [
            ("`.eh_frame` frames", live.get("ehframe_frames"), exp["ehframe_frames"],
             "frames ≠ callables — one frame can cover a whole interpreter"),
            ("vtable classes (typeinfo)", live.get("vtable_classes"), exp["vtable_classes"], ""),
            ("vtable slots (raw)", live.get("vtable_slots_raw"), exp["vtable_slots_raw"],
             "raw slots; the deduplicated virtual-target census is 2,413"),
            ("assert-string names", live.get("assert_names"), exp["assert_names"], "the wider `ident::ident` scan"),
        ]
        for name, lv, rec, note in rows:
            status = "agrees" if lv == rec else "**DRIFT**"
            a(f"| {name} | {lv:,} | {rec:,} | {status} | {note} |")
        a("")
        if drift:
            a("**Drift detected — the snapshot needs re-measuring:**")
            for d in drift:
                a(f"- {d}")
        else:
            a("All live oracles agree with the recorded expectations.")
    else:
        a("Binary not available at the default path — table below is the recorded snapshot only.")
        a("")
        a("Run `progress_report.py --binary <path>` with the retail Linux binary to verify live.")
    a("")

    # History
    if history:
        a("## Measurement history")
        a("")
        a("| Date | Binary (sha256) | Frames | Vtable classes | Assert names | Drift |")
        a("|---|---|---:|---:|---:|---|")
        for e in history[-12:]:
            lv = e.get("live", {})

            def fmt(v):
                return f"{v:,}" if isinstance(v, int) else str(v)

            a(f"| {e.get('date','?')} | `{str(e.get('sha256',''))[:12]}…` | "
              f"{fmt(lv.get('ehframe_frames','?'))} | {fmt(lv.get('vtable_classes','?'))} | "
              f"{fmt(lv.get('assert_names','?'))} | {'none' if not e.get('drift') else str(len(e['drift']))+' finding(s)'} |")
        a("")
        a("Full history: [`progress-history.json`](progress-history.json).")
        a("")

    a("---")
    a("*Provenance: snapshot from `research/engine/decompilation-coverage.md` (2026-08-15)")
    a("and `decompilation-corpus.md` (2026-08-29, audit 2026-10-12); live oracles")
    a("`tools/binary/ehframe_funcs.py`, `vtables.py`, `assert_names.py`. Regenerate with")
    a("`python3 tools/binary/progress_report.py`. Chart: `research/progress.png`"
      " (+ `.svg`, vector).*")
    return "\n".join(lines) + "\n"


# --- Main --------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--binary", type=Path, default=DEFAULT_BINARY,
                    help=f"retail Linux binary (default: {DEFAULT_BINARY})")
    ap.add_argument("--out", type=Path, default=ROOT / "research" / "progress.md",
                    help="markdown dashboard output (default: research/progress.md)")
    ap.add_argument("--history", type=Path, default=ROOT / "research" / "progress-history.json",
                    help="history JSON (default: research/progress-history.json)")
    ap.add_argument("--no-history", action="store_true", help="do not read or write history")
    ap.add_argument("--check", action="store_true",
                    help="measure and compare against recorded expectations; exit 1 on drift; write nothing")
    args = ap.parse_args()

    live, drift = None, []
    if args.binary.is_file():
        live = measure(args.binary)
        drift = check_live(live, SNAPSHOT["live_expectations"])
    elif not args.check:
        print(f"note: binary not found at {args.binary}; rendering snapshot only", file=sys.stderr)

    if args.check:
        if live is None:
            print(f"CHECK FAILED: binary not found at {args.binary}", file=sys.stderr)
            return 1
        if drift:
            print("CHECK FAILED:", file=sys.stderr)
            for d in drift:
                print(f"  - {d}", file=sys.stderr)
            return 1
        print("check passed: all live oracles agree with recorded expectations")
        return 0

    history = [] if args.no_history else (
        append_history(args.history, live, drift) if live else load_history(args.history))
    args.out.write_text(render(live, drift, history, args.binary))
    print(f"wrote {args.out}")
    note = render_chart(args.out.parent / "progress.png",
                        args.out.parent / "progress.svg")
    if note:
        print(f"note: {note}", file=sys.stderr)
    else:
        print(f"wrote {args.out.parent / 'progress.png'} (+ .svg)")
    if live and drift:
        print(f"warning: {len(drift)} drift finding(s) — see the dashboard", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())