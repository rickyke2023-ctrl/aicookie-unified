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
        self.assertTrue((starter / "main" / "aicookie_m1_adapter.c").is_file())
        self.assertIn("aicookie_m1_adapter.c", main_cmake)
        self.assertIn("game_sdk", main_cmake)

        top_cmake = (starter / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("EXTRA_COMPONENT_DIRS", top_cmake)
        self.assertIn("../../firmware/components", top_cmake)
        self.assertIn("AICOOKIE_LCD_JD9853_IPS=1", top_cmake)
        self.assertIn("AICOOKIE_LCD_JD9853_TN=1", top_cmake)

    def test_game_sdk_component_complete(self) -> None:
        sdk_dir = ROOT / "firmware" / "components" / "game_sdk"
        expected = (
            "CMakeLists.txt",
            "UPSTREAM.md",
            "board_pins.h",
            "game_display.c",
            "game_display.h",
            "game_keys.c",
            "game_keys.h",
            "jd9853_ips.h",
            "jd9853_tn.h",
            "launcher_battery.c",
            "launcher_battery.h",
            "launcher_boot.c",
            "launcher_boot.h",
            "launcher_config.h",
            "launcher_eeprom.c",
            "launcher_eeprom.h",
            "launcher_lcd.c",
            "launcher_lcd.h",
        )
        for name in expected:
            self.assertTrue((sdk_dir / name).is_file(), f"缺失 game_sdk 文件: {name}")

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

    @unittest.skipUnless(shutil.which("cc"), "缺少主机 C 编译器 cc")
    def test_fast_build_work_proj_depth_incremental_and_compile(self) -> None:
        from tests.fw_helpers import build_esp_image

        starter = ROOT / "templates" / "starter-m1"
        hello = ROOT / "examples" / "hello-cookie" / "hello_cookie.c"
        # 确认 hello_cookie.c 使用相对 play.h 而非 ../../templates/...
        self.assertTrue(hello.read_text(encoding="utf-8").startswith('#include "play.h"'))

        work_proj = ROOT / ".aicookie" / "work-m1-121-ips-starter-m1"
        cache_dir = ROOT / ".aicookie" / "build-cache" / "m1-121-ips-starter-m1-src"
        had_work = work_proj.exists()
        had_cache = cache_dir.exists()
        created_builds: list[Path] = []
        builds_root = ROOT / "builds"
        before_builds = set(builds_root.iterdir()) if builds_root.exists() else set()

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            fake_bin = td_path / "bin"
            fake_bin.mkdir()
            fake_idf = fake_bin / "idf.py"
            fw_path = td_path / "stub_app.bin"
            fw_path.write_bytes(build_esp_image(chip_id=0x0009))
            fake_idf.write_text(
                f"""#!/usr/bin/env python3
import json, shutil, sys
from pathlib import Path
args = sys.argv[1:]
proj = Path(args[args.index('-C') + 1])
bdir = Path(args[args.index('-B') + 1])
bdir.mkdir(parents=True, exist_ok=True)
# 校验 2 层深度下相对引用全部真实存在
assert (proj / 'main' / '..' / '..' / '..' / 'firmware' / 'bsp').resolve().is_dir(), f'bad bsp from {{proj}}'
assert (proj / '..' / '..' / 'firmware' / 'partitions' / 'partitions-m1-12x.csv').resolve().is_file(), f'bad partitions from {{proj}}'
shutil.copy2({str(fw_path)!r}, bdir / 'starter.bin')
(bdir / 'ota_data_initial.bin').write_bytes(b'BAD_OTA_DATA')
(bdir / 'project_description.json').write_text(json.dumps({{'app_bin': 'starter.bin'}}), encoding='utf-8')
""",
                encoding="utf-8",
            )
            fake_idf.chmod(0o755)
            env = os.environ.copy()
            env["PATH"] = f"{fake_bin}:{env['PATH']}"

            try:
                p1 = subprocess.run(
                    [
                        "/bin/bash",
                        str(ROOT / "tools" / "fast-build.sh"),
                        "--project",
                        str(starter),
                        "--source",
                        str(hello),
                        "--profile",
                        "m1-121-ips",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p1.returncode, 0, f"stdout:\n{p1.stdout}\nstderr:\n{p1.stderr}")
                self.assertTrue((work_proj / "main" / "CMakeLists.txt").is_file())
                self.assertTrue((work_proj / "main" / ".." / ".." / ".." / "firmware" / "bsp").resolve().is_dir())
                self.assertTrue(
                    (work_proj / ".." / ".." / "firmware" / "partitions" / "partitions-m1-12x.csv").resolve().is_file()
                )

                # 标记文件验证二次调用不会 rm -rf 破坏工作副本
                sentinel = work_proj / ".incremental-sentinel"
                sentinel.write_text("keep-me\n", encoding="utf-8")
                p2 = subprocess.run(
                    [
                        "/bin/bash",
                        str(ROOT / "tools" / "fast-build.sh"),
                        "--project",
                        str(starter),
                        "--source",
                        str(hello),
                        "--profile",
                        "m1-121-ips",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(p2.returncode, 0, f"stdout:\n{p2.stdout}\nstderr:\n{p2.stderr}")
                self.assertTrue(sentinel.is_file(), "二次调用不得 rm -rf 清空 WORK_PROJ")

                # 校验拷贝到 WORK_PROJ/main/play.c 后可直接用 host C11 编译
                exe = host_runner.compile_play_source(work_proj / "main" / "play.c", work_proj, td_path)
                self.assertTrue(exe.is_file())
            finally:
                if builds_root.exists():
                    for item in set(builds_root.iterdir()) - before_builds:
                        created_builds.append(item)
                for item in created_builds:
                    shutil.rmtree(item, ignore_errors=True)
                if builds_root.exists() and not any(builds_root.iterdir()):
                    builds_root.rmdir()
                if not had_work and work_proj.exists():
                    shutil.rmtree(work_proj, ignore_errors=True)
                if not had_cache and cache_dir.exists():
                    shutil.rmtree(cache_dir, ignore_errors=True)
                aic_dir = ROOT / ".aicookie"
                if aic_dir.exists() and not any(aic_dir.iterdir()):
                    aic_dir.rmdir()

    def test_preview_js_fetches_initial_frame_and_binds_keydown(self) -> None:
        js = (ROOT / "templates" / "starter-m1" / "preview_ui" / "preview.js").read_text(encoding="utf-8")
        self.assertIn("await refreshFrame()", js)
        self.assertIn('addEventListener("keydown"', js)
        self.assertIn("ev.isComposing", js)
        self.assertIn("ev.metaKey || ev.ctrlKey || ev.altKey", js)
        self.assertIn("?pressed=", js)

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
