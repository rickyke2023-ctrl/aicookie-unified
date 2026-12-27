#!/usr/bin/env python3
"""AICookie 字形覆盖静态门禁（对标 AI Passport check_glyphs.py）。

功能：
- 解析 C 头文件中的字库 Unicode 覆盖表，支持两种格式：
  1) AICookie 精简表：`AICOOKIE_FONT_UNICODE_RANGE_START/END` + `AICOOKIE_FONT_CJK_TABLE[] = { 0xXXXXu, ... }`
  2) LVGL `cmap` 描述：`range_start = ...`, `range_length = ...`, `unicode_list_...[] = { ... }`
- 扫描目标 C/H 源码中的显示字符串字面量，自动跳过：
  - 单行/块注释；
  - `#include` 预编译头；
  - 常见调试日志调用（`ESP_LOG[EWIDV]`、`printf`、`fprintf`、`perror`、`puts`、`LOG_*` 等）。
- 发现任何缺字时精确报告 `file:line: missing U+XXXX '字'` 并返回退出码 1。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

LOG_CALL_RE = re.compile(
    r"\b(?:ESP_LOG[EWIDV]|ESP_EARLY_LOG[EWIDV]|printf|fprintf|vprintf|vfprintf|puts|perror|LOG_[A-Z_]+)\s*\("
)
C_STRING_RE = re.compile(r'"((?:\\.|[^"\\])*)"')
COMMENT_RE = re.compile(r"//[^\n]*|/\*[\s\S]*?\*/")
HEX_NUM_RE = re.compile(r"0[xX]([0-9A-Fa-f]+)[uUlL]*")
DEC_NUM_RE = re.compile(r"\b(\d+)[uUlL]*\b")


def repo_root_default() -> Path:
    return Path(__file__).resolve().parent.parent


def parse_font_codepoints(font_paths: Sequence[Path]) -> Set[int]:
    covered: Set[int] = set()
    for path in font_paths:
        text = path.read_text(encoding="utf-8")
        # 先去注释，避免注释示例干扰
        clean = COMMENT_RE.sub("", text)

        # 格式 1：AICookie 范围宏
        m_start = re.search(r"#define\s+AICOOKIE_FONT_UNICODE_RANGE_START\s+(0[xX][0-9A-Fa-f]+|\d+)", clean)
        m_end = re.search(r"#define\s+AICOOKIE_FONT_UNICODE_RANGE_END\s+(0[xX][0-9A-Fa-f]+|\d+)", clean)
        if m_start and m_end:
            start = int(m_start.group(1), 0)
            end = int(m_end.group(1), 0)
            covered.update(range(start, end + 1))

        # 格式 1：AICookie CJK 数组
        for arr in re.findall(r"AICOOKIE_FONT_CJK_TABLE\s*\[\s*\]\s*=\s*\{([\s\S]*?)\};", clean):
            for hx in HEX_NUM_RE.findall(arr):
                covered.add(int(hx, 16))

        # 格式 2：LVGL cmap 片段
        lvgl_lists: Dict[str, List[int]] = {}
        for name, body in re.findall(
            r"unicode_list_([A-Za-z0-9_]+)\s*\[\s*\]\s*=\s*\{([\s\S]*?)\};", clean
        ):
            vals: List[int] = []
            for tok in body.split(","):
                tok = tok.strip()
                if not tok:
                    continue
                if tok.lower().startswith("0x"):
                    vals.append(int(tok.rstrip("uUlL"), 16))
                elif tok.rstrip("uUlL").isdigit():
                    vals.append(int(tok.rstrip("uUlL"), 10))
            lvgl_lists[name] = vals

        for block in re.findall(r"\{([^{}]*\.range_start\s*=[^{}]*)\}", clean):
            ms = re.search(r"\.range_start\s*=\s*(0[xX][0-9A-Fa-f]+|\d+)", block)
            ml = re.search(r"\.range_length\s*=\s*(0[xX][0-9A-Fa-f]+|\d+)", block)
            if not ms or not ml:
                continue
            r_start = int(ms.group(1), 0)
            r_len = int(ml.group(1), 0)
            mu = re.search(r"\.unicode_list\s*=\s*unicode_list_([A-Za-z0-9_]+)", block)
            if mu and mu.group(1) in lvgl_lists:
                for off in lvgl_lists[mu.group(1)]:
                    covered.add(r_start + off)
            else:
                covered.update(range(r_start, r_start + r_len))

    return covered


def decode_c_string(raw: str) -> str:
    """解码基础 C 字符串转义（保留控制符跳过判断）。"""
    out: List[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "0", "a", "b", "f", "v"):
                i += 2
                continue
            if nxt == "u" and i + 5 < len(raw):
                hex_part = raw[i + 2 : i + 6]
                if all(c in "0123456789abcdefABCDEF" for c in hex_part):
                    out.append(chr(int(hex_part, 16)))
                    i += 6
                    continue
            if nxt in ('"', "'", "\\"):
                out.append(nxt)
                i += 2
                continue
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def mask_comments_preserve_lines(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        s = match.group(0)
        return "".join("\n" if c == "\n" else " " for c in s)

    return COMMENT_RE.sub(_repl, text)


def find_log_call_spans(code: str) -> List[Tuple[int, int]]:
    spans: List[Tuple[int, int]] = []
    for m in LOG_CALL_RE.finditer(code):
        start = m.end() - 1  # '('
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(code)):
            c = code[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    spans.append((start, i + 1))
                    break
    return spans


def in_any_span(pos: int, spans: Sequence[Tuple[int, int]]) -> bool:
    return any(s <= pos < e for s, e in spans)


def check_glyphs(font_paths: Sequence[Path], source_paths: Sequence[Path]) -> Tuple[int, List[str]]:
    covered = parse_font_codepoints(font_paths)
    if not covered:
        return 1, ["未能从字体头文件中解析到任何有效码位"]

    issues: List[str] = []
    files_to_scan: List[Path] = []
    for sp in source_paths:
        if sp.is_dir():
            for p in sorted(sp.rglob("*")):
                if p.suffix in (".c", ".h") and p.is_file():
                    files_to_scan.append(p)
        elif sp.is_file():
            files_to_scan.append(sp)

    for src in files_to_scan:
        raw_text = src.read_text(encoding="utf-8")
        code = mask_comments_preserve_lines(raw_text)
        log_spans = find_log_call_spans(code)

        # 预处理指令行（#include / #pragma / #error 等）不纳入屏幕显示字形检查
        line_starts = [0]
        for idx, ch in enumerate(code):
            if ch == "\n":
                line_starts.append(idx + 1)

        def line_info(pos: int) -> Tuple[int, str]:
            # 二分定位简化为线性或 bisect
            lo, hi = 0, len(line_starts) - 1
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if line_starts[mid] <= pos:
                    lo = mid
                else:
                    hi = mid - 1
            l_start = line_starts[lo]
            l_end = code.find("\n", l_start)
            if l_end == -1:
                l_end = len(code)
            return lo + 1, code[l_start:l_end]

        for m in C_STRING_RE.finditer(code):
            pos = m.start()
            if in_any_span(pos, log_spans):
                continue
            lineno, line_text = line_info(pos)
            stripped = line_text.lstrip()
            if stripped.startswith(("#include", "#pragma", "#error", "#warning")):
                continue
            if "check_glyphs:ignore" in raw_text.splitlines()[lineno - 1]:
                continue

            decoded = decode_c_string(m.group(1))
            # 移除 printf 风格占位符不影响基本 ASCII，忽略控制字符
            missing_seen: Set[int] = set()
            for ch in decoded:
                cp = ord(ch)
                if cp < 0x20:
                    continue
                if cp not in covered and cp not in missing_seen:
                    missing_seen.add(cp)
                    issues.append(f"{src}:{lineno}: missing U+{cp:04X} '{ch}' in \"{decoded}\"")

    return (1 if issues else 0), issues


def main(argv: List[str] | None = None) -> int:
    root = repo_root_default()
    parser = argparse.ArgumentParser(description="检查源码显示字符串是否被字库表完整覆盖")
    parser.add_argument(
        "--fonts",
        nargs="+",
        type=Path,
        default=[root / "firmware" / "bsp" / "aicookie_font_ascii.h"],
        help="字库头文件列表",
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        type=Path,
        default=[
            root / "templates" / "starter-m1" / "main",
            root / "examples" / "hello-cookie",
        ],
        help="待扫描的 C/H 源码目录或文件列表",
    )
    args = parser.parse_args(argv)

    code, issues = check_glyphs(args.fonts, args.sources)
    if code == 0:
        print(f"check_glyphs: PASS ({len(args.fonts)} font(s), {len(args.sources)} source root(s))")
    else:
        for msg in issues:
            print(f"  [GLYPH] {msg}", file=sys.stderr)
        print(f"check_glyphs: FAIL ({len(issues)} issue(s))", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
