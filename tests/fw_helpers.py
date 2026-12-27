"""合成 ESP32-S3 应用镜像与 0x8000 分区表合并包的测试夹具工厂。"""

from __future__ import annotations

import hashlib
import struct
from typing import List, Optional, Tuple


def build_esp_image(
    *,
    chip_id: int = 0x0009,
    magic: int = 0xE9,
    segments: Optional[List[Tuple[int, bytes]]] = None,
    append_sha256: bool = True,
    entry_addr: int = 0x42000100,
    corrupt_checksum: bool = False,
    corrupt_sha256: bool = False,
) -> bytes:
    if segments is None:
        segments = [
            (0x3C020000, b"\x11\x22\x33\x44" * 32),
            (0x42000020, b"\xAA\x55\x01\x02" * 64),
        ]

    hdr = bytearray(24)
    hdr[0] = magic
    hdr[1] = len(segments)
    hdr[2] = 0x02  # DIO
    hdr[3] = 0x2F  # 16MB 80MHz
    struct.pack_into("<I", hdr, 4, entry_addr)
    hdr[12:14] = struct.pack("<H", chip_id)
    hdr[23] = 1 if append_sha256 else 0

    body = bytearray()
    checksum = 0xEF
    for load_addr, payload in segments:
        body.extend(struct.pack("<II", load_addr, len(payload)))
        body.extend(payload)
        for b in payload:
            checksum ^= b

    buf = bytearray(hdr) + body
    pad_total = (len(buf) + 16) & ~15
    buf.extend(b"\x00" * (pad_total - len(buf)))
    ck = (checksum ^ 0xFF) & 0xFF if corrupt_checksum else (checksum & 0xFF)
    buf[-1] = ck

    if append_sha256:
        digest = hashlib.sha256(bytes(buf)).digest()
        if corrupt_sha256:
            digest = bytes([digest[0] ^ 0xFF]) + digest[1:]
        buf.extend(digest)
    return bytes(buf)


def build_partition_table(
    entries: List[Tuple[str, int, int, int, int]],
    *,
    corrupt_md5: bool = False,
    include_md5: bool = True,
) -> bytes:
    raw = bytearray()
    for name, ptype, subtype, offset, size in entries:
        label = name.encode("ascii")[:16].ljust(16, b"\x00")
        raw.extend(struct.pack("<2sBBII16sI", b"\xaa\x50", ptype, subtype, offset, size, label, 0))
    if include_md5:
        md5 = hashlib.md5(bytes(raw)).digest()
        if corrupt_md5:
            md5 = bytes([md5[0] ^ 0xFF]) + md5[1:]
        raw.extend(b"\xeb\xeb" + b"\xff" * 14 + md5)
    return bytes(raw).ljust(0x1000, b"\xff")


def build_merged_image(
    *,
    factory_img: Optional[bytes] = None,
    game0_img: Optional[bytes] = None,
    corrupt_md5: bool = False,
    include_md5: bool = True,
    include_game0_entry: bool = True,
    overlapping_partitions: bool = False,
    unaligned_game0: bool = False,
    low_offset_partition: bool = False,
    total_size: Optional[int] = None,
) -> bytes:
    if factory_img is None:
        factory_img = build_esp_image(chip_id=0x0009, segments=[(0x3C000000, b"\x01" * 64)])

    nvs_off = 0x4000 if low_offset_partition else 0x9000
    parts: List[Tuple[str, int, int, int, int]] = [
        ("nvs", 0x01, 0x02, nvs_off, 0x6000),
        ("factory", 0x00, 0x00, 0x10000, 0x10000),
    ]
    if include_game0_entry:
        if overlapping_partitions:
            g0_off = 0x18000
        elif unaligned_game0:
            g0_off = 0x21000
        else:
            g0_off = 0x20000
        parts.append(("game_0", 0x00, 0x10, g0_off, 0x10000))
    else:
        g0_off = 0x20000

    size = total_size if total_size is not None else (0x24000 if (include_game0_entry and game0_img) else 0x20000)
    buf = bytearray(b"\xff" * size)
    pt = build_partition_table(parts, corrupt_md5=corrupt_md5, include_md5=include_md5)
    buf[0x8000 : 0x8000 + len(pt)] = pt
    buf[0x10000 : 0x10000 + len(factory_img)] = factory_img
    if game0_img is not None and g0_off < len(buf):
        buf[g0_off : g0_off + len(game0_img)] = game0_img
    return bytes(buf)
