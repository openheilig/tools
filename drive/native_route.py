#!/usr/bin/env python3
"""Capture guarded state and frames from the hash-pinned, owned LGP oracle.

This is a measurement driver, not an engine or a retail distribution. Every
output, including the isolated LGP profile and saves, must remain private.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import select
import signal
import subprocess
import struct
import time
import sys
import uuid

from PIL import Image

LIVE_SHA256 = "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4"
TOOLS_ROOT = Path(__file__).resolve().parents[1]

OBSERVATION_PROTOCOL = "selective-v1"
OBSERVER_BITS = {"font": 1, "scene": 2}


def scene_configuration(config):
    """Validate the authored ordered windows before any native instrumentation."""
    if (not isinstance(config, dict) or set(config) != {"schema", "mode", "checkpoints"}
            or type(config["schema"]) is not int or config["schema"] != 1
            or config["mode"] != "route-checkpoints-v1"
            or not isinstance(config["checkpoints"], list) or not 1 <= len(config["checkpoints"]) <= 12):
        raise ValueError("scene config requires explicit route-checkpoints-v1 and1..12 windows")
    entries, roles = [], set()
    for row in config["checkpoints"]:
        if not isinstance(row, dict) or set(row) != {"role", "roi_world_xyxy"}:
            raise ValueError("scene config entry requires only role and roi_world_xyxy")
        role, roi = row["role"], row["roi_world_xyxy"]
        if (not isinstance(role, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", role)
                or role in roles or not isinstance(roi, list) or len(roi) != 4
                or any(type(v) is not int or not -2147483648 <= v <= 2147483647 for v in roi)
                or not 1 <= roi[2]-roi[0]+1 <= 27 or not 1 <= roi[3]-roi[1]+1 <= 22):
            raise ValueError("scene config roles must be unique and each canonical signed32 ROI <=27x22")
        roles.add(role)
        entries.append(role + ":" + ",".join(map(str, roi)))
    wire = "route-checkpoints-v1|" + ";".join(entries)
    return wire, hashlib.sha256(wire.encode("ascii")).hexdigest()


def validate_scene_capture_configuration(state, config, sequence=None):
    scope, payload = state.get("bridge_scene_context", {}), state.get("bridge_scene", {})
    keys = ("scene_mode", "scene_config_sha256", "scene_role", "scene_sequence")
    if config is None:
        if any(isinstance(row, dict) and key in row for row in (scope, payload) for key in keys):
            raise ValueError("route scene sample cannot alias default historical bridge mode")
        return
    if not isinstance(scope, dict) or not isinstance(payload, dict):
        raise ValueError("configured scene lacks typed source context/capture")
    _, digest = scene_configuration(config)
    if scope.get("scene_mode") != config["mode"] or scope.get("scene_config_sha256") != digest:
        raise ValueError("scene scope does not own frozen configuration")
    if state.get("observation_request", {}).get("scene") is not True:
        return
    actual = payload.get("scene_sequence")
    if (type(actual) is not int or not 1 <= actual <= len(config["checkpoints"])
            or payload.get("sequence") != actual or (sequence is not None and actual != sequence)):
        raise ValueError("selected scene does not own next configured sequence")
    row = config["checkpoints"][actual-1]
    if (payload.get("scene_mode") != config["mode"] or payload.get("scene_config_sha256") != digest
            or payload.get("scene_role") != row["role"] or payload.get("roi_world_xyxy") != row["roi_world_xyxy"]
            or scope.get("roi_world_xyxy") != row["roi_world_xyxy"]):
        raise ValueError("selected scene role/ROI differs from pre-instrumentation configuration")


def observer_mask(channels):
    if (not isinstance(channels, (list, tuple))
            or any(type(channel) is not str or channel not in OBSERVER_BITS for channel in channels)
            or list(channels) != [name for name in OBSERVER_BITS if name in channels]):
        raise ValueError("observers must be unique canonical font/scene channels")
    return sum(OBSERVER_BITS[channel] for channel in channels)


def initial_observer_selection(shots, font_shots, scene_shots, *,
        font_enabled=False, scene_enabled=False, bridge_after_ms=0):
    selection = {ms: [] for ms in shots}
    for channel, text, enabled, limit in (("font", font_shots, font_enabled, 31),
            ("scene", scene_shots, scene_enabled, 12)):
        if text == "":
            continue
        if type(text) is not str or not re.fullmatch(r"(0|[1-9][0-9]*)(,(0|[1-9][0-9]*))*", text):
            raise ValueError(f"{channel} shots must be canonical comma-separated timestamps")
        values = [int(value) for value in text.split(",")]
        if (not enabled or len(values) > limit or any(ms not in selection for ms in values)
                or any(a >= b for a, b in zip(values, values[1:]))):
            raise ValueError(f"{channel} shots must be an enabled increasing subset within its capture budget")
        if channel == "scene" and any(ms < bridge_after_ms for ms in values):
            raise ValueError("scene observation precedes its declared phase")
        for ms in values:
            selection[ms].append(channel)
    return selection


def validate_observation_selection(state, observers, enabled_observers, *, bridge_after_ms=0):
    observer_mask(observers)
    observer_mask(enabled_observers)
    if any(channel not in enabled_observers for channel in observers):
        raise ValueError("capture requests an observer not enabled by its run")
    expected = {name: name in observers for name in OBSERVER_BITS}
    request = state.get("observation_request")
    if (not isinstance(request, dict) or set(request) != set(expected)
            or any(type(request[name]) is not bool or request[name] is not expected[name]
                for name in expected)):
        raise ValueError("capture observation selection does not match its request")
    if "scene" in observers and state["wanted_ms"] < bridge_after_ms:
        raise ValueError("scene observation precedes its declared phase")
    validate_auxiliary_source_capture(state, "font", "font" in enabled_observers,
        capture_requested="font" in observers)
    validate_bridge_capture(state, "scene" in enabled_observers,
        capture_requested="scene" in observers)


def script_steps(text):
    steps = []
    for segment in text.strip().split(";"):
        segment = segment.strip()
        if not segment:
            continue
        words = segment.split()
        if len(segment.encode("ascii")) >= 128 or len(words) < 2:
            raise ValueError("input segment exceeds the native parser or lacks a time/action")
        if any(not re.fullmatch(r"0|[1-9][0-9]*|-?[1-9][0-9]*", word) for word in (words[0], *words[2:])):
            raise ValueError("native route input requires canonical integer arguments")
        ms, action, *args = words
        ms, args = int(ms), [int(arg) for arg in args]
        if not 0 <= ms <= 2147483647 or (steps and ms < steps[-1]["ms"]):
            raise ValueError("input times must be ordered nonnegative native longs")
        if action in ("move", "click", "rclick", "hold"):
            accepted = len(args) == 2 and all(-32768 <= arg <= 32767 for arg in args)
        elif action in ("key", "down"):
            accepted = len(args) in (1, 2) and 0 <= args[0] < 512 and (len(args) == 1 or 0 <= args[1] <= 255)
        elif action == "up":
            accepted = len(args) == 1 and 0 <= args[0] < 512
        elif action == "release":
            accepted = not args
        elif action == "wheel":
            accepted = len(args) == 2 and args[0] in (4, 5) and 1 <= args[1] <= 64
        else:
            accepted = False
        if not accepted:
            raise ValueError(f"unsupported/malformed native route action: {action}")
        steps.append({"ms": ms, "action": action, "args": args})
    if not 0 < len(steps) <= 1024:
        raise ValueError("native route requires 1..1024 input steps")
    return steps


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def oracle_context(directory, requested):
    """Admit corrected context only from this run's complete guarded hook log."""
    path = directory / "clock-correction.jsonl"
    context = {"mode": "unmodified", "clock_precision_requested": requested,
        "corrected_oracle": False, "original_file_mutated": False,
        "clock_epoch_changed": False, "game_owned_targets": []}
    if not requested:
        if path.exists():
            raise ValueError("unrequested clock correction evidence")
        return context
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    except (OSError, ValueError) as error:
        raise ValueError("requested clock correction lacks a valid log; rebuild native_route.so") from error
    if len(rows) < 3 or any(not isinstance(row, dict) for row in rows):
        raise ValueError("requested clock correction log is incomplete")
    installed, end = rows[0], rows[-1]
    targets = ["0x83d03d0", "0x83d03fc"]
    if (installed.get("event") != "correction_installed" or installed.get("corrected_oracle") is not True
            or installed.get("original_file_mutated") is not False or installed.get("clock_epoch_changed") is not False
            or installed.get("game_owned_targets") != targets
            or any(not isinstance(installed.get(key), str) or not re.fullmatch(r"e9[0-9a-f]{8}", installed[key])
                for key in ("getter_jump_hex", "setter_jump_hex"))):
        raise ValueError("requested clock correction installation/targets/scope are invalid")
    if (end.get("event") != "correction_end"
            or any(type(end.get(key)) is not int or not 0 < end[key] <= 0xffffffff for key in ("clock", "sets", "gets"))):
        raise ValueError("requested clock correction lacks an active singleton and complete end record")
    sets, gets = 0, 0
    for row in rows[1:-1]:
        event = row.get("event")
        if (event not in ("pause_set", "pause_get") or type(row.get("clock")) is not int or row["clock"] != end["clock"]
                or any(type(row.get(key)) is not int or row[key] not in (0, 1) for key in ("flag", "clock_byte0"))
                or (event == "pause_set" and row["flag"] != row["clock_byte0"])):
            raise ValueError("requested clock correction event/instance is invalid")
        for key, width, fmt in (("now_bits", 16, ">d"), ("baseline_before_bits", 16, ">d"),
                ("baseline_after_bits", 16, ">d"), ("returned_or_cached_duration_bits", 8, ">f")):
            bits = row.get(key)
            if not isinstance(bits, str) or not re.fullmatch(r"0x[0-9a-f]{" + str(width) + "}", bits):
                raise ValueError("requested clock correction event bits are invalid")
            value = struct.unpack(fmt, bytes.fromhex(bits[2:]))[0]
            if not math.isfinite(value) or (width == 8 and value < 0):
                raise ValueError("requested clock correction duration/reference is invalid")
        sets += event == "pause_set"
        gets += event == "pause_get"
    if sets != end["sets"] or gets > end["gets"]:
        raise ValueError("requested clock correction event counters are inconsistent")
    context.update(mode="corrected-clock-precision", corrected_oracle=True, game_owned_targets=targets)
    return context


TALK_TRACE_SITES = ["0x82d830e", "0x82d811d", "0x82d81d8", "0x82f2205", "0x82f2aa1"]


def talk_trace_context(directory, requested):
    """Admit only the explicitly requested complete game-owned observation log."""
    path = directory / "talk-trace.jsonl"
    context = {"requested": requested, "installed": requested,
        "extra_SDK_queries": False, "forced_data_state": False, "original_file_mutated": False}
    if not requested:
        if path.exists():
            raise ValueError("unrequested game-owned TALK trace evidence")
        return context
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    except (OSError, ValueError) as error:
        raise ValueError("requested TALK trace lacks a valid log; rebuild native_route.so") from error
    if len(rows) < 2 or any(not isinstance(row, dict) for row in rows):
        raise ValueError("requested TALK trace log is incomplete")
    installed, end = rows[0], rows[-1]
    if (installed.get("event") != "trace_installed" or installed.get("sites") != TALK_TRACE_SITES
            or any(installed.get(key) is not False for key in
                ("extra_SDK_queries", "forced_data_state", "original_file_mutated"))):
        raise ValueError("TALK trace installation or observation scope is invalid")
    if (end.get("event") != "trace_end"
            or any(type(end.get(key)) is not int for key in
                ("records", "refusals", "unfinished_cleanup"))
            or end["records"] != len(rows) - 2 or end["refusals"] != 0
            or end["unfinished_cleanup"] != 0):
        raise ValueError("TALK trace lacks complete guarded shutdown")
    def words(value, length, maximum=0xffffffff):
        return (isinstance(value, list) and len(value) == length
            and all(type(word) is int and 0 <= word <= maximum for word in value))
    for serial, row in enumerate(rows[1:-1], 1):
        if (row.get("event") not in ("request_clock", "promotion_before", "promotion_after",
                "cleanup_logical", "cleanup_return") or type(row.get("serial")) is not int
                or row["serial"] != serial
                or not words([row.get(key) for key in
                    ("actor_address", "ref", "type", "caller_pc", "motion",
                        "pending_selector", "flags176", "flags512")], 8)
                or row["actor_address"] == 0 or row["ref"] == 0 or row["type"] not in (1, 679)
                or not words(row.get("state"), 4, 0xffff)
                or not words(row.get("active"), 3) or not words(row.get("pending"), 3)
                or not words(row.get("deadline_words"), 2) or not words(row.get("task340"), 8)
                or type(row.get("clock_authoritative")) is not bool):
            raise ValueError("TALK trace event identity/owned fields are invalid")
        if (row["clock_authoritative"] and not words(row.get("clock_words"), 2)
                or not row["clock_authoritative"] and row.get("clock_words") is not None):
            raise ValueError("TALK trace clock authority/words are invalid")
        if row["event"] == "request_clock" and not words(
                [row.get("duration_bits"), row.get("requested_selector")], 2):
            raise ValueError("TALK request clock operands are invalid")
    return context


SAMPLE_TRACE_SITES = ["0x80fc959"]
SAMPLE_GEOMETRY_CAPS = {"vertex_stride_words_min": 3, "vertex_stride_words_max": 64,
    "vertex_count_max": 65536, "observed_vertices_max": 2}
SAMPLE_SCOPE_KEYS = ("requested", "installed", "extra_SDK_queries",
    "forced_data_state", "original_file_mutated")


def sample_words(value, length, maximum=0xffffffff):
    return (isinstance(value, list) and len(value) == length
        and all(type(word) is int and 0 <= word <= maximum for word in value))


def validate_sample_scope(scope):
    if (not isinstance(scope, dict) or set(scope) != set(SAMPLE_SCOPE_KEYS)
            or any(type(scope.get(key)) is not bool for key in SAMPLE_SCOPE_KEYS)
            or scope["requested"] != scope["installed"]
            or any(scope[key] for key in SAMPLE_SCOPE_KEYS[2:])):
        raise ValueError("sample trace lacks typed nonmutating observation scope")


def validate_sample_record(sample):
    if (not isinstance(sample, dict)
            or not sample_words([sample.get(key) for key in
                ("serial", "frame", "actor_address", "ref", "type", "motion", "pending_selector")], 7)
            or any(sample[key] == 0 for key in ("serial", "frame", "actor_address", "ref"))
            or sample["type"] not in (1, 679)
            or not sample_words(sample.get("state"), 4, 0xffff)
            or not sample_words(sample.get("model_sequence"), 2)
            or not sample_words(sample.get("active"), 3)
            or not sample_words(sample.get("pending"), 3)
            or not sample_words(sample.get("deadline_words"), 2)
            or type(sample.get("vertex_stride_words")) is not int
            or not 3 <= sample["vertex_stride_words"] <= 64
            or type(sample.get("vertex_count")) is not int
            or not 1 <= sample["vertex_count"] <= 65536
            or sample.get("presentation_boundary") != "after_game_owned_draw_before_unlock"
            or "sample_time_argument" not in sample or sample["sample_time_argument"] is not None):
        raise ValueError("sample trace identity/owned fields or observational boundary are invalid")
    vertices = sample.get("first_vertices_u32")
    if (not isinstance(vertices, list) or len(vertices) != min(2, sample["vertex_count"])
            or any(not sample_words(vertex, 3) for vertex in vertices)
            or any(not math.isfinite(struct.unpack("<f", struct.pack("<I", word))[0])
                for vertex in vertices for word in vertex)):
        raise ValueError("sample trace bounded draw coordinate words are invalid")


