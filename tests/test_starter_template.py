from __future__ import annotations

import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
RUNNER_PATH = ROOT / "templates" / "starter-m1" / "host_runner.py"
SPEC = importlib.util.spec_from_file_location("host_runner", RUNNER_PATH)
assert SPEC and SPEC.loader
host_runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(host_runner)


class StarterTemplateTests(unittest.TestCase):
    def test_bash32_fetch_failure_shows_friendly_error(self) -> None:
        env = os.environ.copy()
        env["AICOOKIE_FAKE_FETCH_STATUS"] = "000"
        proc = subprocess.run(
            ["/bin/bash", str(ROOT / "templates" / "starter-m1" / "start.sh"), "fetch-test", "demo.zip"],
            env=env,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("unbound variable", proc.stderr)
        self.assertIn("HTTP 000", proc.stderr)
        self.assertIn("demo.zip", proc.stderr)

    def test_frame_reader_timeout_returns_504_and_terminates(self) -> None:
        rc, msg = host_runner.run_with_timeout_process(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            timeout=0.35,
        )
        self.assertEqual(rc, 504)
        self.assertIn("疑似死循环", msg)

    def test_windows_exclusive_port_option(self) -> None:
        fake_sock = mock.Mock()
        with mock.patch.object(host_runner, "IS_WINDOWS", True), mock.patch.object(
            socket, "SO_EXCLUSIVEADDRUSE", 999, create=True
        ):
            host_runner.apply_exclusive_port_option(fake_sock)
        fake_sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 999, 1)

    def test_http_meta_and_504_endpoint(self) -> None:
        meta = host_runner.compute_source_meta(ROOT / "templates" / "starter-m1" / "main" / "play.c", ROOT)

        def hanging_provider() -> str:
            raise host_runner.FrameTimeoutError("单帧响应超过 3.0s")

        port = host_runner.find_free_port()
        srv = host_runner.ExclusiveHTTPServer(
            ("127.0.0.1", port),
            host_runner.make_handler(meta, ROOT / "templates" / "starter-m1" / "preview_ui", hanging_provider),
        )
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/meta", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                got = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(got["play_name"], "play.c")
                self.assertEqual(len(got["sha8"]), 8)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as resp:
                html = resp.read().decode("utf-8")
                self.assertIn("出包说明（M1）", html)
                self.assertIn(got["sha8"], html)

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/frame", timeout=3)
            self.assertEqual(ctx.exception.code, 504)
            ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
