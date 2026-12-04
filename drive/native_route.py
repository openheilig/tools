#!/usr/bin/env python3
"""Capture guarded state and frames from the hash-pinned, owned LGP oracle.

This is a measurement driver, not an engine or a retail distribution. Every
output, including the isolated LGP profile and saves, must remain private.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import select
import signal
import struct
import subprocess
import time

from PIL import Image

LIVE_SHA256 = "8784ae11f876d1c7aeb2f9afeb4d721c8c6ac0c1788ac71b5d817095812528a4"
TOOLS_ROOT = Path(__file__).resolve().parents[1]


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
    parser.add_argument("--shots", required=True, help="strictly increasing milliseconds from process start")
    parser.add_argument("--duration", type=float, required=True, help="owned process deadline, seconds")
    parser.add_argument("--profile-source", type=Path, help="clone a previous private home/.lgp/sacred profile for restart/load")
    parser.add_argument("--frame-clock", action="store_true", help="retain guarded native clock samples at each presented frame")
    args = parser.parse_args()
    install, preloads, out = (path.resolve() for path in (args.install, args.preload_dir, args.output))
    if out.exists() or out.is_relative_to(install) or out.is_relative_to(TOOLS_ROOT):
        raise ValueError("output must be new and outside the installation and source checkout")
    launcher, executable = install / "play.sh", install / "sacred"
    if not launcher.is_file() or not os.access(launcher, os.X_OK) or not executable.is_file():
        raise ValueError("the owned install must supply executable play.sh and sacred")
    if sha256(executable) != LIVE_SHA256:
        raise ValueError("native observer offsets refuse this executable SHA256")
    libraries = [preloads / name for name in ("autopilot.so", "native_route.so")]
    if any(not path.is_file() for path in libraries):
        raise ValueError("both private rebuilt preload libraries are required")
    text = args.input_file.read_text(encoding="ascii")
    steps = script_steps(text)
    if not re.fullmatch(r"[0-9]+(,[0-9]+)*", args.shots):
        raise ValueError("shots must be a comma-separated integer list")
    shots = [int(value) for value in args.shots.split(",")]
    if not 0 < len(shots) <= 64 or any(ms > 2147483647 for ms in shots) or any(a >= b for a, b in zip(shots, shots[1:])):
        raise ValueError("shots must be unique, increasing native timestamps (at most 64)")
    if not math.isfinite(args.duration) or args.duration <= max(shots[-1], steps[-1]["ms"]) / 1000:
        raise ValueError("deadline must follow every requested input and capture")
    if shots[-1] < steps[-1]["ms"]:
        raise ValueError("final guarded capture must follow every declared input")
    profile = None
    if args.profile_source:
        profile = (args.profile_source / ".lgp" / "sacred").resolve()
        if not profile.is_dir() or not (profile / "settings.cfg").is_file():
            raise ValueError("profile-source must be an existing private oracle home")
        if out.is_relative_to(profile):
            raise ValueError("output must not be inside the source profile")
    if not shutil.which("Xvfb"):
        raise ValueError("Xvfb is required")

    out.mkdir(parents=True, mode=0o700)
    home, private_tmp = out / "home", out / "runtime-tmp"
    home.mkdir(mode=0o700)
    private_tmp.mkdir(mode=0o700)
    if profile:
        shutil.copytree(profile, home / ".lgp" / "sacred")
    # Remove inherited test/alternate-binary/mutating observer switches. The
    # install launcher supplies its normal xshim/GL stack; add only our observers.
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("SACRED_", "XSHIM_"))}
    environment.pop("LD_PRELOAD", None)
    environment.pop("SDL_VIDEODRIVER", None)
    environment.pop("XAUTHORITY", None)
    environment.update(HOME=str(home), TMPDIR=str(private_tmp), LC_ALL="C", TZ="UTC",
        SACRED_ORACLE_HOME=str(home), SACRED_ROUTE_DIR=str(out), SACRED_SHOT_DIR=str(out),
        SACRED_PRELOAD=":".join(str(path) for path in libraries),
        SACRED_AUTO="; ".join(f"{step['ms']} {step['action']}" + "".join(f" {arg}" for arg in step["args"]) for step in steps),
        SACRED_SHOT=",".join(str(ms) for ms in shots), SACRED_INPUT_LOG=str(out / "input.tsv"))
    if args.frame_clock:
        environment["SACRED_ROUTE_CLOCK"] = str(out / "frame-clock.tsv")
    command = [str(launcher), "--windowed", "--nodialog"]
    start = time.monotonic()
    terminated = False
    # Wait for the actual exec'd game, not an xvfb-run shell that can exit
    # on SIGTERM before Sacred finishes saving preferences and closing logs.
    with (out / "xserver.log").open("wb") as xlog, (out / "process.log").open("wb") as log:
        protocol = b"MIT-MAGIC-COOKIE-1"
        xauthority = private_tmp / "Xauthority"
        with os.fdopen(os.open(xauthority, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as authority:
            authority.write(b"\xff\xff\x00\x00\x00\x00\x00\x12" + protocol + b"\x00\x10" + os.urandom(16))
        display_read, display_write = os.pipe()
        server = subprocess.Popen(["Xvfb", "-displayfd", str(display_write), "-screen", "0", "1024x768x24", "-nolisten", "tcp", "-auth", str(xauthority)],
            env=environment, stdout=xlog, stderr=subprocess.STDOUT, pass_fds=(display_write,), start_new_session=True)
        os.close(display_write)
        try:
            if not select.select([display_read], [], [], 10)[0]:
                raise ValueError("owned Xvfb did not announce a display")
            display = os.read(display_read, 64).decode("ascii").strip()
            if not display.isdigit():
                raise ValueError("owned Xvfb returned an invalid display")
            environment.update(DISPLAY=":" + display, XAUTHORITY=str(xauthority))
            process = subprocess.Popen(command, env=environment, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                process.wait(timeout=args.duration)
            except subprocess.TimeoutExpired:
                terminated = True
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                code = process.wait()
        finally:
            os.close(display_read)
            if server.poll() is None:
                os.killpg(server.pid, signal.SIGTERM)
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(server.pid, signal.SIGKILL)
                server.wait()
            xauthority.unlink()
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
        "owned_deadline_termination": terminated, "duration_seconds": time.monotonic() - start, "captures": []}
    failure = None
    try:
        if not terminated or code not in (-signal.SIGTERM, 0):
            raise ValueError("oracle exited early or required forced termination")
        if not (out / "debug.log").is_file() or not (out / "input.tsv").is_file():
            raise ValueError("owned native log/input evidence is missing")
        process_log = (out / "process.log").read_text(errors="replace")
        delivered = re.findall(r"^\[autopilot\] t=([0-9]+)ms ([a-z]+)$", process_log, re.MULTILINE)
        if len(delivered) != len(steps) or any(int(at) < step["ms"] or action != step["action"] for (at, action), step in zip(delivered, steps)):
            raise ValueError("native input dispatch is missing, reordered or early")
        previous_frame = -1
        clock_receipts = {}
        for ms in shots:
            state_path, ppm = out / f"state-{ms}.json", out / f"sacred-{ms}.ppm"
            state = json.loads(state_path.read_text())
            if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 2 or state.get("valid") is not True or state.get("stable_roots") is not True or type(state.get("wanted_ms")) is not int or state["wanted_ms"] != ms:
                raise ValueError(f"native checkpoint {ms} is missing, invalid or from another capture")
            census, stats = state.get("item_census"), state.get("hero_raw_stats")
            if state.get("qualified") is not True or not isinstance(census, dict) or census.get("complete") is not True:
                raise ValueError(f"native checkpoint {ms} lacks a qualified complete item census")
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
            previous_frame = state["frame"]
            if args.frame_clock:
                clock_receipts[previous_frame] = (state["actual_ms"], counts["completed_steps"],
                                                 counts["queued_events"], counts["delivered_events"])
            with Image.open(ppm) as image:
                image.load()
                if image.size != (1024, 768) or image.mode != "RGB":
                    raise ValueError(f"native image {ms} has the wrong surface")
                png = ppm.with_suffix(".png")
                image.save(png)
            report["captures"].append({"shot_ms": ms, "actual_ms": state["actual_ms"], "frame": state["frame"],
                "image": png.name, "image_sha256": sha256(png), "state": state_path.name, "state_sha256": sha256(state_path)})
        if args.frame_clock:
            report["frame_clock"] = frame_clock_summary(out / "frame-clock.tsv", clock_receipts)
        report["settings_sha256"] = sha256(out / "settings.cfg")
        report["complete"] = True
    except (OSError, ValueError, KeyError, TypeError) as error:
        failure = str(error)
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
