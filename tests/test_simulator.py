from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from simulator.serve import ExclusiveSimServer, find_free_port, make_handler  # noqa: E402
from simulator.validate_manifest import validate_simulator_manifest  # noqa: E402


class SimulatorTests(unittest.TestCase):
    def test_validate_example_meta_passes(self) -> None:
        ok, summary, errs = validate_simulator_manifest(ROOT / "examples" / "hello-cookie" / "play.meta.json")
        self.assertTrue(ok, errs)
        self.assertEqual(summary["id"], "hello-cookie")
        self.assertFalse(summary["has_firmware_block"])

    def test_validate_app_vs_merged_size_contracts(self) -> None:
        base = json.loads((ROOT / "examples" / "hello-cookie" / "play.meta.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "m.json"

            # merged: 总包 4.3 MB (<=16 MiB)，提取应用段 262 KB (<=2.50 MB) -> PASS
            m_ok = dict(base)
            m_ok["firmware"] = {
                "chip_id": "0x0009",
                "mode": "merged",
                "size_bytes": 4_325_376,
                "app_bytes": 262_160,
                "sha256": "0" * 64,
                "app_sha256": "1" * 64,
            }
            p.write_text(json.dumps(m_ok, ensure_ascii=False), encoding="utf-8")
            self.assertTrue(validate_simulator_manifest(p)[0])

            # app: 总包 4.3 MB (>2.50 MB) -> FAIL
            a_bad = dict(base)
            a_bad["firmware"] = {
                "chip_id": "0x0009",
                "mode": "app",
                "size_bytes": 4_325_376,
                "sha256": "0" * 64,
            }
            p.write_text(json.dumps(a_bad, ensure_ascii=False), encoding="utf-8")
            self.assertFalse(validate_simulator_manifest(p)[0])

            # merged: app_bytes > 2.50 MB -> FAIL
            m_bad = dict(base)
            m_bad["firmware"] = {
                "chip_id": "0x0009",
                "mode": "merged",
                "size_bytes": 4_325_376,
                "app_bytes": 2_700_000,
                "sha256": "0" * 64,
                "app_sha256": "1" * 64,
            }
            p.write_text(json.dumps(m_bad, ensure_ascii=False), encoding="utf-8")
            self.assertFalse(validate_simulator_manifest(p)[0])

    def test_validate_rejects_bad_chip_and_board(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.json"
            p.write_text(
                json.dumps(
                    {
                        "content_format": 2,
                        "id": "bad-play",
                        "title": "异常玩法",
                        "version": "1.0.0",
                        "category": "测试",
                        "board_compat": ["unknown-board"],
                        "min_launcher_ver": "1.2.1",
                        "description": "正常描述",
                        "instructions": "按 A 键操作",
                        "changelog": "初始版本",
                        "firmware": {"chip_id": "0x0005", "mode": "app", "size_bytes": 100, "sha256": "abc"},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            ok, _, errs = validate_simulator_manifest(p)
            self.assertFalse(ok)
            self.assertTrue(any("unknown-board" in e for e in errs), errs)
            self.assertTrue(any("0x0009" in e for e in errs), errs)

    def test_server_serves_meta_manifest_and_ui(self) -> None:
        manifest = ROOT / "examples" / "hello-cookie" / "play.meta.json"
        port = find_free_port()
        srv = ExclusiveSimServer(("127.0.0.1", port), make_handler(manifest))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/manifest", timeout=3) as r:
                self.assertEqual(r.status, 200)
                data = json.loads(r.read().decode("utf-8"))
                self.assertTrue(data["ok"])
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as r:
                self.assertEqual(r.status, 200)
                self.assertIn("AICOOKIE", r.read().decode("utf-8"))
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
