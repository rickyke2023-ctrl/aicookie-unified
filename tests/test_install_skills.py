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

    def test_symlink_escape_rejected(self) -> None:
        outside = self.tmp / "outside-secret"
        outside.mkdir()
        (outside / "SKILL.md").write_text("bad", encoding="utf-8")
        agents_dir = self.tmp / ".agents" / "skills"
        agents_dir.mkdir(parents=True)
        os.symlink(outside, agents_dir / "escape-skill")

        code, lines = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 1)
        self.assertTrue(any("逃逸" in l for l in lines), lines)

    def test_copy_fallback_passes_check(self) -> None:
        code, lines = install_skills(self.tmp, force_copy_fallback=True)
        self.assertEqual(code, 0, lines)
        self.assertTrue((self.tmp / ".agents" / "skills" / "aicookie-build" / DEGRADED_MARKER).is_file())
        code, _ = install_skills(self.tmp, check_only=True)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
