#!/usr/bin/env python3
"""AICookie 标准发布包生成与校验 CLI（零第三方强依赖，纯标准库解析 PNG/JPEG/WebP 尺寸）。

封面口径（对齐 AICookie 现行线上唯一事实源）：
- 默认横版 **4:3**（>= 320x240，<= 2 MiB）。
固件口径：
- mode="app"：file size_bytes <= 2,621,440 B（2.50 MB）；
- mode="merged"：file size_bytes <= 16,777,216 B（16 MiB），提取应用段 app_bytes <= 2,621,440 B。
"""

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

from tools.verify_firmware import MAX_APP_BYTES_DEFAULT, MAX_MERGED_BYTES, verify_firmware  # noqa: E402

ALLOWED_BOARDS = {"m1-121-ips", "m1-120-tn", "m1-120-ips", "m1-110-tn"}
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
MAX_COVER_BYTES = 2 * 1024 * 1024  # 线上口径：<= 2 MB
MIN_COVER_W = 320
MIN_COVER_H = 240
TARGET_ASPECT_RATIO = 4.0 / 3.0
TARGET_ASPECT_LABEL = "4:3"
ASPECT_TOLERANCE = 0.015  # 允许 <=1.5% 取整误差

# 玩家向文案禁用底层硬件黑话
JARGON_PATTERNS = (
    re.compile(r"\bESP32(?:-S3|-C3|-C5)?\b", re.IGNORECASE),
    re.compile(r"\bES8311\b", re.IGNORECASE),
    re.compile(r"\bJD9853\b", re.IGNORECASE),
    re.compile(r"\bSTK8321\b", re.IGNORECASE),
    re.compile(r"\bST7789\b", re.IGNORECASE),
    re.compile(r"\bI2C\b|\bSPI\b|\bI2S\b|\bLVGL\b|\bGPIO\d*\b", re.IGNORECASE),
    re.compile(r"\bPSRAM\b|\bSHA-256\b", re.IGNORECASE),
)

# JPEG 无长度载荷标记（RST0..RST7, SOI, EOI, TEM）
JPEG_NO_LEN_MARKERS = {0x01, 0xD8, 0xD9, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7}
JPEG_SOF_MARKERS = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_safe_filename(base_dir: Path, raw_name: Any) -> Tuple[Optional[Path], Optional[str]]:
    if not isinstance(raw_name, str) or not raw_name.strip():
        return None, "文件名缺失或非字符串"
    if raw_name in (".", "..") or "/" in raw_name or "\\" in raw_name or Path(raw_name).name != raw_name:
        return None, f"非法文件名（禁止路径分隔符或目录穿越）: {raw_name!r}"
    candidate = (base_dir / raw_name).resolve()
    try:
        candidate.relative_to(base_dir.resolve())
    except ValueError:
        return None, f"文件路径越出发布包目录: {raw_name!r}"
    return candidate, None


def parse_strict_int(val: Any) -> Optional[int]:
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    return None


