"""業務用サービスを変更せず、専用ポートだけを使えることを検証する。"""
from contextlib import redirect_stderr
from io import StringIO
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import local_models
from start_ui import parse_options, ui_command


class SharedPC(unittest.TestCase):
    def test_conflict_preserves_listener(self):
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            other.settimeout(3)
            address = other.getsockname()
            command = [sys.executable, str(Path(__file__).with_name("start_ui.py")), "--port", str(address[1])]
            result = subprocess.run(command, capture_output=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"--port", result.stderr)
            with socket.create_connection(address, timeout=3) as client, other.accept()[0] as peer:
                client.sendall(b"ok")
                self.assertEqual(peer.recv(2), b"ok")

    def test_defaults_and_invalid_options(self):
        opts = parse_options([])
        self.assertEqual((opts.port, opts.ollama_port, opts.ollama), (8080, 11434, False))
        for args in (["--port", "0"], ["--ollama-port", "11435"],
                     ["--ollama", "--ollama-port", "65536"], ["--ollama", "--port", "11434"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                parse_options(args)

    def test_process_only(self):
        args = parse_options(["--port", "18080", "--ollama", "--ollama-port", "11435"])
        before = os.environ.copy()
        entries = [{"model": model} for model in local_models.MODELS]
        with TemporaryDirectory() as tmp, patch.object(local_models, "PORT", args.ollama_port), \
                patch("local_models._metadata", return_value={"models": entries, "capabilities": ["completion", "vision"]}), \
                patch("start_ui.shutil.which", return_value="open-webui"):
            cmd, env = ui_command(Path(tmp), "local", "key", args.port, args.ollama)
            self.assertEqual(cmd[-2:], ["18080", "11435"])
            self.assertEqual(env["CORS_ALLOW_ORIGIN"], "http://127.0.0.1:18080")
            self.assertEqual(env["OLLAMA_BASE_URL"], "http://127.0.0.1:11435")
            self.assertEqual(env["ENABLE_WEB_SEARCH"], "false")
            self.assertNotIn("MANUAL_WEB_ENDPOINT", env)
        self.assertEqual(os.environ.copy(), before)

    def test_container_library_is_opt_in(self):
        with TemporaryDirectory() as tmp, patch("start_ui.shutil.which", return_value="open-webui"), \
                patch.dict(os.environ, {"MANUAL_EMBEDDED_LIBRARY": "1"}):
            args = (Path(tmp), "local", "key", 18080)
            self.assertNotIn("MANUAL_EMBEDDED_LIBRARY", ui_command(*args)[1])
            _, env = ui_command(*args, embedded=True)
            self.assertEqual(env["MANUAL_EMBEDDED_LIBRARY"], "1")
            self.assertNotIn("MANUAL_DOCKER_LIBRARY", env)
            self.assertNotIn("MANUAL_WEB_ENDPOINT", env)
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            parse_options(["--embedded-library", "--docker-library"])
