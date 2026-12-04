import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "native_route.py"
spec = importlib.util.spec_from_file_location("native_route", MODULE)
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


@unittest.skipUnless(shutil.which("Xvfb") and shutil.which("xdpyinfo"), "requires Xvfb and xdpyinfo")
class OwnedDisplayTests(unittest.TestCase):
    def test_real_owned_display_rejects_clients_without_its_cookie(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            install = root / "fixture-install"
            install.mkdir()
            executable = install / "sacred"
            executable.write_text("identity fixture only; never executed\n")
            launcher = install / "play.sh"
            launcher.write_text(f"#!{sys.executable}\n" + """\
import json, os, stat, subprocess
from pathlib import Path
home = Path(os.environ['HOME'])
auth = Path(os.environ['XAUTHORITY']) if 'XAUTHORITY' in os.environ else None
trusted = subprocess.run(['xdpyinfo'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
untrusted = subprocess.run(['xdpyinfo'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    env={**os.environ, 'XAUTHORITY': str(home / 'foreign-authority')})
report = {'trusted': trusted.returncode, 'untrusted': untrusted.returncode,
          'mode': stat.S_IMODE(auth.stat().st_mode) if auth and auth.is_file() else None,
          'auth_filename': str(auth) if auth else None}
(home / 'display-fixture.json').write_text(json.dumps(report))
""")
            launcher.chmod(0o700)
            preloads = root / "fixture-shims"
            preloads.mkdir()
            for name in ("autopilot.so", "native_route.so"):
                (preloads / name).touch()
            input_file = root / "input"
            input_file.write_text("0 move 0 0")
            out = root / "output"
            argv = [str(MODULE), "--install", str(install), "--preload-dir", str(preloads),
                    "--output", str(out), "--input-file", str(input_file), "--shots", "1", "--duration", "3"]
            with patch.object(route, "LIVE_SHA256", route.sha256(executable)), \
                    patch.object(sys, "argv", argv), patch.dict(os.environ, {"XAUTHORITY": str(root / "foreign")}):
                with self.assertRaisesRegex(ValueError, "incomplete private native observation"):
                    route.main()
            fixture = json.loads((out / "home" / "display-fixture.json").read_text())
            self.assertEqual(fixture["trusted"], 0, "the route child must connect to its display")
            self.assertNotEqual(fixture["untrusted"], 0, "foreign X clients must not reach the route display")
            self.assertEqual(fixture["mode"], 0o600)
            self.assertFalse(Path(fixture["auth_filename"]).exists(), "remove the cookie after the session")
