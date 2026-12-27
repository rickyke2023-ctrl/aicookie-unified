from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from publisher.build_package import pack_package, parse_image_size, verify_manifest  # noqa: E402
from tests.fw_helpers import build_esp_image, build_merged_image  # noqa: E402


def write_solid_png(path: Path, width: int, height: int, rgb: tuple[int, int, int] = (20, 40, 60)) -> None:
    """纯标准库生成合法 RGB PNG（零第三方依赖）。"""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + bytes(rgb) * width
    idat = zlib.compress(row * height, level=1)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    path.write_bytes(png)


class PublisherTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.fw = self.tmp / "hello.bin"
        self.fw.write_bytes(build_esp_image(chip_id=0x0009))
        self.cover_ok = self.tmp / "cover-4x3.png"
        write_solid_png(self.cover_ok, 480, 360)
        self.meta_ok = ROOT / "examples" / "hello-cookie" / "play.meta.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pack_and_verify_roundtrip_and_tamper_guards(self) -> None:
        out_dir = self.tmp / "pkg"
        code, msgs = pack_package(self.meta_ok, self.fw, self.cover_ok, out_dir)
        self.assertEqual(code, 0, msgs)
        manifest = out_dir / "manifest.json"
        code, msgs = verify_manifest(manifest)
        self.assertEqual(code, 0, msgs)

        base = json.loads(manifest.read_text(encoding="utf-8"))

        # 逐项篡改必须全部拦截
        tamper_cases = [
            ("fw sha256", lambda d: d["firmware"].__setitem__("sha256", "a" * 64)),
            ("fw app_sha256", lambda d: d["firmware"].__setitem__("app_sha256", "b" * 64)),
            ("fw app_bytes", lambda d: d["firmware"].__setitem__("app_bytes", 99)),
            ("fw chip_id", lambda d: d["firmware"].__setitem__("chip_id", "0x0005")),
            ("fw mode", lambda d: d["firmware"].__setitem__("mode", "merged")),
            ("fw size str", lambda d: d["firmware"].__setitem__("size_bytes", "100")),
            ("fw traversal", lambda d: d["firmware"].__setitem__("filename", "../hello.bin")),
            ("cover traversal", lambda d: d["cover"].__setitem__("filename", "../cover-4x3.png")),
            ("cover aspect", lambda d: d["cover"].__setitem__("aspect_ratio", "3:4")),
        ]
        for label, mutate in tamper_cases:
            d = json.loads(json.dumps(base))
            mutate(d)
            manifest.write_text(json.dumps(d), encoding="utf-8")
            code, msgs = verify_manifest(manifest)
            self.assertEqual(code, 1, f"未拦截篡改场景: {label} ({msgs})")

    def test_merged_firmware_pack_and_verify(self) -> None:
        game0 = build_esp_image(chip_id=0x0009, segments=[(0x3C030000, b"\x5A" * 128)])
        merged = self.tmp / "merged.bin"
        merged.write_bytes(build_merged_image(game0_img=game0))
        out_dir = self.tmp / "pkg-merged"
        code, msgs = pack_package(self.meta_ok, merged, self.cover_ok, out_dir)
        self.assertEqual(code, 0, msgs)
        code, msgs = verify_manifest(out_dir / "manifest.json")
        self.assertEqual(code, 0, msgs)

    def test_reject_wrong_cover_ratio_and_jpeg_dos(self) -> None:
        for name, w, h in (("portrait.png", 360, 480), ("square.png", 320, 320), ("tiny.png", 160, 120)):
            bad = self.tmp / name
            write_solid_png(bad, w, h)
            code, msgs = pack_package(self.meta_ok, self.fw, bad, self.tmp / f"pkg-{name}")
            self.assertEqual(code, 1, f"应拒绝 {name}: {msgs}")

        # JPEG seg_len = 0 死循环 DoS 与连续 0xFF 填充
        bad_jpg = self.tmp / "dos.jpg"
        bad_jpg.write_bytes(b"\xff\xd8\xff\xff\xe0\x00\x00\x00\x00\x00\x00\x00\x00")
        with self.assertRaises(ValueError):
            parse_image_size(bad_jpg)

        valid_jpg = self.tmp / "pad.jpg"
        valid_jpg.write_bytes(
            b"\xff\xd8\xff\xff\x01\xff\xe0\x00\x04\x00\x00\xff\xc0\x00\x0b\x08\x01\x68\x01\xe0\x03\x01\x11\x00\xff\xd9"
        )
        self.assertEqual(parse_image_size(valid_jpg), (480, 360, "jpeg"))

    def test_reject_non_s3_firmware_and_jargon(self) -> None:
        c3_fw = self.tmp / "c3.bin"
        c3_fw.write_bytes(build_esp_image(chip_id=0x0005))
        code, msgs = pack_package(self.meta_ok, c3_fw, self.cover_ok, self.tmp / "pkg-c3")
        self.assertEqual(code, 1)
        self.assertTrue(any("ESP32-S3" in m for m in msgs), msgs)

        bad_meta = self.tmp / "meta-jargon.json"
        data = json.loads(self.meta_ok.read_text(encoding="utf-8"))
        data["description"] = "基于 ESP32-S3 与 SPI 驱动的计时器"
        bad_meta.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        code, msgs = pack_package(bad_meta, self.fw, self.cover_ok, self.tmp / "pkg-jargon")
        self.assertEqual(code, 1)
        self.assertTrue(any("工程术语" in m for m in msgs), msgs)


if __name__ == "__main__":
    unittest.main()
