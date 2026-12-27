from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.check_repo import check_repo  # noqa: E402


class CheckRepoTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_clean_fixture_passes_and_ignores_inline_code_link(self) -> None:
        (self.tmp / "README.md").write_text(
            "详见 [文档](docs/a.md) 与示例 `[not-a-link](missing.md)`\n",
            encoding="utf-8",
        )
        (self.tmp / "docs" / "reference").mkdir(parents=True)
        (self.tmp / "docs" / "a.md").write_text("统一叫玩法。\n", encoding="utf-8")
        (self.tmp / "docs" / "reference" / "note.md").write_text("纯文本经验。\n", encoding="utf-8")
        code, issues = check_repo(self.tmp, check_structure_flag=False)
        self.assertEqual(code, 0, issues)

    def test_detects_binary_archive_escape_link_secret_conflict_term_and_shell(self) -> None:
        (self.tmp / "docs" / "reference").mkdir(parents=True)
        (self.tmp / "docs" / "reference" / "cover.png").write_bytes(b"fake")
        (self.tmp / "play.bin").write_bytes(b"\xe9\x00")
        (self.tmp / "README.md").write_text(
            "死链 [缺失](no-such.md)\n"
            + "越界 [逃逸](../../etc/passwd)\n"
            + "<<<<<<< HEAD\n"
            + "令牌 " + "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4\n"
            + "私钥 " + "-----BEGIN " + "PRIVATE KEY-----\n"
            + "电话 " + "138" + "1234" + "5678\n"
            + "禁用 \u4f5c\u54c1 和 \u69fd\n"
            + "```bash\n"
            + "TOKEN=" + "sk-" + "abcdefghijklmnopqrstuvwxyz1234\n"
            + "```\n",
            encoding="utf-8",
        )
        (self.tmp / "bad.sh").write_text('#!/bin/bash\necho "失败：$status）"\n', encoding="utf-8")

        code, issues = check_repo(self.tmp, check_structure_flag=False)
        self.assertEqual(code, 1)
        joined = "\n".join(issues)
        self.assertIn("[BINARY]", joined)
        self.assertIn("[ARCHIVE]", joined)
        self.assertIn("[LINK]", joined)
        self.assertIn("越出仓库根目录", joined)
        self.assertIn("[CONFLICT]", joined)
        self.assertIn("GitHub Token", joined)
        self.assertIn("API Key (sk-)", joined)
        self.assertIn("Private Key Header", joined)
        self.assertIn("Mainland Phone Number", joined)
        self.assertIn("[TERM]", joined)
        self.assertIn("[SHELL]", joined)

    def test_missing_required_structure_fails(self) -> None:
        code, issues = check_repo(self.tmp, check_structure_flag=True)
        self.assertEqual(code, 1)
        self.assertTrue(any("[STRUCT]" in i for i in issues))


if __name__ == "__main__":
    unittest.main()
