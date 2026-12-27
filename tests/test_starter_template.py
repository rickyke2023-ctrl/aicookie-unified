from __future__ import annotations

import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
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
    def test_esp_idf_project_skeleton_and_include_path(self) -> None:
        starter = ROOT / "templates" / "starter-m1"
        self.assertTrue((starter / "CMakeLists.txt").is_file())
        self.assertTrue((starter / "sdkconfig.defaults").is_file())
        self.assertTrue((starter / "main" / "app_main.c").is_file())
        main_cmake = (starter / "main" / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("../../../firmware/bsp", main_cmake)
        self.assertTrue((starter / "main" / "../../../firmware/bsp").resolve().is_dir())

    def test_fast_build_requires_cmake_and_start_bin_validates_source_arg(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_proj = subprocess.run(
                ["/bin/bash", str(ROOT / "tools" / "fast-build.sh"), "--project", td, "--check-only"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(bad_proj.returncode, 2)
            self.assertIn("CMakeLists.txt", bad_proj.stderr)

        bad_src = subprocess.run(
            ["/bin/bash", str(ROOT / "templates" / "starter-m1" / "start.sh"), "bin", "/no/such/play.c"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad_src.returncode, 0)
        self.assertIn("不存在", bad_src.stderr)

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

    @unittest.skipUnless(shutil.which("cc"), "缺少主机 C 编译器 cc")
    def test_real_c_compile_frame_lines_query_and_html_escape(self) -> None:
        starter_dir = ROOT / "templates" / "starter-m1"
        src = ROOT / "examples" / "hello-cookie" / "hello_cookie.c"
        with tempfile.TemporaryDirectory() as td:
            exe = host_runner.compile_play_source(src, starter_dir, Path(td))
            session = host_runner.CompiledPlaySession(exe, timeout=2.0)
            meta = host_runner.compute_source_meta(src, ROOT, host_cc_ready=True)
            # 验证 HTML 转义防 XSS
            meta["play_name"] = '<script>alert("x")</script>.c'

            srv = host_runner.ExclusiveHTTPServer(
                ("127.0.0.1", 0),
                host_runner.make_handler(
                    meta,
                    starter_dir / "preview_ui",
                    lambda mask: session.step(pressed_mask=mask),
                ),
            )
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as resp:
                    html = resp.read().decode("utf-8")
                    self.assertNotIn("<script>alert", html)
                    self.assertIn("&lt;script&gt;", html)
                    self.assertIn("出包说明（M1）", html)

                # 首帧：已暂停
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/frame", timeout=3) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(payload["ok"])
                    self.assertIn("已暂停", " ".join(payload["lines"]))

                # 按 A 键（带 ?pressed=A 查询参数）：切至运行中
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/frame?pressed=A", timeout=3) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(payload["ok"])
                    self.assertIn("运行中", " ".join(payload["lines"]))
            finally:
                session.close()
                srv.shutdown()
                srv.server_close()

    def test_http_504_endpoint(self) -> None:
        meta = host_runner.compute_source_meta(ROOT / "templates" / "starter-m1" / "main" / "play.c", ROOT)

        def hanging_provider(_mask: int) -> list[str]:
            raise host_runner.FrameTimeoutError("单帧响应超过 3.0s")

        srv = host_runner.ExclusiveHTTPServer(
            ("127.0.0.1", 0),
            host_runner.make_handler(meta, ROOT / "templates" / "starter-m1" / "preview_ui", hanging_provider),
        )
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/frame", timeout=3)
            self.assertEqual(ctx.exception.code, 504)
            ctx.exception.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