def validate_sample_evaluation(evaluation):
    if not isinstance(evaluation, dict):
        raise ValueError("native capture lacks sample evaluation object")
    validate_sample_scope(evaluation.get("scope"))
    if (not sample_words([evaluation.get("records"), evaluation.get("refusals"),
                evaluation.get("frame")], 3)
            or (evaluation["scope"]["requested"] and evaluation["frame"] == 0)
            or evaluation["refusals"] != 0 or not isinstance(evaluation.get("samples"), list)
            or len(evaluation["samples"]) > 2):
        raise ValueError("sample trace capture counts/refusals are invalid")
    samples = evaluation["samples"]
    for sample in samples:
        validate_sample_record(sample)
        if sample["frame"] != evaluation["frame"]:
            raise ValueError("sample trace draw frame does not match capture frame")
    if (len({sample["type"] for sample in samples}) != len(samples)
            or [sample["serial"] for sample in samples] !=
                list(range(evaluation["records"] - len(samples) + 1, evaluation["records"] + 1))
            or (not evaluation["scope"]["requested"] and (evaluation["records"] or samples))):
        raise ValueError("sample trace capture identity/serial ledger is invalid")


def sample_trace_context(directory, requested):
    """Return admitted scope and ordered snapshot observations from a complete log."""
    path = directory / "sample-trace.jsonl"
    scope = {"requested": requested, "installed": requested, "extra_SDK_queries": False,
        "forced_data_state": False, "original_file_mutated": False}
    validate_sample_scope(scope)
    if not requested:
        if path.exists():
            raise ValueError("unrequested game-owned sample trace evidence")
        return scope, []
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="ascii").splitlines()]
    except (OSError, ValueError) as error:
        raise ValueError("requested sample trace lacks a valid log; rebuild native_route.so") from error
    if len(rows) < 3 or any(not isinstance(row, dict) for row in rows):
        raise ValueError("requested sample trace log is incomplete")
    installed, end = rows[0], rows[-1]
    caps = installed.get("geometry_caps")
    if (installed.get("event") != "trace_installed" or installed.get("sites") != SAMPLE_TRACE_SITES
            or any(installed.get(key) is not False for key in SAMPLE_SCOPE_KEYS[2:])
            or not isinstance(caps, dict) or caps != SAMPLE_GEOMETRY_CAPS
            or any(type(caps.get(key)) is not int for key in SAMPLE_GEOMETRY_CAPS)):
        raise ValueError("sample trace installation/geometry/observation scope is invalid")
    if (end.get("event") != "trace_end"
            or not sample_words([end.get("records"), end.get("refusals")], 2)
            or end["refusals"] != 0):
        raise ValueError("sample trace lacks complete guarded shutdown")
    records, pending, captures = 0, [], []
    for row in rows[1:-1]:
        payload = {key: value for key, value in row.items() if key != "event"}
        if row.get("event") == "sample":
            validate_sample_record(payload)
            records += 1
            if payload["serial"] != records:
                raise ValueError("sample trace serial ledger is inconsistent")
            pending.append(payload)
        elif row.get("event") == "sample_capture":
            validate_sample_evaluation(payload)
            if payload["scope"] != scope or payload["records"] != records or payload["samples"] != pending:
                raise ValueError("sample trace snapshot does not match emitted sample ledger")
            if captures and payload["frame"] <= captures[-1]["frame"]:
                raise ValueError("sample trace capture frames are repeated or stale")
            captures.append(payload)
            pending = []
        else:
            raise ValueError("sample trace contains unsupported observation event")
    if pending or not captures or end["records"] != records:
        raise ValueError("sample trace snapshot/shutdown counts are inconsistent")
    return scope, captures


def validate_sample_capture(state, expected=None):
    """Join only one-use body draw witnesses to this capture's guarded actors."""
    evaluation = state.get("sample_evaluation")
    if evaluation is None:
        if expected is not None:
            raise ValueError("native capture lacks requested sample observation")
        return
    validate_sample_evaluation(evaluation)
    if (type(state.get("frame")) is not int
            or (evaluation["frame"] != state["frame"]
                and (evaluation["scope"]["requested"] or evaluation["frame"] != 0))):
        raise ValueError("sample trace observation belongs to another presented frame")
    if expected is not None and evaluation != expected:
        raise ValueError("native capture lacks matching logged sample observation")
    for sample in evaluation["samples"]:
        if sample["type"] == 1:
            actor = state.get("hero")
        else:
            dialogues = state.get("dialogues")
            if not isinstance(dialogues, list):
                raise ValueError("sample trace lacks bound dialogue actor")
            actors = []
            for dialogue in dialogues:
                if not isinstance(dialogue, dict):
                    continue
                candidate = dialogue.get("actor")
                if (dialogue.get("round_trip") is True and isinstance(candidate, dict)
                        and type(dialogue.get("ref")) is int and dialogue["ref"] == sample["ref"]
                        and type(dialogue.get("index")) is int
                        and type(candidate.get("dialogue_index")) is int
                        and candidate["dialogue_index"] == dialogue["index"]):
                    actors.append(candidate)
            if not actors or any(candidate != actors[0] for candidate in actors[1:]):
                raise ValueError("sample trace lacks unambiguous bound dialogue actor")
            actor = actors[0]
        if not isinstance(actor, dict):
            raise ValueError("sample trace lacks same-frame actor identity")
        control, native_state = actor.get("native_control"), actor.get("native_state")
        if not isinstance(control, dict) or not isinstance(native_state, dict):
            raise ValueError("sample trace lacks same-frame control/state")
        joined = {"serial": sample["serial"], "actor_address": actor.get("address"),
            "ref": actor.get("ref"), "type": actor.get("type"), "motion": actor.get("motion"),
            "state": [native_state.get(key) for key in
                ("state252", "substate254", "state336", "substate338")],
            "model_sequence": control.get("model_sequence"), "active": actor.get("active"),
            "pending": control.get("pending565"), "pending_selector": control.get("selector577"),
            "deadline_words": control.get("deadline557_words")}
        validate_sample_record({**sample, **joined})
        if any(joined[key] != sample[key] for key in joined):
            raise ValueError("sample trace actor state/control/model sequence is stale or mismatched")


def validate_auxiliary_source_capture(state, producer, requested=False, *, capture_requested=None):
    scope, payload = state.get(f"{producer}_trace"), state.get(producer)
    if not requested:
        if isinstance(scope, dict) and scope.get("requested") is True:
            raise ValueError(f"unrequested {producer} observation")
        if producer == "font" and capture_requested is not None and isinstance(payload, dict):
            for key in ("capture_requested", "capture_fulfilled", "window_available"):
                if key in payload and payload[key] is not False:
                    raise ValueError("disabled font observer claims a source window")
        return
    field = "context" if producer == "cursor" else "scope"
    if not isinstance(scope, dict) or not isinstance(payload, dict) or payload.get(field) != scope:
        raise ValueError(f"{producer} capture lacks matching observation scope")
    for key in ("requested", "installed"):
        if scope.get(key) is not True:
            raise ValueError(f"{producer} capture lacks installed authority")
    write_key = "game_state_writes" if producer == "font" else "forced_data_state"
    for key in ("disabled", "native_getter_calls", write_key,
                "source_gate_qualified", "native_route_qualified"):
        if scope.get(key) is not False:
            raise ValueError(f"{producer} capture contains refused or unsupported scope")
    if (payload.get("exactframe") is not True or type(payload.get("frame")) is not int
            or payload["frame"] <= 0 or payload["frame"] != state.get("frame")):
        raise ValueError(f"{producer} capture lacks exact presented-frame authority")
    for key in ("records", "logged", "dropped", "refusals"):
        if type(scope.get(key)) is not int or scope[key] < 0:
            raise ValueError(f"{producer} source counter is invalid")
    if scope["dropped"] != 0:
        raise ValueError(f"{producer} observation dropped source records")
    if producer == "balance":
        if scope.get("additional_stream_reads") is not False or payload.get("live_words_available") is not True:
            raise ValueError("balance capture lacks passive live coefficient bytes")
        if not sample_words(payload.get("live_coefficient_words"), 8):
            raise ValueError("balance coefficient words are invalid")
    elif producer == "cursor":
        if scope.get("extra_SDK_queries") is not False or scope.get("RNG_calls") is not False:
            raise ValueError("cursor capture contains unsupported calls")
        for key in ("draw_available", "world_selection_joined"):
            if type(payload.get(key)) is not bool:
                raise ValueError("cursor availability is not typed")
        if payload["draw_available"] and not isinstance(payload.get("draw"), dict):
            raise ValueError("cursor draw witness is missing")
        if payload["world_selection_joined"] and not isinstance(payload.get("world_selection"), dict):
            raise ValueError("cursor selection witness is missing")
    elif producer == "font":
        if (scope.get("extra_SDK_queries") is not False or scope.get("RNG_calls") is not False
                or scope.get("library_implementation_decoded") is not False
                or scope.get("frame_callback_bound") is not True):
            raise ValueError("font capture contains unsupported calls or frame authority")
        selected = True if capture_requested is None else capture_requested
        for key in ("capture_requested", "capture_fulfilled", "window_available"):
            if payload.get(key) is not selected:
                raise ValueError("font capture does not match its requested source window")
        if ("budget_dropped_records" in scope and
                (type(scope["budget_dropped_records"]) is not int or scope["budget_dropped_records"] != 0)):
            raise ValueError("font capture exhausted its observation budget")
        if scope.get("stop_reason") is not None:
            raise ValueError("font capture producer was stopped")
        for key in ("first_serial", "last_serial", "pending_records"):
            if type(payload.get(key)) is not int or payload[key] < 0:
                raise ValueError("font source range/count is invalid")
    else:
        raise ValueError("unknown auxiliary source producer")


def auxiliary_source_trace(directory, producer):
    field = "context" if producer == "cursor" else "scope"
    event = {"cursor": "source_observation", "balance": "balance_source", "font": "font_observation"}[producer]
    count, captures, end, presented_frame = 0, [], None, 0
    requests = {}
    with (directory / f"{producer}-trace.jsonl").open() as stream:
        first = json.loads(next(stream))
        if first.get("event") != "trace_installed":
            raise ValueError(f"{producer} trace lacks guarded installation")
        if producer == "font":
            for request in first.get("scope", {}).get("observation_requests", []):
                if (not isinstance(request, dict) or type(request.get("frame")) is not int
                        or request["frame"] <= 0 or request["frame"] in requests
                        or request.get("fulfilled") is not False):
                    raise ValueError("font cold observation request is invalid")
                requests[request["frame"]] = False
        for line in stream:
            row = json.loads(line)
            if end is not None:
                raise ValueError(f"{producer} trace contains records after shutdown")
            if row.get("event") == "trace_end":
                end = row
            elif row.get("event") == "ordered_capture" and producer == "cursor":
                captures.append(row["capture"])
            elif row.get("event") == "observation_request" and producer == "font":
                frame = row.get("frame")
                if (type(frame) is not int or frame <= presented_frame or frame in requests
                        or row.get("accepted") is not True
                        or type(row.get("declared_after_frame")) is not int
                        or row["declared_after_frame"] != presented_frame):
                    raise ValueError("font observation request lacks prospective frame authority")
                requests[frame] = False
            elif row.get("event") == "presented_frame" and producer == "font":
                if type(row.get("frame")) is not int or row["frame"] != presented_frame + 1:
                    raise ValueError("font presented-frame sequence is invalid")
                presented_frame = row["frame"]
                requested = presented_frame in requests
                if row.get("capture_requested") is not requested or row.get("capture_fulfilled") is not requested:
                    raise ValueError("font presented window lacks its declared request")
                if requested:
                    requests[presented_frame] = True
                    captures.append(row)
            elif row.get("event") == event:
                count += 1
                if type(row.get("serial")) is not int or row["serial"] != count:
                    raise ValueError(f"{producer} trace source sequence is invalid")
            else:
                raise ValueError(f"{producer} trace contains a refusal or unknown record")
    pending = ("unfinished_open_calls", "unfinished_import_calls") if producer == "balance" else ("unfinished_calls",)
    if (not isinstance(end, dict) or end.get("counts_consistent") is not True
            or any(type(end.get(k)) is not int or end[k] != 0 for k in ("buffered_records",) + pending)
            or not isinstance(end.get(field), dict)):
        raise ValueError(f"{producer} trace lacks accounted shutdown")
    scope = end[field]
    if (scope.get("disabled") is not False or type(scope.get("records")) is not int
            or type(scope.get("logged")) is not int or scope["records"] != count
            or scope["logged"] != count or type(scope.get("dropped")) is not int or scope["dropped"] != 0):
        raise ValueError(f"{producer} trace was disabled, dropped records or miscounted observations")
    error = scope.get("log_write_error") if producer == "balance" else end.get("log_write_error")
    if error is not False:
        raise ValueError(f"{producer} trace contains a write failure")
    if producer == "font":
        if (scope.get("observation_mode") != "declared_frames_with_construction_provenance"
                or scope.get("stop_reason") is not None
                or type(scope.get("budget_dropped_records")) is not int
                or scope["budget_dropped_records"] != 0
                or not requests or not all(requests.values())
                or scope.get("observation_requests") !=
                    [{"frame": frame, "fulfilled": fulfilled} for frame, fulfilled in requests.items()]):
            raise ValueError("font windows or bounded log accounting are incomplete")
    return {"observations": count, "shutdown": end, "source_gate_qualified": False,
            "native_route_qualified": False}, captures


