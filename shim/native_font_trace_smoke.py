#!/usr/bin/env python3
"""Private, offline original-font observation consumer; never launches native code.

Parent supplies frozen selected presented frames and required UI source kinds.
Raw strings/raster remain in the private input JSONL; summaries retain digests,
source PCs, exact missing joins and fields, not decoded retail text/media.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import struct
from typing import Iterable

UI_KINDS = frozenset({"textlines", "static_text", "static_text_fx", "tooltip_draw", "book_body", "book_page", "statistics_char", "inventory_draw", "headline", "floating"})
FORWARD_KINDS = frozenset({"forward_raw", "forward_percent07", "forward_percent08", "forward_wstring"})
OUTPUT_KINDS = frozenset({"metrics", "kerning", "raster", "cache", "glyph_record", "raster_upload"})


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _pieces(record: dict) -> dict[str, list[tuple[int, bytes]]]:
    result: dict[str, list[tuple[int, bytes]]] = defaultdict(list)
    total = 0
    for piece in record["pieces"]:
        raw = bytes.fromhex(piece["hex"])
        _require(len(raw) == piece["length"], f"piece length mismatch at serial {record['serial']}")
        _require(0 <= piece["address"] <= 0xFFFFFFFF and len(raw) <= 0xFFFFFFFF - piece["address"], "piece pointer span wraps")
        total += len(raw)
        result[piece["name"]].append((piece["address"], raw))
    _require(len(record["pieces"]) <= 40 and total <= 270336, "record exceeds declared observer capacity")
    _require(len(bytes.fromhex(record["return_st0_80_hex"])) == 10, "invalid raw preserved ST0 witness")
    return result


def _first(pieces: dict, name: str) -> bytes | None:
    rows = pieces.get(name)
    return rows[0][1] if rows else None


def _digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()

def _timestamp_only_reserved(row: dict, raw: bytes, constructors: dict) -> bool:
    # Original 83BD4AC uses only record+28 for 83AFC74's timestamp touch.
    # Constructor 83BBDAC appends slot zero without texture/size/UV/scalar.
    # Bytes4..7 are retained but are not consumed by this endpoint.
    constructor = constructors.get(row["construct_call_id"])
    return (len(raw) == 40 and row["caller_pc"] == 0x083BD4AC
            and row["args_u32"] == [row["font_address"] + 168, 0]
            and constructor is not None
            and constructor["font_address"] == row["font_address"]
            and not any(raw[:4] + raw[8:28] + raw[36:40]))



def _floating_membership(row: dict, pieces: dict, ui: dict | None) -> bool:
    if not ui or ui["kind"] != "floating" or ui["frame"] != row["frame"]:
        return False
    owner = ui["row"]
    args = owner.get("args_u32", [])
    engine = row.get("floating_engine_address", 0)
    ebp = row.get("floating_engine_ebp", 0)
    slot = row.get("floating_slot", 32)
    render = row.get("floating_render_ebp", 0)
    record_address = row["ui_owner_address"]
    record = _first(pieces, "floating_record")
    engine_frame = _first(pieces, "floating_engine_frame")
    return bool(
        len(args) == 7 and 0 < engine <= 0xFFFFFFFF - 316 and 0 <= slot < 32
        and 0xB0 <= ebp <= 0xFFFFFFFF - 16 and render >= 0x64
        and owner.get("entry_esp") == render and owner["caller_ebp"] == ebp
        and owner["caller_pc"] == 0x080B8644 and owner["ebp"] == ebp
        and args[0] == ui["owner"] == record_address
        and all(row.get(key) == owner.get(key) for key in (
            "floating_engine_address", "floating_engine_ebp", "floating_slot", "floating_render_ebp"))
        and engine_frame is not None and len(engine_frame) == 16
        and struct.unpack_from("<I", engine_frame, 8)[0] == engine
        and pieces.get("floating_engine_frame") == [(ebp, engine_frame)]
        and pieces.get("floating_engine_draw") == [(ebp - 0xB0, struct.pack("<I", args[1]))]
        and pieces.get("floating_font_api") == [(0x08906CF0, struct.pack("<I", args[2]))]
        and pieces.get("floating_engine_slot") == [(engine + 188 + slot * 4, struct.pack("<I", record_address))]
        and args[6] == ebp - 0x48 and record is not None and len(record) == 48
        and pieces.get("floating_record") == [(record_address, record)]
        and record == _first(ui["pieces"], "floating_record")
        and engine_frame == _first(ui["pieces"], "floating_engine_frame")
        and not pieces.get("ui_owner") and not pieces.get("ui_parent_header")
        and not row.get("selected_creature_address") and not row.get("selected_creature_serial")
        and (row["kind"] != "floating" or (
            row["args_u32"] == args and row["caller_pc"] == 0x080B8644 and row["caller_ebp"] == ebp
            and row["source_pc"] == (0x080F62C8 if row["phase"] == 0 else 0x080F6712)
            and (row["phase"] == 0 or row["ebp"] == render))))


def summarize_font_trace(
    trace_dir: str | Path,
    selected_frames: Iterable[int] = (),
    install_root: str | Path | None = None,
    required_ui_kinds: Iterable[str] = (),
) -> dict:
    directory = Path(trace_dir)
    selected = frozenset(int(frame) for frame in selected_frames)
    required_ui = frozenset(required_ui_kinds)
    _require(required_ui <= UI_KINDS, "unknown required typed UI kind")
    _require(all(frame > 0 for frame in selected), "selected presented frames must be positive")
    trace_path = directory / "font-trace.jsonl"
    serial = 0
    presented = 0
    previous_boundary = 0
    pending: list[dict] = []
    counts: Counter[tuple[str, int]] = Counter()
    missing: dict[tuple, dict] = {}
    boundaries: dict[int, tuple[int, int]] = {}
    requested: dict[int, bool] = {}
    fulfilled_boundaries: set[int] = set()
    coverage: Counter[str] = Counter()
    ui_coverage: Counter[str] = Counter()
    selected_draws = 0
    selected_returns = 0
    selected_wrap_outputs = 0
    selected_metrics = 0
    selected_kerning = 0
    selected_raster = 0
    reserved_timestamp_records = []
    bitmap_digests: Counter[str] = Counter()
    text_digests: Counter[str] = Counter()
    face_records: dict[bytes, dict] = {}
    constructors: dict[int, dict] = {}
    resolved: dict[int, dict] = {}
    registered: dict[int, dict] = {}
    creatures: dict[int, dict] = {}
    retained_ui: dict[int, dict] = {}
    metrics_by_scalar: dict[tuple[int, int, int], int] = {}
    raster_pending: dict[int, dict] = {}
    raster_by_scalar: dict[tuple[int, int, int], dict] = {}
    cache_lineage: dict[tuple[int, int, int], dict] = {}
    selected_cache_lineage: dict[tuple[int, int, int], dict] = {}
    manager_instances: dict[int, dict] = {}
    headline_preparations: dict[int, dict] = {}
    headline_commits: dict[int, dict] = {}
    current_manager: int | None = None
    latest_headline_commit: int | None = None
    pending_headline_copy: int | None = None
    selected_headline_outputs: list[dict] = []
    selected_floating_outputs: list[dict] = []
    library_path: bytes = b""
    library_identity = False
    install_seen = False
    final = None

    def absent(source: str, caller: int | None, reason: str, **details) -> None:
        key = (source, caller, reason, details.get("frame"), details.get("ui_source_kind"), details.get("scalar"))
        if key not in missing:
            missing[key] = {"source": source, "callsite_return_pc": caller, "reason": reason, **details, "occurrences": 0}
        missing[key]["occurrences"] += 1

    with trace_path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            _require(bool(line.strip()), f"empty JSONL record at line {line_number}")
            row = json.loads(line)
            event = row.get("event")
            if event == "trace_installed":
                _require(not install_seen and serial == 0 and final is None, "duplicate/misordered trace installation")
                scope = row["scope"]
                _require(scope["requested"] and scope["installed"], "trace installation not requested/installed")
                _require(not scope["source_gate_qualified"] and not scope["native_route_qualified"], "observer illegally promotes admission")
                _require(scope.get("observation_mode") == "declared_frames_with_construction_provenance",
                         "font trace does not declare bounded observation windows")
                for request in scope["observation_requests"]:
                    frame = request["frame"]
                    _require(frame > 0 and frame not in requested and not request["fulfilled"], "invalid initial observation request")
                    requested[frame] = False
                _require(len(requested) <= 32, "initial request capacity exceeded")
                library_path = bytes.fromhex(scope["freetype_loaded_module_path_hex"])
                library_identity = scope["library_identity_available"] and bool(library_path)
                install_seen = True
                continue
            if event == "observation_request":
                _require(install_seen and final is None and row["accepted"], "request outside installed observer lifecycle")
                frame = row["frame"]
                _require(frame > row["declared_after_frame"] == presented and frame not in requested, "late/duplicate observation declaration")
                _require(len(requested) < 32, "observation request capacity exceeded")
                requested[frame] = False
                continue
            if event == "presented_frame":
                _require(install_seen and final is None, "frame boundary outside installed trace lifecycle")
                _require(row["frame"] == presented + 1, "presented-frame discontinuity")
                _require(row["first_serial"] == previous_boundary + 1 and row["last_serial"] == serial, "presented-frame serial range disagreement")
                _require(row["unfinished_calls"] == 0 and not pending, "presented frame cuts an unfinished selected original call")
                _require(pending_headline_copy is None, "presented frame cuts an unconsumed headline setter-copy witness")
                presented = row["frame"]
                previous_boundary = serial
                boundaries[presented] = (row["first_serial"], row["last_serial"])
                _require(row["capture_requested"] == (presented in requested), "frame/request identity mismatch")
                if row["capture_fulfilled"]:
                    _require(row["capture_requested"], "unrequested frame falsely fulfilled")
                    fulfilled_boundaries.add(presented)
                    requested[presented] = True
                continue
            if event == "trace_end":
                _require(final is None, "duplicate final ledger")
                final = row
                continue
            if event == "installation_refused":
                raise ValueError(f"native font installation refused: {row.get('reason')}")
            _require(event == "font_observation" and install_seen and final is None, f"unknown/misordered event {event!r}")
            serial += 1
            _require(row["serial"] == serial, "observation serial is not contiguous")
            _require(row["frame"] == presented + 1, "event does not use upcoming presented-frame authority")
            _require(row["frame_authority"] == (presented != 0), "event frame-authority flag contradicts boundary")
            _require(not row["source_gate_qualified"] and not row["native_route_qualified"], "observation illegally promotes admission")
            kind, phase = row["kind"], row["phase"]
            _require(phase in (0, 1, 2), "unknown original-call phase")
            pieces = _pieces(row)
            counts[kind, phase] += 1
            coverage[kind] += 1
            if phase == 0:
                _require(row["call_id"] == serial, "entry call ID not its actual entry serial")
                _require(len(pending) < 64, "observed selected nesting overflow")
                _require(row["parent_call_id"] == (pending[-1]["call_id"] if pending else 0), "entry parent-call join mismatch")
                pending.append(row)
            elif phase == 1:
                _require(bool(pending), "return without original entry")
                entry = pending.pop()
                _require(entry["kind"] == kind and entry["call_id"] == row["call_id"], "original return kind/call mismatch")
                _require(entry["caller_pc"] == row["caller_pc"] and entry["args_u32"] == row["args_u32"], "original argument/caller join changed")
                if "entry_esp" in row or "entry_esp" in entry:
                    _require(row.get("entry_esp") == entry.get("entry_esp") == row["ebp"],
                             "original entry-ESP/return-EBP lifetime mismatch")
            else:
                _require(kind in {"raster_upload", "forward_raw", "statistics_creature", "headline_prepare",
                                 "headline_commit", "manager_new", "manager_end_base", "manager_end", "manager_delete"},
                         "unknown point observation")
                _require(row["parent_call_id"] == (pending[-1]["call_id"] if pending else 0), "point observation missing original parent invocation")
            if kind == "manager_new":
                _require(phase == 2 and row["source_pc"] == 0x084F4DB4 and len(row["args_u32"]) == 1,
                         "headline manager constructor source mismatch")
                current_manager = serial
                latest_headline_commit = None
                pending_headline_copy = None
                manager_instances[serial] = {"address": row["args_u32"][0], "alive": True, "serial": serial}
                _require(row["manager_instance_id"] == serial, "headline manager generation mismatch")
            elif kind in {"manager_end_base", "manager_end", "manager_delete"}:
                source = {"manager_end_base": 0x084F51A8, "manager_end": 0x084F5512, "manager_delete": 0x084F587C}[kind]
                _require(phase == 2 and row["source_pc"] == source, "headline manager destructor source mismatch")
                instance = manager_instances.get(row.get("manager_instance_id"))
                if instance and instance["address"] == row["args_u32"][0]:
                    instance["alive"] = False
                    if current_manager == instance["serial"]:
                        latest_headline_commit = None
            elif kind == "headline_prepare":
                latest_headline_commit = None
                instance = manager_instances.get(row.get("manager_instance_id"))
                descriptor = _first(pieces, "headline_prepared_descriptor")
                creature = _first(pieces, "headline_final_creature")
                singleton = pieces.get("manager_singleton", [])
                vtable = pieces.get("manager_vtable", [])
                unmapped = pieces.get("headline_unmapped_creature", [])
                valid = bool(
                    phase == 2 and row["source_pc"] == 0x084FD718 and row["caller_pc"] == 0x080BE180
                    and instance and instance["alive"] and current_manager == instance["serial"]
                    and len(row["args_u32"]) == 2 and row["args_u32"][0] == instance["address"]
                    and row["headline_prepare_serial"] == serial and not row["headline_commit_serial"]
                    and row["selected_creature_serial"] == serial and row["selected_creature_address"]
                    and row["headline_producer_ebp"] == row["ebp"] == row["caller_ebp"]
                    and row["args_u32"][1] == row["headline_producer_ebp"] - 0xA8
                    and descriptor is not None and len(descriptor) == 52
                    and pieces["headline_prepared_descriptor"] == [(row["args_u32"][1], descriptor)]
                    and creature is not None and len(creature) == 24
                    and pieces["headline_final_creature"] == [(row["selected_creature_address"], creature)]
                    and singleton == [(0x09500EA4, struct.pack("<I", instance["address"]))]
                    and vtable == [(instance["address"], struct.pack("<I", 0x0872DBF0))]
                    and len(unmapped) == 1 and unmapped[0][0] == row["headline_producer_ebp"] - 0xD4
                    and len(unmapped[0][1]) == 4 and not row["issues"])
                headline_preparations[serial] = {"row": row, "descriptor": descriptor, "valid": valid}
                pending_headline_copy = serial if valid else None
            elif kind == "headline_commit":
                preparation = headline_preparations.get(row.get("headline_prepare_serial"))
                instance = manager_instances.get(row.get("manager_instance_id"))
                prepared = preparation["row"] if preparation else {}
                descriptor = _first(pieces, "headline_descriptor")
                valid = bool(
                    phase == 2 and row["source_pc"] == 0x080BE183 and row["caller_pc"] == 0x080BE180
                    and row.get("headline_commit_operands_from_preparation") is True
                    and pending_headline_copy == prepared.get("serial")
                    and preparation and preparation["valid"] and instance and instance["alive"]
                    and current_manager == instance["serial"] and row["headline_commit_serial"] == serial
                    and row["args_u32"] == prepared["args_u32"]
                    and row["manager_instance_id"] == prepared.get("manager_instance_id")
                    and row["headline_producer_ebp"] == row["ebp"] == prepared["headline_producer_ebp"]
                    and row["selected_creature_address"] == prepared["selected_creature_address"]
                    and row["selected_creature_serial"] == prepared["serial"]
                    and row["frame"] == prepared["frame"] and serial > prepared["serial"]
                    and descriptor == preparation["descriptor"]
                    and pieces.get("headline_descriptor") == [(instance["address"] + 220, descriptor)]
                    and not row["issues"])
                _require(valid,
                         "headline commit at0x080be183 lacks fresh same-frame manager/final-creature/descriptor setter-copy provenance")
                headline_commits[serial] = {"row": row, "preparation": preparation, "valid": valid}
                latest_headline_commit = serial if valid else None
                pending_headline_copy = None
            if kind == "register" and phase == 1:
                registered[serial] = {"address": row["args_u32"][2], "font_id": row["font_id"],
                    "construct_call_id": row["construct_call_id"]}
            if kind == "statistics_creature":
                _require(row["source_pc"] == 0x0854B010 and phase == 2 and row["selected_creature_serial"] == serial,
                         "StatisticsChar consumed creature point mismatch")
                creatures[serial] = {"address": row["selected_creature_address"], "ui_call_id": row["ui_call_id"]}

            if kind in UI_KINDS and phase == 0:
                _require(row["ui_call_id"] == row["call_id"] and row["ui_owner_address"] == row["args_u32"][0], "typed UI entry owner join mismatch")
                retained_ui[row["call_id"]] = {"kind": kind, "owner": row["ui_owner_address"], "source": row["source_pc"],
                                             "frame": row["frame"], "row": row, "pieces": pieces}
                if kind == "floating":
                    _require(len(row["args_u32"]) == 7 and row["source_pc"] == 0x080F62C8,
                             "floating renderer seven-word original ABI/source mismatch")
            if kind == "construct" and phase == 1:
                constructors[row["call_id"]] = {"font_address": row["args_u32"][0], "size": row["args_u32"][2] & 0xFFFF,
                    "AA": row["args_u32"][3] & 255, "filter": row["args_u32"][4] & 255, "serial": serial}
            if kind == "resolve" and phase == 1 and row["result_eax_u32"]:
                resolved[serial] = {"address": row["result_eax_u32"], "font_id": row["font_id"], "ui_call_id": row["ui_call_id"], "frame": row["frame"],
                                    "caller_pc": row["caller_pc"], "caller_ebp": row["caller_ebp"]}
            if kind == "statistics_helper" and row["frame"] in selected and row["frame_authority"]:
                creature = creatures.get(row["selected_creature_serial"])
                if not creature or creature["ui_call_id"] != row["ui_call_id"] or creature["address"] != row["args_u32"][7]:
                    absent("0x0854b010 -> 0x0854a62a", row["caller_pc"], "actual_StatisticsChar_consumed_creature_missing", frame=row["frame"])
                if row["ui_source_kind"] != "statistics_char" or row["ui_owner_address"] != row["args_u32"][0]:
                    absent("0x0854af5e -> 0x0854a62a", row["caller_pc"], "actual_StatisticsChar_helper_owner_missing", frame=row["frame"])
            face = _first(pieces, "face_path")
            if face:
                _require(face[-1] == 0, "unterminated native face path")
                path_bytes = face[:-1]
                if path_bytes not in face_records:
                    face_records[path_bytes] = {"native_path_sha256": hashlib.sha256(path_bytes).hexdigest(), "content_sha256": None,
                        "source": "0x08054362 -> 0x083bbdac wrapper+4", "constructor_or_observation_serial": serial}
            # Preserve original cache-generation ancestry across startup/cold
            # raster calls and later warm selected-frame consumption. Merely
            # finding the same scalar in another font/run is never sufficient.
            if kind == "metrics" and phase == 1 and row["result_eax_u32"]:
                metric = _first(pieces, "metrics_out")
                if metric is not None and len(metric) == 16:
                    metrics_by_scalar[(*row["args_u32"][:2], row["construct_call_id"])] = serial
            if kind == "raster_upload":
                rgba = _first(pieces, "raster_rgba")
                raster_call = next((call for call in reversed(pending) if call["kind"] == "raster"), None)
                cache_call = next((call for call in reversed(pending) if call["kind"] in {"cache", "replace", "glyph_new"}), None)
                if rgba is not None and raster_call and cache_call:
                    wrapper, _, _, scalar = raster_call["args_u32"]
                    raster_pending[raster_call["call_id"]] = {
                        "font_address": cache_call["args_u32"][0],
                        "construct_call_id": row["construct_call_id"], "scalar": scalar,
                        "RGBA_serial": serial, "RGBA_sha256": hashlib.sha256(rgba).hexdigest(),
                        "metric_serial": metrics_by_scalar.get((wrapper, scalar, row["construct_call_id"])),
                        "atlas_xy": row["args_u32"][2:4],
                        "upload_wh": row["args_u32"][4:6],
                    }
            if kind == "raster" and phase == 1:
                original_upload = raster_pending.pop(row["call_id"], None)
                if original_upload and row["result_eax_u32"]:
                    key = (original_upload["font_address"], original_upload["construct_call_id"], original_upload["scalar"])
                    original_upload["raster_return_serial"] = serial
                    raster_by_scalar[key] = original_upload
            if kind in {"cache", "replace", "glyph_new"} and phase == 1:
                scalar_bytes = _first(pieces, "scalar")
                cache_bytes = _first(pieces, "glyph_record")
                if scalar_bytes is not None and cache_bytes is not None and len(cache_bytes) == 40:
                    scalar = struct.unpack("<I", scalar_bytes)[0]
                    key = (row["args_u32"][0], row["construct_call_id"], scalar)
                    if struct.unpack_from("<I", cache_bytes, 36)[0] == scalar:
                        # Source cache timestamps28..35 change on consumption;
                        # page/atlas/size/UV/scalar bytes must still match.
                        cache_lineage[key] = {
                            "cache_commit_serial": serial,
                            "record_structural_sha256": hashlib.sha256(cache_bytes[:28] + cache_bytes[36:40]).hexdigest(),
                            "page_handle": struct.unpack_from("<I", cache_bytes)[0],
                            "original_raster": raster_by_scalar.get(key),
                        }
            in_scope = row["frame"] in selected and row["frame_authority"]
            if not in_scope:
                continue
            if row["issues"]:
                absent(hex(row["source_pc"]), row["caller_pc"], "observer_source_refusal", frame=row["frame"],
                    issues=row["issues"], ui_source_kind=row["ui_source_kind"], original_missing_join=row["missing_join_source"])
            if kind in UI_KINDS:
                if kind == "headline":
                    commit = headline_commits.get(row.get("headline_commit_serial"))
                    instance = manager_instances.get(row.get("manager_instance_id"))
                    descriptor = _first(pieces, "headline_descriptor")
                    parent = pieces.get("headline_render_parent", [])
                    if (not instance or not instance["alive"] or current_manager != instance["serial"]
                            or (phase == 1 and row["headline_draw_ebp"] != row["ebp"])
                            or row["args_u32"][0] != instance["address"] or row["caller_pc"] != 0x084F9D5A
                            or row["source_pc"] != (0x084FD040 if phase == 0 else 0x084FD70F)
                            or len(parent) != 1 or parent[0][0] != row["caller_ebp"] or len(parent[0][1]) != 16
                            or struct.unpack_from("<II", parent[0][1], 8) != tuple(row["args_u32"][:2])):
                        absent("0x084f9040 -> 0x084fd040", row["caller_pc"],
                               "headline_actual_current_manager_render_lifetime_missing", frame=row["frame"])
                    prepared_descriptor = commit["preparation"]["descriptor"] if commit else None
                    # A source-gated-off invocation is not a visible headline:
                    # missing preparation is required at actual output below,
                    # not manufactured from a merely entered suppressed call.
                    if (commit and commit["valid"] and
                            (not descriptor or not prepared_descriptor or len(descriptor) != 52
                             or descriptor[:44] + descriptor[48:] != prepared_descriptor[:44] + prepared_descriptor[48:])):
                        absent("0x080be17b -> 0x084fd718 manager+220", row["caller_pc"],
                               "headline_original_descriptor_copy_lineage_missing", frame=row["frame"])
                elif kind == "floating":
                    ui = retained_ui.get(row["ui_call_id"])
                    if not _floating_membership(row, pieces, ui):
                        absent("0x080b8638/0x080b863f -> 0x080f62c8", row["caller_pc"],
                               "floating_original_engine_frame_slot_record_membership_missing", frame=row["frame"])
                ui_coverage[kind] += 1
            if kind in {"draw", "draw_wrapper"} | FORWARD_KINDS:
                if kind in {"draw", "draw_wrapper"}:
                    if phase == 0:
                        selected_draws += 1
                    elif phase == 1:
                        selected_returns += 1
                        selected_wrap_outputs += "wrap_lines" in pieces or "font_head" in pieces
                ui = retained_ui.get(row["ui_call_id"])
                original_resolution = resolved.get(row["resolve_serial"])
                same_ui_resolution = bool(original_resolution and original_resolution["address"] == row["font_address"]
                    and original_resolution["font_id"] == row["font_id"] and original_resolution["ui_call_id"] == row["ui_call_id"])
                if not ui or ui["owner"] != row["ui_owner_address"]:
                    absent(hex(row["source_pc"]), row["caller_pc"], "typed_original_UI_invocation_missing", frame=row["frame"])
                    # Diagnose an observed original callsite, never recover a
                    # typed owner or unobserved EDI/EBX from an old stack dump.
                    if (row["caller_pc"] == 0x080F64FB or
                            (row["caller_pc"] == 0x083BE92E and row.get("caller_frames")
                             and row["caller_frames"][0][1] == 0x080F64FB)):
                        absent("0x080b8638/0x080b863f -> 0x080f62c8", row["caller_pc"],
                               "floating_original_renderer_entry_engineEDI_slotEBX_missing",
                               frame=row["frame"], required_caller_return_pc=0x080B8644,
                               missing_operands=["original engine EDI", "original loop slot EBX",
                                                 "paired renderer entryESP/returnEBP lifetime"])
                if row["ui_source_kind"] == "headline":
                    owner_call = next((call for call in reversed(pending) if call["kind"] == "headline"), None)
                    commit = headline_commits.get(row.get("headline_commit_serial"))
                    instance = manager_instances.get(row.get("manager_instance_id"))
                    prepared = commit["preparation"]["row"] if commit and commit["preparation"] else {}
                    source_font = _first(pieces, "headline_source_font")
                    source_colour = _first(pieces, "headline_source_colour")
                    source_rect = _first(pieces, "headline_source_rect")
                    source_text = _first(pieces, "headline_source_text")
                    descriptor = _first(pieces, "headline_descriptor")
                    original_descriptor = commit["preparation"]["descriptor"] if commit and commit["preparation"] else None
                    owner_row = ui["row"] if ui else {}
                    source_ebp = row["headline_producer_ebp"]
                    owner_ebp = row["headline_draw_ebp"]
                    frame_address = row["caller_ebp"]
                    render_frame_join = False
                    for frame_words in row.get("caller_frames", []):
                        if len(frame_words) != 4:
                            break
                        if frame_address == owner_ebp:
                            render_frame_join = bool(
                                frame_words[0] == owner_row.get("caller_ebp")
                                and frame_words[1] == 0x084F9D5A
                                and frame_words[2:] == owner_row.get("args_u32", [])[:2])
                            break
                        frame_address = frame_words[0]
                    current = bool(
                        ui and ui["kind"] == "headline" and ui["frame"] == row["frame"]
                        and owner_call and owner_call["call_id"] == row["ui_call_id"]
                        and instance and instance["alive"] and current_manager == instance["serial"]
                        and instance["address"] == row["ui_owner_address"]
                        and commit and commit["valid"] and latest_headline_commit == row["headline_commit_serial"]
                        and row["headline_prepare_serial"] == prepared.get("serial")
                        and row["selected_creature_serial"] == prepared.get("serial")
                        and row["selected_creature_address"] == prepared.get("selected_creature_address")
                        and source_ebp == prepared.get("headline_producer_ebp")
                        and row["headline_commit_serial"] == owner_row.get("headline_commit_serial")
                        and row["manager_instance_id"] == owner_row.get("manager_instance_id")
                        and owner_ebp == owner_row.get("headline_draw_ebp")
                        and render_frame_join
                        and row["headline_prepare_serial"] == owner_row.get("headline_prepare_serial")
                        and row["selected_creature_address"] == owner_row.get("selected_creature_address")
                        and row["ui_source_kind"] == owner_row.get("ui_source_kind")
                        and kind == "draw" and row["caller_pc"] == 0x084FD4A8
                        and row["caller_ebp"] == owner_ebp
                        and commit["row"]["serial"] < owner_row.get("serial", 0)
                        and commit["row"]["frame"] <= row["frame"] and not row["issues"])
                    if not current:
                        absent("0x080bd654 final ESI -> 0x084fd718 -> 0x084fd040", row["caller_pc"],
                               "headline_exact_remapped_creature_manager_generation_or_lifetime_missing", frame=row["frame"])
                    layout = bool(
                        owner_ebp >= 0x2080 and source_font == struct.pack("<I", row["font_address"])
                        and pieces.get("headline_source_font") == [(owner_ebp - 0x2078, source_font)]
                        and source_colour == struct.pack("<I", row["args_u32"][4]) and row["args_u32"][5] == 0
                        and pieces.get("headline_source_colour") == [(owner_ebp - 0x2080, source_colour)]
                        and source_rect == _first(pieces, "rect")
                        and pieces.get("headline_source_rect") == [(owner_ebp - 0x2038, source_rect)]
                        and row["args_u32"][2] == owner_ebp - 0x2038 and row["args_u32"][1] == owner_row.get("args_u32", [0, 0])[1]
                        and source_text is not None and source_text == _first(pieces, "wide_text")
                        and row["args_u32"][3] == owner_ebp - 0x2018
                        and pieces.get("headline_source_text") == [(owner_ebp - 0x2018, source_text)]
                        and row["font_id"] == 1 and original_resolution
                        and original_resolution["frame"] == row["frame"] and same_ui_resolution
                        and descriptor is not None and len(descriptor) == 52 and original_descriptor
                        and descriptor[:44] + descriptor[48:] == original_descriptor[:44] + original_descriptor[48:]
                        and struct.unpack_from("<f", descriptor, 44)[0] > 0
                        and pieces.get("headline_descriptor") == [(row["ui_owner_address"] + 220, descriptor)]
                        and ui and descriptor == _first(ui["pieces"], "headline_descriptor")
                        and pieces.get("manager_vtable") == [(row["ui_owner_address"], struct.pack("<I", 0x0872DBF0))]
                        and pieces.get("manager_singleton") == [(0x09500EA4, struct.pack("<I", row["ui_owner_address"]))]
                        and not pieces.get("ui_parent_header"))
                    for gate in (132, 200):
                        pointer = _first(pieces, f"headline_gate{gate}")
                        flags = _first(pieces, f"headline_gate{gate}_flags")
                        layout = bool(layout and pointer is not None and len(pointer) == 4 and flags is not None
                                      and len(flags) == 4 and not (struct.unpack("<I", flags)[0] & 1)
                                      and pieces.get(f"headline_gate{gate}") == [(row["ui_owner_address"] + gate, pointer)]
                                      and pieces.get(f"headline_gate{gate}_flags") == [(struct.unpack("<I", pointer)[0] + 8, flags)])
                    if not layout:
                        absent("0x084fd040 locals -0x2080/-0x2078/-0x2038/-0x2018 -> original font draw",
                               row["caller_pc"], "headline_original_gate_descriptor_font_text_layout_output_missing", frame=row["frame"])
                    if current and layout and kind == "draw" and phase == 1:
                        selected_headline_outputs.append({"frame": row["frame"], "serial": serial,
                            "manager_instance_id": row["manager_instance_id"], "ui_call_id": row["ui_call_id"],
                            "prepare_serial": row["headline_prepare_serial"], "commit_serial": row["headline_commit_serial"],
                            "creature_address": row["selected_creature_address"], "font_address": row["font_address"],
                            "text_sha256": hashlib.sha256(source_text).hexdigest(),
                            "rect_hex": source_rect.hex(), "original_return_eax": row["result_eax_u32"]})
                if row["ui_source_kind"] == "floating":
                    owner_row = ui["row"] if ui else {}
                    owner_args = owner_row.get("args_u32", [])
                    b = row.get("floating_render_ebp", 0)
                    source_text = _first(pieces, "floating_source_text")
                    source_copy = _first(pieces, "floating_copy_text")
                    source_rect = _first(pieces, "floating_source_rect")
                    record = _first(pieces, "floating_record")
                    owner_call = next((call for call in reversed(pending) if call["kind"] == "floating"), None)
                    forward_call = next((call for call in reversed(pending) if call["kind"] == "forward_wstring"), None)
                    current = bool(
                        _floating_membership(row, pieces, ui) and owner_call
                        and owner_call["call_id"] == row["ui_call_id"] and ui["frame"] == row["frame"]
                        and owner_row.get("serial", serial) < serial and not row["issues"]
                        and kind == "forward_wstring" and row["caller_pc"] == 0x080F64FB
                        and row["caller_ebp"] == b)
                    if kind == "draw":
                        current = bool(
                            _floating_membership(row, pieces, ui) and owner_call
                            and owner_call["call_id"] == row["ui_call_id"] and ui["frame"] == row["frame"]
                            and owner_row.get("serial", serial) < serial and not row["issues"]
                            and forward_call and row["caller_pc"] == 0x083BE92E
                            and forward_call["caller_pc"] == 0x080F64FB and forward_call["caller_ebp"] == b
                            and forward_call["ui_call_id"] == row["ui_call_id"]
                            and forward_call["args_u32"][3] == b - 0x48
                            and row["caller_ebp"] == forward_call.get("entry_esp")
                            and bool(row["caller_frames"])
                            and row["caller_frames"][0][:2] == [b, 0x080F64FB]
                            and row["caller_frames"][0][2:] == row["args_u32"][:2])
                    layout = bool(
                        b >= 0x64 and len(owner_args) == 7 and record and len(record) == 48
                        and struct.unpack_from("<H", record, 8)[0] & 1
                        and pieces.get("floating_render_args") == [(b + 8, struct.pack("<7I", *owner_args))]
                        and pieces.get("floating_source_font") == [(b - 0x64, struct.pack("<I", row["font_address"]))]
                        and source_rect == _first(pieces, "rect")
                        and pieces.get("floating_source_rect") == [(b - 0x38, source_rect)]
                        and row["args_u32"][2] == b - 0x38 and row["args_u32"][1] == owner_args[1]
                        and row["args_u32"][4] == struct.unpack_from("<I", record, 40)[0]
                        and row["args_u32"][5] == 1
                        and source_text is not None and source_text == source_copy == _first(pieces, "wide_text")
                        and len(pieces.get("floating_source_text", [])) == 1
                        and len(pieces.get("floating_copy_text", [])) == 1
                        and pieces.get("floating_source_text_object") == [(b - 0x28, struct.pack("<I", pieces["floating_source_text"][0][0]))]
                        and pieces.get("floating_copy_text_object") == [(b - 0x48, struct.pack("<I", pieces["floating_copy_text"][0][0]))]
                        and (kind != "forward_wstring" or row["args_u32"][3] == b - 0x48)
                        and row["font_id"] == 1 and original_resolution and same_ui_resolution
                        and original_resolution["frame"] == row["frame"]
                        and original_resolution["caller_pc"] == 0x080F62F3 and original_resolution["caller_ebp"] == b
                        and (not owner_args[6] or (len(pieces.get("floating_clip", [])) == 1
                             and pieces["floating_clip"][0][0] == owner_args[6] and len(pieces["floating_clip"][0][1]) == 12)))
                    if kind == "draw":
                        tail = _first(pieces, "font_tail")
                        layout = bool(layout and tail is not None and len(tail) == 68
                                      and row["args_u32"][3] == struct.unpack_from("<I", tail, 56)[0]
                                      and pieces.get("wide_text") == [(row["args_u32"][3], source_text)])
                    elif kind == "forward_wstring":
                        layout = bool(layout and pieces.get("wide_text") == pieces.get("floating_copy_text"))
                    if record and len(record) == 48:
                        value0, value4 = struct.unpack_from("<II", record)
                        format_address, format_text = (
                            (0x086D8060, " %d ") if not value0 else
                            (0x086D8048, "%d %s") if value4 else (0x086D8038, "%s "))
                        layout = bool(layout and pieces.get("floating_format") == [
                            (format_address, (format_text + "\0").encode("utf-32-le"))])
                    if not current:
                        absent("0x080b8644 -> 0x080f62c8 -> 0x080f64fb -> 0x083be92e", row["caller_pc"],
                               "floating_actual_entered_engine_render_forwarder_lifetime_missing", frame=row["frame"])
                    if not layout:
                        absent("0x080f62c8 record48/locals-64/-38/-28/-48 -> original draw", row["caller_pc"],
                               "floating_original_record_format_font_text_layout_colour_missing", frame=row["frame"])
                    if current and layout and kind == "draw" and phase == 1:
                        selected_floating_outputs.append({
                            "frame": row["frame"], "serial": serial, "ui_call_id": row["ui_call_id"],
                            "engine_address": row["floating_engine_address"], "engine_ebp": row["floating_engine_ebp"],
                            "slot": row["floating_slot"], "record_address": row["ui_owner_address"],
                            "render_ebp": b, "font_address": row["font_address"],
                            "text_sha256": hashlib.sha256(source_text).hexdigest(), "rect_hex": source_rect.hex(),
                            "original_return_eax": row["result_eax_u32"],
                            "actor_ownership": None, "record_generation": None})
                registration = registered.get(row.get("register_serial", 0))
                cached_instance = bool(not row["resolve_serial"] and row["ui_source_kind"] != "textlines"
                    and row.get("font_binding") == "registered_instance" and registration
                    and registration["address"] == row["font_address"] and registration["font_id"] == row["font_id"]
                    and registration["construct_call_id"] == row["construct_call_id"])
                if not same_ui_resolution and not cached_instance:
                    absent("0x083b8aa2 /0x083b8a5a -> 0x083bc5ba/0x083b7140", row["caller_pc"],
                           "actual_same_UI_resolution_or_registered_cached_instance_missing", frame=row["frame"])
                if row["ui_source_kind"] == "statistics_char":
                    creature = creatures.get(row.get("selected_creature_serial", 0))
                    if not creature or creature["ui_call_id"] != row["ui_call_id"] or creature["address"] != row.get("selected_creature_address"):
                        absent("0x0854b010 -> 0x083bc5ba", row["caller_pc"], "actual_StatisticsChar_consumed_creature_missing", frame=row["frame"])
                    helper = next((call for call in reversed(pending) if call["kind"] == "statistics_helper"), None)
                    if helper and (helper["ui_owner_address"] != row["ui_owner_address"]
                                   or helper["args_u32"][6] != row["font_address"]
                                   or helper["args_u32"][7] != row.get("selected_creature_address")):
                        absent("0x0854a62a arg0/arg6/arg7 -> original font draw", row["caller_pc"],
                               "actual_StatisticsChar_helper_consumed_owner_font_creature_mismatch", frame=row["frame"])
                if row["font_id"] is None:
                    absent("0x083b8aa2", row["caller_pc"], "actual_fontID_missing", frame=row["frame"])
                construction = constructors.get(row["construct_call_id"])
                if kind == "draw" and (not construction or construction["font_address"] != row["font_address"]):
                    absent("0x083bbdac -> 0x083bc5ba", row["caller_pc"], "actual_font_constructor_size_AA_filter_join_missing", frame=row["frame"])
                if "rect" not in pieces or (kind not in {"forward_percent07", "forward_percent08"} and "wide_text" not in pieces):
                    absent(hex(row["source_pc"]), row["caller_pc"], "original_text_rect_colour_flags_operand_missing", frame=row["frame"])
                text = _first(pieces, "wide_text")
                if text:
                    _require(len(text) % 4 == 0 and text[-4:] == b"\0\0\0\0", "invalid native UTF32 wchar payload")
                    text_digests[hashlib.sha256(text).hexdigest()] += 1
                if row["ui_source_kind"] == "textlines" and not row["text_entry_serial"]:
                    absent("0x085ea9c0 -> 0x086d02a0", row["caller_pc"], "actual_TextLines_entry_ordinal_missing", frame=row["frame"])
                if row["ui_source_kind"] == "textlines":
                    source_text = _first(pieces, "textlines_source_text")
                    if not source_text or source_text != text:
                        absent("0x085ea9c0 copied entry -> original draw", row["caller_pc"],
                               "actual_TextLines_temporary_value_lineage_missing", frame=row["frame"])
            if kind == "metrics" and phase == 1:
                _require(len(row["args_u32"]) == 3, "metrics actual three-stackword ABI changed")
                metric = _first(pieces, "metrics_out")
                if not metric or len(metric) != 16:
                    absent("0x080540d0", row["caller_pc"], "original_fourword_metric_output_missing", frame=row["frame"])
                else:
                    selected_metrics += 1
            if kind == "kerning" and phase == 1:
                selected_kerning += 1
            if kind == "raster" and phase == 1:
                selected_raster += 1
            if kind == "glyph_record" and phase == 1:
                cache_bytes = _first(pieces, "glyph_record")
                if cache_bytes is None or len(cache_bytes) != 40:
                    absent("0x0869f856 original font+168 record", row["caller_pc"], "selected_original_cache_record_missing", frame=row["frame"])
                else:
                    scalar = struct.unpack_from("<I", cache_bytes, 36)[0]
                    key = (row["font_address"], row["construct_call_id"], scalar)
                    lineage = cache_lineage.get(key)
                    structural = hashlib.sha256(cache_bytes[:28] + cache_bytes[36:40]).hexdigest()
                    if _timestamp_only_reserved(row, cache_bytes, constructors):
                        reserved_timestamp_records.append({"serial": serial, "frame": row["frame"],
                            "font_address": row["font_address"], "construct_call_id": row["construct_call_id"],
                            "caller_pc": row["caller_pc"], "record_sha256": hashlib.sha256(cache_bytes).hexdigest(),
                            "role": "original timestamp-only non-bitmap slot-zero touch"})
                    elif not lineage or lineage["record_structural_sha256"] != structural:
                        absent("0x083bf31a /0x083bf488 /0x083bc026 -> 0x0869f856", row["caller_pc"],
                               "selected_cache_page_record_generation_join_missing", frame=row["frame"], scalar=scalar)
                    elif not lineage["original_raster"] or not lineage["original_raster"]["metric_serial"]:
                        absent("0x080540d0 /0x08054a98 /0x08054c31 -> 0x0869f856", row["caller_pc"],
                               "selected_warm_cache_original_metric_RGBA_lineage_missing", frame=row["frame"], scalar=scalar)
                    else:
                        selected_cache_lineage[key] = lineage
                        bitmap_digests[lineage["original_raster"]["RGBA_sha256"]] += 1
            if kind == "raster_upload":
                args = row["args_u32"]
                _require(len(args) == 9 and args[0] == 3553 and args[1] == 0 and args[6:8] == [6408, 5121], "original GL upload operand law changed")
                _require(args[4] <= 256 and args[5] <= 256, "raster rectangle exceeds native page observer bound")
                rgba = _first(pieces, "raster_rgba")
                expected = args[4] * args[5] * 4
                if expected and (rgba is None or len(rgba) != expected):
                    absent("0x08054c31 original0x09551dd4 target", row["caller_pc"], "original_prepared_RGBA_output_missing", frame=row["frame"])
                elif rgba is not None:
                    bitmap_digests[hashlib.sha256(rgba).hexdigest()] += 1

    _require(install_seen and final is not None, "installed trace lacks final refusal/count/nesting ledger")
    scope = final["scope"]
    _require(scope.get("stop_reason") is None and not scope.get("budget_dropped_records"),
             f"font observation stopped/refused: {scope.get('stop_reason')}; dropped={scope.get('budget_dropped_records')}")
    final_requests = {item["frame"]: item["fulfilled"] for item in scope["observation_requests"]}
    _require(final_requests == requested, "final requested/fulfilled identities disagree with frame boundaries")
    _require(final["presented_frame"] == presented, "final presented-frame authority mismatch")
    _require(trace_path.stat().st_size <= scope["log_budget_bytes"], "font log exceeds declared byte budget")
    _require(final["counts_consistent"] and final["last_serial"] == serial, "final serial/count ledger disagrees")
    _require(scope["records"] == serial and scope["logged"] == serial and final["buffered_records"] == 0, "final storage/log counts disagree")
    _require(not final["log_write_error"], "original observation log reports I/O failure")
    _require(final["unfinished_calls"] == 0 and not final["unfinished_call_ids"] and not pending, "unfinished original font calls at shutdown")
    _require(not scope.get("headline_copy_pending", False) and pending_headline_copy is None,
             "unfinished original headline setter-copy witness at shutdown")
    for count in final["kind_counts"]:
        name = count["kind"]
        _require([count["entry"], count["return"], count["point"]] == [counts[name, phase] for phase in (0, 1, 2)], f"final kind count mismatch for {name}")
    if scope["disabled"] or scope["dropped"]:
        absent("font observer final lifecycle ledger", None, "observer_disabled_or_records_dropped", dropped=scope["dropped"])
    if not selected:
        absent("frozen native checkpoint protocol C0/C2/C3/C4", None, "selected_presented_frames_not_supplied")
    for frame in sorted(selected - boundaries.keys()):
        absent("sacred_route_font_frame", None, "selected_frame_has_no_presented_boundary", frame=frame)
    for frame in sorted(selected - fulfilled_boundaries):
        absent("sacred_route_font_request /sacred_route_font_frame", None,
               "selected_frame_not_declared_and_fulfilled_as_complete_font_window", frame=frame)
    for kind in sorted(required_ui - ui_coverage.keys()):
        absent(kind, None, "required_typed_UI_source_not_observed_at_selected_frames")
    if "headline" in required_ui and not selected_headline_outputs:
        absent("0x084fd040 virtual+12 return0x084fd4a8 -> 0x083bc5ba", None,
               "required_headline_original_leaf_return_output_not_qualified")
    if "floating" in required_ui and not selected_floating_outputs:
        absent("0x080b863f -> 0x080f62c8 -> 0x080f64f8 -> 0x083be8a2 -> 0x083bc5ba", None,
               "required_floating_original_leaf_return_output_not_qualified")
    for kind in sorted(OUTPUT_KINDS - coverage.keys()):
        absent(kind, None, "original_required_output_call_not_observed")
    if not selected_draws or selected_draws != selected_returns or not selected_wrap_outputs:
        absent("0x083bc5ba /0x083b7140", None, "selected_original_draw_return_wrap_coverage_missing")
    if not selected_metrics and not selected_cache_lineage:
        absent("0x080540d0 -> 0x0869f856", None, "selected_original_metrics_or_exact_warm_cache_lineage_not_observed")
    if not selected_kerning:
        absent("0x080547f2", None, "selected_original_kerning_not_observed")
    if (not selected_raster and not selected_cache_lineage) or not bitmap_digests:
        absent("0x08054a98 /0x08054c31 -> 0x0869f856", None, "selected_original_raster_or_exact_warm_cache_RGBA_lineage_not_observed")
    if not library_identity:
        absent("loaded original FreeType module", None, "unique_loaded_module_identity_missing")
    if install_root is not None:
        root = Path(install_root).resolve(strict=True)
        for native_path, evidence in face_records.items():
            try:
                text_path = native_path.decode("utf-8", errors="strict").replace("\\", "/")
                candidate = Path(text_path)
                path = (candidate if candidate.is_absolute() else root / candidate).resolve(strict=True)
                _require(path.is_relative_to(root), "native face path escapes original installation")
                evidence["content_sha256"] = _digest(path)
                evidence["content_bytes"] = path.stat().st_size
            except (OSError, UnicodeError, ValueError) as exc:
                absent("0x08054362 original face path", None, "source_resolved_original_face_content_unavailable", detail=str(exc), native_path_sha256=evidence["native_path_sha256"])
    else:
        absent("0x08054362 original face path", None, "original_installation_root_not_supplied_for_face_content_binding")
    if not face_records:
        absent("0x083bbdac wrapper+4", None, "actual_source_face_path_not_observed")
    return {
        "schema": 1, "status": "offline_original_output_evidence_not_runtime_admission",
        "source_gate_qualified": False, "native_route_qualified": False, "R0_qualified": False,
        "trace_sha256": _digest(trace_path), "records": serial, "presented_frames": presented,
        "selected_frames": sorted(selected), "required_ui_kinds": sorted(required_ui),
        "observation_requests": [{"frame": frame, "fulfilled": complete} for frame, complete in requested.items()],
        "selected_ui_coverage": dict(ui_coverage), "kind_coverage": dict(coverage),
        "selected_draw_entries": selected_draws, "selected_draw_returns": selected_returns,
        "selected_original_metrics": selected_metrics, "selected_original_kerning": selected_kerning,
        "selected_original_raster": selected_raster, "text_payload_sha256_counts": dict(text_digests),
        "RGBA_payload_sha256_counts": dict(bitmap_digests), "faces": list(face_records.values()),
        "selected_cache_generation_lineage": [
            {"font_address": key[0], "construct_call_id": key[1], "scalar": key[2], **value}
            for key, value in selected_cache_lineage.items()
        ],
        "reserved_timestamp_records": reserved_timestamp_records,
        "selected_headline_owner_outputs": selected_headline_outputs,
        "selected_floating_owner_outputs": selected_floating_outputs,
        "headline_contract_scope": "Selected-creature headline only; floating80F62C8 has its own engine-slot/render-call ancestry, never headline/window/actor ancestry.",
        "FreeType_loaded_module_path_sha256": hashlib.sha256(library_path).hexdigest() if library_path else None,
        "library_identity_available": library_identity, "pressure_drains": scope["pressure_drains"],
        "refusal_counts": final["refusal_counts"], "missing_required_joins": list(missing.values()),
        "observed_selected_contract_complete": not missing,
        "limits": ["No compiler/native/CPU-transparency claim comes from this offline consumer.",
            "Source gates remain false until parent exercises all required controls and exact frozen-route joins.",
            "Omitting a required UI kind cannot establish that its source consumer is outside the frozen route."]
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_dir", type=Path)
    parser.add_argument("--frame", action="append", type=int, default=[])
    parser.add_argument("--require-ui", action="append", choices=sorted(UI_KINDS), default=[])
    parser.add_argument("--install-root", type=Path)
    args = parser.parse_args()
    try:
        result = summarize_font_trace(args.trace_dir, args.frame, args.install_root, args.require_ui)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "refused", "reason": str(exc), "source_gate_qualified": False,
                          "native_route_qualified": False, "R0_qualified": False}, indent=2))
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["observed_selected_contract_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
