#!/usr/bin/env python3
"""Render the OpenHeilig RE-progress dashboard (research/progress.md).

Keep dated measurements, local receipts and repeatable binary checks separate:

* SNAPSHOT — dated measurements already published in
  research/engine/decompilation-coverage.md and decompilation-corpus.md.
  Reproducible by the documented routes; re-deriving the 13,716-callable
  census needs the call-target scan described there, which has no committed
  tool, so the census stays a dated snapshot.
* LOCAL — read the retained recovery receipt and current work queue when
  present. The queue counts work units, not comparable amounts of gameplay.
* LIVE — what the cheap oracles in ../binary produce right now against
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

Also renders research/progress/progress.png (+ .svg) from the same snapshot numbers
when matplotlib is available; the markdown embeds the PNG at the top.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import evidence_progress as evidence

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
        ("armalion-us01", 7401, 7395, 6, 0, "787 (10.6%)", "127 (736)"),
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
        [sys.executable, str(HERE.parent / "binary" / script), str(binary)],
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


def progress(workspace=WORKSPACE, root=ROOT):
    """Keep the original export audit distinct from later source accounting."""
    corpus = SNAPSHOT["corpus"]
    total = sum(row[1] for row in corpus)
    nonempty = sum(row[2] for row in corpus)
    warned = sum(row[4] for row in corpus)
    if (total, nonempty, warned) != (74592, 73548, 38) or any(
            n != text + missing or not 0 <= warnings <= text
            for _, n, text, missing, warnings, *_ in corpus):
        raise ValueError("inconsistent original export counts")

    receipt = (workspace / "evidence/workflow-reference-20261016/full-oracle-source-20261019T065524246Z"
               / "effective-source-final/verification.json")
    executable, imports = 73640, 952  # retained October 19 verification, not new decompilation
    if receipt.is_file():
        data = json.loads(receipt.read_text())
        executable = data["executable_original_records"]
        imports = data["external_import_symbols_not_local_bodies"]
        if (data["all_8_builds_present"] is not True
                or data["all_original_records_have_complete_effective_source_form"] is not True
                or data["original_records"] != total or executable + imports != total):
            raise ValueError("effective recovery receipt does not cover the original inventory")

    queue = root / "engine/docs/full-reimplementation-work-queue.json"
    workload = "Work queue not available"
    gates = "See the parity ledger"
    if queue.is_file():
        data = json.loads(queue.read_text())
        units = {unit["id"]: unit["status"] for unit in data["units"]}
        if len(units) != len(data["units"]):
            raise ValueError("duplicate work queue unit")
        statuses = list(units.values())
        workload = "  ·  ".join(f"{statuses.count(k)} {k}" for k in sorted(set(statuses)))
        gates = "  ·  ".join(f"{label}: {units[key]}" for label, key in (
            ("R0", "R0-current-qualified-reference"), ("C0–C1", "C0-C1-strict-parity"),
            ("Release", "W9-qualified-runtime-release")))
    entries = evidence.history() if root == ROOT else []
    if root == ROOT and evidence.DB.is_file():
        entries = evidence.sync()
    return dict(total=total, nonempty=nonempty, warned=warned, executable=executable,
                imports=imports, receipt=receipt.is_file(), workload=workload, gates=gates, entries=entries)


def render_chart(out_png, out_svg, metrics):
    """Render the same evidence as the Markdown, without a composite score."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return "chart skipped: matplotlib not installed"

    s = SNAPSHOT
    ident, ops = s["identity"], s["opcode_semantics"]
    total = metrics["total"]
    fig = plt.figure(figsize=(12, 8), dpi=130)
    fig.patch.set_facecolor("white")

    def text(x, y, label, size=10, color=INK, bold=False):
        fig.text(x, y, label, fontsize=size, color=color, va="top",
                 fontweight="bold" if bold else "normal")

    text(.045, .963, "OpenHeilig  /  Recovery, implementation and retail parity", 17, bold=True)
    snapshot = metrics['entries'][-1] if metrics['entries'] else None
    caption = f"Generated {date.today()}   ·   No overall completion score."
    if snapshot and (graft := snapshot.get('graft')):
        caption = f"Graft {graft['date']}: {evidence.graft_summary(graft['repositories'])} files including metadata   ·   No overall completion score."
    text(.045, .914, caption, 10, MUTED)
    text(.045, .839, "100% accounted for", 23, FULL, True)
    text(.045, .778, f"{total:,} retained records across eight builds", 11, bold=True)
    text(.045, .743, f"{metrics['executable']:,} executable entries + {metrics['imports']:,} external imports", 10)
    text(.045, .704, "October 19 recovery includes native interfaces and disassembly, not just C.", 9, MUTED)

    rows = [
        ("Original nonempty exports", metrics["nonempty"], total),
        ("August call-target census", ident["identified"], ident["callables_union"]),
        ("Static script records", ops["script_records_total"], ops["script_records_total"]),
        ("Behaviour-table names", ops["named_by_behaviour_table"], ops["opcodes_total"]),
    ]
    ax = fig.add_axes([.755, .666, .20, .195])
    _panel(ax, "Measured coverage")
    for y, (_, n, count) in enumerate(reversed(rows)):
        _row(ax, y, n, count, 100 * n / count)
    _labels(ax, [(y, f"{label}   {n:,} / {count:,}") for y, (label, n, count) in enumerate(reversed(rows))])

    semantic_note = "No versioned semantic inventory available."
    identity_note = "Earlier inventories did not distinguish structural identity from purpose."
    implementation_note = "Queue units, not game coverage:  " + metrics["workload"]
    parity_note = metrics["gates"]
    if snapshot:
        groups = snapshot['groups']['all']
        def counts(axis, start, end):
            data = groups[axis]
            return '   ·   '.join(f"{axis}{n}+: {data['supported'][n]:,}/{data['total']:,}" for n in range(start, end))
        corpus = snapshot.get('corpus')
        semantic_note = counts('S', 3, 6)
        if corpus:
            semantic_note += f"   ·   {corpus['owners']:,} explicit owner assessments   ·   {corpus['units']['finding']:,} findings indexed"
        if 'identity' in groups:
            ids = groups['identity']
            identity_note = (f"Of {groups['S']['total']:,} eligible Linux functions, {ids['S1a']:,} have an identity (S1a). "
                             f"Of those, {ids['S1b']:,} have an identified purpose (S1b).")
        implementation_note = counts('I', 2, 5) + "   ·   catalogued behaviours only"
        parity_note = counts('I', 5, 6) + '   ·   ' + metrics['gates']
    sections = [
        ("Semantic understanding", "Documented lower bounds",
         identity_note,
         semantic_note),
        ("Implementation", "Playable early alpha",
         "Ordinary inputs: Ancaria Quest 44 and Underworld Quest 34. Prepared Dwarf fixture: Quest 51 reload.",
         implementation_note),
        ("Verified retail parity", "Not qualified",
         "Four matched opening pairs: HP, support and motion agreed in 4/4. Exact RGB frames agreed in 0/4.",
         parity_note),
    ]
    for i, (label, status, detail, note) in enumerate(sections):
        y = .589 - .171 * i
        fig.add_artist(plt.Line2D([.045, .955], [y + .028] * 2, color=UNKNOWN, lw=1))
        text(.045, y, label, 12, bold=True)
        text(.343, y, status, 12, NAMED, True)
        text(.045, y - .045, detail)
        text(.045, y - .083, note, 9.5, MUTED)
    text(.045, .067, "S3 algorithm understood    /    S4 independently verified    /    S5 specified for reimplementation    /    August census: 15 Aug 2026", 9, MUTED)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fingerprint = snapshot['digest'] if snapshot else 'unavailable'
    text(.045, .032, f"Inventory {fingerprint[:12]}    /    I2 functional    /    I3 integrated    /    I4 regression tested    /    I5 retail verified", 8, MUTED)
    fig.savefig(out_png, facecolor="white", metadata={'Description': fingerprint})
    if out_svg:
        # Identical approved inputs must not invalidate the publication digest on every render.
        with matplotlib.rc_context({'svg.hashsalt': fingerprint}):
            fig.savefig(out_svg, facecolor="white", metadata={'Date': None})
        out_svg.write_text(''.join(line.rstrip() + '\n' for line in out_svg.read_text().splitlines()))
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


