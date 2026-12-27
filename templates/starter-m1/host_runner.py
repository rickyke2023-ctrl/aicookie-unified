#!/usr/bin/env python3
"""AICookie Starter M1 主机预览服务（整合 PR #1 的 5 项 P0 修复）。

关键特性：
- /meta 返回 JSON: { instance, play_name, sha8, source_sha256, rel, build_cmd }
- /instance 保留纯文本实例 ID 兼容
- 端口绑定：Windows 自动设置 SO_EXCLUSIVEADDRUSE，防止双开复用同一端口串线
- 显式 --port 若被占用直接报错并退出码 2；--port 0 自动选择空闲端口
- FrameReader：为子进程 stdout 提供 3.0s 单帧超时保护；超时后回收子进程并返回 HTTP 504
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import secrets
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

FRAME_TIMEOUT_SEC = 3.0
IS_WINDOWS = os.name == "nt"


class FrameTimeoutError(TimeoutError):
    """子进程单帧响应超过 FRAME_TIMEOUT_SEC。"""


class FrameReader:
    """跨平台非阻塞行读取器（每子进程 1 个 daemon 读线程 + 有界队列）。"""

    def __init__(self, stream: Any, max_queue: int = 32) -> None:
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


def apply_exclusive_port_option(sock: socket.socket) -> None:
    """Windows 下启用 SO_EXCLUSIVEADDRUSE，避免端口被多进程复用串线。"""
    if IS_WINDOWS and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        apply_exclusive_port_option(probe)
        probe.bind((host, 0))
        return int(probe.getsockname()[1])


def bind_check_port(host: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        apply_exclusive_port_option(probe)
        probe.bind((host, port))


class ExclusiveHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        apply_exclusive_port_option(self.socket)
        super().server_bind()


def compute_source_meta(source_path: Path, repo_root: Path) -> Dict[str, Any]:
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
        "build_cmd": f"bash templates/starter-m1/start.sh bin {rel}",
    }


def make_handler(meta: Dict[str, Any], ui_dir: Path, frame_provider: Optional[Any] = None):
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
            if self.path == "/instance":
                body = meta["instance"].encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/meta":
                self._send_json(200, meta)
                return

            if self.path == "/frame":
                if frame_provider is None:
                    self._send_json(200, {"ok": True, "lines": [meta["play_name"], f"SHA {meta['sha8']}"]})
                    return
                try:
                    data = frame_provider()
                except FrameTimeoutError as exc:
                    self._send_json(504, {"ok": False, "error": str(exc)})
                    return
                except Exception as exc:  # noqa: BLE001
                    self._send_json(500, {"ok": False, "error": str(exc)})
                    return
                self._send_json(200, {"ok": True, "data": data})
                return

            if self.path in ("/", "/index.html"):
                html = (ui_dir / "index.html").read_text(encoding="utf-8")
                html = (
                    html.replace("__PLAY_NAME__", meta["play_name"])
                    .replace("__SHA8__", meta["sha8"])
                    .replace("__BUILD_CMD__", meta["build_cmd"])
                )
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/preview.js":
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
    parser.add_argument("--port", type=int, default=0, help="监听端口（0 为自动分配空闲端口）")
    args = parser.parse_args(argv)

    source_path = args.source.resolve()
    if not source_path.is_file():
        print(f"错误：源码文件不存在: {source_path}", file=sys.stderr)
        return 2

    repo_root = Path(__file__).resolve().parent.parent.parent
    ui_dir = Path(__file__).resolve().parent / "preview_ui"
    meta = compute_source_meta(source_path, repo_root)

    try:
        port = find_free_port(args.host) if args.port == 0 else args.port
        if args.port != 0:
            bind_check_port(args.host, port)
        server = ExclusiveHTTPServer((args.host, port), make_handler(meta, ui_dir))
    except OSError as exc:
        print(f"端口不可用（{args.host}:{args.port}），请核对原预览进程，或使用 --port 0：{exc}", file=sys.stderr)
        return 2

    print(f"AICookie Starter 预览已启动: http://{args.host}:{port}/  ({meta['play_name']} · {meta['sha8']})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
