from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.check_glyphs import check_glyphs  # noqa: E402


class CheckGlyphsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.font = self.tmp / "font.h"
        self.font.write_text(
            """
            #define AICOOKIE_FONT_UNICODE_RANGE_START 0x0020u
            #define AICOOKIE_FONT_UNICODE_RANGE_END   0x007Eu
            static const uint32_t AICOOKIE_FONT_CJK_TABLE[] = {
                0x4F60u, /* 你 */
                0x597Du, /* 好 */
            };
            """,
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_covered_strings_and_skipped_logs_pass(self) -> None:
        src = self.tmp / "ok.c"
        src.write_text(
            """
            // 注释里的缺字：饕餮
            #include <stdio.h>
            void demo(void) {
                ESP_LOGI("TAG", "日志缺字：饕餮");
                printf("调试：麒麟\\n");
                draw_text("https://aicookie.cn 你好!");
            }
            """,
            encoding="utf-8",
        )
        code, issues = check_glyphs([self.font], [src])
        self.assertEqual(code, 0, issues)

    def test_url_string_does_not_swallow_following_missing_glyph(self) -> None:
        src = self.tmp / "url_miss.c"
        src.write_text(
            'void demo(void) { const char *u = "https://a.cn"; draw_text("饕"); }\n',
            encoding="utf-8",
        )
        code, issues = check_glyphs([self.font], [src])
        self.assertEqual(code, 1)
        self.assertTrue(any("U+9955" in i for i in issues), issues)

    def test_missing_glyph_unicode_and_hex_escapes_fail(self) -> None:
        src = self.tmp / "esc.c"
        # \U00009955 and UTF-8 bytes \xE9\xA5\x95 both decode to U+9955 '饕'
        src.write_text(
            'void a(void) { draw_text("\\U00009955"); }\n'
            'void b(void) { draw_text("\\xE9\\xA5\\x95"); }\n',
            encoding="utf-8",
        )
        code, issues = check_glyphs([self.font], [src])
        self.assertEqual(code, 1)
        self.assertEqual(len(issues), 2, issues)
        self.assertTrue(all("U+9955" in i for i in issues), issues)

    def test_lvgl_cmap_format_supported(self) -> None:
        lvgl = self.tmp / "lv_font.h"
        lvgl.write_text(
            """
            static const uint16_t unicode_list_0[] = { 0, 2 };
            static const lv_font_fmt_txt_cmap_t cmaps[] = {
                { .range_start = 0x4E00, .range_length = 4, .unicode_list = unicode_list_0 },
                { .range_start = 0x0020, .range_length = 95 },
            };
            """,
            encoding="utf-8",
        )
        src_ok = self.tmp / "lv_ok.c"
        src_ok.write_text('draw_text("\u4e00\u4e02 ABC");\n', encoding="utf-8")
        self.assertEqual(check_glyphs([lvgl], [src_ok])[0], 0)

        src_bad = self.tmp / "lv_bad.c"
        src_bad.write_text('draw_text("\u4e01");\n', encoding="utf-8")
        self.assertEqual(check_glyphs([lvgl], [src_bad])[0], 1)


if __name__ == "__main__":
    unittest.main()
