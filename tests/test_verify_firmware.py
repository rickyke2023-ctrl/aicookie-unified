from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.fw_helpers import build_esp_image, build_merged_image  # noqa: E402
from tools.verify_firmware import MAX_APP_BYTES_DEFAULT, verify_firmware  # noqa: E402


class VerifyFirmwareTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_valid_s3_app_passes(self) -> None:
        img = build_esp_image(chip_id=0x0009, append_sha256=True)
        path = self.tmp / "ok.bin"
        path.write_bytes(img)
        res = verify_firmware(path, expect_sha256=hashlib.sha256(img).hexdigest())
        self.assertTrue(res.ok, res.errors)
        self.assertEqual(res.mode, "app")
        self.assertEqual(res.chip_id, 0x0009)
        self.assertEqual(res.chip_name, "ESP32-S3")

    def test_valid_merged_extracts_game0(self) -> None:
        game0 = build_esp_image(chip_id=0x0009, segments=[(0x3C030000, b"\x5A" * 128)])
        merged = build_merged_image(game0_img=game0)
        path = self.tmp / "merged.bin"
        path.write_bytes(merged)
        res = verify_firmware(path, expect_sha256=hashlib.sha256(game0).hexdigest())
        self.assertTrue(res.ok, res.errors)
        self.assertEqual(res.mode, "merged")
        self.assertEqual(res.extracted_partition, "game_0")
        self.assertEqual(res.app_offset, 0x20000)
        self.assertEqual(res.app_bytes, len(game0))

    def test_reject_non_s3_chip_c3_and_c5(self) -> None:
        for cid in (0x0005, 0x0017):
            p = self.tmp / f"chip-{cid:x}.bin"
            p.write_bytes(build_esp_image(chip_id=cid))
            res = verify_firmware(p)
            self.assertFalse(res.ok)
            self.assertTrue(any("ESP32-S3" in e for e in res.errors), res.errors)

    def test_reject_bad_magic(self) -> None:
        p = self.tmp / "bad-magic.bin"
        p.write_bytes(build_esp_image(magic=0xE8))
        res = verify_firmware(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("魔数" in e for e in res.errors), res.errors)

    def test_reject_truncated_image(self) -> None:
        img = build_esp_image(chip_id=0x0009)
        p = self.tmp / "trunc.bin"
        p.write_bytes(img[:40])
        res = verify_firmware(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("截断" in e for e in res.errors), res.errors)

    def test_reject_overlapping_segments(self) -> None:
        segs = [
            (0x42000000, b"\x01" * 128),
            (0x42000040, b"\x02" * 64),
        ]
        p = self.tmp / "overlap-seg.bin"
        p.write_bytes(build_esp_image(segments=segs))
        res = verify_firmware(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("重叠" in e for e in res.errors), res.errors)

    def test_exact_boundary_2_5mb_and_plus_one_byte(self) -> None:
        # 24B header + 8B seg hdr + payload + 16B align/cksum + 32B sha256 = 2,621,440 B 整
        payload_exact = MAX_APP_BYTES_DEFAULT - (24 + 8 + 16 + 32)
        exact = build_esp_image(segments=[(0x3C000000, b"\x42" * payload_exact)])
        self.assertEqual(len(exact), MAX_APP_BYTES_DEFAULT)
        p_ok = self.tmp / "exact.bin"
        p_ok.write_bytes(exact)
        self.assertTrue(verify_firmware(p_ok).ok)

        over = build_esp_image(segments=[(0x3C000000, b"\x42" * (payload_exact + 16))])
        self.assertGreater(len(over), MAX_APP_BYTES_DEFAULT)
        p_bad = self.tmp / "over.bin"
        p_bad.write_bytes(over)
        self.assertFalse(verify_firmware(p_bad).ok)

    def test_reject_oversize_over_2_5mb(self) -> None:
        oversize = build_esp_image(segments=[(0x3C000000, b"\x33" * (MAX_APP_BYTES_DEFAULT + 16))])
        p = self.tmp / "big.bin"
        p.write_bytes(oversize)
        res = verify_firmware(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("超限" in e for e in res.errors), res.errors)

    def test_reject_bad_checksum_and_sha256_mismatch(self) -> None:
        p1 = self.tmp / "bad-ck.bin"
        p1.write_bytes(build_esp_image(corrupt_checksum=True))
        self.assertFalse(verify_firmware(p1).ok)

        p2 = self.tmp / "bad-hash.bin"
        p2.write_bytes(build_esp_image(corrupt_sha256=True))
        self.assertFalse(verify_firmware(p2).ok)

        p3 = self.tmp / "manifest-mismatch.bin"
        p3.write_bytes(build_esp_image())
        m = self.tmp / "manifest.json"
        m.write_text(json.dumps({"firmware": {"sha256": "0" * 64, "size_bytes": 123}}), encoding="utf-8")
        res = verify_firmware(p3, manifest_path=m)
        self.assertFalse(res.ok)
        self.assertTrue(any("manifest" in e for e in res.errors), res.errors)

    def test_reject_bad_merged_cases(self) -> None:
        game0 = build_esp_image()
        p_md5 = self.tmp / "bad-md5.bin"
        p_md5.write_bytes(build_merged_image(game0_img=game0, corrupt_md5=True))
        self.assertFalse(verify_firmware(p_md5).ok)

        p_ov = self.tmp / "ov-part.bin"
        p_ov.write_bytes(build_merged_image(game0_img=game0, overlapping_partitions=True))
        self.assertFalse(verify_firmware(p_ov).ok)

        p_only_factory = self.tmp / "factory-only.bin"
        p_only_factory.write_bytes(build_merged_image(include_game0_entry=False))
        self.assertFalse(verify_firmware(p_only_factory).ok)

        p_empty_game0 = self.tmp / "empty-g0.bin"
        p_empty_game0.write_bytes(build_merged_image(game0_img=None, total_size=0x24000))
        self.assertFalse(verify_firmware(p_empty_game0).ok)


if __name__ == "__main__":
    unittest.main()
