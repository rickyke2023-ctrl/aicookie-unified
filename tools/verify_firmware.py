#!/usr/bin/env python3
"""AICookie ESP32-S3 固件强门禁校验器。

校验项目：
1. 支持两种输入形态：
   - 独立应用镜像（app.bin）；
   - 包含 0x8000 分区表的合并镜像（merged.bin）：校验结构特征、强制存在 MD5 校验项、
     偏移 >= 0x9000、app 分区 64 KiB 对齐、无重叠，并提取首个非 factory 应用分区。
2. ESP32 镜像魔数必须为 0xE9。
3. 芯片 ID 必须为 ESP32-S3（0x0009），拒绝 C3(0x0005)/C5/其他芯片。
4. 镜像段头完整无截断（放行 load_addr==0 && data_len==0 合法 MMU 填充段），非零段地址不重叠。
5. 应用段字节长度 <= 2,621,440 B（2.50 MB，可用 --max-bytes 收紧）。
6. 校验镜像尾部 XOR 校验和与可选附加 SHA-256 摘要。
7. 可选核对 --expect-sha256 与 --manifest（含整数类型安全校验）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ESP_IMAGE_MAGIC = 0xE9
ESP32S3_CHIP_ID = 0x0009
CHIP_NAMES = {
    0x0000: "ESP32",
    0x0002: "ESP32-S2",
    0x0005: "ESP32-C3",
    0x0009: "ESP32-S3",
    0x000C: "ESP32-C2",
    0x000D: "ESP32-C6",
    0x0010: "ESP32-H2",
    0x0012: "ESP32-P4",
    0x0017: "ESP32-C5",
}

MAX_APP_BYTES_DEFAULT = 2_621_440  # 2.50 MB
MAX_MERGED_BYTES = 16 * 1024 * 1024  # 16 MiB Flash
PART_TABLE_OFFSET = 0x8000
PART_TABLE_SIZE = 0x1000
PART_DATA_MIN_OFFSET = 0x9000
APP_ALIGN_BYTES = 0x10000  # 64 KiB
PART_ENTRY_SIZE = 32
PART_MAGIC = b"\xaa\x50"
PART_MD5_MAGIC = b"\xeb\xeb"
HEADER_SIZE = 24
CHECKSUM_SEED = 0xEF


@dataclass
class PartitionEntry:
    name: str
    ptype: int
    subtype: int
    offset: int
    size: int
    flags: int


@dataclass
class SegmentInfo:
    index: int
    load_addr: int
    data_len: int
    file_offset: int


@dataclass
class VerifyResult:
    ok: bool
    mode: str
    file_path: str
    file_bytes: int
    file_sha256: str
    extracted_partition: Optional[str]
    app_offset: int
    app_bytes: int
    app_sha256: str
    chip_id: Optional[int]
    chip_name: Optional[str]
    segment_count: int
    entry_addr: Optional[str]
    errors: List[str]
    warnings: List[str]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_partition_table(data: bytes) -> Tuple[List[PartitionEntry], List[str]]:
    errors: List[str] = []
    if len(data) < PART_TABLE_OFFSET + PART_ENTRY_SIZE:
        return [], ["合并包长度不足以容纳 0x8000 分区表"]

    table = data[PART_TABLE_OFFSET : PART_TABLE_OFFSET + PART_TABLE_SIZE]
    entries: List[PartitionEntry] = []
    raw_entries = bytearray()
    seen_md5 = False

    for idx in range(0, len(table), PART_ENTRY_SIZE):
        chunk = table[idx : idx + PART_ENTRY_SIZE]
        if len(chunk) < PART_ENTRY_SIZE:
            break
        if chunk == b"\xff" * PART_ENTRY_SIZE:
            break
        magic = chunk[:2]
        if magic == PART_MD5_MAGIC:
            seen_md5 = True
            expected_md5 = chunk[16:32]
            actual_md5 = hashlib.md5(bytes(raw_entries)).digest()
            if expected_md5 != actual_md5:
                errors.append(
                    f"0x8000 分区表 MD5 校验失败（期望 {expected_md5.hex()}，实际 {actual_md5.hex()}）"
                )
            break
        if magic != PART_MAGIC:
            errors.append(f"0x8000 分区表第 {idx // PART_ENTRY_SIZE} 项魔数错误: {magic.hex()}")
            break
        raw_entries.extend(chunk)
        ptype, subtype, offset, size = struct.unpack_from("<BBII", chunk, 2)
        label_raw = chunk[12:28].split(b"\x00", 1)[0]
        name = label_raw.decode("ascii", errors="replace")
        (flags,) = struct.unpack_from("<I", chunk, 28)
        entries.append(
            PartitionEntry(
                name=name,
                ptype=ptype,
                subtype=subtype,
                offset=offset,
                size=size,
                flags=flags,
            )
        )

    if not entries and not errors:
        errors.append("0x8000 分区表为空")
    elif entries and not seen_md5 and not errors:
        errors.append("0x8000 分区表缺少强制 MD5 校验项（0xEBEB）")

    ordered = sorted(entries, key=lambda e: e.offset)
    for i, cur in enumerate(ordered):
        if cur.offset < PART_DATA_MIN_OFFSET:
            errors.append(f"分区 {cur.name} 偏移 {hex(cur.offset)} 非法（必须 >= 0x9000）")
        if cur.ptype == 0x00 and (cur.offset % APP_ALIGN_BYTES != 0):
            errors.append(f"app 分区 {cur.name} 偏移 {hex(cur.offset)} 未按 64 KiB（0x10000）对齐")
        if cur.size == 0:
            errors.append(f"分区 {cur.name} 长度为 0")
        if cur.offset + cur.size > MAX_MERGED_BYTES:
            errors.append(
                f"分区 {cur.name} 越过 16 MiB Flash 上界 ({hex(cur.offset + cur.size)})"
            )
        if i > 0:
            prev = ordered[i - 1]
            if prev.offset + prev.size > cur.offset:
                errors.append(
                    f"分区重叠: {prev.name} [{hex(prev.offset)}, {hex(prev.offset + prev.size)}) "
                    f"与 {cur.name} [{hex(cur.offset)}, {hex(cur.offset + cur.size)})"
                )
    return entries, errors


def is_merged_image(data: bytes) -> bool:
    """增强结构判定，降低普通 app.bin 在 0x8000 巧合出现 0xAA50 导致误判的概率。"""
    if len(data) < PART_TABLE_OFFSET + PART_ENTRY_SIZE:
        return False
    first = data[PART_TABLE_OFFSET : PART_TABLE_OFFSET + PART_ENTRY_SIZE]
    if first[:2] != PART_MAGIC:
        return False
    ptype, _subtype, offset, size = struct.unpack_from("<BBII", first, 2)
    if ptype not in (0x00, 0x01):
        return False
    if offset < PART_DATA_MIN_OFFSET or size == 0 or offset + size > MAX_MERGED_BYTES:
        return False
    # 若 0x0 处已是合法 ESP32-S3 扩展头且第一条分区表之后不是合法条目/MD5/0xFF，则谨慎视为合并包候选
    if len(data) >= PART_TABLE_OFFSET + PART_ENTRY_SIZE * 2:
        nxt_magic = data[PART_TABLE_OFFSET + PART_ENTRY_SIZE : PART_TABLE_OFFSET + PART_ENTRY_SIZE + 2]
        if nxt_magic not in (PART_MAGIC, PART_MD5_MAGIC, b"\xff\xff"):
            return False
    return True


def pick_app_partition(
    entries: List[PartitionEntry], requested: Optional[str]
) -> Tuple[Optional[PartitionEntry], Optional[str]]:
    app_entries = [e for e in entries if e.ptype == 0x00]
    if requested:
        for e in app_entries:
            if e.name == requested:
                return e, None
        return None, f"未在分区表中找到指定应用分区: {requested}"

    non_factory = [e for e in app_entries if e.subtype != 0x00 and e.name.lower() != "factory"]
    if not non_factory:
        return None, "合并包仅含 factory 或无非 factory 玩法应用分区，拒绝接收"
    return non_factory[0], None


def parse_esp_image(app: bytes, max_bytes: int) -> Tuple[Dict[str, Any], List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    meta: Dict[str, Any] = {
        "chip_id": None,
        "chip_name": None,
        "segment_count": 0,
        "entry_addr": None,
        "parsed_end": 0,
    }

    if len(app) == 0:
        return meta, ["应用镜像为空（0 B）"], warnings
    if len(app) < HEADER_SIZE:
        return meta, [f"应用镜像头被截断（仅 {len(app)} B，至少需要 {HEADER_SIZE} B）"], warnings

    magic = app[0]
    seg_count = app[1]
    if magic != ESP_IMAGE_MAGIC:
        errors.append(f"镜像魔数错误: 0x{magic:02X}（期望 0xE9）")
        return meta, errors, warnings

    if seg_count == 0 or seg_count > 16:
        errors.append(f"镜像段数异常: {seg_count}（合法范围 1..16）")
        return meta, errors, warnings

    (entry_addr,) = struct.unpack_from("<I", app, 4)
    (chip_id,) = struct.unpack_from("<H", app, 12)
    hash_appended = app[23]

    meta["chip_id"] = chip_id
    meta["chip_name"] = CHIP_NAMES.get(chip_id, f"UNKNOWN(0x{chip_id:04X})")
    meta["segment_count"] = seg_count
    meta["entry_addr"] = f"0x{entry_addr:08X}"

    if chip_id != ESP32S3_CHIP_ID:
        errors.append(
            f"芯片不匹配: {meta['chip_name']} (0x{chip_id:04X})，仅允许 ESP32-S3 (0x0009)"
        )

    pos = HEADER_SIZE
    segments: List[SegmentInfo] = []
    checksum = CHECKSUM_SEED
    for idx in range(seg_count):
        if pos + 8 > len(app):
            errors.append(f"第 {idx} 段头被截断（偏移 {pos}，总长 {len(app)}）")
            return meta, errors, warnings
        load_addr, data_len = struct.unpack_from("<II", app, pos)
        pos += 8
        # ESP-IDF 合法的 MMU 页对齐填充段：load_addr == 0 且 data_len == 0
        if load_addr == 0 and data_len == 0:
            segments.append(SegmentInfo(idx, 0, 0, pos))
            continue
        if data_len == 0:
            errors.append(f"第 {idx} 段长度为 0（load_addr=0x{load_addr:08X}）")
            continue
        if pos + data_len > len(app):
            errors.append(
                f"第 {idx} 段数据被截断（偏移 {pos} + {data_len} > 文件长度 {len(app)}）"
            )
            return meta, errors, warnings
        seg_data = app[pos : pos + data_len]
        for b in seg_data:
            checksum ^= b
        segments.append(SegmentInfo(idx, load_addr, data_len, pos))
        pos += data_len

    nonzero_segs = [s for s in segments if s.load_addr != 0 and s.data_len > 0]
    nonzero_segs.sort(key=lambda s: s.load_addr)
    for i in range(1, len(nonzero_segs)):
        prev = nonzero_segs[i - 1]
        cur = nonzero_segs[i]
        if prev.load_addr + prev.data_len > cur.load_addr:
            errors.append(
                f"镜像段内存地址重叠: seg#{prev.index} "
                f"[0x{prev.load_addr:08X}, 0x{prev.load_addr + prev.data_len:08X}) "
                f"与 seg#{cur.index} "
                f"[0x{cur.load_addr:08X}, 0x{cur.load_addr + cur.data_len:08X})"
            )

    pad_total = (pos + 16) & ~15
    checksum_idx = pad_total - 1
    if checksum_idx >= len(app):
        errors.append(
            f"镜像尾部校验和缺失/被截断（需要至少 {checksum_idx + 1} B，实际 {len(app)} B）"
        )
        return meta, errors, warnings

    expected_cksum = checksum & 0xFF
    actual_cksum = app[checksum_idx]
    if actual_cksum != expected_cksum:
        errors.append(
            f"镜像 XOR 校验和错误（期望 0x{expected_cksum:02X}，实际 0x{actual_cksum:02X}）"
        )

    end_offset = checksum_idx + 1
    if hash_appended == 1:
        if end_offset + 32 > len(app):
            errors.append(
                f"镜像声明含 SHA-256 摘要但文件截断（需要 {end_offset + 32} B，实际 {len(app)} B）"
            )
            return meta, errors, warnings
        app_digest_expected = app[end_offset : end_offset + 32]
        app_digest_actual = hashlib.sha256(app[:end_offset]).digest()
        if app_digest_expected != app_digest_actual:
            errors.append(
                f"镜像内置 SHA-256 校验失败（期望 {app_digest_expected.hex()}，实际 {app_digest_actual.hex()}）"
            )
        end_offset += 32
    elif hash_appended != 0:
        warnings.append(f"未知 hash_appended 标志值: {hash_appended}")

    meta["parsed_end"] = end_offset
    if end_offset > max_bytes:
        errors.append(
            f"玩法应用段超限: {end_offset:,} B > 上限 {max_bytes:,} B（超出 {end_offset - max_bytes:,} B）"
        )
    if len(app) > max_bytes:
        errors.append(
            f"玩法应用镜像体积超限: {len(app):,} B > 上限 {max_bytes:,} B"
        )

    return meta, errors, warnings


def verify_firmware(
    path: Path,
    *,
    max_bytes: int = MAX_APP_BYTES_DEFAULT,
    partition_name: Optional[str] = None,
    expect_sha256: Optional[str] = None,
    manifest_path: Optional[Path] = None,
) -> VerifyResult:
    errors: List[str] = []
    warnings: List[str] = []
    if not path.is_file():
        return VerifyResult(
            ok=False,
            mode="missing",
            file_path=str(path),
            file_bytes=0,
            file_sha256="",
            extracted_partition=None,
            app_offset=0,
            app_bytes=0,
            app_sha256="",
            chip_id=None,
            chip_name=None,
            segment_count=0,
            entry_addr=None,
            errors=[f"文件不存在: {path}"],
            warnings=[],
        )

    data = path.read_bytes()
    file_sha = sha256_hex(data)
    mode = "app"
    extracted_partition: Optional[str] = None
    app_offset = 0
    app_bytes_buf = data

    if is_merged_image(data):
        mode = "merged"
        if len(data) > MAX_MERGED_BYTES:
            errors.append(f"合并包超过 16 MiB 上限: {len(data):,} B")
        entries, pt_errors = parse_partition_table(data)
        errors.extend(pt_errors)
        if not pt_errors:
            part, pick_err = pick_app_partition(entries, partition_name)
            if pick_err:
                errors.append(pick_err)
            elif part is not None:
                extracted_partition = part.name
                app_offset = part.offset
                if part.offset >= len(data):
                    errors.append(
                        f"应用分区 {part.name} 偏移 {hex(part.offset)} 超出合并包文件长度 {hex(len(data))}"
                    )
                else:
                    raw_slice = data[part.offset : min(len(data), part.offset + part.size)]
                    if not raw_slice or all(b == 0xFF for b in raw_slice):
                        errors.append(f"应用分区 {part.name} 内容为空（全 0xFF）")
                    else:
                        meta_tmp, parse_errs, parse_warns = parse_esp_image(
                            raw_slice, max_bytes=max(len(raw_slice), max_bytes)
                        )
                        warnings.extend(parse_warns)
                        if meta_tmp["parsed_end"] > 0:
                            trailing = raw_slice[meta_tmp["parsed_end"] :]
                            if trailing and not all(b in (0xFF, 0x00) for b in trailing):
                                warnings.append(
                                    f"分区 {part.name} 镜像尾部后仍有 {len(trailing)} B 非空字节"
                                )
                            app_bytes_buf = raw_slice[: meta_tmp["parsed_end"]]
                        else:
                            errors.extend(parse_errs)
                            app_bytes_buf = b""
    elif len(data) == 0:
        errors.append("固件文件为空（0 B）")

    meta: Dict[str, Any] = {
        "chip_id": None,
        "chip_name": None,
        "segment_count": 0,
        "entry_addr": None,
        "parsed_end": 0,
    }
    if app_bytes_buf and not (mode == "merged" and errors and extracted_partition is None):
        meta, parse_errs, parse_warns = parse_esp_image(app_bytes_buf, max_bytes=max_bytes)
        errors.extend(parse_errs)
        warnings.extend(parse_warns)

    app_sha = sha256_hex(app_bytes_buf) if app_bytes_buf else ""

    if expect_sha256:
        want = expect_sha256.strip().lower()
        if file_sha != want and app_sha != want:
            errors.append(
                f"SHA-256 不一致（期望 {want}，文件 {file_sha}，提取应用段 {app_sha}）"
            )

    if manifest_path:
        if not manifest_path.is_file():
            errors.append(f"manifest 文件不存在: {manifest_path}")
        else:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"manifest JSON 解析失败: {exc}")
            else:
                fw = manifest.get("firmware") or {}
                if not isinstance(fw, dict):
                    errors.append("manifest firmware 须为对象")
                else:
                    m_sha = str(fw.get("sha256", "")).strip().lower()
                    m_size = fw.get("size_bytes")
                    if not m_sha:
                        errors.append("manifest 缺少 firmware.sha256")
                    elif m_sha != file_sha and m_sha != app_sha:
                        errors.append(
                            f"manifest firmware.sha256 不一致（manifest={m_sha}, file={file_sha}, app={app_sha}）"
                        )
                    if m_size is None:
                        errors.append("manifest 缺少 firmware.size_bytes")
                    elif isinstance(m_size, bool) or not isinstance(m_size, int):
                        errors.append(f"manifest firmware.size_bytes 须为整数（当前 {m_size!r}）")
                    elif m_size not in (len(data), len(app_bytes_buf)):
                        errors.append(
                            f"manifest firmware.size_bytes 不一致（manifest={m_size}, file={len(data)}, app={len(app_bytes_buf)}）"
                        )

    dedup_errors: List[str] = list(dict.fromkeys(errors))
    return VerifyResult(
        ok=len(dedup_errors) == 0,
        mode=mode,
        file_path=str(path),
        file_bytes=len(data),
        file_sha256=file_sha,
        extracted_partition=extracted_partition,
        app_offset=app_offset,
        app_bytes=len(app_bytes_buf),
        app_sha256=app_sha,
        chip_id=meta["chip_id"],
        chip_name=meta["chip_name"],
        segment_count=meta["segment_count"],
        entry_addr=meta["entry_addr"],
        errors=dedup_errors,
        warnings=list(dict.fromkeys(warnings)),
    )


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 AICookie ESP32-S3 固件与合并包")
    parser.add_argument("firmware", type=Path, help="待校验的 .bin 文件路径")
    parser.add_argument(
        "--max-bytes",
        type=int,
        default=MAX_APP_BYTES_DEFAULT,
        help="单玩法应用段上限字节数（默认 2,621,440 B = 2.50 MB）",
    )
    parser.add_argument("--partition", help="合并包指定提取的分区名（默认首个非 factory app 分区）")
    parser.add_argument("--expect-sha256", help="期望的 SHA-256 摘要")
    parser.add_argument("--manifest", type=Path, help="可选 manifest.json 路径，核对 SHA-256 与字节数")
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON")
    args = parser.parse_args(argv)

    res = verify_firmware(
        args.firmware,
        max_bytes=args.max_bytes,
        partition_name=args.partition,
        expect_sha256=args.expect_sha256,
        manifest_path=args.manifest,
    )

    if args.json:
        print(json.dumps(asdict(res), ensure_ascii=False, indent=2))
    else:
        status = "PASS" if res.ok else "FAIL"
        print(f"verify_firmware: {status} ({res.mode})")
        print(f"  file: {res.file_path} ({res.file_bytes:,} B, sha256={res.file_sha256[:16]}...)")
        if res.extracted_partition:
            print(
                f"  extracted: {res.extracted_partition} @ {hex(res.app_offset)} "
                f"({res.app_bytes:,} B, sha256={res.app_sha256[:16]}...)"
            )
        if res.chip_name:
            print(f"  chip: {res.chip_name} (0x{res.chip_id:04X}), segs={res.segment_count}, entry={res.entry_addr}")
        for w in res.warnings:
            print(f"  [WARN] {w}")
        for e in res.errors:
            print(f"  [FAIL] {e}", file=sys.stderr)

    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
