"""Bridge process lifetime only; authored TCP child, no Godot/game/retail inputs."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest

BRIDGE = Path(__file__).resolve().parents[1] / "godot_lsp.py"


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux private editor bridge")
class EditorLifetimeTests(unittest.TestCase):
    def test_sigterm_reaps_owned_editor_child(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = root / "project"
            project.mkdir()
            (project / "project.godot").write_text("; Authored lifecycle fixture\n")
            marker = root / "child.pid"
            child = root / "godot"
            child.write_text(f"#!{sys.executable}\n" + '''import os, socket, sys
from pathlib import Path
if "--version" in sys.argv:
    print("4.8.stable.fixture")
    sys.exit(0)
port = int(sys.argv[sys.argv.index("--lsp-port") + 1])
with socket.socket() as server:
    server.bind(("127.0.0.1", port))
    server.listen()
    Path(os.environ["FIXTURE_PID"]).write_text(str(os.getpid()))
    connection, _ = server.accept()
    with connection:
        while connection.recv(1024):
            pass
''')
            child.chmod(0o700)
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            environment = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"], "FIXTURE_PID": str(marker)}
            process = subprocess.Popen([sys.executable, "-B", str(BRIDGE), "--project", str(project), "--runtime", str(root / "runtime"), "--port", str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, start_new_session=True)
            try:
                deadline = time.monotonic() + 8
                while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(marker.exists(), "Bridge did not start its owned editor fixture")
                child_pid = int(marker.read_text())
                process.send_signal(signal.SIGTERM)
                process.communicate(timeout=8)
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.communicate(timeout=8)


if __name__ == "__main__":
    unittest.main()