def validate_bridge_capture(state, requested=False, *, capture_requested=None):
    payload, scope = state.get("bridge_scene"), state.get("bridge_scene_context")
    if not requested:
        if isinstance(payload, dict) and payload.get("available") is True:
            raise ValueError("bridge scene capture lies outside its declared phase")
        if capture_requested is not None:
            if isinstance(scope, dict) and scope.get("requested") is True:
                raise ValueError("unrequested bridge scene producer")
            if (isinstance(payload, dict) and "available" in payload
                    and payload["available"] is not False):
                raise ValueError("unrequested bridge scene availability is not false")
        return
    if not isinstance(payload, dict) or not isinstance(scope, dict):
        raise ValueError("requested bridge scene observation is missing")
    if scope.get("requested") is not True or scope.get("installed") is not True:
        raise ValueError("bridge scene observation lacks installed authority")
    for key in ("extra_SDK_queries", "SDK_implementation_inspected", "game_state_write",
                "original_file_mutated", "source_admitted", "route_qualified"):
        if scope.get(key) is not False:
            raise ValueError("bridge scene observation contains unsupported scope")
    if capture_requested is not None and scope.get("frame_authority") != "autopilot":
        raise ValueError("bridge scene lacks owned frame authority")
    if capture_requested is False:
        if (payload.get("available") is not False
                or payload.get("prior_frame_reused", False) is not False):
            raise ValueError("unrequested bridge scene contains an available or reused sample")
        return
    if (scope.get("frame_authority") != "autopilot" or payload.get("available") is not True
            or payload.get("collector_complete") is not True
            or payload.get("prior_frame_reused") is not False
            or payload.get("source_admitted") is not False
            or payload.get("route_qualified") is not False):
        raise ValueError("bridge scene collector is unavailable, incomplete or overclaimed")
    if (type(payload.get("native_frame")) is not int or payload["native_frame"] != state.get("frame")
            or type(payload.get("sequence")) is not int or not 1 <= payload["sequence"] <= 12
            or payload.get("token") != f"shot-{state['wanted_ms']}"
            or payload.get("binary_sha256") != LIVE_SHA256
            or not isinstance(payload.get("sample"), str)
            or not re.fullmatch(r"sample-[0-9]{4}-frame-[0-9]{10}", payload["sample"])):
        raise ValueError("bridge scene lacks exact frame/token/source binding")


def bridge_trace_summary(directory, expected_count):
    with (directory / "bridge-scenes" / "session.jsonl").open() as stream:
        rows = [json.loads(line) for line in stream]
    if not rows or rows[-1].get("event") != "shutdown":
        raise ValueError("bridge scene trace lacks shutdown/restoration evidence")
    end = rows[-1]
    for key in ("requested", "completed", "refused"):
        if type(end.get(key)) is not int or end[key] < 0:
            raise ValueError("bridge scene shutdown counter is invalid")
    if (end["requested"] != expected_count or end["completed"] != expected_count
            or end["refused"] != 0 or end.get("accounted") is not True
            or end.get("slots_restored") is not True or end.get("all_source_patches_restored") is not True
            or end.get("source_admitted") is not False or end.get("route_qualified") is not False):
        raise ValueError("bridge scene requests were refused, lost, unrestored or overclaimed")
    return {"shutdown": end, "source_admitted": False, "route_qualified": False}


def validate_gameplay_capture(state, requested=False):
    scope, payload = state.get("gameplay_trace"), state.get("gameplay")
    if not requested:
        if isinstance(scope, dict) and scope.get("requested") is True:
            raise ValueError("unrequested gameplay observation")
        return
    if not isinstance(scope, dict) or not isinstance(payload, dict) or payload.get("scope") != scope:
        raise ValueError("gameplay capture lacks matching observation scope")
    for key in ("requested", "installed"):
        if scope.get(key) is not True:
            raise ValueError("gameplay capture lacks installed observation authority")
    for key in ("disabled", "extra_SDK_queries", "native_getter_calls", "forced_data_state",
                "RNG_calls", "original_file_mutated", "source_gate_qualified", "native_route_qualified"):
        if scope.get(key) is not False:
            raise ValueError("gameplay capture contains refused or unsupported scope")
    if (payload.get("exactframe") is not True or type(payload.get("frame")) is not int
            or payload["frame"] <= 0 or payload["frame"] != state.get("frame")):
        raise ValueError("gameplay capture lacks exact presented-frame authority")
    for key in ("records", "logged", "dropped", "refusals"):
        if type(scope.get(key)) is not int or scope[key] < 0:
            raise ValueError("gameplay observation counter is invalid")
    if scope["dropped"] != 0:
        raise ValueError("gameplay observation dropped source records")
    pending = payload.get("pending_records")
    if type(pending) is not int or pending < 0 or scope["records"] != scope["logged"] + pending:
        raise ValueError("gameplay observation counters are inconsistent")


def gameplay_trace_summary(directory):
    """Retain refusals; complete logging is not admission of each source operand."""
    count, unavailable = 0, 0
    with (directory / "gameplay-trace.jsonl").open() as stream:
        first = json.loads(next(stream))
        if first.get("event") != "trace_installed":
            raise ValueError("gameplay trace lacks source-bound installation")
        end = None
        for line in stream:
            row = json.loads(line)
            if end is not None:
                raise ValueError("gameplay trace contains records after shutdown")
            if row.get("event") == "trace_end":
                end = row
                continue
            count += 1
            if (row.get("event") != "gameplay_observation" or type(row.get("serial")) is not int
                    or row["serial"] != count or type(row.get("exactframe")) is not bool
                    or type(row.get("issues")) is not int or not 0 <= row["issues"] <= 255):
                raise ValueError("gameplay trace contains an invalid ordered source record")
            unavailable += row["issues"] != 0 or not row["exactframe"]
    if (not isinstance(end, dict) or end.get("counts_consistent") is not True
            or end.get("log_write_error") is not False or end.get("buffered_records") != 0
            or end.get("unfinished_calls") != 0 or not isinstance(end.get("scope"), dict)):
        raise ValueError("gameplay trace lacks complete accounted shutdown")
    scope = end["scope"]
    for key in ("buffered_records", "unfinished_calls", "presented_frame"):
        if type(end.get(key)) is not int or end[key] < 0:
            raise ValueError("gameplay shutdown counter is invalid")
    for key in ("records", "logged", "dropped", "refusals"):
        if type(scope.get(key)) is not int or scope[key] < 0:
            raise ValueError("gameplay shutdown observation counter is invalid")
    for key in ("requested", "installed"):
        if scope.get(key) is not True:
            raise ValueError("gameplay shutdown lacks installed observation authority")
    for key in ("disabled", "extra_SDK_queries", "native_getter_calls", "forced_data_state",
                "RNG_calls", "original_file_mutated", "source_gate_qualified", "native_route_qualified"):
        if scope.get(key) is not False:
            raise ValueError("gameplay shutdown contains refused or unsupported scope")
    if (scope.get("disabled") is not False or type(scope.get("logged")) is not int
            or scope["logged"] != count or scope.get("records") != count or scope.get("dropped") != 0):
        raise ValueError("gameplay trace was disabled, dropped records or miscounted observations")
    return {"observations": count, "unavailable_or_unframed_operands": unavailable,
            "shutdown": end, "source_gate_qualified": False, "native_route_qualified": False}


def validate_navigation_capture(state, requested=False):
    """Admit camera/pointer bytes only when joined to this presented hero."""
    payload, scope = state.get("navigation"), state.get("navigation_trace")
    if not requested:
        if isinstance(scope, dict) and scope.get("requested") is True:
            raise ValueError("unrequested navigation observation")
        return
    if not isinstance(payload, dict) or not isinstance(scope, dict) or payload.get("context") != scope:
        raise ValueError("navigation observation lacks matching scope")
    for key in ("requested", "installed", "frame_callback_bound"):
        if scope.get(key) is not True:
            raise ValueError("navigation observation lacks installed frame authority")
    for key in ("extra_SDK_queries", "native_getter_calls", "game_state_writes",
                "position_writes", "original_file_mutated", "source_admitted",
                "route_admitted", "frame_authority_fault"):
        if scope.get(key) is not False:
            raise ValueError("navigation observation has unsupported scope")
    source = payload.get("source")
    if (not isinstance(source, dict) or source.get("available") is not True
            or source.get("pre_post_stable") is not True
            or type(source.get("frame")) is not int or source["frame"] != state.get("frame")):
        raise ValueError("navigation source bytes are unavailable, changed or stale")
    hero, observed = state.get("hero"), source.get("hero")
    if not isinstance(hero, dict) or not isinstance(observed, dict):
        raise ValueError("navigation source lacks hero identity")
    position = hero.get("position")
    if not isinstance(position, dict):
        raise ValueError("navigation source lacks hero position")
    for key in ("address", "ref", "type"):
        if type(observed.get(key)) is not int or observed[key] != hero.get(key):
            raise ValueError("navigation source belongs to another actor")
    world = observed.get("world_u32")
    if world != [position.get("world_x"), position.get("world_y")]:
        raise ValueError("navigation source belongs to another hero position")
    for section in ("pointer", "pan"):
        value = source.get(section)
        if (not isinstance(value, dict) or type(value.get("root")) is not int
                or value["root"] <= 0 or not isinstance(value.get("xy"), list)
                or len(value["xy"]) != 2
                or any(type(n) is not int or not -(1 << 31) <= n < (1 << 31)
                       for n in value["xy"])):
            raise ValueError("navigation pointer/pan source is invalid")
    clock = source.get("clock")
    if (not isinstance(clock, dict) or not sample_words(clock.get("seconds_words"), 2)
            or type(clock.get("root")) is not int or clock["root"] <= 0):
        raise ValueError("navigation source clock is invalid")
    if type(payload.get("same_frame_steering_available")) is not bool:
        raise ValueError("navigation steering availability is not typed")
    steering = payload.get("steering")
    if payload["same_frame_steering_available"]:
        if (not isinstance(steering, dict) or steering.get("corroborated") is not True
                or type(steering.get("frame")) is not int
                or steering["frame"] != state["frame"]
                or steering.get("recipient") != hero["address"]
                or steering.get("command") != hero["address"] + 340):
            raise ValueError("navigation steering lacks same-frame recipient authority")
        nested = steering.get("source")
        if (steering.get("kind") != "post_goal" or steering.get("site_pc") != 0x082499B3
                or not isinstance(nested, dict) or nested.get("available") is not True
                or nested.get("pre_post_stable") is not True
                or type(nested.get("frame")) is not int or nested["frame"] != state["frame"]
                or not isinstance(nested.get("hero"), dict)):
            raise ValueError("navigation goal lacks its source-bound post-goal witness")
        nested_hero = nested["hero"]
        for key in ("address", "ref", "type", "game_root", "manager_root"):
            if type(nested_hero.get(key)) is not int or nested_hero[key] != observed.get(key):
                raise ValueError("navigation steering source belongs to another actor/root")
        if (not sample_words(nested_hero.get("ref_vector"), 3)
                or nested_hero["ref_vector"] != observed.get("ref_vector")):
            raise ValueError("navigation steering reference vector is invalid or changed")
        operands = [steering.get(key) for key in
                    ("actual_goal_u32", "executed_pointer_u32", "executed_pan_u32")]
        if not all(sample_words(value, 2) for value in operands):
            raise ValueError("navigation goal arithmetic operands are invalid")
        goal, pointer, pan = operands
        if (not isinstance(nested.get("pointer"), dict) or not isinstance(nested.get("pan"), dict)
                or pointer != nested["pointer"].get("xy_u32")
                or pan != nested["pan"].get("xy_u32")
                or nested["pointer"].get("root") != source["pointer"]["root"]
                or nested["pan"].get("root") != source["pan"]["root"]
                or nested["pan"].get("view") != source["pan"].get("view")
                or not sample_words(nested_hero.get("world_u32"), 2)):
            raise ValueError("navigation goal lacks executed pointer/pan source joins")
        mask = (1 << 32) - 1
        dx, dy = (pointer[0] + 2 * pan[0] - 512) & mask, (pointer[1] + 2 * pan[1] - 384) & mask
        signed_dx = dx if dx < (1 << 31) else dx - (1 << 32)
        half_dx = signed_dx // 2 if signed_dx >= 0 else -((-signed_dx) // 2)
        world = nested_hero["world_u32"]
        if goal != [(world[0] + dx + dy) & mask, (world[1] + dy - half_dx) & mask]:
            raise ValueError("navigation goal differs from source-bound executed arithmetic")
    elif steering is not None:
        raise ValueError("navigation source contains an unadmitted steering record")


_RETIREMENT_PCS = {
    "lookup_source_pc": 0x08112776, "lookup_return_pc": 0x081127B1,
    "d0_source_pc": 0x0816C05C, "d0_return_pc": 0x0816C0ED,
    "d0_caller_pc": 0x081127AE,
}
_RETIREMENT_KEYS = frozenset((
    "manager", "ref", "address", "type", "generation_byte56",
    "lookup_call_id", "lookup_enter_serial", "d0_call_id", "d0_enter_serial",
    "d0_return_serial", "lookup_return_serial", "frame", "lookup_source_pc",
    "d0_source_pc", "lookup_return_pc", "d0_return_pc", "lookup_caller_pc",
    "d0_caller_pc", "slot_address", "slot_value",
))


def _retained_uint(value, label, *, minimum=0, maximum=0xffffffff):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError("retained lifetime has invalid " + label)
    return value


