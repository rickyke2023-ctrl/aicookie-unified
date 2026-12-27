from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.install_skills import DEGRADED_MARKER, REQUIRED_SKILLS, install_skills  # noqa: E402


class InstallSkillsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        for name in REQUIRED_SKILLS:
            d = self.tmp / "skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(f"---\nname: {name}\n---\n", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_install_idempotent_and_check(self) -> None:
        code, _ = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 1)

        code, _ = install_skills(self.tmp)
        self.assertEqual(code, 0)

        code, lines = install_skills(self.tmp)
        self.assertEqual(code, 0)
        self.assertTrue(any(l.startswith("KEEP ") for l in lines), lines)

        code, _ = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 0)
        target = os.readlink(self.tmp / ".agents" / "skills" / "aicookie-setup")
        self.assertEqual(Path(target).as_posix(), "../../skills/aicookie-setup")

    def test_symlink_escape_and_nested_escape_and_unknown_item_rejected(self) -> None:
        outside = self.tmp / "outside-secret"
        outside.mkdir()
        (outside / "SKILL.md").write_text("bad", encoding="utf-8")

        agents_dir = self.tmp / ".agents" / "skills"
        agents_dir.mkdir(parents=True)
        os.symlink(outside, agents_dir / "escape-skill")
        (agents_dir / "stray-dir").mkdir()

        # 嵌套在权威技能目录内的逃逸软链
        nested_dir = self.tmp / "skills" / "aicookie-setup" / "refs"
        nested_dir.mkdir()
        os.symlink(outside / "SKILL.md", nested_dir / "evil.md")

        code, lines = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 1)
        joined = "\n".join(lines)
        self.assertIn("逃逸未知软链", joined)
        self.assertIn("未知残留项", joined)
        self.assertIn("技能内部软链逃逸", joined)

    def test_copy_fallback_detects_sha256_drift(self) -> None:
        code, lines = install_skills(self.tmp, force_copy_fallback=True)
        self.assertEqual(code, 0, lines)
        self.assertTrue((self.tmp / ".agents" / "skills" / "aicookie-build" / DEGRADED_MARKER).is_file())
        self.assertEqual(install_skills(self.tmp, check_only=True)[0], 0)

        # 修改源技能内容后，--check 必须检出副本 SHA-256 漂移
        (self.tmp / "skills" / "aicookie-build" / "SKILL.md").write_text("updated!\n", encoding="utf-8")
        code, lines = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 1)
        self.assertTrue(any("SHA-256 不一致" in l for l in lines), lines)


if __name__ == "__main__":
    unittest.main()
