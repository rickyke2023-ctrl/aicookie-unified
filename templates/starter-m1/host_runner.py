#!/usr/bin/env python3
"""AICookie Starter M1 主机预览服务（整合 PR #1 的 5 项 P0 修复与真实 C11 编译）。

关键特性：
- 真正用主机 `cc -std=c11 -Wall -Wextra -Werror` 编译目标玩法 `.c` 并挂 `FrameReader`；
- `/meta` 返回 JSON: { instance, play_name, sha8, source_sha256, rel, build_cmd, host_cc_ready }；
- `/instance` 保留纯文本实例 ID 兼容；
- `/frame` 统一返回 JSON: { ok: true, lines: [...] }（超 3.0s 返回 HTTP 504 并回收子进程）；
- 端口绑定：直接 `bind((host, port))`（port=0 由 OS 原子分配，消除 TOCTOU）；Windows 启用 `SO_EXCLUSIVEADDRUSE`；
- HTML 注入全部经 `html.escape(..., quote=True)`，路由解析自动剥离 `?query`。
"""

from __future__ import annotations

import argparse
import atexit
import hashlib
import html
import json
import os
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

FRAME_TIMEOUT_SEC = 3.0
IS_WINDOWS = os.name == "nt"

KEY_BITS = {
    "UP": 1 << 0,
    "DOWN": 1 << 1,
    "LEFT": 1 << 2,
    "RIGHT": 1 << 3,
    "A": 1 << 4,
    "B": 1 << 5,
    "F1": 1 << 6,
    "F2": 1 << 7,
}

HOST_HARNESS_C = r"""
#include <stdio.h>
#include <stdint.h>
#include "play.h"

static void on_clear(uint16_t color) {
    (void)color;
}
static void on_rect(int x, int y, int w, int h, uint16_t color) {
    (void)x; (void)y; (void)w; (void)h; (void)color;
}
static void on_text(int x, int y, const char *utf8, uint16_t color) {
    (void)x; (void)y; (void)color;
    printf("TEXT\t%s\n", utf8 ? utf8 : "");
}

int main(void) {
    const play_draw_api_t api = { on_clear, on_rect, on_text };
    uint32_t ms = 0, pressed = 0, down = 0;
    play_init();
    while (scanf("%u %u %u", &ms, &pressed, &down) == 3) {
        play_tick(ms, pressed, down);
        play_render(&api);
        printf("END\n");
        fflush(stdout);
    }
    return 0;
}
"""


class FrameTimeoutError(TimeoutError):
    """子进程单帧响应超过 FRAME_TIMEOUT_SEC。"""


class FrameReader:
    """跨平台非阻塞行读取器（每子进程 1 个 daemon 读线程 + 有界队列）。"""

    def __init__(self, stream: Any, max_queue: int = 128) -> None:
        self._stream = stream
        self._queue: queue.Queue[Optional[str]] = queue.Queue(maxsize=max_queue)
        self._closed = False
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        try:
            for line in iter(self._stream.readline, ""):
                try:
                    self._queue.put(line, timeout=1.0)
                except queue.Full:
                    break
                if self._closed:
                    break
        except (OSError, ValueError):
            pass
        finally:
            try:
                self._queue.put_nowait(None)
            except queue.Full:
                pass

    def read_frame(self, timeout: float = FRAME_TIMEOUT_SEC) -> str:
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty as exc:
            raise FrameTimeoutError(f"单帧响应超过 {timeout:.1f}s，疑似死循环") from exc
        if item is None:
            raise EOFError("预览子进程已退出")
        return item

    def close(self) -> None:
        self._closed = True


