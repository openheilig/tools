#!/usr/bin/env python3
"""Stdio bridge to a private recovery-mode Godot editor. Never runs gameplay."""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time


def read_frame(stream):
    headers = {}
    while True:
        line = stream.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        key, separator, value = line.partition(b":")
        if not separator:
            raise ValueError("Malformed LSP header")
        headers[key.strip().lower()] = value.strip()
    length = int(headers[b"content-length"])
    if length < 0 or length > 16 * 1024 * 1024:
        raise ValueError("LSP frame outside the bridge's 16MiB bound")
    content = stream.read(length)
    if len(content) != length:
        raise ValueError("Truncated LSP frame")
    return json.loads(content)


def encode_frame(message):
    data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode()
    return f"Content-Length: {len(data)}\r\n\r\n".encode() + data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--runtime", required=True)
    parser.add_argument("--port", type=int, default=6167)
    args = parser.parse_args()
    project = Path(args.project).resolve()
    runtime = Path(args.runtime).resolve()
    if not (project / "project.godot").is_file():
        raise SystemExit("Godot project is missing")
    version = subprocess.check_output(['godot', '--version'], text=True, timeout=10).strip()
    if version != '4.8.stable' and not version.startswith('4.8.stable.'):
        raise SystemExit(f'Godot 4.8 stable required; found {version}')
    runtime.mkdir(parents=True, exist_ok=True)
    try:
        probe = socket.create_connection(("127.0.0.1", args.port), timeout=0.2)
    except OSError:
        probe = None
    if probe is not None:
        probe.close()
        raise SystemExit("Refusing to attach to an unowned Godot LSP port")
    command = ["godot", "--headless", "--editor", "--recovery-mode", "--disable-render-loop", "--path", str(project), "--lsp-port", str(args.port)]
    connection = None
    process = None
    signal.signal(signal.SIGTERM, lambda number, _frame: sys.exit(128 + number))
    with (runtime / "godot-editor.log").open("ab") as log:
        try:
            process = subprocess.Popen(command, cwd=project, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "TMPDIR": str(runtime)})
            deadline = time.monotonic() + 45
            while connection is None:
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError(f"Godot LSP did not become ready; inspect {runtime / 'godot-editor.log'}")
                try:
                    connection = socket.create_connection(("127.0.0.1", args.port), timeout=0.2)
                except OSError:
                    time.sleep(0.1)
            connection.settimeout(None)
            def receive():
                try:
                    while data := connection.recv(65536):
                        sys.stdout.buffer.write(data)
                        sys.stdout.buffer.flush()
                except (OSError, BrokenPipeError):
                    return
            receiver = threading.Thread(target=receive, daemon=True)
            receiver.start()
            while (message := read_frame(sys.stdin.buffer)) is not None:
                if message.get("method") == "initialize":
                    parameters = message.setdefault("params", {})
                    parameters["rootUri"] = project.as_uri()
                    parameters["rootPath"] = str(project)
                    parameters["workspaceFolders"] = [{"uri": project.as_uri(), "name": project.name}]
                connection.sendall(encode_frame(message))
        finally:
            if connection is not None:
                connection.close()
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    main()