def render(live, drift, history, binary_path, metrics, chart):
    s = SNAPSHOT
    ident = s["identity"]
    ops = s["opcode_semantics"]
    today = date.today().isoformat()
    unidentified = ident["callables_union"] - ident["identified"]

    lines = []
    a = lines.append
    a("# OpenHeilig — recovery, implementation and retail parity")
    a("")
    a(f"Generated {today} · " + ("binary checks run" if live else "binary unavailable; dated evidence only"))
    a("")
    a("**The retained inventory is accounted for. The game is not finished.** "
      f"The {ident['identified_pct']}% figure measures recovered Linux callable identities in August, not overall progress.")
    a("")
    if chart:
        a("![Recovery, script coverage, playable reach and retail comparisons](progress/progress.png)")
        a("")
    n = metrics["total"]
    bodies = metrics["nonempty"]
    a(evidence.dashboard(metrics["entries"]))
    a("")
    a("## Source recovery · eight retained builds")
    a("")
    a("| Evidence | Result | Meaning |")
    a("|---|---:|---|")
    a(f"| October 19 effective inventory | {n:,} / {n:,} (100%) | Every original record has a source form or an external interface. |")
    a(f"| Executable entries | {metrics['executable']:,} | Includes disassembly where C pseudocode was not appropriate. |")
    a(f"| External imports | {metrics['imports']:,} | Identified as external, not reconstructed local implementations. |")
    a(f"| Original exports with text | {bodies:,} / {n:,} ({100*bodies/n:.1f}%) | Includes {metrics['warned']} warnings; {n-bodies:,} original nulls remain recorded. |")
    a("")
    a(("Counts checked against the October 19 verification receipt." if metrics["receipt"] else "Using the dated recovery snapshot; local receipt unavailable.")
      + " This is not a new corpus audit. See [recovery and mapping](engine/progress-method.md#keep-the-evidence-layers-separate), "
      "[original exports](engine/decompilation-corpus.md) and [identity methods](engine/decompilation-coverage.md).")
    a("")
    a("## Semantic understanding")
    a("")
    a("**No whole-engine percentage is available.** The static script census covers "
      f"{ops['script_records_total']:,} records. It does not show which branches execute or whether the port reproduces every effect. "
      "[Combat](engine/combat-formulas.md) has live checks for specific calculations. "
      "The identity study’s zero confirmed names does not mean zero verified behaviours.")
    a("")
    a("## Implementation · playable early alpha")
    a("")
    a("December 2026 [route evidence](https://github.com/openheilig/engine/blob/main/docs/development-status.md): ordinary Seraphim play reached "
      "Ancaria Quest 44; the Dwarf rescued the navigator and accepted Vernon's amulet hunt in Underworld Quest 34. "
      "A prepared 4.8 session verified the key demon reward, the last two glyphs and Valor’s Quest 51 dialogue after reload. "
      "Neither campaign ending is qualified.")
    a("")
    a(f"**Work queue:** {metrics['workload']}. "
      "Units vary in size and include research and testing. They are not a percentage of the game.")
    a("")
    a("## Verified retail parity · not qualified")
    a("")
    a("In four matched Linux opening pairs, HP, support and motion agreed in all four. "
      "Two middle positions differed by `(1,2)` native units. **0/4 frames matched exactly in RGB.** "
      "Repeatable engine runs are not comparisons against retail. See the [parity ledger](https://github.com/openheilig/engine/blob/main/docs/parity-ledger.md).")
    a("")
    a(metrics["gates"])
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
    a(f"- **Recovered names confirmed by behaviour in the August census: {ident['behavioural_confirmations']}.** "
      "This is not a count of all behaviour tests.")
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
    a(f"| Static records counted in shipped scripts | {ops['script_records_total']:,} |")
    a(f"| **Records covered by a recovered meaning** | **{ops['records_covered_pct']:.0f}%** |")
    a("")
    a("The three naming oracles (handler dispatch, observed behaviour, compiler keywords)")
    a("are deliberately redundant. See the [script findings](formats/script-bytecode.md) for operand and execution limits.")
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
    a("## Binary checks · static file measurements, not gameplay")
    a("")
    if live:
        exp = s["live_expectations"]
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
        a("Full history: [`progress-history.json`](progress/progress-history.json).")
        a("")

    a("---")
    a("*Provenance: snapshot from `research/engine/decompilation-coverage.md` (2026-08-15)")
    a("and `decompilation-corpus.md` (2026-08-29, audit 2026-10-12); live oracles")
    a("`tools/binary/ehframe_funcs.py`, `vtables.py`, `assert_names.py`. Regenerate with")
    a("`python3 tools/progress/progress_report.py`. Chart: `research/progress/progress.png`"
      " (+ `.svg`, vector).*")
    return "\n".join(lines) + "\n"


# --- Main --------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--binary", type=Path, default=DEFAULT_BINARY,
                    help=f"retail Linux binary (default: {DEFAULT_BINARY})")
    ap.add_argument("--out", type=Path, default=ROOT / "research" / "progress.md",
                    help="markdown dashboard output (default: research/progress.md)")
    ap.add_argument("--history", type=Path, default=ROOT / "research/progress/progress-history.json",
                    help="history JSON (default: research/progress/progress-history.json)")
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

    metrics = progress()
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

    args.out.parent.mkdir(parents=True, exist_ok=True)
    charts = args.out.parent / "progress"
    note = render_chart(charts / "progress.png", charts / "progress.svg", metrics)
    history = [] if args.no_history else (
        append_history(args.history, live, drift) if live else load_history(args.history))
    args.out.write_text(render(live, drift, history, args.binary, metrics, not note))
    print(f"wrote {args.out}")
    if note:
        print(f"note: {note}", file=sys.stderr)
    else:
        print(f"wrote {charts / 'progress.png'} (+ .svg)")
    if live and drift:
        print(f"warning: {len(drift)} drift finding(s) — see the dashboard", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())