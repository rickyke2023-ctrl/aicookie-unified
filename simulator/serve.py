#!/usr/bin/env python3
"""AICookie 本地浏览器预览与模拟器 HTTP 服务（零外部依赖）。"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

REPO_ROOT = Path(__file__).resolve().parent.parent
SIM_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulator.validate_manifest import validate_simulator_manifest  # noqa: E402

IS_WINDOWS = os.name == "nt"


def apply_exclusive_port(sock: socket.socket) -> None:
    if IS_WINDOWS and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        apply_exclusive_port(probe)
        probe.bind((host, 0))
        return int(probe.getsockname()[1])


class ExclusiveSimServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        apply_exclusive_port(self.socket)
        super().server_bind()


def make_handler(manifest_path: Path):
    instance_id = secrets.token_hex(4)

    class SimHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, path: Path) -> None:
            if not path.is_file():
                self.send_error(404, "Not Found")
                return
            mime, _ = mimetypes.guess_type(str(path))
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            route = self.path.split("?", 1)[0]
            if route == "/meta":
                ok, summary, _ = validate_simulator_manifest(manifest_path)
                self._send_json(
                    200,
                    {
                        "instance": instance_id,
                        "service": "aicookie-simulator",
                        "manifest_path": str(manifest_path.name),
                        "manifest_ok": ok,
                        "play": summary,
                    },
                )
                return

            if route == "/api/manifest":
                ok, summary, errors = validate_simulator_manifest(manifest_path)
                raw_data = {}
                if manifest_path.is_file():
                    try:
                        raw_data = json.loads(manifest_path.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        raw_data = {}
                self._send_json(
                    200 if ok else 422,
                    {"ok": ok, "summary": summary, "errors": errors, "manifest": raw_data},
                )
                return

            if route in ("/", "/index.html"):
                self._send_file(SIM_DIR / "index.html")
                return
            if route == "/style.css":
                self._send_file(SIM_DIR / "style.css")
                return
            if route == "/simulator.js":
                self._send_file(SIM_DIR / "simulator.js")
                return

            self.send_error(404, "Not Found")

    return SimHandler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动 AICookie 本地浏览器预览与模拟器")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=8765, help="监听端口（0 为自动分配空闲端口）")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=REPO_ROOT / "examples" / "hello-cookie" / "play.meta.json",
        help="要加载校验的 manifest / play.meta.json",
    )
    args = parser.parse_args(argv)

    try:
        port = find_free_port(args.host) if args.port == 0 else args.port
        server = ExclusiveSimServer((args.host, port), make_handler(args.manifest.resolve()))
    except OSError as exc:
        print(f"端口不可用（{args.host}:{args.port}）：{exc}", file=sys.stderr)
        return 2

    print(f"AICookie Simulator 已启动: http://{args.host}:{port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
