#!/usr/bin/env python3
"""Read-only text-availability audit; not semantic decompiler qualification."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

VERSION = "1.0"
COLUMNS = ["addr", "end", "size", "name", "demangled", "status", "chunk"]
STATUSES = {"ok", "warning", "unavailable", "fail", "timeout"}
HEADER = re.compile(r"^// ==== addr=(0x[0-9a-fA-F]+) end=(0x[0-9a-fA-F]+) size=([0-9]+) name=(.*?) status=(\S+)$")
CHUNK = re.compile(r"^[0-9]{5}$")
COUNT_KEYS = (
    "records", "headers", "joined", "join_errors", "summary_errors",
    "nonempty_text", "literal_none", "empty", "diagnostic_only",
    "short_null", "substantive_null", "warned_text", "false_success",
    "status_body_mismatch", "admitted", "unadmitted",
)


def warning_comments(text):
    """Recognize diagnostic comments without interpreting literals as comments.

    Hex-Rays backtick/apostrophe C++ identifier pairs are not character literals.
    This scanner is for diagnostics only: it deliberately reports no brace shape.
    """
    if not (
        any(term in text for term in ("output may be wrong", "positive sp value", "bad sp value", "stack pointer"))
        or "warning:" in text.lower()
    ):
        return
    i = 0
    while i < len(text):
        if text[i] == "`":
            end = text.find("'", i + 1)
            i = end + 1 if end >= 0 else i + 1
        elif text[i] in "\"'":
            quote = text[i]
            i += 1
            while i < len(text):
                if text[i] == "\\":
                    i += 2
                elif text[i] == quote:
                    i += 1
                    break
                else:
                    i += 1
        elif text.startswith("//", i):
            end = text.find("\n", i)
            if end < 0:
                end = len(text)
            comment = text[i:end]
            line_prefix = text[text.rfind("\n", 0, i) + 1:i]
            if not line_prefix.strip() and (
                any(term in comment for term in ("output may be wrong", "positive sp value", "bad sp value", "stack pointer"))
                or "warning:" in comment.lower()
            ):
                yield comment
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = end + 2 if end >= 0 else len(text)
        else:
            i += 1


def body_kind(text):
    stripped = text.strip()
    if not stripped:
        return "empty"
    if stripped == "None":
        return "literal_none"
    if all(not line.strip() or line.lstrip().startswith("// DECOMPILE ") for line in stripped.splitlines()):
        return "diagnostic_only"
    return "nonempty_text"


def classify_export(value):
    """Classify a real decompiler return before admitting/counting its text."""
    if value is None:
        return "unavailable", "// DECOMPILE UNAVAILABLE: null result"
    text = str(value)
    if body_kind(text) != "nonempty_text":
        return "unavailable", "// DECOMPILE UNAVAILABLE: empty or null text"
    return ("warning" if next(warning_comments(text), None) else "ok"), text


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def audit_corpus(corpus, build, binary=None):
    """Return metadata/counts/repair queue only; never export body text."""
    corpus = Path(corpus)
    counts = dict.fromkeys(COUNT_KEYS, 0)
    errors = []
    queue = []
    queue_by_address = {}
    duplicate_addresses = set()
    identity = {"binary_path": None, "binary_sha256": None, "hash_bound": False}

    def error(code, addr=None, chunk=None, summary=False):
        counts["summary_errors" if summary else "join_errors"] += 1
        item = {"code": code}
        if addr is not None:
            item["address"] = f"0x{addr:08x}"
        if chunk is not None:
            item["chunk"] = chunk
        errors.append(item)

    def repair(addr, size, chunk, reasons):
        if addr in queue_by_address:
            item = queue_by_address[addr]
            item["reasons"] = sorted(set(item["reasons"]) | set(reasons))
            return
        item = {"build": build, "binary_sha256": identity["binary_sha256"],
                "address": f"0x{addr:08x}", "size": size, "chunk": chunk,
                "reasons": sorted(set(reasons)), "excluded": False}
        queue.append(item)
        queue_by_address[addr] = item

    try:
        summary = json.loads((corpus / "summary.json").read_text(encoding="utf-8"))
        if not isinstance(summary, dict):
            raise ValueError("summary must be an object")
    except (OSError, ValueError, UnicodeError):
        summary = {}
        error("missing_or_invalid_summary", summary=True)
    target = summary.get("binary_path", summary.get("target"))
    if binary is None and isinstance(target, str) and target:
        candidate = Path(target)
        binary = candidate if candidate.is_file() else corpus / candidate.name
    if binary is not None:
        binary = Path(binary)
        identity["binary_path"] = str(binary.resolve())
        try:
            identity["binary_sha256"] = sha256_file(binary)
        except OSError:
            error("binary_unreadable", summary=True)
    else:
        error("binary_identity_missing", summary=True)
    declared_hash = summary.get("binary_sha256")
    if declared_hash is not None:
        if not isinstance(declared_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", declared_hash) or declared_hash.lower() != identity["binary_sha256"]:
            error("binary_identity_mismatch", summary=True)
        else:
            identity["hash_bound"] = True
    # Old summaries have no hash. Their target path is a declaration, not proof.
    if not isinstance(target, str) or not target:
        error("summary_target_missing", summary=True)
    elif Path(target).is_file() and identity["binary_sha256"] is not None:
        try:
            if sha256_file(Path(target)) != identity["binary_sha256"]:
                error("summary_source_identity_mismatch", summary=True)
                identity["hash_bound"] = False
        except OSError:
            error("summary_source_unreadable", summary=True)
    if summary.get("limited"):
        error("limited_corpus", summary=True)

    manifest = {}
    status_counts = Counter()
    try:
        with (corpus / "functions.tsv").open(encoding="utf-8", newline="") as source:
            reader = csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE)
            if next(reader, None) != COLUMNS:
                error("invalid_manifest_columns")
            else:
                for row in reader:
                    counts["records"] += 1
                    try:
                        if len(row) != len(COLUMNS):
                            raise ValueError("columns")
                        addr, end, size, name, demangled, status, chunk = row
                        if not re.fullmatch(r"0x[0-9a-fA-F]+", addr) or not re.fullmatch(r"0x[0-9a-fA-F]+", end) or not size.isascii() or not size.isdecimal():
                            raise ValueError("numeric fields")
                        addr, end, size = int(addr, 16), int(end, 16), int(size)
                        if end <= addr or size <= 0 or status not in STATUSES or not CHUNK.fullmatch(chunk):
                            raise ValueError("metadata")
                    except ValueError:
                        error("invalid_manifest_row")
                        continue
                    status_counts[status] += 1
                    if addr in manifest:
                        error("duplicate_manifest_address", addr, chunk)
                        duplicate_addresses.add(addr)
                        repair(addr, size, chunk, ["duplicate_manifest_address"])
                        continue
                    manifest[addr] = (end, size, name, demangled, status, chunk)
    except (OSError, UnicodeError, csv.Error):
        error("manifest_unreadable")
    if not counts["records"]:
        error("empty_manifest")

    headers = {}
    chunk_files = sorted((corpus / "chunks").glob("*.c"))
    for path in chunk_files:
        chunk = path.stem
        if not CHUNK.fullmatch(chunk):
            error("invalid_chunk_filename", chunk=chunk)
        try:
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        except (OSError, UnicodeError):
            error("chunk_unreadable", chunk=chunk)
            continue
        starts = [i for i, line in enumerate(lines) if line.startswith("// ==== addr=")]
        if not starts or any(line.strip() for line in lines[:starts[0]]):
            error("unframed_chunk_text", chunk=chunk)
        for index, start in enumerate(starts):
            counts["headers"] += 1
            match = HEADER.fullmatch(lines[start].rstrip("\r\n"))
            if not match:
                error("invalid_chunk_header", chunk=chunk)
                continue
            addr, end, size = int(match[1], 16), int(match[2], 16), int(match[3])
            name, status = match[4], match[5]
            stop = starts[index + 1] if index + 1 < len(starts) else len(lines)
            body_start = start + 1
            demangled = ""
            if body_start < stop and lines[body_start].startswith("// ==== demangled="):
                demangled = lines[body_start].rstrip("\r\n")[len("// ==== demangled="):]
                body_start += 1
            if addr in headers:
                error("duplicate_chunk_address", addr, chunk)
                duplicate_addresses.add(addr)
                repair(addr, size, chunk, ["duplicate_chunk_address"])
                continue
            headers[addr] = (end, size, name, demangled, status, chunk, "".join(lines[body_start:stop]))

    for addr, row in manifest.items():
        end, size, name, demangled, status, chunk = row
        if addr in duplicate_addresses:
            continue
        header = headers.get(addr)
        if header is None:
            error("missing_chunk_record", addr, chunk)
            repair(addr, size, chunk, ["missing_chunk_record"])
            continue
        if header[:6] != row:
            error("manifest_header_mismatch", addr, chunk)
            repair(addr, size, chunk, ["manifest_header_mismatch"])
            continue
        counts["joined"] += 1
        text = header[6]
        kind = body_kind(text)
        counts[kind] += 1
        reasons = []
        warned = kind == "nonempty_text" and next(warning_comments(text), None) is not None
        if warned:
            counts["warned_text"] += 1
            reasons.append("warning_comment")
        if kind == "literal_none":
            counts["short_null" if size <= 6 else "substantive_null"] += 1
        if kind != "nonempty_text":
            reasons.append(kind)
            if status == "ok":
                counts["false_success"] += 1
        mismatch = (status == "ok" and (kind != "nonempty_text" or warned)) or (status == "warning" and not warned) or (status in {"fail", "timeout", "unavailable"} and kind == "nonempty_text")
        if mismatch:
            counts["status_body_mismatch"] += 1
            reasons.append("status_body_mismatch")
        if status != "ok":
            reasons.append("status_" + status)
        if reasons:
            repair(addr, size, chunk, reasons)
        else:
            counts["admitted"] += 1
    for addr, header in headers.items():
        if addr not in manifest:
            error("extra_chunk_record", addr, header[5])
            repair(addr, header[1], header[5], ["extra_chunk_record"])
    counts["unadmitted"] = counts["records"] - counts["admitted"]
    expected_summary = {"functions": counts["records"], "decompiled": status_counts["ok"],
                        "failed": status_counts["fail"], "timeout": status_counts["timeout"],
                        "chunks": len(chunk_files)}
    for optional, status in (("unavailable", "unavailable"), ("warnings", "warning")):
        if optional in summary or status_counts[status]:
            expected_summary[optional] = status_counts[status]
    for key, expected in expected_summary.items():
        if type(summary.get(key)) is not int or summary[key] != expected:
            error("summary_count_mismatch_" + key, summary=True)
    availability_pass = not (counts["join_errors"] or counts["summary_errors"] or counts["unadmitted"])
    return {"build": build, "corpus": str(corpus.resolve()), "identity": identity,
            "counts": counts, "status_counts": dict(status_counts),
            "summary_reported_decompiled": summary.get("decompiled"),
            "availability_pass": availability_pass, "correctness": "unqualified",
            "errors": errors, "repair_queue": queue}


def assignment(value):
    build, separator, path = value.partition("=")
    if not separator or not build or not path:
        raise argparse.ArgumentTypeError("expected BUILD=PATH")
    return build, Path(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--corpus", type=assignment, action="append", required=True, metavar="BUILD=DIR")
    parser.add_argument("--binary", type=assignment, action="append", default=[], metavar="BUILD=FILE")
    parser.add_argument("--output", type=Path, help="private JSON report path; default stdout")
    parser.add_argument("--repair-queue", type=Path, help="optional private JSON repair queue path")
    args = parser.parse_args(argv)
    builds = [build for build, _ in args.corpus]
    binaries = dict(args.binary)
    if len(set(builds)) != len(builds) or len(binaries) != len(args.binary) or set(binaries) - set(builds):
        parser.error("builds must be unique and every --binary must match a --corpus")
    inputs = [path.resolve() for _, path in args.corpus] + [path.resolve() for _, path in args.binary]
    for output in (args.output, args.repair_queue):
        if output is not None:
            destination = output.resolve()
            if any(destination == source or source.is_dir() and source in destination.parents for source in inputs):
                parser.error("outputs must be outside corpus directories and binary inputs")
    if args.output is not None and args.repair_queue is not None and args.output.resolve() == args.repair_queue.resolve():
        parser.error("report and repair queue need distinct paths")
    reports = [audit_corpus(path, build, binaries.get(build)) for build, path in args.corpus]
    resolved_binaries = {Path(item["identity"]["binary_path"]) for item in reports if item["identity"]["binary_path"]}
    if any(output is not None and output.resolve() in resolved_binaries for output in (args.output, args.repair_queue)):
        parser.error("outputs must not overwrite resolved binary inputs")
    totals = {key: sum(report["counts"][key] for report in reports) for key in COUNT_KEYS}
    report = {"schema_version": 1, "tool_version": VERSION,
              "availability_pass": all(item["availability_pass"] for item in reports),
              "correctness": "unqualified", "totals": totals, "corpora": reports}
    try:
        encoded = json.dumps(report, indent=2) + "\n"
        if args.output is None:
            sys.stdout.write(encoded)
        else:
            args.output.write_text(encoded, encoding="utf-8")
        if args.repair_queue is not None:
            args.repair_queue.write_text(json.dumps([row for item in reports for row in item["repair_queue"]], indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"audit output failed: {exc}", file=sys.stderr)
        return 2
    return 0 if report["availability_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
