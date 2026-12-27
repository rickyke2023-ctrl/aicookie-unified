#!/usr/bin/env python3
"""AICookie 标准发布包生成与校验 CLI（零第三方强依赖，纯标准库可解析 PNG/JPEG/WebP 尺寸）。"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.verify_firmware import MAX_APP_BYTES_DEFAULT, verify_firmware  # noqa: E402

ALLOWED_BOARDS = {"m1-121-ips", "m1-120-tn", "m1-120-ips", "m1-110-tn"}
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
MAX_COVER_BYTES = 10 * 1024 * 1024
ASPECT_TOLERANCE = 0.015  # 允许 <=1.5% 取整误差

# 玩家向文案禁用底层硬件黑话（对标 AI Passport publisher v1.16.0）
JARGON_PATTERNS = (
    re.compile(r"\bESP32(?:-S3|-C3|-C5)?\b", re.IGNORECASE),
    re.compile(r"\bES8311\b", re.IGNORECASE),
    re.compile(r"\bJD9853\b", re.IGNORECASE),
    re.compile(r"\bSTK8321\b", re.IGNORECASE),
    re.compile(r"\bST7789\b", re.IGNORECASE),
    re.compile(r"\bI2C\b|\bSPI\b|\bI2S\b|\bLVGL\b|\bGPIO\d*\b", re.IGNORECASE),
    re.compile(r"\bPSRAM\b|\bSHA-256\b", re.IGNORECASE),
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_image_size(path: Path) -> Tuple[int, int, str]:
    """纯标准库解析 PNG / JPEG / WebP 宽高。"""
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h), "png"

    if data.startswith(b"\xff\xd8"):
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                break
            marker = data[i + 1]
            i += 2
            if marker in (0xD8, 0xD9):
                continue
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 3 : i + 7])
                return int(w), int(h), "jpeg"
            i += seg_len
        raise ValueError("JPEG 文件缺少 SOF 帧头，无法读取尺寸")

    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X":
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return w, h, "webp"
        if chunk == b"VP8 " and len(data) >= 30:
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF, "webp"
        if chunk == b"VP8L" and len(data) >= 25:
            bits = struct.unpack("<I", data[21:25])[0]
            w = (bits & 0x3FFF) + 1
            h = ((bits >> 14) & 0x3FFF) + 1
            return w, h, "webp"

    raise ValueError(f"不支持或损坏的封面图片格式: {path}")


def check_cover(cover_path: Path) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    if not cover_path.is_file():
        return None, [f"封面文件不存在: {cover_path}"]
    size_bytes = cover_path.stat().st_size
    if size_bytes == 0 or size_bytes > MAX_COVER_BYTES:
        return None, [f"封面体积异常: {size_bytes:,} B（允许 1..{MAX_COVER_BYTES:,} B）"]
    try:
        w, h, fmt = parse_image_size(cover_path)
    except ValueError as exc:
        return None, [str(exc)]

    if w < 120 or h < 160:
        errors.append(f"封面分辨率过小: {w}×{h}（至少 120×160）")
    ratio = w / h if h else 0.0
    if abs(ratio - 0.75) > ASPECT_TOLERANCE:
        errors.append(f"封面宽高比必须为 3:4 竖版，当前 {w}×{h}（比例 {ratio:.3f}）")
    if errors:
        return None, errors
    return (
        {
            "filename": cover_path.name,
            "format": fmt,
            "width": w,
            "height": h,
            "size_bytes": size_bytes,
            "sha256": sha256_file(cover_path),
            "aspect_ratio": "3:4",
        },
        [],
    )


def validate_meta_fields(meta: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if meta.get("content_format") != 2:
        errors.append("content_format 必须为 2（拆开 description / instructions / changelog）")

    play_id = str(meta.get("id", ""))
    if not SLUG_RE.match(play_id):
        errors.append(f"id 不符合 slug 规范（小写字母/数字/连字符）: {play_id!r}")

    title = str(meta.get("title", "")).strip()
    if not title or len(title) > 40:
        errors.append("title 须为 1..40 字")

    ver = str(meta.get("version", ""))
    if not SEMVER_RE.match(ver):
        errors.append(f"version 须为 SemVer (x.y.z): {ver!r}")

    min_lv = str(meta.get("min_launcher_ver", ""))
    if not SEMVER_RE.match(min_lv):
        errors.append(f"min_launcher_ver 须为 SemVer (x.y.z): {min_lv!r}")

    boards = meta.get("board_compat")
    if not isinstance(boards, list) or not boards:
        errors.append("board_compat 须为非空数组")
    else:
        invalid = [b for b in boards if b not in ALLOWED_BOARDS]
        if invalid:
            errors.append(f"board_compat 含未知 Hardware ID: {invalid}（允许 {sorted(ALLOWED_BOARDS)}）")

    for field_name in ("category", "description", "instructions", "changelog"):
        val = str(meta.get(field_name, "")).strip()
        if not val:
            errors.append(f"缺失必填字段: {field_name}")

    # 检查玩家向文案不含工程黑话
    for field_name in ("description", "instructions"):
        text = str(meta.get(field_name, ""))
        for pat in JARGON_PATTERNS:
            m = pat.search(text)
            if m:
                errors.append(f"玩家向字段 {field_name} 含底层工程术语「{m.group(0)}」，请改写为玩家能懂的操作描述")

    return errors


def pack_package(
    meta_path: Path,
    firmware_path: Path,
    cover_path: Path,
    out_dir: Path,
    *,
    max_bytes: int = MAX_APP_BYTES_DEFAULT,
) -> Tuple[int, List[str]]:
    errors: List[str] = []
    if not meta_path.is_file():
        return 1, [f"meta 文件不存在: {meta_path}"]
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return 1, [f"meta JSON 解析失败: {exc}"]

    errors.extend(validate_meta_fields(meta))

    fw_res = verify_firmware(firmware_path, max_bytes=max_bytes)
    if not fw_res.ok:
        errors.extend([f"固件校验失败: {e}" for e in fw_res.errors])

    cover_info, cover_errs = check_cover(cover_path)
    errors.extend(cover_errs)

    if errors:
        return 1, errors

    assert cover_info is not None
    out_dir.mkdir(parents=True, exist_ok=True)
    fw_dest_name = f"{meta['id']}-{meta['version']}.bin"
    cover_dest_name = f"cover.{cover_info['format']}"
    shutil.copy2(firmware_path, out_dir / fw_dest_name)
    shutil.copy2(cover_path, out_dir / cover_dest_name)

    cover_info["filename"] = cover_dest_name
    manifest: Dict[str, Any] = {
        "schema_version": 1,
        "content_format": 2,
        "id": meta["id"],
        "title": meta["title"],
        "version": meta["version"],
        "author": meta.get("author", "unknown"),
        "category": meta["category"],
        "board_compat": meta["board_compat"],
        "min_launcher_ver": meta["min_launcher_ver"],
        "description": meta["description"],
        "instructions": meta["instructions"],
        "changelog": meta["changelog"],
        "keys": meta.get("keys", {}),
        "firmware": {
            "filename": fw_dest_name,
            "size_bytes": fw_res.file_bytes,
            "sha256": fw_res.file_sha256,
            "app_offset": fw_res.app_offset,
            "app_bytes": fw_res.app_bytes,
            "app_sha256": fw_res.app_sha256,
            "extracted_partition": fw_res.extracted_partition,
            "chip_id": f"0x{fw_res.chip_id:04X}",
            "mode": fw_res.mode,
            "max_bytes": max_bytes,
        },
        "cover": cover_info,
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0, [f"packed: {manifest_path}"]


def verify_manifest(manifest_path: Path) -> Tuple[int, List[str]]:
    if not manifest_path.is_file():
        return 1, [f"manifest 不存在: {manifest_path}"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return 1, [f"manifest JSON 解析失败: {exc}"]

    errors: List[str] = []
    if manifest.get("schema_version") != 1:
        errors.append(f"schema_version 必须为 1（当前 {manifest.get('schema_version')!r}）")
    errors.extend(validate_meta_fields(manifest))

    base_dir = manifest_path.parent
    fw = manifest.get("firmware") or {}
    fw_name = fw.get("filename")
    if not fw_name:
        errors.append("manifest 缺少 firmware.filename")
    else:
        fw_path = base_dir / fw_name
        max_bytes = int(fw.get("max_bytes", MAX_APP_BYTES_DEFAULT))
        fw_res = verify_firmware(fw_path, max_bytes=min(max_bytes, MAX_APP_BYTES_DEFAULT), manifest_path=manifest_path)
        if not fw_res.ok:
            errors.extend([f"固件校验失败: {e}" for e in fw_res.errors])

    cover = manifest.get("cover") or {}
    cover_name = cover.get("filename")
    if not cover_name:
        errors.append("manifest 缺少 cover.filename")
    else:
        cover_path = base_dir / cover_name
        cover_info, cover_errs = check_cover(cover_path)
        errors.extend(cover_errs)
        if cover_info:
            if cover.get("sha256") != cover_info["sha256"]:
                errors.append(
                    f"封面 SHA-256 不一致（manifest={cover.get('sha256')}, actual={cover_info['sha256']}）"
                )
            if cover.get("width") != cover_info["width"] or cover.get("height") != cover_info["height"]:
                errors.append("封面宽高字段与实际文件不一致")

    if errors:
        return 1, errors
    return 0, [f"manifest OK: {manifest['id']} v{manifest['version']} ({', '.join(manifest['board_compat'])})"]


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AICookie 标准发布包 CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pack = sub.add_parser("pack", help="生成发布包目录与 manifest.json")
    p_pack.add_argument("--meta", type=Path, required=True)
    p_pack.add_argument("--firmware", type=Path, required=True)
    p_pack.add_argument("--cover", type=Path, required=True)
    p_pack.add_argument("--out", type=Path, required=True)
    p_pack.add_argument("--max-bytes", type=int, default=MAX_APP_BYTES_DEFAULT)

    p_verify = sub.add_parser("verify", help="校验已有发布包 manifest.json")
    p_verify.add_argument("--manifest", type=Path, required=True)

    sub.add_parser("authorize-hint", help="输出未来云端授权码安全接入说明")

    args = parser.parse_args(argv)
    if args.cmd == "authorize-hint":
        print("未来接入云端发布 API 时：授权码（create_once/update_once）必须经 stdin 传入，严禁写入代码或命令行历史。")
        return 0

    if args.cmd == "pack":
        code, lines = pack_package(
            args.meta, args.firmware, args.cover, args.out, max_bytes=args.max_bytes
        )
    else:
        code, lines = verify_manifest(args.manifest)

    for line in lines:
        print(line, file=sys.stderr if code else sys.stdout)
    print(f"publisher {args.cmd}: {'PASS' if code == 0 else 'FAIL'}", file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
