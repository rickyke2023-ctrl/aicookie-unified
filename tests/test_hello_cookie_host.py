from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

KEY_BITS = {
    "UP": 1 << 0,
    "DOWN": 1 << 1,
    "LEFT": 1 << 2,
    "RIGHT": 1 << 3,
    "A": 1 << 4,
    "B": 1 << 5,
    "F1": 1 << 6,
    "F2": 1 << 7,
}

HARNESS_C = r"""
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include "play.h"

static void on_clear(uint16_t color) {
    printf("CLEAR %u\n", (unsigned)color);
}
static void on_rect(int x, int y, int w, int h, uint16_t color) {
    printf("RECT %d %d %d %d %u\n", x, y, w, h, (unsigned)color);
}
static void on_text(int x, int y, const char *utf8, uint16_t color) {
    printf("TEXT %d %d %u %s\n", x, y, (unsigned)color, utf8);
}

int main(void) {
    const play_draw_api_t api = { on_clear, on_rect, on_text };
    uint32_t ms = 0, pressed = 0, down = 0;
    play_init();
    while (scanf("%u %u %u", &ms, &pressed, &down) == 3) {
        play_tick(ms, pressed, down);
        printf("---FRAME---\n");
        play_render(&api);
        printf("---END---\n");
    }
    return 0;
}
"""


@unittest.skipUnless(shutil.which("cc"), "缺少 C 编译器 cc")
class HostPlayReplayTests(unittest.TestCase):
    def _compile_and_replay(self, play_c: Path, replay_json: Path) -> None:
        spec = json.loads(replay_json.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            harness = td_path / "harness.c"
            exe = td_path / "play_test"
            harness.write_text(HARNESS_C, encoding="utf-8")

            build = subprocess.run(
                [
                    "cc",
                    "-std=c11",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    f"-I{ROOT / 'templates' / 'starter-m1'}",
                    str(harness),
                    str(play_c),
                    "-o",
                    str(exe),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, f"C11 编译失败:\n{build.stderr}")

            stdin_lines = []
            for frame in spec["frames"]:
                mask = 0
                for key in frame.get("pressed", []):
                    mask |= KEY_BITS[key]
                stdin_lines.append(f"{int(frame['ms'])} {mask} {mask}")

            run = subprocess.run(
                [str(exe)],
                input="\n".join(stdin_lines) + "\n",
                capture_output=True,
                text=True,
                timeout=5,
            )
            self.assertEqual(run.returncode, 0, run.stderr)

            chunks = [c for c in run.stdout.split("---FRAME---\n") if "---END---" in c]
            self.assertEqual(len(chunks), len(spec["frames"]))

            for idx, (frame, chunk) in enumerate(zip(spec["frames"], chunks)):
                lines = chunk.split("---END---")[0].splitlines()
                texts = [ln.split(" ", 4)[4] for ln in lines if ln.startswith("TEXT ")]
                joined_text = " | ".join(texts)
                for expected in frame.get("expect_text", []):
                    self.assertIn(expected, joined_text, f"帧#{idx} 缺少文字 {expected!r}，实际: {texts}")
                if "expect_rect_x" in frame:
                    rects = [int(ln.split(" ")[1]) for ln in lines if ln.startswith("RECT ")]
                    self.assertIn(frame["expect_rect_x"], rects, f"帧#{idx} 矩形 X 不符，实际: {rects}")

    def test_starter_play_replay(self) -> None:
        self._compile_and_replay(
            ROOT / "templates" / "starter-m1" / "main" / "play.c",
            ROOT / "templates" / "starter-m1" / "tests" / "play.test.json",
        )

    def test_hello_cookie_replay(self) -> None:
        self._compile_and_replay(
            ROOT / "examples" / "hello-cookie" / "hello_cookie.c",
            ROOT / "examples" / "hello-cookie" / "hello_cookie.test.json",
        )


if __name__ == "__main__":
    unittest.main()