class CompiledPlaySession:
    """维护编译后的主机 C 玩法子进程，支持逐帧读取、超时回收与安全重启。"""

    def __init__(self, exe_path: Path, timeout: float = FRAME_TIMEOUT_SEC) -> None:
        self._exe_path = exe_path
        self._timeout = timeout
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        self._reader: Optional[FrameReader] = None
        self._ms = 0

    def _stop_locked(self) -> None:
        if self._reader is not None:
            self._reader.close()
            self._reader = None
        if self._proc is not None:
            proc = self._proc
            self._proc = None
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=1.0)
            if proc.stdin is not None:
                proc.stdin.close()
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()

    def _ensure_started_locked(self) -> None:
        if self._proc is not None and self._proc.poll() is None and self._reader is not None:
            return
        self._stop_locked()
        proc = subprocess.Popen(
            [str(self._exe_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert proc.stdout is not None
        self._proc = proc
        self._reader = FrameReader(proc.stdout)
        self._ms = 0

    def step(self, pressed_mask: int = 0, step_ms: int = 100) -> List[str]:
        with self._lock:
            self._ensure_started_locked()
            assert self._proc is not None and self._proc.stdin is not None and self._reader is not None
            self._ms += max(0, step_ms)
            try:
                self._proc.stdin.write(f"{self._ms} {pressed_mask} {pressed_mask}\n")
                self._proc.stdin.flush()
            except OSError as exc:
                self._stop_locked()
                raise RuntimeError(f"无法写入子进程: {exc}") from exc

            lines: List[str] = []
            try:
                while True:
                    raw = self._reader.read_frame(timeout=self._timeout)
                    line = raw.rstrip("\r\n")
                    if line == "END":
                        break
                    if line.startswith("TEXT\t"):
                        lines.append(line[5:])
                    elif line:
                        lines.append(line)
                    if len(lines) > 64:
                        raise FrameTimeoutError("单帧输出行数超过上限")
            except (FrameTimeoutError, EOFError):
                self._stop_locked()
                raise
            return lines

    def close(self) -> None:
        with self._lock:
            self._stop_locked()


def compile_play_source(source_path: Path, starter_dir: Path, work_dir: Path) -> Path:
    cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
    if not cc:
        raise RuntimeError("未找到主机 C 编译器（cc / clang / gcc）")
    harness = work_dir / "host_harness.c"
    exe = work_dir / "play_preview"
    harness.write_text(HOST_HARNESS_C, encoding="utf-8")
    proc = subprocess.run(
        [
            cc,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{starter_dir}",
            str(harness),
            str(source_path),
            "-o",
            str(exe),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"主机 C11 编译失败:\n{proc.stderr.strip()}")
    return exe


def apply_exclusive_port_option(sock: socket.socket) -> None:
    """Windows 下启用 SO_EXCLUSIVEADDRUSE，避免端口被多进程复用串线。"""
    if IS_WINDOWS and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)


class ExclusiveHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        apply_exclusive_port_option(self.socket)
        super().server_bind()


def compute_source_meta(source_path: Path, repo_root: Path, *, host_cc_ready: bool = False) -> Dict[str, Any]:
    raw = source_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    try:
        rel = source_path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel = source_path.name
    return {
        "instance": secrets.token_hex(4),
        "play_name": source_path.name,
        "sha8": sha[:8],
        "source_sha256": sha,
        "rel": rel,
        "host_cc_ready": host_cc_ready,
        "build_cmd": f"bash templates/starter-m1/start.sh bin {rel}",
    }


def make_handler(
    meta: Dict[str, Any],
    ui_dir: Path,
    frame_provider: Optional[Callable[[int], List[str]]] = None,
):
    class StarterHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlsplit(self.path)
            route = parsed.path

            if route == "/instance":
                body = meta["instance"].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if route == "/meta":
                self._send_json(200, meta)
                return

            if route == "/frame":
                qs = parse_qs(parsed.query)
                pressed_mask = 0
                for raw_key in qs.get("pressed", []):
                    for token in raw_key.split(","):
                        pressed_mask |= KEY_BITS.get(token.strip().upper(), 0)
                if frame_provider is None:
                    self._send_json(200, {"ok": True, "lines": [meta["play_name"], f"SHA {meta['sha8']}"]})
                    return
                try:
                    lines = frame_provider(pressed_mask)
                except FrameTimeoutError as exc:
                    self._send_json(504, {"ok": False, "error": str(exc)})
                    return
                except Exception as exc:  # noqa: BLE001
                    self._send_json(500, {"ok": False, "error": str(exc)})
                    return
                self._send_json(200, {"ok": True, "lines": lines})
                return

            if route in ("/", "/index.html"):
                page = (ui_dir / "index.html").read_text(encoding="utf-8")
                page = (
                    page.replace("__PLAY_NAME__", html.escape(str(meta["play_name"]), quote=True))
                    .replace("__SHA8__", html.escape(str(meta["sha8"]), quote=True))
                    .replace("__BUILD_CMD__", html.escape(str(meta["build_cmd"]), quote=True))
                )
                body = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if route == "/preview.js":
                body = (ui_dir / "preview.js").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            self.send_error(404, "Not Found")

    return StarterHandler


def run_with_timeout_process(cmd: list[str], timeout: float = FRAME_TIMEOUT_SEC) -> Tuple[int, str]:
    """辅助函数：以 FrameReader 读取首帧并在超时后安全终止子进程。"""
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    reader = FrameReader(proc.stdout)
    try:
        frame = reader.read_frame(timeout=timeout)
        return 0, frame.strip()
    except FrameTimeoutError as exc:
        proc.terminate()
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=1.0)
        return 504, str(exc)
    finally:
        reader.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1.0)
        if proc.stdout is not None:
            proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动 AICookie Starter M1 本地预览服务")
    parser.add_argument("source", type=Path, help="玩法 C 源码路径")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=0, help="监听端口（0 为由 OS 原子分配空闲端口）")
    args = parser.parse_args(argv)

    source_path = args.source.resolve()
    if not source_path.is_file():
        print(f"错误：源码文件不存在: {source_path}", file=sys.stderr)
        return 2

    starter_dir = Path(__file__).resolve().parent
    repo_root = starter_dir.parent.parent
    ui_dir = starter_dir / "preview_ui"
    tmp_dir = tempfile.TemporaryDirectory(prefix="aicookie-host-preview-")
    atexit.register(tmp_dir.cleanup)

    session: Optional[CompiledPlaySession] = None
    frame_provider: Optional[Callable[[int], List[str]]] = None
    host_cc_ready = False
    try:
        exe = compile_play_source(source_path, starter_dir, Path(tmp_dir.name))
        session = CompiledPlaySession(exe, timeout=FRAME_TIMEOUT_SEC)
        atexit.register(session.close)
        frame_provider = lambda mask: session.step(pressed_mask=mask)  # type: ignore[union-attr]
        host_cc_ready = True
    except RuntimeError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    meta = compute_source_meta(source_path, repo_root, host_cc_ready=host_cc_ready)

    try:
        server = ExclusiveHTTPServer((args.host, args.port), make_handler(meta, ui_dir, frame_provider))
        bound_port = server.server_address[1]
    except OSError as exc:
        print(f"端口不可用（{args.host}:{args.port}），请核对原预览进程，或使用 --port 0：{exc}", file=sys.stderr)
        return 2

    print(
        f"AICookie Starter 预览已启动: http://{args.host}:{bound_port}/  ({meta['play_name']} · {meta['sha8']})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if session is not None:
            session.close()
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
