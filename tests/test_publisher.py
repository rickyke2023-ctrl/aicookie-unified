from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from publisher.build_package import pack_package, verify_manifest  # noqa: E402
from tests.fw_helpers import build_esp_image  # noqa: E402


class PublisherTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.fw = self.tmp / "hello.bin"
        self.fw.write_bytes(build_esp_image(chip_id=0x0009))
        self.cover_ok = self.tmp / "cover-3x4.png"
        Image.new("RGB", (360, 480), (20, 40, 60)).save(self.cover_ok)
        self.meta_ok = ROOT / "examples" / "hello-cookie" / "play.meta.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_pack_and_verify_roundtrip(self) -> None:
        out_dir = self.tmp / "pkg"
        code, msgs = pack_package(self.meta_ok, self.fw, self.cover_ok, out_dir)
        self.assertEqual(code, 0, msgs)
        manifest = out_dir / "manifest.json"
        code, msgs = verify_manifest(manifest)
        self.assertEqual(code, 0, msgs)

        # 篡改 SHA-256 后 verify 必须拒绝
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["firmware"]["sha256"] = "a" * 64
        manifest.write_text(json.dumps(data), encoding="utf-8")
        code, msgs = verify_manifest(manifest)
        self.assertEqual(code, 1)
        self.assertTrue(any("sha256" in m.lower() for m in msgs), msgs)

    def test_reject_wrong_cover_ratio(self) -> None:
        bad_cover = self.tmp / "square.png"
        Image.new("RGB", (300, 300), (10, 10, 10)).save(bad_cover)
        code, msgs = pack_package(self.meta_ok, self.fw, bad_cover, self.tmp / "pkg-bad-cover")
        self.assertEqual(code, 1)
        self.assertTrue(any("3:4" in m for m in msgs), msgs)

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
