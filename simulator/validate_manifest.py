#!/usr/bin/env python3
"""独立校验 simulator 可加载的 play.meta.json 或发布包 manifest.json。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from publisher.build_package import ALLOWED_BOARDS, validate_meta_fields  # noqa: E402
from tools.verify_firmware import MAX_APP_BYTES_DEFAULT  # noqa: E402


def validate_simulator_manifest(path: Path) -> Tuple[bool, Dict[str, Any], List[str]]:
    if not path.is_file():
        return False, {}, [f"文件不存在: {path}"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, {}, [f"JSON 解析失败: {exc}"]

    if not isinstance(data, dict):
        return False, {}, ["manifest 顶层必须是 JSON 对象"]

    errors: List[str] = []
    # 同时兼容轻量 play.meta.json 与完整 publisher manifest.json
    errors.extend(validate_meta_fields(data))

    fw = data.get("firmware")
    if fw is not None:
        if not isinstance(fw, dict):
            errors.append("firmware 字段须为对象")
        else:
            chip = fw.get("chip_id")
            if chip != "0x0009":
                errors.append(f"仅允许 ESP32-S3 (0x0009)，当前 {chip!r}")
            size = fw.get("size_bytes")
            if not isinstance(size, int) or size <= 0 or size > MAX_APP_BYTES_DEFAULT:
                errors.append(f"firmware.size_bytes 越界（须为 1..{MAX_APP_BYTES_DEFAULT:,}）: {size!r}")
            sha = str(fw.get("sha256", ""))
            if len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha):
                errors.append("firmware.sha256 须为 64 位小写十六进制字符串")

    boards = data.get("board_compat") or []
    summary = {
        "id": data.get("id"),
        "title": data.get("title"),
        "version": data.get("version"),
        "board_compat": [b for b in boards if b in ALLOWED_BOARDS],
        "min_launcher_ver": data.get("min_launcher_ver"),
        "has_firmware_block": fw is not None,
    }
    return (len(errors) == 0), summary, errors


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 AICookie 模拟器 manifest / play.meta.json")
    parser.add_argument("manifest", type=Path, help="JSON 文件路径")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = parser.parse_args(argv)

    ok, summary, errors = validate_simulator_manifest(args.manifest)
    if args.json:
        print(json.dumps({"ok": ok, "summary": summary, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        print(f"validate_manifest: {'PASS' if ok else 'FAIL'} ({args.manifest})")
        if summary.get("id"):
            print(f"  play: {summary['title']} ({summary['id']} v{summary['version']})")
            print(f"  boards: {', '.join(summary['board_compat'])}, min_launcher={summary['min_launcher_ver']}")
        for err in errors:
            print(f"  [FAIL] {err}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