def validate_retained_lifecycles(state):
    """Admit a historical terminal identity, never a replacement live actor."""
    payload = state.get("tot1_actors")
    if payload is None:
        return []
    if not isinstance(payload, dict) or not isinstance(payload.get("actors"), list):
        raise ValueError("retained lifetime payload is not typed")
    actors = payload["actors"]
    if "lifecycle_schema" not in payload:
        if any(not isinstance(row, dict) or "retired" in row or "retirement" in row
               for row in actors):
            raise ValueError("retirement claim lacks its source lifecycle schema")
        return []
    if type(payload["lifecycle_schema"]) is not int or payload["lifecycle_schema"] != 1:
        raise ValueError("unsupported retained lifetime schema")
    manager = _retained_uint(payload.get("manager"), "manager", minimum=1)
    _retained_uint(state.get("manager"), "snapshot manager", minimum=1)
    vector = payload.get("ref_vector")
    if (manager != state.get("manager") or not isinstance(vector, list) or len(vector) != 3
            or any(type(value) is not int or not 0 <= value <= 0xffffffff for value in vector)):
        raise ValueError("retained lifetime belongs to another manager/vector")
    begin, end, capacity = vector
    if (not begin or not begin <= end <= capacity or (end-begin) % 4
            or (end-begin)//4 > 65536 or type(state.get("object_count")) is not int
            or state["object_count"] != (end-begin)//4):
        raise ValueError("retained lifetime reference vector is invalid")
    serial = _retained_uint(payload.get("source_serial"), "source serial")
    frame = _retained_uint(state.get("frame"), "snapshot frame", minimum=1)
    cap = _retained_uint(payload.get("capture_cap"), "capture cap", minimum=1, maximum=64)
    if payload.get("overflow") is not False or len(actors) > cap:
        raise ValueError("retained lifetime capture overflow")
    callbacks = state.get("death_callbacks")
    if not isinstance(callbacks, list) or any(not isinstance(row, dict) for row in callbacks):
        raise ValueError("retained lifetime lacks current callback evidence")
    active_refs = {_retained_uint(row.get("ref"), "current callback ref") for row in callbacks}
    seen, proofs = set(), []
    for row in actors:
        if not isinstance(row, dict):
            raise ValueError("retained lifetime row is not typed")
        ref = _retained_uint(row.get("ref"), "ref", minimum=1, maximum=(end-begin)//4-1)
        address = _retained_uint(row.get("bound_address"), "address", minimum=1)
        kind = _retained_uint(row.get("bound_type"), "type", minimum=1, maximum=32351)
        generation = _retained_uint(row.get("bound_generation"), "generation", maximum=255)
        first_frame = _retained_uint(row.get("first_seen_frame"), "first frame", minimum=1, maximum=frame)
        _retained_uint(row.get("first_seen_ms"), "first timestamp", maximum=state["wanted_ms"])
        if ref in seen or type(row.get("retired")) is not bool:
            raise ValueError("duplicate or untyped retained lifetime")
        seen.add(ref)
        if not row["retired"]:
            actor = row.get("actor")
            if (row.get("identity_match") is not True or not isinstance(actor, dict)
                    or any(type(actor.get(key)) is not int for key in
                           ("ref", "address", "type", "generation_byte56"))
                    or (actor.get("ref"), actor.get("address"), actor.get("type"),
                        actor.get("generation_byte56")) != (ref, address, kind, generation)
                    or row.get("retirement") is not None):
                raise ValueError("unproved current retained lifetime")
            continue
        proof = row.get("retirement")
        if (row.get("identity_match") is not False or row.get("actor") is not None
                or row.get("stats") is not None or ref in active_refs
                or not isinstance(proof, dict) or set(proof) != _RETIREMENT_KEYS):
            raise ValueError("retired historical identity cannot supply a current actor")
        for key, value in proof.items():
            _retained_uint(value, "retirement " + key)
        _retained_uint(row.get("current_slot_address"), "current retired slot", minimum=1)
        if ((proof["manager"], proof["ref"], proof["address"], proof["type"],
             proof["generation_byte56"]) != (manager, ref, address, kind, generation)
                or not first_frame <= proof["frame"] <= frame
                or any(proof[key] != value for key, value in _RETIREMENT_PCS.items())
                or proof["lookup_caller_pc"] == 0):
            raise ValueError("retirement source belongs to another lifetime or owner")
        if not (0 < proof["lookup_call_id"] == proof["lookup_enter_serial"]
                < proof["d0_call_id"] == proof["d0_enter_serial"]
                < proof["d0_return_serial"] < proof["lookup_return_serial"] <= serial):
            raise ValueError("retirement lacks complete ordered original calls")
        slot = begin + ref * 4
        if (proof["slot_address"] != slot or proof["slot_value"] != 0
                or row.get("current_slot_address") != slot
                or type(row.get("current_slot_value")) is not int or row["current_slot_value"] != 0):
            raise ValueError("retired lifetime has an unreadable, unrelated or reused slot")
        proofs.append(proof)
    return proofs


def validate_retirement_source_joins(states, source_rows):
    """Join emitted dispositions to complete original source records once."""
    proofs = {}
    for state in states:
        for proof in validate_retained_lifecycles(state):
            key = proof["lookup_call_id"]
            if key in proofs and proofs[key] != proof:
                raise ValueError("retirement proof changed between owning captures")
            proofs[key] = proof
    if not proofs:
        return []
    wanted = {proof[key] for proof in proofs.values() for key in
              ("lookup_enter_serial", "d0_enter_serial", "d0_return_serial", "lookup_return_serial")}
    records = {}
    for row in source_rows:
        if row.get("serial") in wanted:
            if row["serial"] in records:
                raise ValueError("duplicate retirement source serial")
            records[row["serial"]] = row
    if set(records) != wanted:
        raise ValueError("retirement lacks its original source records")
    for proof in proofs.values():
        lookup = records[proof["lookup_enter_serial"]]
        parent = lookup.get("parent_call_id")
        for serial_key, kind, phase, call, ancestor, pc_key, caller_key, args in (
            ("lookup_enter_serial", "lookup_retire", "enter", proof["lookup_call_id"], parent,
             "lookup_source_pc", "lookup_caller_pc", [proof["manager"], proof["ref"]]),
            ("d0_enter_serial", "creature_D0", "enter", proof["d0_call_id"], proof["lookup_call_id"],
             "d0_source_pc", "d0_caller_pc", [proof["address"]]),
            ("d0_return_serial", "creature_D0", "return", proof["d0_call_id"], proof["lookup_call_id"],
             "d0_return_pc", "d0_caller_pc", [proof["address"]]),
            ("lookup_return_serial", "lookup_retire", "return", proof["lookup_call_id"], parent,
             "lookup_return_pc", "lookup_caller_pc", [proof["manager"], proof["ref"]]),
        ):
            row = records[proof[serial_key]]
            if (any(type(row.get(key)) is not int for key in
                    ("serial", "call_id", "parent_call_id", "source_pc", "caller_pc", "frame", "issues"))
                    or row.get("event") != "gameplay_observation" or row.get("kind") != kind
                    or row.get("phase") != phase or row["call_id"] != call
                    or row["parent_call_id"] != ancestor or row["source_pc"] != proof[pc_key]
                    or row["caller_pc"] != proof[caller_key] or row["frame"] != proof["frame"]
                    or row.get("exactframe") is not True or row["issues"] != 0
                    or row.get("args_u32") != args
                    or any(type(value) is not int for value in row["args_u32"])):
                raise ValueError("retirement source call identity/ancestry differs")
        for serial_key, basis in (("lookup_enter_serial", "live_manager_roundtrip"),
                                  ("d0_enter_serial", "deleting_entry_pointer_header")):
            objects = records[proof[serial_key]].get("objects")
            if not isinstance(objects, list) or not objects or not isinstance(objects[0], dict):
                raise ValueError("retirement lacks pre-delete object identity")
            obj = objects[0]
            raw = obj.get("raw_hex")
            length = obj.get("raw_length")
            if (obj.get("available") is not True or type(obj.get("issues")) is not int or obj["issues"] != 0
                    or obj.get("identity_basis") != basis or not isinstance(raw, str)
                    or type(length) is not int or not 57 <= length <= 1280 or len(raw) != length * 2):
                raise ValueError("retirement pre-delete header is unavailable")
            raw = bytes.fromhex(raw)
            if (any(type(obj.get(key)) is not int for key in
                    ("address", "ref", "type", "generation_byte56"))
                    or (obj.get("address"), obj.get("ref"), obj.get("type"), obj.get("generation_byte56")) !=
                    (proof["address"], proof["ref"], proof["type"], proof["generation_byte56"])
                    or struct.unpack_from("<II", raw, 12) != (proof["ref"], proof["type"])
                    or raw[56] != proof["generation_byte56"]):
                raise ValueError("retirement pre-delete lifetime changed")
        objects = records[proof["d0_return_serial"]].get("objects")
        if (not isinstance(objects, list) or not objects or not isinstance(objects[0], dict)
                or objects[0].get("available") is not False
                or type(objects[0].get("issues")) is not int or objects[0]["issues"] != 8
                or any(type(objects[0].get(key)) is not int for key in ("address", "ref", "type"))
                or (objects[0].get("address"), objects[0].get("ref"), objects[0].get("type")) !=
                    (proof["address"], proof["ref"], proof["type"])):
            raise ValueError("deleting return must retain its unavailable receiver sentinel")
    return list(proofs.values())


def validate_capture(directory, ms, steps, previous_frame, context, sample_observation=None, *,
        observers=None, enabled_observers=(), bridge_after_ms=0):
    """One admission convention for static, provisional and final captures."""
    state_path, ppm = directory / f"state-{ms}.json", directory / f"sacred-{ms}.ppm"
    state = json.loads(state_path.read_text())
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 2 or state.get("valid") is not True or state.get("stable_roots") is not True or type(state.get("wanted_ms")) is not int or state["wanted_ms"] != ms:
        raise ValueError(f"native checkpoint {ms} is missing, invalid or from another capture")
    state_context = state.get("oracle_context")
    if (not isinstance(state_context, dict) or state_context != context
            or any(type(state_context.get(key)) is not bool for key in
                ("clock_precision_requested", "corrected_oracle", "original_file_mutated", "clock_epoch_changed"))):
        raise ValueError(f"native checkpoint {ms} lacks matching oracle context; rebuild native_route.so")
    trace_scope = state.get("talk_trace")
    if (trace_scope is not None and (not isinstance(trace_scope, dict)
            or any(type(trace_scope.get(key)) is not bool for key in
                ("requested", "installed", "extra_SDK_queries",
                    "forced_data_state", "original_file_mutated")))):
        raise ValueError(f"native checkpoint {ms} lacks typed TALK observation scope")
    validate_sample_capture(state, sample_observation)
    census, stats = state.get("item_census"), state.get("hero_raw_stats")
    if state.get("qualified") is not True or not isinstance(census, dict) or census.get("complete") is not True:
        raise ValueError(f"native checkpoint {ms} lacks a qualified complete item census")
    validate_retained_lifecycles(state)
    if not isinstance(stats, dict) or any(type(stats.get(key)) is not int for key in ("level", "xp", "currency", "hp_cached", "hp_max", "hp_live")) or type(stats.get("alive_predicate")) is not bool:
        raise ValueError(f"native checkpoint {ms} lacks typed live-HP/progression evidence")
    if type(state.get("actual_ms")) is not int or state["actual_ms"] < ms or type(state.get("frame")) is not int or state["frame"] <= previous_frame:
        raise ValueError(f"native checkpoint {ms} has an invalid presentation timeline")
    counts = state.get("input")
    if not isinstance(counts, dict) or any(type(counts.get(key)) is not int or counts[key] < 0 for key in ("completed_steps", "queued_events", "delivered_events")):
        raise ValueError(f"native checkpoint {ms} lacks typed input delivery evidence")
    required = sum(step["ms"] <= ms for step in steps)
    due = sum(step["ms"] <= state["actual_ms"] for step in steps)
    if not required <= counts["completed_steps"] <= due or counts["queued_events"] != counts["delivered_events"]:
        raise ValueError(f"native checkpoint {ms} contains lost or undrained input")
    if observers is not None:
        validate_observation_selection(state, observers, enabled_observers,
            bridge_after_ms=bridge_after_ms)
    with Image.open(ppm) as image:
        image.load()
        if image.size != (1024, 768) or image.mode != "RGB":
            raise ValueError(f"native image {ms} has the wrong surface")
        png = ppm.with_suffix(".png")
        image.save(png)
    capture = {"shot_ms": ms, "actual_ms": state["actual_ms"], "frame": state["frame"],
        "image": png.name, "image_sha256": sha256(png), "state": state_path.name, "state_sha256": sha256(state_path)}
    if observers is not None:
        capture["observers"] = list(observers)
    scene = state.get("bridge_scene", {})
    if observers is not None and "scene" in observers and scene.get("scene_mode") == "route-checkpoints-v1":
        capture.update(scene_sequence=scene.get("scene_sequence"), scene_role=scene.get("scene_role"),
            roi_world_xyxy=scene.get("roi_world_xyxy"), scene_config_sha256=scene.get("scene_config_sha256"))
    return capture, state


def stop_owned(process):
    if process is None:
        return None
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    return process.wait()


RELAY_MAGIC = 0x4f48524c
RELAY_LINE_LIMIT = 8192
RELAY_QUEUE_LIMIT = 16
RELAY_OPCODES = {name: index for index, name in enumerate(
    ("move", "click", "rclick", "hold", "release", "key", "down", "up", "wheel"), 1)}


def relay_json(text):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate relay JSON key")
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=object_pairs)


def parse_relay_operation(line, enabled_observers):
    if len(line) > RELAY_LINE_LIMIT:
        raise ValueError("relay command exceeds bounded line size")
    value = relay_json(line)
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("relay command requires exactly one operation")
    entry = {"operation": 0, "argument": 0, "observer_mask": 0}
    if set(value) == {"input"} and type(value["input"]) is str:
        relative = script_steps(value["input"])
        if len(relative) > 64:
            raise ValueError("relay input batch exceeds 64 steps")
        entry.update(operation=1, relative_input=relative)
    elif set(value) == {"checkpoint"} and type(value["checkpoint"]) is int and 0 <= value["checkpoint"] <= 2147483647:
        entry.update(operation=2, argument=value["checkpoint"], observers=[])
    elif set(value) == {"observe"}:
        request = value["observe"]
        if (not isinstance(request, dict) or set(request) != {"delay_ms", "channels"}
                or type(request["delay_ms"]) is not int
                or not 0 <= request["delay_ms"] <= 2147483647
                or not isinstance(request["channels"], list) or not request["channels"]
                or any(type(name) is not str or name not in OBSERVER_BITS for name in request["channels"])
                or len(set(request["channels"])) != len(request["channels"])):
            raise ValueError("malformed selective observation request")
        channels = [name for name in OBSERVER_BITS if name in request["channels"]]
        if any(name not in enabled_observers for name in channels):
            raise ValueError("selective observation requests a disabled channel")
        entry.update(operation=4, argument=request["delay_ms"],
            observer_mask=observer_mask(channels), observers=channels)
    elif value == {"finish": True} and type(value["finish"]) is bool:
        entry["operation"] = 3
    else:
        raise ValueError("unknown or malformed relay operation")
    return entry


def validate_observation_ledger(run, *, directory=None):
    """Bind selective capture ownership to initial selection and the native relay journal."""
    if not isinstance(run, dict):
        raise ValueError("observation ledger must be a run object")
    if "observation_protocol" not in run:
        if run.get("scene_capture_config") is not None or run.get("scene_capture_config_sha256") is not None:
            raise ValueError("versioned scene configuration requires selective observation ownership")
        return None
    if run["observation_protocol"] != OBSERVATION_PROTOCOL or run.get("complete") is not True:
        raise ValueError("unsupported or incomplete selective observation ledger")
    enabled = []
    for channel, flag in (("font", "font_trace_requested"), ("scene", "bridge_trace_requested")):
        if type(run.get(flag)) is not bool:
            raise ValueError("selective ledger lacks typed observer permissions")
        if run[flag]:
            enabled.append(channel)
    after = run.get("bridge_after_ms")
    if type(after) is not int or not 0 <= after <= 2147483647:
        raise ValueError("selective ledger lacks a valid scene phase")

    def selections(rows, *, allow_empty=False, streamed=False):
        if (not isinstance(rows, list) or (not allow_empty and not rows)
                or (not streamed and len(rows) > 64)):
            raise ValueError("selective ledger lacks bounded initial/accepted selections")
        result = {}
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {"shot_ms", "observers"}
                    or type(row["shot_ms"]) is not int or not 0 <= row["shot_ms"] <= 2147483647
                    or not isinstance(row["observers"], list)
                    or (result and row["shot_ms"] <= next(reversed(result)))):
                raise ValueError("selective ledger selection timestamps are invalid")
            observer_mask(row["observers"])
            if any(channel not in enabled for channel in row["observers"]):
                raise ValueError("selective ledger requests a disabled observer")
            if "scene" in row["observers"] and row["shot_ms"] < after:
                raise ValueError("selective ledger scene request precedes its phase")
            result[row["shot_ms"]] = list(row["observers"])
        return result

    initial = selections(run.get("initial_observers"), allow_empty=run.get("relay") is True)
    accepted = selections(run.get("accepted_observers"), streamed=run.get("relay") is True)
    shots = run.get("shots_ms")
    if (not isinstance(shots, list) or any(type(ms) is not int for ms in shots)
            or shots != list(accepted) or shots[:len(initial)] != list(initial)
            or any(accepted[ms] != channels for ms, channels in initial.items())):
        raise ValueError("selective ledger does not match its initial/accepted shot prefix")
    for channel, limit in (("font", 31), ("scene", 12)):
        if sum(channel in channels for channels in accepted.values()) > limit:
            raise ValueError("selective ledger exceeds an observer capture budget")
    captures = run.get("captures")
    if not isinstance(captures, list) or len(captures) != len(shots):
        raise ValueError("selective ledger lacks complete captures")
    by_shot, previous_frame = {}, 0
    for ms, capture in zip(shots, captures):
        if (not isinstance(capture, dict) or type(capture.get("shot_ms")) is not int
                or capture["shot_ms"] != ms or not isinstance(capture.get("observers"), list)
                or capture["observers"] != accepted[ms]
                or type(capture.get("frame")) is not int or capture["frame"] <= previous_frame
                or type(capture.get("actual_ms")) is not int or capture["actual_ms"] < ms):
            raise ValueError("selective capture does not match its accepted selection/timeline")
        observer_mask(capture["observers"])
        previous_frame = capture["frame"]
        by_shot[ms] = capture
    scene_config = run.get("scene_capture_config")
    if scene_config is not None:
        _, digest = scene_configuration(scene_config)
        if ("scene" not in enabled or run.get("scene_capture_config_sha256") != digest
                or sum("scene" in channels for channels in accepted.values()) != len(scene_config["checkpoints"])
                or directory is None):
            raise ValueError("scene config/hash/count lacks complete owning selected captures")
    elif run.get("scene_capture_config_sha256") is not None:
        raise ValueError("scene digest lacks explicit authored configuration")
    if directory is not None and run.get("bridge_trace_requested") is True:
        sequence = 0
        for capture in captures:
            path = Path(directory) / capture["state"]
            if sha256(path) != capture["state_sha256"]:
                raise ValueError("scene configuration snapshot hash mismatch")
            state = relay_json(path.read_text(encoding="ascii"))
            if "scene" in capture["observers"]:
                sequence += 1
            validate_scene_capture_configuration(state, scene_config, sequence)
            if scene_config is not None and "scene" in capture["observers"]:
                payload = state["bridge_scene"]
                if any(capture.get(key) != payload.get(key) for key in
                        ("scene_sequence", "scene_role", "roi_world_xyxy", "scene_config_sha256")):
                    raise ValueError("owning capture metadata differs from exact configured source sample")
    if type(run.get("relay", False)) is not bool:
        raise ValueError("selective ledger relay permission is not typed")
    if not run.get("relay", False):
        if accepted != initial or run.get("relay_commands") or run.get("relay_events"):
            raise ValueError("non-relay selective ledger contains dynamic capture requests")
        return accepted
    trace_hash = run.get("relay_trace_sha256")
    if (directory is None or type(trace_hash) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", trace_hash)):
        raise ValueError("selective relay ledger lacks its hash-bound journal")
    trace = Path(directory) / "relay.jsonl"
    if sha256(trace) != trace_hash:
        raise ValueError("selective relay journal hash mismatch")
    events = [relay_json(line) for line in trace.read_text(encoding="ascii").splitlines()]
    if (json.dumps(events, sort_keys=True) != json.dumps(run.get("relay_events"), sort_keys=True)
            or not events or not all(isinstance(row, dict) for row in events)):
        raise ValueError("selective relay journal does not match run evidence")
    prefix = events[0]
    if (prefix.get("event") != "prefix" or prefix.get("observation_protocol") != OBSERVATION_PROTOCOL
            or selections(prefix.get("initial_observers"), allow_empty=True) != initial
            or not isinstance(prefix.get("shots_ms"), list)
            or any(type(ms) is not int for ms in prefix["shots_ms"])
            or prefix["shots_ms"] != list(initial) or not isinstance(prefix.get("input"), list)
            or not isinstance(run.get("input"), list)
            or run["input"][:len(prefix["input"])] != prefix["input"]):
        raise ValueError("selective relay journal has a different initial prefix")
    if (any(not isinstance(step, dict) or type(step.get("ms")) is not int
            or not 0 <= step["ms"] <= 2147483647 for step in run["input"])
            or any(a["ms"] > b["ms"] for a, b in zip(run["input"], run["input"][1:]))):
        raise ValueError("selective relay input timeline is invalid")
    commands = run.get("relay_commands")
    if not isinstance(commands, list) or not all(isinstance(command, dict) for command in commands):
        raise ValueError("selective relay ledger lacks accepted commands")
    requested, transmitted, admitted, acknowledgements, done, validated = [], {}, [], {}, {}, {}
    previous_now, ready = -1, False
    pending_shots = len(initial)
    for index, event in enumerate(events[1:], 1):
        kind = event.get("event")
        if kind == "requested":
            if event.get("request_id") is not None or event.get("status") != "requested" or type(event.get("raw")) is not str:
                raise ValueError("selective relay requested command is malformed")
            requested.append((index, event["raw"]))
        elif kind == "transmission_queued":
            identifier = event.get("request_id")
            if type(identifier) is not int or identifier != len(transmitted) + 1:
                raise ValueError("selective relay transmission identity is invalid")
            transmitted[identifier] = (index, event)
        elif kind == "accepted":
            admitted.append((index, {key: value for key, value in event.items() if key != "event"}))
        elif kind == "native_reply":
            if any(type(event.get(key)) is not int or not 0 <= event[key] <= 0xffffffff
                    for key in ("request_id", "status", "native_now_ms", "value", "detail", "extra")):
                raise ValueError("selective relay native reply has untyped words")
            # Input ACK carries its scheduled base t+1, unlike checkpoint/READY
            # receipt t. Compare receipt clocks, not those distinct wire domains.
            receipt_now = event["native_now_ms"] - (1 if event["status"] == 1 else 0)
            if receipt_now < previous_now:
                raise ValueError("selective relay native reply time moved backwards")
            previous_now = receipt_now
            identifier, status = event["request_id"], event["status"]
            if status == 0:
                if ready or identifier or (event["value"], event["detail"], event["extra"]) != (1024, 64, 64):
                    raise ValueError("selective relay READY is invalid")
                ready = True
            elif not ready:
                raise ValueError("selective relay reply precedes READY")
            elif status == 3:
                ms = event["value"]
                if ms in done:
                    raise ValueError("selective relay capture completion is duplicated")
                done[ms] = (index, event)
                pending_shots -= 1
            elif status in (1, 2, 5):
                if status == 2:
                    pending_shots += 1
                    if pending_shots > 64:
                        raise ValueError("selective relay exceeds pending capture capacity")
                if identifier in acknowledgements:
                    raise ValueError("selective relay acknowledgement is duplicated")
                acknowledgements[identifier] = (index, event)
            else:
                raise ValueError("selective relay journal contains refusal or unknown status")
        elif kind == "checkpoint_validated":
            capture = event.get("capture")
            if (not isinstance(capture, dict) or type(capture.get("shot_ms")) is not int
                    or capture["shot_ms"] in validated or type(event.get("request_id")) is not int
                    or event.get("context") != "provisional"):
                raise ValueError("selective relay capture validation is malformed/duplicated")
            validated[capture["shot_ms"]] = (index, event)
        else:
            raise ValueError("selective relay journal contains an unsupported event")
    if (not ready or [command for _, command in admitted] != commands
            or [raw for _, raw in requested] != [command.get("raw") for command in commands]
            or len(transmitted) != len(commands) or set(acknowledgements) != set(transmitted)):
        raise ValueError("selective relay command admission ledger is incomplete")
    owners = {ms: 0 for ms in initial}
    expected = dict(initial)
    input_count = len(prefix["input"])
    for identifier, command in enumerate(commands, 1):
        if (not isinstance(command, dict) or type(command.get("request_id")) is not int
                or command["request_id"] != identifier or command.get("status") != "accepted"
                or type(command.get("raw")) is not str
                or any(type(command.get(key)) is not int for key in ("operation", "argument", "observer_mask"))):
            raise ValueError("selective relay accepted command identity/words are invalid")
        parsed = parse_relay_operation(command["raw"].encode("utf-8"), enabled)
        if any(command.get(key) != value for key, value in parsed.items()):
            raise ValueError("selective relay accepted operation differs from its raw request")
        sent_index, sent = transmitted[identifier]
        ack_index, ack = acknowledgements[identifier]
        admitted_index = admitted[identifier - 1][0]
        if (not requested[identifier - 1][0] < sent_index < ack_index < admitted_index
                or (identifier > 1 and sent_index <= admitted[identifier - 2][0])
                or any(type(sent.get(key)) is not int or sent[key] != command[key]
                    for key in ("operation", "argument", "observer_mask"))):
            raise ValueError("selective relay transmission/ACK ownership differs")
        operation = parsed["operation"]
        if operation in (2, 4):
            wanted = command.get("wanted_ms")
            if (type(wanted) is not int or wanted != ack["native_now_ms"] + 1 + parsed["argument"]
                    or (expected and wanted <= next(reversed(expected))) or wanted > 2147483647
                    or (input_count and wanted <= run["input"][input_count - 1]["ms"])
                    or ack["status"] != 2 or ack["value"] != wanted
                    or ack["detail"] != len(expected) + 1 or ack["extra"] != parsed["observer_mask"]):
                raise ValueError("selective relay capture ACK does not bind wanted/mask")
            observer_mask(command.get("observers"))
            expected[wanted] = list(parsed["observers"])
            owners[wanted] = identifier
        elif operation == 1:
            if (ack["status"] != 1 or ack["value"] != input_count
                    or ack["detail"] != len(parsed["relative_input"])
                    or ack["extra"] != input_count + ack["detail"]):
                raise ValueError("selective relay input ACK operation/counters mismatch")
            absolute = [{**step, "ms": ack["native_now_ms"] + step["ms"]}
                for step in parsed["relative_input"]]
            if (type(command.get("native_base_ms")) is not int
                    or command["native_base_ms"] != ack["native_now_ms"]
                    or command.get("absolute_input") != absolute
                    or run["input"][input_count:ack["extra"]] != absolute):
                raise ValueError("selective relay input request differs from accepted native scheduling")
            input_count = ack["extra"]
        elif (ack["status"] != 5 or ack["extra"] != 0 or identifier != len(commands)
                or ack["value"] != input_count or ack["detail"] != len(expected)
                or set(done) != set(expected) or any(position >= ack_index for position, _ in done.values())):
            raise ValueError("selective relay FINISH ACK operation/completion mismatch")
    if input_count != len(run["input"]) or expected != accepted or set(done) != set(shots) or set(validated) != set(shots):
        raise ValueError("selective relay selections/completions do not match requested captures")
    for ms in shots:
        done_index, completion = done[ms]
        validated_index, validation = validated[ms]
        capture = by_shot[ms]
        state_name, state_hash = capture.get("state"), capture.get("state_sha256")
        if (state_name != f"state-{ms}.json" or type(state_hash) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", state_hash)
                or sha256(Path(directory) / state_name) != state_hash):
            raise ValueError("selective relay capture lacks its hash-bound owning snapshot")
        state = relay_json((Path(directory) / state_name).read_text(encoding="ascii"))
        counts = state.get("input") if isinstance(state, dict) else None
        if (not isinstance(state, dict) or not isinstance(counts, dict)
                or any(type(state.get(key)) is not int for key in ("wanted_ms", "actual_ms", "frame"))
                or state["wanted_ms"] != ms or state["actual_ms"] != capture["actual_ms"]
                or state["frame"] != capture["frame"]
                or type(counts.get("completed_steps")) is not int
                or counts["completed_steps"] != completion["extra"]):
            raise ValueError("selective relay DONE does not bind its snapshot time/frame/completed input")
        if (completion["request_id"] != owners[ms] or completion["detail"] != capture["frame"]
                or completion["native_now_ms"] < capture["actual_ms"]
                or validation["request_id"] != owners[ms]
                or any(validation["capture"].get(key) != capture.get(key) for key in
                    ("shot_ms", "actual_ms", "frame", "image", "image_sha256", "state", "state_sha256", "observers"))
                or any(type(validation["capture"].get(key)) is not int for key in ("shot_ms", "frame", "actual_ms"))
                or validated_index <= done_index
                or (owners[ms] and done_index <= acknowledgements[owners[ms]][0])):
            raise ValueError("selective relay capture has a different DONE/selection owner")
    return accepted


class RelaySession:
    """Bounded host endpoint; native replies alone admit receipt timestamps."""

    def __init__(self, directory, steps, shots, deadline_ms, corrected, *,
            enabled_observers=(), shot_observers=None, bridge_after_ms=0, scene_config=None):
        self.directory, self.steps, self.shots = directory, steps, shots
        self.deadline_ms, self.corrected = deadline_ms, corrected
        observer_mask(enabled_observers)
        self.enabled_observers = tuple(enabled_observers)
        self.bridge_after_ms = bridge_after_ms
        self.scene_config = scene_config
        if scene_config is not None:
            scene_configuration(scene_config)
        if shot_observers is not None and not isinstance(shot_observers, dict):
            raise ValueError("initial observer selection must map shot timestamps to channels")
        selection = {ms: [] for ms in shots} if shot_observers is None else shot_observers
        if set(selection) != set(shots) or any(type(ms) is not int for ms in selection):
            raise ValueError("initial observer selection does not match shots")
        self.shot_observers = {}
        for ms, channels in selection.items():
            observer_mask(channels)
            self.shot_observers[ms] = list(channels)
            if any(channel not in self.enabled_observers for channel in channels):
                raise ValueError("initial capture requests a disabled observer")
            if "scene" in channels and ms < bridge_after_ms:
                raise ValueError("initial scene observation precedes its declared phase")
        if (sum("font" in channels for channels in self.shot_observers.values()) > 31
                or sum("scene" in channels for channels in self.shot_observers.values()) > 12):
            raise ValueError("initial observer selection exceeds capture budget")
        if scene_config is not None and sum("scene" in channels for channels in self.shot_observers.values()) > len(scene_config["checkpoints"]):
            raise ValueError("initial scene selection exceeds configured windows")
        self.request_read = self.request_write = self.ack_read = self.ack_write = None
        self.commands, self.captures, self.events = [], [], []
        self.completed_shots, self.shot_ids = set(), {ms: 0 for ms in shots}
        self.pending = None
        self.next_id = 1
        self.ready = self.finished = False
        self.outgoing, self.incoming = bytearray(), bytearray()
        self.hello_timeout = 10
        self.journal = None
        try:
            self.request_read, self.request_write = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
            self.ack_read, self.ack_write = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
            self.journal = (directory / "relay.jsonl").open("x", encoding="ascii")
            self.record("prefix", input=list(steps), shots_ms=list(shots),
                observation_protocol=OBSERVATION_PROTOCOL,
                initial_observers=[{"shot_ms": ms, "observers": self.shot_observers[ms]} for ms in shots])
        except BaseException:
            self.close()
            raise

    def record(self, event, **values):
        row = {"event": event, **values}
        self.events.append(row)
        self.journal.write(json.dumps(row, ensure_ascii=True) + "\n")
        self.journal.flush()

    def progress(self, event, **values):
        print(json.dumps({"event": event, **values}, ensure_ascii=True), flush=True)

    def environment(self):
        return {"SACRED_RELAY_FD": str(self.request_read),
            "SACRED_RELAY_ACK_FD": str(self.ack_write),
            "SACRED_RELAY_DEADLINE_MS": str(self.deadline_ms)}

    def release_game_ends(self):
        for name in ("request_read", "ack_write"):
            fd = getattr(self, name)
            if fd is not None:
                os.close(fd)
                setattr(self, name, None)

    def close(self):
        for name in ("request_read", "request_write", "ack_read", "ack_write"):
            fd = getattr(self, name)
            if fd is not None:
                os.close(fd)
                setattr(self, name, None)
        if self.journal is not None:
            self.journal.close()
            self.journal = None

    def command(self, line):
        self.transmit(self.admit(line))

    def admit(self, line):
        entry = {"request_id": None, "raw": line[:RELAY_LINE_LIMIT].decode("utf-8", errors="replace"),
            "status": "requested"}
        self.commands.append(entry)
        self.record("requested", **entry)
        try:
            entry.update(parse_relay_operation(line, self.enabled_observers))
            return entry
        except (ValueError, TypeError, UnicodeError, struct.error) as error:
            entry.update(status="rejected", error=str(error))
            self.record("rejected", **entry)
            raise ValueError(str(error)) from error

    def transmit(self, entry):
        if not self.ready or self.pending is not None or self.finished:
            entry.update(status="rejected", error="relay endpoint is not ready for another request")
            self.record("rejected", **entry)
            raise ValueError(entry["error"])
        if entry["operation"] == 3 and not self.shots:
            entry.update(status="rejected", error="FINISH requires at least one guarded capture")
            self.record("rejected", **entry)
            raise ValueError(entry["error"])
        channels = entry.get("observers", [])
        if any(name not in self.enabled_observers for name in channels):
            raise ValueError("selective observation requests a disabled channel")
        for name, limit in (("font", 31), ("scene", 12)):
            if name in channels and sum(name in selected for selected in self.shot_observers.values()) >= limit:
                entry.update(status="rejected", error=f"{name} observation capture budget exhausted")
                self.record("rejected", **entry)
                raise ValueError(entry["error"])
        if (self.scene_config is not None and "scene" in channels
                and sum("scene" in selected for selected in self.shot_observers.values()) >= len(self.scene_config["checkpoints"])):
            entry.update(status="rejected", error="authored scene windows exhausted")
            self.record("rejected", **entry)
            raise ValueError(entry["error"])
        relative = entry.get("relative_input", [])
        payload = b"".join(struct.pack("<Iiii", step["ms"], RELAY_OPCODES[step["action"]],
            *(step["args"] + [0, 0])[:2]) for step in relative)
        entry["request_id"] = self.next_id
        self.outgoing.extend(struct.pack("<6I", RELAY_MAGIC, 1, self.next_id,
            entry["operation"], entry["argument"],
            entry["observer_mask"] if entry["operation"] == 4 else len(relative)) + payload)
        self.next_id += 1
        self.pending = entry
        self.record("transmission_queued", request_id=entry["request_id"],
            operation=entry["operation"], argument=entry["argument"],
            observer_mask=entry["observer_mask"])

    def flush(self):
        if self.outgoing:
            try:
                count = os.write(self.request_write, self.outgoing)
            except BlockingIOError:
                return
            del self.outgoing[:count]

    def read_replies(self):
        try:
            data = os.read(self.ack_read, 4096)
        except BlockingIOError:
            return
        if not data:
            raise ValueError("native relay reply EOF/truncated channel")
        self.incoming.extend(data)
        while len(self.incoming) >= 32:
            reply = struct.unpack("<8I", self.incoming[:32])
            del self.incoming[:32]
            self.accept_reply(reply)

    def accept_reply(self, reply):
        magic, version, request_id, status, now, value, detail, extra = reply
        self.record("native_reply", request_id=request_id, status=status, native_now_ms=now,
            value=value, detail=detail, extra=extra)
        if magic != RELAY_MAGIC or version != 1 or now >= self.deadline_ms:
            raise ValueError("invalid native relay reply header/timeline")
        if status == 0:
            if self.ready or request_id or (value, detail, extra) != (1024, 64, 64):
                raise ValueError("invalid/duplicate native relay READY")
            self.ready = True
            self.progress("ready", context="provisional", native_now_ms=now)
            return
        if not self.ready:
            raise ValueError("native reply before READY")
        if status == 3:
            if value not in self.shot_ids or self.shot_ids[value] != request_id or value in self.completed_shots:
                raise ValueError("unrequested/duplicate native checkpoint notification")
            # The complete clock log is only admitted after shutdown. Match the
            # requested state context now, without claiming final provenance.
            context = {"mode": "corrected-clock-precision" if self.corrected else "unmodified",
                "clock_precision_requested": self.corrected, "corrected_oracle": self.corrected,
                "original_file_mutated": False, "clock_epoch_changed": False,
                "game_owned_targets": ["0x83d03d0", "0x83d03fc"] if self.corrected else []}
            if not self.corrected and (self.directory / "clock-correction.jsonl").exists():
                raise ValueError("unrequested live clock correction evidence")
            previous = self.captures[-1]["frame"] if self.captures else -1
            capture, state = validate_capture(self.directory, value, self.steps, previous, context,
                observers=self.shot_observers[value], enabled_observers=self.enabled_observers,
                bridge_after_ms=self.bridge_after_ms)
            scene_sequence = None
            if self.scene_config is not None and "scene" in self.shot_observers[value]:
                scene_sequence = 1 + sum("scene" in row["observers"] for row in self.captures)
            validate_scene_capture_configuration(state, self.scene_config, scene_sequence)
            if state["actual_ms"] > now or state["frame"] != detail or state["input"]["completed_steps"] != extra:
                raise ValueError("native DONE does not match checkpoint state")
            position = state.get("hero", {}).get("position")
            if not isinstance(position, dict) or any(type(position.get(key)) is not int for key in ("world_x", "world_y", "cell_x", "cell_y")):
                raise ValueError("native checkpoint lacks typed hero position")
            self.completed_shots.add(value)
            self.captures.append(capture)
            self.record("checkpoint_validated", request_id=request_id, context="provisional", capture=capture)
            self.progress("checkpoint", request_id=request_id, context="provisional",
                image=str(self.directory / capture["image"]), wanted_ms=value,
                hero_position=position, hero_hp=state["hero_raw_stats"]["hp_live"])
            return
        entry = self.pending
        if entry is None or entry["request_id"] != request_id:
            raise ValueError("unsolicited or mismatched native relay acknowledgement")
        if status == 4:
            entry.update(status="rejected", native_error=value, offending_index=detail)
            self.record("rejected", **entry)
            raise ValueError(f"native relay refused request {request_id}: reason {value}, index {detail}")
        operation = entry["operation"]
        if operation == 1 and status == 1:
            relative = entry["relative_input"]
            if value != len(self.steps) or detail != len(relative) or extra != value + detail:
                raise ValueError("native input acceptance counters mismatch")
            absolute = [{**step, "ms": now + step["ms"]} for step in relative]
            if any(step["ms"] >= self.deadline_ms or step["ms"] > 2147483647 for step in absolute) or absolute[0]["ms"] < self.steps[-1]["ms"]:
                raise ValueError("native input acceptance timeline mismatch")
            self.steps.extend(absolute)
            entry["absolute_input"] = absolute
            entry["native_base_ms"] = now
        elif operation in (2, 4) and status == 2:
            if (value != now + 1 + entry["argument"] or detail != len(self.shots) + 1
                    or extra != entry["observer_mask"] or value >= self.deadline_ms
                    or (self.shots and value <= self.shots[-1])
                    or value <= self.steps[-1]["ms"]
                    or ("scene" in entry["observers"] and value < self.bridge_after_ms)):
                raise ValueError("native checkpoint acceptance timeline/counters/mask mismatch")
            self.shot_observers[value] = list(entry["observers"])
            self.shots.append(value)
            self.shot_ids[value] = request_id
            entry["wanted_ms"] = value
        elif operation == 3 and status == 5:
            if value != len(self.steps) or detail != len(self.shots) or extra or self.completed_shots != set(self.shots) or self.outgoing:
                raise ValueError("native FINISH lacks complete input/checkpoint proof")
            self.finished = True
        else:
            raise ValueError("native relay acknowledgement operation/status mismatch")
        entry["status"] = "accepted"
        self.pending = None
        self.record("accepted", **entry)
        self.progress("accepted", **entry)

    def run(self, process, stdin_fd, *, provider_capture=None):
        started = time.monotonic()
        stdin_buffer, queue = bytearray(), []
        provider_report = None
        try:
            while not self.finished:
                elapsed = time.monotonic() - started
                if elapsed >= self.deadline_ms / 1000:
                    if not self.ready or self.pending or self.outgoing or stdin_buffer or queue:
                        raise ValueError("relay deadline with unproven commands or missing READY")
                    return None, True
                if not self.ready and elapsed >= self.hello_timeout:
                    raise ValueError("native relay READY timeout; stale or unrequested library")
                if process.poll() is not None:
                    raise ValueError("owned oracle exited before relay finish/deadline")
                if queue and self.ready and self.pending is None:
                    self.transmit(queue.pop(0))
                readable, writable, _ = select.select([stdin_fd, self.ack_read],
                    [self.request_write] if self.outgoing else [], [], min(0.1, self.deadline_ms / 1000 - elapsed))
                if writable:
                    self.flush()
                if self.ack_read in readable:
                    self.read_replies()
                if provider_capture is not None and self.captures and provider_report is None:
                    if len(self.captures) != 1 or self.finished:
                        raise ValueError("provider metadata requires exactly one validated capture before FINISH")
                    collector, config = provider_capture
                    provider_report = collector.collect_owned(process.pid, config["executable"],
                        config["imports"], started + self.deadline_ms / 1000, context=config.get("context"))
                    provider_report["capture"] = self.captures[0]
                    with (self.directory / "provider-metadata.json").open("x") as stream:
                        json.dump(provider_report, stream, indent=2)
                        stream.write("\n")
                if self.finished:
                    if queue or stdin_buffer:
                        raise ValueError("relay commands after FINISH")
                    break
                if stdin_fd in readable:
                    chunk = os.read(stdin_fd, 4096)
                    if not chunk:
                        raise ValueError("relay stdin EOF before accepted FINISH")
                    stdin_buffer.extend(chunk)
                    while b"\n" in stdin_buffer:
                        line, _, remaining = stdin_buffer.partition(b"\n")
                        stdin_buffer = bytearray(remaining)
                        entry = self.admit(bytes(line))
                        if provider_capture is not None and entry["operation"] != 3:
                            raise ValueError("provider acquisition accepts only FINISH after its fixed startup inputs")
                        queue.append(entry)
                        if len(queue) > RELAY_QUEUE_LIMIT:
                            raise ValueError("relay stdin queue capacity exceeded")
                    if len(stdin_buffer) > RELAY_LINE_LIMIT:
                        self.admit(bytes(stdin_buffer))
            return None, False
        except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            reason = str(error) or "relay interrupted"
            for entry in self.commands:
                if entry["status"] == "requested":
                    entry.update(status="rejected", error=reason)
                    self.record("rejected", **entry)
            self.record("session_error", error=reason, buffered_bytes=len(stdin_buffer), queued_lines=len(queue))
            self.progress("error", error=reason, complete=False)
            return reason, False


def measure_runtime_content(install, output, private_home, private_tmp):
    supplied = os.environ.get("OPENHEILIG_CONTENT_MEASURER")
    if not supplied and TOOLS_ROOT.parent.name != "m001-oracle":
        raise ValueError("set OPENHEILIG_CONTENT_MEASURER to an owned content measurement script")
    script = Path(supplied or TOOLS_ROOT.parents[2] / "evidence/milestone-0.0.1-qualification/reverse/measure_runtime_content.gd").resolve(strict=True)
    engine = TOOLS_ROOT.parent / "engine"
    if not script.is_file() or script.suffix != ".gd" or not (engine / "project.godot").is_file():
        raise ValueError("runtime content measurement requires a Godot script and sibling engine checkout")
    environment = dict(os.environ, HOME=str(private_home), TMPDIR=str(private_tmp))
    environment.pop("LD_PRELOAD", None)
    try:
        version = subprocess.check_output(["godot", "--version"], env=environment, text=True, timeout=10).strip()
        if version != "4.8.stable" and not version.startswith("4.8.stable."):
            raise ValueError(f"Godot 4.8 stable required; found {version}")
        result = subprocess.run(["godot", "--headless", "--path", str(engine),
            "--script", str(script), "--", str(install), str(output)],
            env=environment, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as error:
        raise ValueError("mounted content measurement exceeded its owned deadline") from error
    if result.returncode:
        raise ValueError("mounted content measurement failed: " + result.stderr.strip())
    measurement = json.loads(output.read_text())
    identity, encoded = measurement.get("identity"), measurement.get("contract_json")
    if (not isinstance(identity, dict) or identity.get("policy") != "whole-file-data-v1"
            or not isinstance(encoded, str)
            or hashlib.sha256(encoded.encode("utf-8")).hexdigest() != identity.get("sha256")
            or measurement.get("install_root") != str(install)):
        raise ValueError("mounted content lacks canonical measured identity")
    return measurement


def check_capture_space(out, duration, frames, trace, bridge):
    # Admission estimate, not a recorder limit. Never drop observations.
    parent = out.parent
    while not parent.exists():
        parent = parent.parent
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("capture needs a finite positive duration")
    mib = 256 + 6 * frames + (math.ceil(duration) * 32 if trace else 0)
    if bridge:
        mib += 12 * 128
    if shutil.disk_usage(parent).free < (4096 + mib) * 1048576:
        raise ValueError(f"insufficient space for whole capture ({mib} MiB estimate plus 4 GiB reserve)")


def frame_clock_summary(path, receipts):
    first, last = min(receipts), max(receipts)
    previous = None
    frame_gaps = tick_gaps = resets = count = 0
    matched = set()
    with path.open(encoding="ascii") as stream:
        for line in stream:
            fields = line.rstrip("\n").split("\t")
            if len(fields) != 8 or any(not value.isdecimal() for value in fields):
                raise ValueError("malformed native frame clock row")
            frame, at, tick, stamp, elapsed, completed, queued, drained = map(int, fields)
            if not frame or not stamp or drained > queued or tick >= 2**32:
                raise ValueError("invalid native frame clock operands")
            if frame < first or frame > last:
                continue
            count += 1
            if previous is not None:
                old_frame, old_at, old_tick, old_stamp, old_counts = previous
                if frame <= old_frame or at < old_at or stamp < old_stamp \
                        or any(a < b for a, b in zip((completed, queued, drained), old_counts)):
                    raise ValueError("native frame clock or input receipts moved backward")
                frame_gaps += frame - old_frame - 1
                if tick < old_tick:
                    resets += 1
                elif tick == old_tick and stamp != old_stamp:
                    raise ValueError("unchanged native update counter emitted a new timestamp")
                elif tick == old_tick + 1 and stamp - old_stamp != elapsed:
                    raise ValueError("native frame clock interval disagrees with consecutive timestamps")
                elif tick > old_tick + 1:
                    tick_gaps += tick - old_tick - 1
            previous = frame, at, tick, stamp, (completed, queued, drained)
            if frame in receipts:
                if receipts[frame] != (at, completed, queued, drained):
                    raise ValueError("native frame clock does not join its checkpoint input receipt")
                matched.add(frame)
    if matched != receipts.keys():
        raise ValueError("native frame clock is missing a checkpoint")
    return {"file": path.name, "sha256": sha256(path), "first_frame": first,
            "last_frame": last, "rows": count, "missing_presented_frames": frame_gaps,
            "unobserved_updates": tick_gaps, "counter_resets": resets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, required=True)
    parser.add_argument("--preload-dir", type=Path, required=True, help="private rebuilt autopilot.so and native_route.so")
    parser.add_argument("--output", type=Path, required=True, help="new private directory outside install/source")
    parser.add_argument("--input-file", type=Path, required=True, help="authored semicolon-separated native input")
    parser.add_argument("--shots", required=True, help="increasing process milliseconds; empty only with --relay for source-driven first capture")
    parser.add_argument("--font-shots", default="", help="canonical initial --shots subset requesting font windows")
    parser.add_argument("--scene-shots", default="", help="canonical initial --shots subset requesting scene samples")
    parser.add_argument("--duration", type=float, required=True, help="owned process deadline, seconds")
    parser.add_argument("--profile-source", type=Path, help="clone a previous private home/.lgp/sacred profile for restart/load")
    parser.add_argument("--correct-clock-precision", action="store_true",
        help="explicitly enable the guarded private game-owned pause precision correction")
    parser.add_argument("--trace-talk", action="store_true",
        help="explicitly enable byte-bound game-owned TALK/request/promotion observation hooks")
    parser.add_argument("--trace-samples", action="store_true",
        help="explicitly observe bounded game-owned body draw output without SDK queries")
    parser.add_argument("--trace-navigation", action="store_true",
        help="observe source-owned pointer/pan/goal calls without additional getters")
    parser.add_argument("--trace-gameplay", action="store_true",
        help="observe source-owned art/healing/damage/item/save calls without state writes")
    parser.add_argument("--trace-cursor", action="store_true",
        help="observe source-owned cursor/grid/item context without additional getters")
    parser.add_argument("--trace-font", action="store_true",
        help="observe original font/text/glyph call inputs and outputs without provider inspection")
    parser.add_argument("--trace-bootstrap", action="store_true",
        help="observe original startup resolver lifecycle and capability output words")
    parser.add_argument("--trace-bridge", action="store_true",
        help="request bounded exact-next-frame bridge scene samples for captures")
    parser.add_argument("--bind-runtime-inputs", action="store_true",
        help="bind existing measured mounted data/settings provenance without bridge sampling")
    parser.add_argument("--bridge-after-ms", type=int, default=0,
        help="declared process-time lower bound for bridge scene capture requests")
    parser.add_argument("--scene-config", type=Path,
        help="preauthored route-checkpoints-v1 JSON with ordered role/ROI windows; no implicit bridge goals")
    parser.add_argument("--relay", action="store_true",
        help="opt in to bounded stdin JSON input/checkpoint/finish commands; progress is provisional")
    parser.add_argument("--mouse-hold-max-ms", type=int,
        help="owned synthetic left-hold shadow ceiling in milliseconds, 1..3600000; no key/right-button change")
    parser.add_argument("--provider-config", type=Path,
        help="permit-bound read-only provider metadata; dedicated caller owns once-only authorization")
    parser.add_argument("--writer-probe", type=Path,
        help="permit-bound passive writer config; consolidated caller owns the once-only source authorization")
    parser.add_argument("--frame-clock", action="store_true", help="retain guarded native clock samples at each presented frame")
    args = parser.parse_args()
    if args.mouse_hold_max_ms is not None and not 1 <= args.mouse_hold_max_ms <= 3600000:
        raise ValueError("owned mouse hold ceiling must be 1..3600000 milliseconds")
    bind_runtime_inputs = args.trace_bridge or args.bind_runtime_inputs
    scene_config = None
    if args.scene_config is not None:
        if not args.trace_bridge:
            raise ValueError("--scene-config requires --trace-bridge")
        scene_config = relay_json(args.scene_config.read_text(encoding="ascii"))
        scene_wire, scene_digest = scene_configuration(scene_config)
    if args.trace_font and not args.trace_cursor:
        raise ValueError("font source observation requires its shared cursor texture owner")
    if args.bridge_after_ms < 0 or (args.bridge_after_ms and not args.trace_bridge):
        raise ValueError("bridge phase start must be nonnegative and explicitly requested")
    install, preloads, out = (path.resolve() for path in (args.install, args.preload_dir, args.output))
    if out.exists() or out.is_relative_to(install) or out.is_relative_to(TOOLS_ROOT):
        raise ValueError("output must be new and outside the installation and source checkout")
    launcher, executable = install / "play.sh", install / "sacred"
    if not launcher.is_file() or not os.access(launcher, os.X_OK) or not executable.is_file():
        raise ValueError("the owned install must supply executable play.sh and sacred")
    if sha256(executable) != LIVE_SHA256:
        raise ValueError("native observer offsets refuse this executable SHA256")
    libraries = [preloads / name for name in ("autopilot.so", "native_route.so")]
    provider_capture = None
    if args.provider_config is not None:
        if (not args.relay or not args.bind_runtime_inputs or not args.correct_clock_precision or
                args.duration != 30 or args.shots != "24250" or args.writer_probe is not None or
                any((args.trace_talk, args.trace_samples, args.trace_navigation, args.trace_gameplay,
                     args.trace_cursor, args.trace_font, args.trace_bootstrap, args.trace_bridge))):
            raise ValueError("provider acquisition requires the fixed startup-only relay/capture scope")
        provider_spec = importlib.util.spec_from_file_location("owned_provider_metadata",
            Path(__file__).with_name("native_provider_metadata.py"))
        provider_module = importlib.util.module_from_spec(provider_spec)
        provider_spec.loader.exec_module(provider_module)
        provider_config = provider_module.load_config(args.provider_config)
        if Path(provider_config["executable"]["path"]).resolve() != executable:
            raise ValueError("provider configuration executable differs from owned installation")
        if script_steps(args.input_file.read_text()) != script_steps(
                "6000 click 512 287; 12000 click 228 400; 16000 click 605 715"):
            raise ValueError("provider acquisition startup inputs differ")
        provider_capture = (provider_module, provider_config)
    if args.trace_bridge:
        if not args.trace_navigation or not args.trace_samples:
            raise ValueError("bridge scene captures require source-bound navigation and body-output observation")
        libraries.append(preloads / "bridge_scene_probe.so")
    if any(not path.is_file() for path in libraries):
        raise ValueError("requested private rebuilt preload libraries are required")
    writer_watch = writer_config = None
    if args.writer_probe is not None:
        spec = importlib.util.spec_from_file_location("owned_native_writer_watch",
            Path(__file__).with_name("native_writer_watch.py"))
        writer_watch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(writer_watch)
        writer_config = writer_watch.load_config(args.writer_probe)
        if (not args.relay or not args.trace_navigation or not args.trace_gameplay or
                writer_watch.bound_file(writer_config["executable"]) != executable or
                writer_watch.bound_file(writer_config["observer"]) != preloads / "native_route.so" or
                writer_watch.private_path(writer_config["output"]) != out):
            raise ValueError("writer probe must retain this exact relay, observer, executable and output")
    text = args.input_file.read_text(encoding="ascii")
    steps = script_steps(text)
    if args.shots == "" and args.relay:
        shots = []
    else:
        if not re.fullmatch(r"[0-9]+(,[0-9]+)*", args.shots):
            raise ValueError("shots must be a comma-separated integer list")
        shots = [int(value) for value in args.shots.split(",")]
        if not 0 < len(shots) <= 64 or any(ms > 2147483647 for ms in shots) or any(a >= b for a, b in zip(shots, shots[1:])):
            raise ValueError("shots must be unique, increasing native timestamps (at most 64)")
    shot_observers = initial_observer_selection(shots, args.font_shots, args.scene_shots,
        font_enabled=args.trace_font, scene_enabled=args.trace_bridge,
        bridge_after_ms=args.bridge_after_ms)
    if scene_config is not None:
        scene_count = sum("scene" in channels for channels in shot_observers.values())
        if scene_count > len(scene_config["checkpoints"]) or (not args.relay and scene_count != len(scene_config["checkpoints"])):
            raise ValueError("selected scenes must consume the authored windows exactly, without raising caps")
    initial_observers = [{"shot_ms": ms, "observers": list(shot_observers[ms])} for ms in shots]
    enabled_observers = [name for name, enabled in (("font", args.trace_font),
        ("scene", args.trace_bridge)) if enabled]
    last_initial_shot = shots[-1] if shots else 0
    if not math.isfinite(args.duration) or args.duration <= max(last_initial_shot, steps[-1]["ms"]) / 1000:
        raise ValueError("deadline must follow every requested input and capture")
    if shots and last_initial_shot < steps[-1]["ms"]:
        raise ValueError("final guarded capture must follow every declared input")
    if args.relay and not 0 < args.duration * 1000 <= 2147483647:
        raise ValueError("relay deadline must fit a positive signed native millisecond timestamp")
    profile = None
    if args.profile_source:
        profile = (args.profile_source / ".lgp" / "sacred").resolve()
        if not profile.is_dir() or not (profile / "settings.cfg").is_file():
            raise ValueError("profile-source must be an existing private oracle home")
        if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in profile.rglob("*")):
            raise ValueError("restart profile must contain only private regular files and directories")
        if out.is_relative_to(profile):
            raise ValueError("output must not be inside the source profile")
    if bind_runtime_inputs and profile is None:
        raise ValueError("runtime input binding requires the retained frozen settings profile")
    if not shutil.which("Xvfb"):
        raise ValueError("Xvfb is required")

    check_capture_space(out, args.duration, 64 if args.relay else len(shots),
                        any(value for key, value in vars(args).items() if key.startswith('trace_')),
                        args.trace_bridge)
    out.mkdir(parents=True, mode=0o700)
    home, private_tmp = out / "home", out / "runtime-tmp"
    home.mkdir(mode=0o700)
    private_tmp.mkdir(mode=0o700)
    bridge_out = out / "bridge-scenes"
    if args.trace_bridge:
        bridge_out.mkdir(mode=0o700)
    if profile:
        (home / ".lgp").mkdir(mode=0o700)
        subprocess.run(["/usr/bin/cp", "-a", "--reflink=auto", "--", str(profile),
                        str(home / ".lgp" / "sacred")], check=True)
    run_id = uuid.uuid4().hex
    content_before = None
    input_settings_sha256 = None
    measurement_home = out / "measurement-home"
    if bind_runtime_inputs:
        measurement_home.mkdir(mode=0o700)
        shutil.copyfile(home / ".lgp" / "sacred" / "settings.cfg", out / "input-settings.cfg")
        input_settings_sha256 = sha256(out / "input-settings.cfg")
        content_before = measure_runtime_content(install, out / "content-before.json",
            measurement_home, private_tmp)
    # Remove inherited test/alternate-binary/mutating observer switches. The
    # install launcher supplies its normal xshim/GL stack; add only our observers.
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("SACRED_", "XSHIM_", "BRIDGE_SCENE"))}
    environment.pop("LD_PRELOAD", None)
    environment.pop("SDL_VIDEODRIVER", None)
    environment.pop("XAUTHORITY", None)
    environment.update(HOME=str(home), TMPDIR=str(private_tmp), LC_ALL="C", TZ="UTC",
        SACRED_ORACLE_HOME=str(home), SACRED_ROUTE_DIR=str(out), SACRED_SHOT_DIR=str(out),
        SACRED_PRELOAD=":".join(str(path) for path in libraries),
        SACRED_AUTO="; ".join(f"{step['ms']} {step['action']}" + "".join(f" {arg}" for arg in step["args"]) for step in steps),
        SACRED_SHOT=",".join(str(ms) for ms in shots),
        SACRED_SHOT_OBSERVERS=",".join(str(observer_mask(shot_observers[ms])) for ms in shots),
        SACRED_INPUT_LOG=str(out / "input.tsv"))
    if args.mouse_hold_max_ms is not None:
        environment["SACRED_MOUSE_HOLD_MAX_MS"] = str(args.mouse_hold_max_ms)
    if args.correct_clock_precision:
        environment["SACRED_ORACLE_CLOCK_PRECISION"] = "1"
    if args.trace_talk:
        environment["SACRED_ROUTE_TALK_TRACE"] = "1"
    if args.trace_samples:
        environment["SACRED_ROUTE_SAMPLE_TRACE"] = "1"
    if args.trace_navigation:
        environment["SACRED_ROUTE_NAV_TRACE"] = "1"
    if args.trace_gameplay:
        environment["SACRED_ROUTE_GAMEPLAY_TRACE"] = "1"
    if args.trace_cursor:
        environment["SACRED_ROUTE_CURSOR_TRACE"] = "1"
    if args.trace_font:
        environment.update(SACRED_ROUTE_FONT_TRACE="1", SACRED_ROUTE_FONT_FRAMES="1")
    if args.trace_bootstrap:
        environment["SACRED_ROUTE_BOOTSTRAP_TRACE"] = "1"
    if args.trace_bridge:
        environment.update(BRIDGE_SCENE="1", BRIDGE_SCENE_OUT=str(bridge_out),
            BRIDGE_SCENE_AFTER_MS=str(args.bridge_after_ms))
        if scene_config is not None:
            environment["BRIDGE_SCENE_CONFIG"] = scene_wire
    if bind_runtime_inputs:
        environment.update(SACRED_RUN_ID=run_id,
            SACRED_CONTENT_SHA256=content_before["identity"]["sha256"],
            SACRED_INPUT_SETTINGS_SHA256=input_settings_sha256)
    if args.frame_clock:
        environment["SACRED_ROUTE_CLOCK"] = str(out / "frame-clock.tsv")
    command = [str(launcher), "--windowed", "--nodialog"]
    if writer_config is not None:
        command = writer_watch.debugger_command(command, args.writer_probe)
    start = time.monotonic()
    terminated = False
    relay = None
    session_error = None
    code, process, server = None, None, None
    display_read = display_write = None
    xauthority = private_tmp / "Xauthority"
    # Only the game receives relay ends; Xvfb gets its display announcement FD.
    try:
        if args.relay:
            relay = RelaySession(out, steps, shots, int(args.duration * 1000), args.correct_clock_precision,
                enabled_observers=enabled_observers, shot_observers=shot_observers,
                bridge_after_ms=args.bridge_after_ms, scene_config=scene_config)
        with (out / "xserver.log").open("wb") as xlog, (out / "process.log").open("wb") as log:
            # The server chooses its display number after loading this file.
            # A per-run FamilyWild record works for that number without xauth.
            protocol = b"MIT-MAGIC-COOKIE-1"
            cookie = os.urandom(16)
            authority = struct.pack(">4H", 0xffff, 0, 0, len(protocol))
            xauthority.touch(mode=0o600, exist_ok=False)
            xauthority.write_bytes(authority + protocol + struct.pack(">H", len(cookie)) + cookie)
            display_read, display_write = os.pipe()
            server = subprocess.Popen(["Xvfb", "-displayfd", str(display_write),
                "-screen", "0", "1024x768x24", "-nolisten", "tcp", "-auth", str(xauthority)],
                env=environment, stdout=xlog, stderr=subprocess.STDOUT, pass_fds=(display_write,), start_new_session=True)
            os.close(display_write)
            display_write = None
            if not select.select([display_read], [], [], 10)[0]:
                raise ValueError("owned Xvfb did not announce a display")
            display = os.read(display_read, 64).decode("ascii").strip()
            if not display.isdigit():
                raise ValueError("owned Xvfb returned an invalid display")
            environment.update(DISPLAY=":" + display, XAUTHORITY=str(xauthority))
            if relay:
                environment.update(relay.environment())
            process = subprocess.Popen(command, env=environment, stdout=log, stderr=subprocess.STDOUT,
                pass_fds=(relay.request_read, relay.ack_write) if relay else (), start_new_session=True)
            if relay:
                relay.release_game_ends()
                session_error, terminated = relay.run(process, sys.stdin.fileno(), provider_capture=provider_capture)
            else:
                try:
                    process.wait(timeout=args.duration)
                except subprocess.TimeoutExpired:
                    terminated = True
    except (OSError, ValueError, KeyboardInterrupt) as error:
        if not args.relay:
            raise
        session_error = str(error) or "relay interrupted"
        if relay:
            relay.record("session_error", error=session_error)
    finally:
        try:
            if writer_config is None:
                code = stop_owned(process)
            else:
                try:
                    code = writer_watch.cleanup(process, writer_config, stop_parent=stop_owned)
                except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                    session_error = (session_error + "; " if session_error else "") + "writer cleanup: " + str(error)
                    code = process.returncode if process is not None else None
        finally:
            stop_owned(server)
            xauthority.unlink(missing_ok=True)
            for fd in (display_read, display_write):
                if fd is not None:
                    os.close(fd)
            if relay:
                relay.close()
    profile_out = home / ".lgp" / "sacred"
    for name in ("debug.log", "settings.cfg", "backtrace.txt"):
        source = profile_out / name
        if source.is_file():
            shutil.copyfile(source, out / name)
    # Keep an incomplete report on refusal. It is diagnosis, never a route PASS.
    report = {"schema": 1, "complete": False, "executable_sha256": LIVE_SHA256,
        "launcher_sha256": sha256(launcher), "preload_sha256": {path.name: sha256(path) for path in libraries},
        "input": steps, "shots_ms": shots, "command": command, "private_home": str(home),
        "profile_source": str(profile) if profile else None, "exit_code": code,
        "owned_deadline_termination": terminated, "duration_seconds": time.monotonic() - start, "captures": [],
        "mouse_hold_max_ms": args.mouse_hold_max_ms,
        "talk_trace_requested": args.trace_talk,
        "sample_trace_requested": args.trace_samples,
        "navigation_trace_requested": args.trace_navigation,
        "gameplay_trace_requested": args.trace_gameplay,
        "cursor_trace_requested": args.trace_cursor,
        "font_trace_requested": args.trace_font,
        "bootstrap_trace_requested": args.trace_bootstrap,
        "bridge_trace_requested": args.trace_bridge,
        "runtime_input_binding_requested": bind_runtime_inputs,
        "bridge_after_ms": args.bridge_after_ms,
        "oracle_context": {"mode": "unqualified-clock-precision" if args.correct_clock_precision else "unmodified",
            "clock_precision_requested": args.correct_clock_precision,
            "corrected_oracle": False, "original_file_mutated": False, "clock_epoch_changed": False,
            "game_owned_targets": []}}
    report.update(run_id=run_id, executable_file=str(executable))
    if writer_config is not None:
        witness_path = out / "writer-watch.json"
        report["source_writer_probe"] = {"purpose": "passive_writer_acquisition_only",
            "config": writer_watch.binding(args.writer_probe), "debugger_exit_code": code,
            "evidence": "writer-watch.json" if witness_path.is_file() else None,
            "evidence_sha256": sha256(witness_path) if witness_path.is_file() else None,
            "source_admitted": False, "R0_qualified": False}
    if scene_config is not None:
        report.update(scene_capture_config=scene_config, scene_capture_config_sha256=scene_digest)
    if relay is not None:
        shot_observers = relay.shot_observers
    report.update(observation_protocol=OBSERVATION_PROTOCOL, initial_observers=initial_observers,
        accepted_observers=[{"shot_ms": ms, "observers": list(shot_observers[ms])} for ms in shots])
    if bind_runtime_inputs:
        report.update(input_settings_file="input-settings.cfg",
            input_settings_sha256=input_settings_sha256)
    if args.relay:
        report.update(relay=True, owned_finish_termination=bool(relay and relay.finished and session_error is None),
            relay_commands=relay.commands if relay else [], relay_events=relay.events if relay else [],
            captures=list(relay.captures) if relay else [],
            relay_context="provisional until complete shutdown audit")
        if relay is not None and (out / "relay.jsonl").is_file():
            report["relay_trace_sha256"] = sha256(out / "relay.jsonl")
    failure = None
    try:
        if bind_runtime_inputs:
            content_after = measure_runtime_content(install, out / "content-after.json",
                measurement_home, private_tmp)
            unchanged = (content_after["contract_json"] == content_before["contract_json"]
                and content_after["identity"] == content_before["identity"])
            content_artifact = {"schema": 1, "run_id": run_id, "install_root": str(install),
                "measurement": "whole-file-data-v1", "before": content_before,
                "after": content_after, "unchanged": unchanged}
            (out / "runtime-content.json").write_text(json.dumps(content_artifact, indent=2) + "\n")
            report["runtime_content"] = {"file": "runtime-content.json",
                "sha256": sha256(out / "runtime-content.json"),
                "content_sha256": content_before["identity"]["sha256"]}
            if not unchanged:
                raise ValueError("mounted native data changed during the owned run")
        if args.trace_navigation:
            report["navigation_trace_sha256"] = sha256(out / "navigation-trace.jsonl")
        if (out / "sample-trace.jsonl").is_file():
            report["sample_trace_sha256"] = sha256(out / "sample-trace.jsonl")
        if session_error:
            raise ValueError(session_error)
        if provider_capture is not None:
            provider_path = out / "provider-metadata.json"
            if not relay.finished or not provider_path.is_file():
                raise ValueError("provider acquisition requires completed metadata and accepted FINISH")
            report["provider_metadata"] = {"file": provider_path.name, "sha256": sha256(provider_path)}
        if not shots:
            raise ValueError("native observation requires at least one complete guarded capture")
        if (not (terminated or (relay and relay.finished)) or code not in (-signal.SIGTERM, 0)):
            raise ValueError("oracle exited early or required forced termination")
        if relay and (not relay.ready or relay.pending or relay.completed_shots != set(shots)
                or any(entry["status"] != "accepted" for entry in relay.commands)):
            raise ValueError("relay commands/captures lack complete native admission proof")
        context = oracle_context(out, args.correct_clock_precision)
        trace_context = talk_trace_context(out, args.trace_talk)
        report["talk_trace_context"] = trace_context
        if args.trace_talk:
            report["talk_trace_sha256"] = sha256(out / "talk-trace.jsonl")
        sample_context, sample_observations = sample_trace_context(out, args.trace_samples)
        report["sample_trace_context"] = sample_context
        if args.trace_gameplay:
            report["gameplay_trace_summary"] = gameplay_trace_summary(out)
            report["gameplay_trace_sha256"] = sha256(out / "gameplay-trace.jsonl")
        cursor_captures, font_windows = [], {}
        if args.trace_gameplay:
            report["balance_trace_summary"], _ = auxiliary_source_trace(out, "balance")
            report["balance_trace_sha256"] = sha256(out / "balance-trace.jsonl")
        if args.trace_cursor:
            report["cursor_trace_summary"], cursor_captures = auxiliary_source_trace(out, "cursor")
            report["cursor_trace_sha256"] = sha256(out / "cursor-trace.jsonl")
            if len(cursor_captures) != len(shots):
                raise ValueError("cursor ordered capture count does not match requested captures")
        if args.trace_font:
            report["font_trace_summary"], windows = auxiliary_source_trace(out, "font")
            font_windows = {window["frame"]: window for window in windows}
            if len(font_windows) != sum("font" in shot_observers[ms] for ms in shots) + 1 or 1 not in font_windows:
                raise ValueError("font trace lacks its cold frame and exact capture requests")
            report["font_trace_sha256"] = sha256(out / "font-trace.jsonl")
        bootstrap_validator = None
        if args.trace_bootstrap:
            bootstrap_spec = importlib.util.spec_from_file_location(
                "native_bootstrap", Path(__file__).with_name("native_bootstrap.py"))
            bootstrap_validator = importlib.util.module_from_spec(bootstrap_spec)
            bootstrap_spec.loader.exec_module(bootstrap_validator)
            bootstrap_path = out / "bootstrap-trace.jsonl"
            bootstrap_rows = [json.loads(line, object_pairs_hook=bootstrap_validator.no_duplicate_keys)
                for line in bootstrap_path.read_text().splitlines()]
            report["bootstrap_trace_summary"] = bootstrap_validator.validate_bootstrap_trace(bootstrap_rows)
            report["bootstrap_trace_sha256"] = sha256(bootstrap_path)
        if args.trace_bridge:
            bridge_count = sum("scene" in shot_observers[ms] for ms in shots)
            report["bridge_trace_summary"] = bridge_trace_summary(out, bridge_count)
            report["bridge_trace_sha256"] = sha256(bridge_out / "session.jsonl")
        if args.trace_samples:
            if len(sample_observations) != len(shots):
                raise ValueError("sample trace snapshot count does not match requested captures")
        if args.correct_clock_precision:
            report["clock_correction"] = {"log": "clock-correction.jsonl",
                "sha256": sha256(out / "clock-correction.jsonl")}
        if not (out / "debug.log").is_file() or not (out / "input.tsv").is_file():
            raise ValueError("owned native log/input evidence is missing")
        process_log = (out / "process.log").read_text(errors="replace")
        delivered = re.findall(r"^\[autopilot\] t=([0-9]+)ms ([a-z]+)$", process_log, re.MULTILINE)
        if len(delivered) != len(steps) or any(int(at) < step["ms"] or action != step["action"] for (at, action), step in zip(delivered, steps)):
            raise ValueError("native input dispatch is missing, reordered or early")
        previous_frame = -1
        clock_receipts = {}
        final_captures, retirement_states = [], []
        for index, ms in enumerate(shots):
            capture, state = validate_capture(out, ms, steps, previous_frame, context,
                sample_observations[index] if args.trace_samples else None,
                observers=shot_observers[ms], enabled_observers=enabled_observers,
                bridge_after_ms=args.bridge_after_ms)
            validate_scene_capture_configuration(state, scene_config,
                1 + sum("scene" in row["observers"] for row in final_captures))
            if ((args.trace_talk and state.get("talk_trace") != trace_context)
                    or (state.get("talk_trace") is not None and state["talk_trace"] != trace_context)):
                raise ValueError("native capture lacks matching TALK observation scope")
            evaluation = state.get("sample_evaluation")
            if evaluation is not None and evaluation["scope"] != sample_context:
                raise ValueError("native capture lacks matching sample observation scope")
            validate_navigation_capture(state, args.trace_navigation)
            validate_gameplay_capture(state, args.trace_gameplay)
            validate_auxiliary_source_capture(state, "balance", args.trace_gameplay)
            validate_auxiliary_source_capture(state, "cursor", args.trace_cursor)
            if bootstrap_validator is not None:
                bootstrap_validator.validate_bootstrap_snapshot(state, report["bootstrap_trace_summary"])
            elif state.get("bootstrap_trace", {}).get("requested") is True:
                raise ValueError("unrequested startup resolver observation")
            if args.trace_cursor and state["cursor"] != cursor_captures[index]:
                raise ValueError("cursor capture lacks its logged exact-frame source witness")
            if "font" in shot_observers[ms]:
                window = font_windows.get(state["frame"])
                if (window is None or any(state["font"].get(key) != window.get(key)
                        for key in ("first_serial", "last_serial", "capture_requested", "capture_fulfilled"))):
                    raise ValueError("font capture lacks its logged exact-frame window")
            if bind_runtime_inputs:
                expected_provenance = {"run_id": run_id, "provenance_file": "run.json",
                    "content_sha256": content_before["identity"]["sha256"],
                    "settings_sha256": input_settings_sha256, "authority": "host_measured_inputs"}
                if state.get("runtime_provenance") != expected_provenance:
                    raise ValueError("native snapshot belongs to another measured input/run identity")
            previous_frame = state["frame"]
            final_captures.append(capture)
            if args.frame_clock:
                counts = state["input"]
                clock_receipts[previous_frame] = (state["actual_ms"], counts["completed_steps"],
                                                 counts["queued_events"], counts["delivered_events"])
            if validate_retained_lifecycles(state):
                retirement_states.append(state)
        if retirement_states:
            if not args.trace_gameplay:
                raise ValueError("retirement lacks its owning gameplay source trace")
            with (out / "gameplay-trace.jsonl").open() as stream:
                validate_retirement_source_joins(retirement_states, (json.loads(line) for line in stream))
        if args.frame_clock:
            if not clock_receipts:
                raise ValueError("frame-clock sampling requires at least one checkpoint")
            report["frame_clock"] = frame_clock_summary(out / "frame-clock.tsv", clock_receipts)
        report["captures"] = final_captures
        if provider_capture is not None:
            metadata = relay_json(provider_path.read_text())
            context44 = provider_config.get("kind") == "native-provider-context44-v1"
            expected_kind = "owned-provider-context44-v1" if context44 else "owned-provider-metadata-v1"
            if (len(final_captures) != 1 or metadata.get("capture") != final_captures[0] or
                    metadata.get("pid") != process.pid or metadata.get("slot_bytes_read") != (44 if context44 else 20) or
                    metadata.get("kind") != expected_kind or
                    sha256(provider_path) != report["provider_metadata"]["sha256"]):
                raise ValueError("provider metadata lacks the same owned final capture/process join")
        report["settings_sha256"] = sha256(out / "settings.cfg")
        report["oracle_context"] = context
        report["complete"] = True
        validate_observation_ledger(report, directory=out)
    except (OSError, ValueError, KeyError, TypeError) as error:
        failure = str(error)
        report["complete"] = False
        report["error"] = failure
    (out / "run.json").write_text(json.dumps(report, indent=2) + "\n")
    if failure:
        raise ValueError(f"incomplete private native observation: {failure}; evidence: {out}")
    print(f"Native observation complete: {len(shots)} guarded frame/state pairs; private evidence: {out}")
    print("This is capture completeness, not C0-C5 acceptance, state equality or retail parity.")


if __name__ == "__main__":
    def interrupted(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(f"native_route: {error}")