def parse_image_size(path: Path) -> Tuple[int, int, str]:
    """纯标准库解析 PNG / JPEG / WebP 宽高（含 JPEG 畸形长度防死循环 DoS 保护）。"""
    data = path.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h), "png"

    if data.startswith(b"\xff\xd8"):
        n = len(data)
        i = 2
        while i < n:
            # 查找下一个 0xFF marker 起始字节
            if data[i] != 0xFF:
                raise ValueError("JPEG 帧结构损坏（预期 0xFF marker）")
            # 跳过连续 0xFF 填充字节
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = data[i]
            i += 1
            if marker == 0xD9 or marker == 0xDA:  # EOI 或 SOS（图像数据段开始）
                break
            if marker in JPEG_NO_LEN_MARKERS:
                continue
            if i + 2 > n:
                raise ValueError("JPEG 段长度字段截断")
            seg_len = struct.unpack(">H", data[i : i + 2])[0]
            if seg_len < 2 or i + seg_len > n:
                raise ValueError(f"JPEG 段长度非法: {seg_len}（防死循环/越界）")
            if marker in JPEG_SOF_MARKERS:
                if seg_len < 7 or i + 7 > n:
                    raise ValueError("JPEG SOF 段截断")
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
        return None, [f"封面体积异常: {size_bytes:,} B（允许 1..{MAX_COVER_BYTES:,} B = 2 MiB）"]
    try:
        w, h, fmt = parse_image_size(cover_path)
    except ValueError as exc:
        return None, [str(exc)]

    if w < MIN_COVER_W or h < MIN_COVER_H:
        errors.append(f"封面分辨率过小: {w}×{h}（至少 {MIN_COVER_W}×{MIN_COVER_H}）")
    ratio = w / h if h else 0.0
    if abs(ratio - TARGET_ASPECT_RATIO) > ASPECT_TOLERANCE:
        errors.append(
            f"封面宽高比必须为 {TARGET_ASPECT_LABEL} 横版，当前 {w}×{h}（比例 {ratio:.3f}）"
        )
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
            "aspect_ratio": TARGET_ASPECT_LABEL,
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

    if not isinstance(meta, dict):
        return 1, ["meta 顶层必须是 JSON 对象"]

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

    if not isinstance(manifest, dict):
        return 1, ["manifest 顶层必须是 JSON 对象"]

    errors: List[str] = []
    if manifest.get("schema_version") != 1:
        errors.append(f"schema_version 必须为 1（当前 {manifest.get('schema_version')!r}）")
    errors.extend(validate_meta_fields(manifest))

    base_dir = manifest_path.parent
    fw = manifest.get("firmware")
    if not isinstance(fw, dict):
        errors.append("manifest 缺少有效的 firmware 对象")
    else:
        fw_path, path_err = is_safe_filename(base_dir, fw.get("filename"))
        if path_err:
            errors.append(f"firmware.filename {path_err}")
        else:
            assert fw_path is not None
            max_bytes_raw = fw.get("max_bytes", MAX_APP_BYTES_DEFAULT)
            max_bytes = parse_strict_int(max_bytes_raw)
            if max_bytes is None or max_bytes <= 0 or max_bytes > MAX_APP_BYTES_DEFAULT:
                errors.append(f"firmware.max_bytes 非法（须为 1..{MAX_APP_BYTES_DEFAULT} 整数）: {max_bytes_raw!r}")
                max_bytes = MAX_APP_BYTES_DEFAULT

            m_mode = fw.get("mode")
            if m_mode not in ("app", "merged"):
                errors.append(f"firmware.mode 必须为 'app' 或 'merged'，当前 {m_mode!r}")

            m_chip = fw.get("chip_id")
            if m_chip != "0x0009":
                errors.append(f"firmware.chip_id 必须为 '0x0009'（ESP32-S3），当前 {m_chip!r}")

            fw_res = verify_firmware(fw_path, max_bytes=max_bytes, manifest_path=manifest_path)
            if not fw_res.ok:
                errors.extend([f"固件校验失败: {e}" for e in fw_res.errors])
            else:
                if fw_res.mode != m_mode:
                    errors.append(f"firmware.mode 与实际文件形态不符（manifest={m_mode}, actual={fw_res.mode}）")
                m_size = parse_strict_int(fw.get("size_bytes"))
                if m_size is None:
                    errors.append(f"firmware.size_bytes 须为整数: {fw.get('size_bytes')!r}")
                elif m_mode == "app" and m_size > MAX_APP_BYTES_DEFAULT:
                    errors.append(f"mode=app 时 firmware.size_bytes 超过 {MAX_APP_BYTES_DEFAULT:,} B")
                elif m_mode == "merged" and m_size > MAX_MERGED_BYTES:
                    errors.append(f"mode=merged 时 firmware.size_bytes 超过 {MAX_MERGED_BYTES:,} B")
                elif m_size != fw_res.file_bytes:
                    errors.append(f"firmware.size_bytes 与文件字节数不符（manifest={m_size}, actual={fw_res.file_bytes}）")

                m_app_bytes = parse_strict_int(fw.get("app_bytes"))
                if m_app_bytes is None:
                    errors.append(f"firmware.app_bytes 须为整数: {fw.get('app_bytes')!r}")
                elif m_app_bytes > MAX_APP_BYTES_DEFAULT or m_app_bytes != fw_res.app_bytes:
                    errors.append(
                        f"firmware.app_bytes 异常（manifest={m_app_bytes}, actual={fw_res.app_bytes}）"
                    )

                m_app_sha = str(fw.get("app_sha256", "")).strip().lower()
                if m_app_sha != fw_res.app_sha256:
                    errors.append(
                        f"firmware.app_sha256 不一致（manifest={m_app_sha}, actual={fw_res.app_sha256}）"
                    )

    cover = manifest.get("cover")
    if not isinstance(cover, dict):
        errors.append("manifest 缺少有效的 cover 对象")
    else:
        cover_path, c_err = is_safe_filename(base_dir, cover.get("filename"))
        if c_err:
            errors.append(f"cover.filename {c_err}")
        else:
            assert cover_path is not None
            cover_info, cover_errs = check_cover(cover_path)
            errors.extend(cover_errs)
            if cover_info:
                if cover.get("sha256") != cover_info["sha256"]:
                    errors.append(
                        f"封面 SHA-256 不一致（manifest={cover.get('sha256')}, actual={cover_info['sha256']}）"
                    )
                if cover.get("format") != cover_info["format"]:
                    errors.append(f"封面格式字段与实际不符（manifest={cover.get('format')}, actual={cover_info['format']}）")
                if cover.get("aspect_ratio") != TARGET_ASPECT_LABEL:
                    errors.append(f"封面 aspect_ratio 必须为 {TARGET_ASPECT_LABEL}，当前 {cover.get('aspect_ratio')!r}")
                if cover.get("size_bytes") != cover_info["size_bytes"]:
                    errors.append("封面 size_bytes 字段与实际文件不一致")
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
