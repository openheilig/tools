#!/usr/bin/env python3
"""Private, build-qualified reference-source navigation. Never admits semantics."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

from decompile_audit import COLUMNS, HEADER, STATUSES, body_kind, warning_comments, sha256_file

SCHEMA = 1
EDGE_KIND = "textual_call_reference_not_native_cfg"
TRUNCATED = re.compile(r"(?:\.\.\.\s*\[\d+ (?:chars|more lines)[^\]]*\]|\[truncated\])\s*$", re.I)
CALL = re.compile(r"\bsub_([0-9a-fA-F]+)\s*\(")


def unqualified(**fields):
    return {**fields, "semantic_admission": False, "native_cfg_admission": False}


def stat_key(path):
    value = Path(path).stat()
    return [value.st_size, value.st_mtime_ns]


def classify(text, status):
    if body_kind(text) != "nonempty_text" or status in ("fail", "timeout", "unavailable"):
        return "unavailable"
    if TRUNCATED.search(text):
        return "truncated"
    if status == "warning" or next(warning_comments(text), None):
        return "warned"
    return "available_unwarned_unqualified"


def code_only(text):
    """Mask quoted strings/comments while preserving newlines and positions."""
    pattern = r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
    return re.sub(pattern, lambda m: "".join("\n" if c == "\n" else " " for c in m[0]), text)


def connect(db):
    connection = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def stats(connection):
    counts = dict(connection.execute("SELECT availability,count(*) FROM functions WHERE variant='original' GROUP BY availability"))
    counts["unavailable"] = counts.get("unavailable", 0)
    counts["warned"] = counts.get("warned", 0)
    counts["legacy_false_success"] = connection.execute("SELECT count(*) FROM functions WHERE variant='original' AND json_extract(data,'$.legacy_false_success')=1").fetchone()[0]
    return unqualified(schema=SCHEMA, builds=[dict(r) for r in connection.execute("SELECT build,binary_sha256,records FROM builds ORDER BY build")],
                       counts=counts, records=connection.execute("SELECT count(*) FROM functions WHERE variant='original'").fetchone()[0],
                       supplements=connection.execute("SELECT count(*) FROM functions WHERE variant!='original'").fetchone()[0],
                       annotations=connection.execute("SELECT count(*) FROM annotations").fetchone()[0],
                       textual_edges=connection.execute("SELECT count(*) FROM edges").fetchone()[0])


def build_index(args):
    corpus_root, workspace, db = Path(args.corpus_root).resolve(), Path(args.workspace).resolve(), Path(args.db).resolve()
    if db.is_relative_to(corpus_root):
        raise ValueError("Index output must be outside the immutable corpus")
    options = {"corpus_root": str(corpus_root), "workspace": str(workspace), "ledger": args.ledger,
               "supplement": args.supplement, "schema": SCHEMA,
               "indexer": [sha256_file(Path(__file__)), sha256_file(Path(__file__).with_name("decompile_audit.py"))]}
    if db.exists():
        with connect(db) as old:
            stored = dict(old.execute("SELECT key,value FROM metadata"))
            if json.loads(stored["options"]) == options and all(stat_key(r[0]) == [r[1], r[2]] for r in old.execute("SELECT path,bytes,mtime_ns FROM inputs")):
                return {**stats(old), "cached": True}
    db.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(db.parent).free < (4 << 30) + max(512 << 20, db.stat().st_size if db.exists() else 0):
        raise ValueError("insufficient space for staged reference index plus 4 GiB reserve")
    handle, temporary = tempfile.mkstemp(prefix="reference-", suffix=".sqlite", dir=db.parent)
    os.close(handle)
    c = sqlite3.connect(temporary)
    tracked = {}
    builds = {}
    try:
        c.executescript("""
          CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);
          CREATE TABLE inputs(path TEXT PRIMARY KEY,bytes INTEGER,mtime_ns INTEGER,sha256 TEXT);
          CREATE TABLE builds(build TEXT PRIMARY KEY,binary_sha256 TEXT,records INTEGER);
          CREATE TABLE functions(id INTEGER PRIMARY KEY,build TEXT,address INTEGER,variant TEXT,name TEXT,best_name TEXT,availability TEXT,data TEXT,UNIQUE(build,address,variant));
          CREATE INDEX names ON functions(build,name,best_name);
          CREATE TABLE edges(build TEXT,caller INTEGER,target INTEGER,variant TEXT,line INTEGER,UNIQUE(build,caller,target,variant));
          CREATE INDEX targets ON edges(build,target);
          CREATE TABLE annotations(build TEXT,address INTEGER,data TEXT);
          CREATE VIRTUAL TABLE body_search USING fts5(text,content='');
        """)

        def track(path):
            path = Path(path).resolve()
            if str(path) not in tracked:
                tracked[str(path)] = [*stat_key(path), sha256_file(path)]
            return tracked[str(path)][2]

        def insert(record, text):
            cursor = c.execute("INSERT INTO functions(build,address,variant,name,best_name,availability,data) VALUES(?,?,?,?,?,?,?)",
                               (record["build"], int(record["address"], 16), record["variant"], record["name"], record["best_name"], record["availability"], json.dumps(record)))
            c.execute("INSERT INTO body_search(rowid,text) VALUES(?,?)", (cursor.lastrowid, text))
            masked = code_only(text)
            brace = masked.find("{")
            for match in CALL.finditer(masked):
                if brace < 0 or match.start() < brace:
                    continue
                c.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?,?,?)", (record["build"], int(record["address"], 16), int(match[1], 16), record["variant"], record["body_first_line"] + masked.count("\n", 0, match.start())))

        for folder in sorted(corpus_root.iterdir()):
            if not folder.is_dir() or not (folder / "functions.tsv").is_file():
                continue
            build = folder.name
            summary_path = folder / "summary.json"
            track(summary_path)
            summary = json.loads(summary_path.read_text())
            target = Path(summary.get("binary_path", summary.get("target", "")))
            candidates = [target] if target.is_absolute() else [workspace / target, folder / target.name]
            binary = next((p.resolve() for p in candidates if p.is_file()), None)
            if binary is None:
                raise ValueError(f"{build}: explicit staged binary identity unavailable")
            binary_hash = track(binary)
            manifest_path = folder / "functions.tsv"
            track(manifest_path)
            manifest = {}
            with manifest_path.open(newline="") as stream:
                reader = csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)
                if reader.fieldnames != COLUMNS:
                    raise ValueError(f"{build}: invalid manifest columns")
                for row in reader:
                    address = int(row["addr"], 16)
                    if address in manifest or not re.fullmatch(r"[0-9]{5}", row["chunk"]) or int(row["end"], 16) <= address or row["status"] not in STATUSES:
                        raise ValueError(f"{build}: invalid or duplicate manifest join")
                    manifest[address] = row
            names = {}
            if (folder / "names.tsv").exists():
                track(folder / "names.tsv")
                with (folder / "names.tsv").open(newline="") as stream:
                    names = {int(r["addr"], 16): r for r in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)}
            seen = set()
            for source_path in sorted((folder / "chunks").glob("*.c")):
                track(source_path)
                raw = source_path.read_bytes()
                lines = raw.splitlines(keepends=True)
                offsets = [0]
                for line in lines:
                    offsets.append(offsets[-1] + len(line))
                starts = [i for i, line in enumerate(lines) if line.startswith(b"// ==== addr=")]
                if any(line.strip() for line in lines[:starts[0] if starts else len(lines)]):
                    raise ValueError(f"{source_path}: unframed source join")
                for i, start in enumerate(starts):
                    stop = starts[i + 1] if i + 1 < len(starts) else len(lines)
                    match = HEADER.fullmatch(lines[start].decode().rstrip("\r\n"))
                    if not match:
                        raise ValueError(f"{source_path}:{start+1}: invalid header join")
                    address = int(match[1], 16)
                    row = manifest.get(address)
                    body_start = start + 1
                    demangled = ""
                    if body_start < stop and lines[body_start].startswith(b"// ==== demangled="):
                        demangled = lines[body_start].decode().rstrip("\r\n")[len("// ==== demangled="):]
                        body_start += 1
                    if row is None or address in seen or (int(match[2], 16), int(match[3]), match[4], match[5], source_path.stem, demangled) != (int(row["end"], 16), int(row["size"]), row["name"], row["status"], row["chunk"], row["demangled"]):
                        raise ValueError(f"{build}:{address:#x}: manifest/header join mismatch")
                    seen.add(address)
                    body = b"".join(lines[body_start:stop]).decode()
                    availability = classify(body, row["status"])
                    data = unqualified(build=build, address=f"0x{address:08x}", end=row["end"], size=int(row["size"]), variant="original", name=row["name"],
                        best_name=names.get(address, {}).get("best_name") or row["name"], identity_join=names.get(address), binary_path=str(binary), binary_sha256=binary_hash,
                        binary_stat=stat_key(binary), historical_export_hash_bound=summary.get("binary_sha256") == binary_hash,
                        manifest=str(manifest_path), manifest_sha256=tracked[str(manifest_path)][2], export_status=row["status"], availability=availability,
                        legacy_false_success=row["status"] == "ok" and availability != "available_unwarned_unqualified", source_kind="file", source_path=str(source_path.resolve()),
                        first_line=start + 1, last_line=stop, body_first_line=body_start + 1, byte_start=offsets[start], byte_length=offsets[stop] - offsets[start],
                        source_sha256=hashlib.sha256(raw[offsets[start]:offsets[stop]]).hexdigest(), address_basis="retained_function_header_and_manifest")
                    insert(data, body)
            if seen != set(manifest):
                raise ValueError(f"{build}: missing manifest/header joins")
            c.execute("INSERT INTO builds VALUES(?,?,?)", (build, binary_hash, len(manifest)))
            builds[build] = binary_hash

        def add_supplement(binding, path, pointer=None, text=None, proof=None):
            build = binding["build"]
            address = int(binding["address"], 16)
            row = c.execute("SELECT data FROM functions WHERE build=? AND address=? AND variant='original'", (build, address)).fetchone()
            binary_hash = binding.get("binarysha", binding.get("binary_sha256"))
            if row is None or builds.get(build) != binary_hash:
                raise ValueError("Supplement binary identity/owner does not match indexed build")
            data = json.loads(row[0])
            # Keep published variant links stable when an evidence directory moves behind a symlink.
            variant = "supplement-" + hashlib.sha256((str(path) + str(pointer)).encode()).hexdigest()[:12]
            path = Path(path).resolve()
            source_hash = track(path)
            expected = binding.get("recoveredsha")
            if expected and expected != source_hash:
                raise ValueError("Supplement source hash mismatch")
            text = path.read_bytes().decode("utf-8") if text is None else text
            data.update(variant=variant, source_kind="json_text" if pointer is not None else "file", source_path=str(path),
                        json_pointer=pointer, container_sha256=source_hash, first_line=1, last_line=len(text.splitlines()), body_first_line=1,
                        byte_start=0, byte_length=len(text.encode()), source_sha256=hashlib.sha256(text.encode()).hexdigest(), export_status="supplement",
                        availability=classify(text, "ok"), legacy_false_success=False, supplement_proof=proof,
                        address_basis="retained_manifest_and_explicit_supplement_binding_not_a_new_header_claim")
            insert(data, text)

        def find_recovered(value, address, pointer=()):
            found = []
            if isinstance(value, dict):
                target = value.get("target", value.get("address", value.get("addr")))
                try:
                    matches = isinstance(target, str) and int(target, 16) == address
                except ValueError:
                    matches = False
                analysis = value.get("analysis")
                if matches and isinstance(analysis, dict) and isinstance(analysis.get("decompile"), str):
                    found.append((pointer + ("analysis", "decompile"), analysis["decompile"]))
                if matches and isinstance(value.get("decompile"), str):
                    found.append((pointer + ("decompile",), value["decompile"]))
                for key, child in value.items():
                    found.extend(find_recovered(child, address, pointer + (key,)))
            elif isinstance(value, list):
                for index, child in enumerate(value):
                    found.extend(find_recovered(child, address, pointer + (index,)))
            return found

        if args.ledger:
            ledger_path = Path(args.ledger).resolve()
            track(ledger_path)
            ledger = json.loads(ledger_path.read_text())
            evidence_cache = {}
            for item in ledger["rows"]:
                c.execute("INSERT INTO annotations VALUES(?,?,?)", (item["build"], int(item["address"], 16), json.dumps(item)))
                observation = item["observation"]
                if not observation.get("body_available") or not observation.get("source_hash_verified"):
                    continue
                evidence_name = observation["evidence"].get("path", observation["evidence"].get("evidence_file"))
                if not evidence_name:
                    raise ValueError("Recovered supplement lacks an explicit evidence source")
                candidate = Path(evidence_name)
                paths = [candidate] if candidate.is_absolute() else [workspace / candidate, ledger_path.parent.parent / candidate]
                evidence_path = next((p.resolve() for p in paths if p.is_file()), None)
                if evidence_path is None:
                    raise ValueError(f"Supplement evidence not found: {evidence_name}")
                if evidence_path not in evidence_cache:
                    track(evidence_path)
                    evidence_cache[evidence_path] = json.loads(evidence_path.read_text())
                found = find_recovered(evidence_cache[evidence_path], int(item["address"], 16))
                if len({text for _, text in found}) != 1:
                    raise ValueError(f"Supplement text missing/ambiguous: {item['build']}:{item['address']}")
                pointer, text = found[0]
                add_supplement(item, evidence_path, pointer, text, str(ledger_path))
        for name in args.supplement:
            path = Path(name).resolve()
            track(path)
            recovered = json.loads(path.read_text())["recovered"]
            for binding in recovered if isinstance(recovered, list) else [recovered]:
                source = Path(binding["recoveredfile"])
                add_supplement(binding, source if source.is_absolute() else workspace / source, proof=str(path))
        if not builds:
            raise ValueError("No corpus manifests found")
        track(Path(__file__))
        track(Path(__file__).with_name("decompile_audit.py"))
        c.executemany("INSERT INTO inputs VALUES(?,?,?,?)", [(path, *values) for path, values in tracked.items()])
        c.executemany("INSERT INTO metadata VALUES(?,?)", [("schema", str(SCHEMA)), ("options", json.dumps(options)), ("corpus_root", str(corpus_root))])
        c.commit()
        c.close()
        os.replace(temporary, db)
        with connect(db) as final:
            return {**stats(final), "cached": False}
    except BaseException:
        c.close()
        Path(temporary).unlink(missing_ok=True)
        raise


def source_record(connection, build, address, variant="original"):
    rows = connection.execute("SELECT data FROM functions WHERE build=? AND address=? ORDER BY variant", (build, int(address, 16))).fetchall()
    records = [json.loads(r[0]) for r in rows]
    if variant == "effective":
        records.sort(key=lambda r: (r["availability"] != "available_unwarned_unqualified", r["variant"] != "original", r["variant"]))
        record = records[0] if records else None
    else:
        record = next((r for r in records if r["variant"] == variant), None)
    if record is None:
        raise ValueError("No indexed build/address/variant owner")
    return record


def source_text(record):
    binary = Path(record["binary_path"])
    if stat_key(binary) != record["binary_stat"]:
        raise ValueError("Binary input changed; rebuild reference index")
    source = Path(record["source_path"])
    if record["variant"] != "original" and sha256_file(source) != record["container_sha256"]:
        raise ValueError("Supplement container changed; rebuild reference index")
    if record["source_kind"] == "json_text":
        value = json.loads(source.read_text())
        for part in record["json_pointer"]:
            value = value[part]
        text = value
    else:
        with source.open("rb") as stream:
            stream.seek(record["byte_start"])
            text = stream.read(record["byte_length"]).decode()
    if hashlib.sha256(text.encode()).hexdigest() != record["source_sha256"]:
        raise ValueError("Source quote changed; rebuild reference index")
    return text


def show(connection, args):
    record = source_record(connection, args.build, args.address, args.variant)
    text = source_text(record)
    lines = text.splitlines()
    begin, end = record["first_line"], record["last_line"]
    if args.lines:
        start, finish = map(int, args.lines.split("-"))
        if start < begin or finish > end or finish < start:
            raise ValueError("Requested source lines escape the indexed owner")
    else:
        start, finish = begin, end if args.full else min(end, begin + 119)
    output = {**record, "source": [{"line": n, "text": lines[n - begin]} for n in range(start, finish + 1)],
              "truncated": finish < end, "remaining_lines": end - finish,
              "line_kind": "decoded_json_text_line" if record["source_kind"] == "json_text" else "original_file_line",
              "variants": [dict(r) for r in connection.execute("SELECT variant,availability FROM functions WHERE build=? AND address=?", (args.build, int(args.address, 16)))],
              "annotations": [json.loads(r[0]) for r in connection.execute("SELECT data FROM annotations WHERE build=? AND address=?", (args.build, int(args.address, 16)))]}
    return output


def make_views(connection, out):
    out = Path(out).resolve()
    corpus = Path(dict(connection.execute("SELECT key,value FROM metadata"))["corpus_root"])
    if out.is_relative_to(corpus) or out.exists():
        raise ValueError("View destination must be new and outside the immutable corpus")
    out.mkdir(parents=True)
    mapping = []
    for build, in connection.execute("SELECT build FROM builds ORDER BY build"):
        folder = out / build
        folder.mkdir()
        part, size, line, stream = 0, 0, 1, None
        try:
            for row in connection.execute("SELECT data FROM functions WHERE build=? AND availability!='unavailable' ORDER BY address,variant", (build,)):
                record = json.loads(row[0])
                text = source_text(record)
                if record["variant"] != "original":
                    text = f"// Workflow navigation view: {build} {record['address']} {record['variant']}; canonical source is in the reference index.\n" + text
                text = text.rstrip("\n") + "\n\n"
                encoded_size = len(text.encode())
                if stream is None or size + encoded_size > 750000:
                    if stream is not None:
                        stream.close()
                    part += 1
                    stream = (folder / f"part-{part:05d}.c").open("w")
                    size, line = 0, 1
                stream.write(text)
                count = text.count("\n")
                mapping.append({"build": build, "address": record["address"], "variant": record["variant"], "name": record["name"], "view": f"{build}/part-{part:05d}.c", "first_line": line, "last_line": line + count - 1,
                                "canonical_source": record["source_path"], "canonical_first_line": record["first_line"], "source_sha256": record["source_sha256"], "availability": record["availability"]})
                size += encoded_size
                line += count
        finally:
            if stream is not None:
                stream.close()
    result = unqualified(functions=mapping, generated_source_only=True, no_original_mutation=True)
    (out / "source-map.json").write_text(json.dumps(result, indent=2) + "\n")
    return unqualified(functions=len(mapping), source_map=str(out / "source-map.json"))


def coverage(views, graphs):
    mapping = json.loads((Path(views) / "source-map.json").read_text())["functions"]
    by_build = {}
    for item in mapping:
        by_build.setdefault(item["build"], []).append(item)
    reports = []
    for build, records in sorted(by_build.items()):
        graph_path = Path(graphs) / build / ".graph/wiring.json"
        covered = set()
        if graph_path.exists():
            graph = json.loads(graph_path.read_text())
            files = {}
            for item in records:
                files.setdefault(Path(item["view"]).name, []).append(item)
            for node in graph["nodes"]:
                if node["kind"] not in ("function", "method"):
                    continue
                match = re.fullmatch(r"L(\d+)-L(\d+)", node.get("span", ""))
                if not match:
                    continue
                for item in files.get(Path(node["path"]).name, []):
                    if item["first_line"] <= int(match[1]) <= int(match[2]) <= item["last_line"] and node.get("name") == item["name"]:
                        covered.add((item["address"], item["variant"]))
        missing = [r for r in records if (r["address"], r["variant"]) not in covered]
        reports.append({"build": build, "view_functions": len(records), "covered_functions": len(covered), "uncovered_functions": len(missing), "graph_present": graph_path.exists(),
                        "uncovered_sample": [{"address": r["address"], "variant": r["variant"]} for r in missing[:30]],
                        "uncovered_sample_truncated": max(0, len(missing) - 30)})
    return unqualified(builds=reports, graph_edges="parser/name-resolved navigation, not native CFG or semantic proof")


def resolve_view(connection, args):
    root = Path(args.views).resolve()
    mapping = json.loads((root / "source-map.json").read_text())["functions"]
    matches = [r for r in mapping if r["build"] == args.build and Path(r["view"]).name == Path(args.view).name and r["first_line"] <= args.line <= r["last_line"]]
    if len(matches) != 1:
        raise ValueError("View hit does not identify exactly one canonical owner")
    item = matches[0]
    record = source_record(connection, item["build"], item["address"], item["variant"])
    text = source_text(record)
    extra = 0 if record["variant"] == "original" else 1
    prefix = "" if not extra else f"// Workflow navigation view: {record['build']} {record['address']} {record['variant']}; canonical source is in the reference index.\n"
    expected = (prefix + text).rstrip("\n") + "\n\n"
    view_lines = (root / item["view"]).read_bytes().decode("utf-8").splitlines(keepends=True)
    if "".join(view_lines[item["first_line"]-1:item["last_line"]]) != expected:
        raise ValueError("Generated view changed; regenerate before resolving source")
    offset = args.line - item["first_line"] - extra
    if offset < 0:
        return {**record, "generated_navigation_header": True, "source": []}
    line = record["first_line"] + offset
    query = argparse.Namespace(build=args.build, address=item["address"], variant=item["variant"], lines=f"{line}-{line}", full=False)
    return show(connection, query)


def build_graphs(views, graphs, db):
    views, graphs = Path(views).resolve(), Path(graphs).resolve()
    with connect(db) as connection:
        corpus = Path(dict(connection.execute("SELECT key,value FROM metadata"))["corpus_root"])
    if graphs.is_relative_to(corpus) or views.is_relative_to(corpus):
        raise ValueError("Graph inputs/outputs must not mutate the immutable corpus")
    mapping = json.loads((views / "source-map.json").read_text())
    if not mapping.get("generated_source_only"):
        raise ValueError("Graft input must be an explicitly generated navigation view")
    graphs.mkdir(parents=True, exist_ok=True)
    for build in sorted({row["build"] for row in mapping["functions"]}):
        command = ["graft", "--dir", str(graphs / build), "build", str(views / build), "--no-gitignore", "--no-ignore"]
        with (graphs / f"{build}.log").open("w") as log:
            result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=300)
        if result.returncode:
            raise ValueError(f"Graft build failed for {build}; inspect {graphs / (build + '.log')}")
    result = coverage(views, graphs)
    (graphs / "coverage.json").write_text(json.dumps(result, indent=2) + "\n")
    return {**result, "coverage_file": str(graphs / "coverage.json")}


def _both_edges(c, build, address, limit):
    """Incoming and outgoing textual references for one address.

    edge_kind is the same label the single-direction commands print; these are
    textual references, not native CFG proof.
    """
    cap = max(1, min(int(limit), 100))
    out = {}
    for name, column in (("callers", "target"), ("callees", "caller")):
        rows = [dict(r) for r in c.execute(
            f"SELECT caller,target,variant,line FROM edges WHERE build=? AND {column}=?"
            f" ORDER BY caller,target LIMIT ?", (build, address, cap + 1))]
        for row in rows:
            row["caller"] = f"0x{row['caller']:08x}"
            row["target"] = f"0x{row['target']:08x}"
        out[name] = unqualified(edge_kind=EDGE_KIND, edges=rows[:cap], more=len(rows) > cap)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="evidence/workflow-reference-20261016/native.sqlite")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--corpus-root", required=True)
    build.add_argument("--workspace", default=".")
    build.add_argument("--ledger")
    build.add_argument("--supplement", action="append", default=[])
    commands.add_parser("stats")
    view = commands.add_parser("show")
    view.add_argument("build")
    view.add_argument("address")
    view.add_argument("--variant", default="original")
    view.add_argument("--lines")
    view.add_argument("--full", action="store_true")
    ## One call instead of three: callers and callees are the next thing a sweep
    ## asks for, and each is a separate process today.
    view.add_argument("--links", action="store_true")
    view.add_argument("--limit", type=int, default=20)
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--build")
    search.add_argument("--text", action="store_true")
    search.add_argument("--limit", type=int, default=20)
    for name in ("callers", "callees"):
        p = commands.add_parser(name)
        p.add_argument("build")
        p.add_argument("address")
        p.add_argument("--limit", type=int, default=30)
    views = commands.add_parser("views")
    views.add_argument("--out", required=True)
    cov = commands.add_parser("coverage")
    cov.add_argument("--views", required=True)
    cov.add_argument("--graphs", required=True)
    graphs = commands.add_parser("graphs")
    graphs.add_argument("--views", required=True)
    graphs.add_argument("--graphs", required=True)
    resolve = commands.add_parser("resolve-view")
    resolve.add_argument("build")
    resolve.add_argument("view")
    resolve.add_argument("line", type=int)
    resolve.add_argument("--views", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            result = build_index(args)
        elif args.command == "coverage":
            result = coverage(args.views, args.graphs)
        elif args.command == "graphs":
            result = build_graphs(args.views, args.graphs, args.db)
        else:
            with connect(args.db) as c:
                if args.command == "stats":
                    result = stats(c)
                elif args.command == "show":
                    result = show(c, args)
                    if args.links:
                        result["links"] = _both_edges(c, args.build,
                                                      int(args.address, 16), args.limit)
                elif args.command == "views":
                    result = make_views(c, args.out)
                elif args.command == "resolve-view":
                    result = resolve_view(c, args)
                elif args.command == "search":
                    limit = max(1, min(args.limit, 100))
                    if args.text:
                        query = '"' + args.query.replace('"', '""') + '"'
                        sql = "SELECT f.build,f.address,f.variant,f.name,f.best_name,f.availability FROM body_search JOIN functions f ON f.id=body_search.rowid WHERE body_search MATCH ?"
                        values = [query]
                    else:
                        sql = "SELECT build,address,variant,name,best_name,availability FROM functions WHERE (name LIKE ? OR best_name LIKE ?)"
                        values = ["%" + args.query + "%"] * 2
                    if args.build:
                        sql += " AND " + ("f.build" if args.text else "build") + "=?"
                        values.append(args.build)
                    rows = [dict(r) for r in c.execute(sql + " LIMIT ?", [*values, limit + 1])]
                    for row in rows:
                        row["address"] = f"0x{row['address']:08x}"
                    result = unqualified(matches=rows[:limit], more=len(rows) > limit)
                else:
                    column = "target" if args.command == "callers" else "caller"
                    rows = [dict(r) for r in c.execute(f"SELECT caller,target,variant,line FROM edges WHERE build=? AND {column}=? ORDER BY caller,target LIMIT ?", (args.build, int(args.address, 16), max(1, min(args.limit, 100)) + 1))]
                    for row in rows:
                        row["caller"], row["target"] = f"0x{row['caller']:08x}", f"0x{row['target']:08x}"
                    result = unqualified(edge_kind=EDGE_KIND, edges=rows[:args.limit], more=len(rows) > args.limit)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, sqlite3.Error, UnicodeError) as error:
        print(f"reference-source: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
