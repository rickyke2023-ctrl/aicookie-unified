#!/usr/bin/env python3
"""AICookie 字形覆盖静态门禁（对标 AI Passport check_glyphs.py）。

修复与特性：
- 单遍词法正则同时匹配注释与字符串字面量，避免 `"https://..."` 被误判为行注释而吞掉引号；
- 完整解码 `\\uXXXX`、`\\UXXXXXXXX` 与 `\\xHH`（UTF-8 字节序列按字节组解码或单字符）；
- 默认扫描 `templates/` 与 `examples/` 全目录；
- 解析 AICookie 字库表与 LVGL `cmap` 两种格式，跳过注释、预处理指令与日志调用。
"""

from __future__ import annotations

import argparse
import bisect
import re
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

LOG_CALL_RE = re.compile(
    r"\b(?:ESP_LOG[EWIDV]|ESP_EARLY_LOG[EWIDV]|printf|fprintf|vprintf|vfprintf|puts|perror|LOG_[A-Z_]+)\s*\("
)
# 单遍词法：字符串 literal | 单行注释 | 块注释 | 字符字面量
TOKEN_RE = re.compile(
    r'(?P<str>"(?:\\.|[^"\\])*")'
    r"|(?P<comment>//[^\n]*|/\*[\s\S]*?\*/)"
    r"|(?P<char>'(?:\\.|[^'\\])*')"
)
HEX_NUM_RE = re.compile(r"0[xX]([0-9A-Fa-f]+)[uUlL]*")


def repo_root_default() -> Path:
    return Path(__file__).resolve().parent.parent


def strip_comments_lexer(text: str, *, preserve_lines: bool = True) -> str:
    def _repl(m: re.Match[str]) -> str:
        if m.group("comment") is None:
            return m.group(0)
        s = m.group("comment")
        if preserve_lines:
            return "".join("\n" if c == "\n" else " " for c in s)
        return " "

    return TOKEN_RE.sub(_repl, text)


def parse_font_codepoints(font_paths: Sequence[Path]) -> Set[int]:
    covered: Set[int] = set()
    for path in font_paths:
        text = path.read_text(encoding="utf-8")
        clean = strip_comments_lexer(text, preserve_lines=True)

        m_start = re.search(r"#define\s+AICOOKIE_FONT_UNICODE_RANGE_START\s+(0[xX][0-9A-Fa-f]+|\d+)", clean)
        m_end = re.search(r"#define\s+AICOOKIE_FONT_UNICODE_RANGE_END\s+(0[xX][0-9A-Fa-f]+|\d+)", clean)
        if m_start and m_end:
            start = int(m_start.group(1), 0)
            end = int(m_end.group(1), 0)
            covered.update(range(start, end + 1))

        for arr in re.findall(r"AICOOKIE_FONT_CJK_TABLE\s*\[\s*\]\s*=\s*\{([\s\S]*?)\};", clean):
            for hx in HEX_NUM_RE.findall(arr):
                covered.add(int(hx, 16))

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
    """解码 C 字符串字面量（含 \\uXXXX、\\UXXXXXXXX、连续 \\xHH UTF-8 字节与基础转义）。"""
    out: List[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "0", "a", "b", "f", "v"):
                i += 2
                continue
            if nxt == "u" and i + 5 < n:
                hex_part = raw[i + 2 : i + 6]
                if all(c in "0123456789abcdefABCDEF" for c in hex_part):
                    out.append(chr(int(hex_part, 16)))
                    i += 6
                    continue
            if nxt == "U" and i + 9 < n:
                hex_part = raw[i + 2 : i + 10]
                if all(c in "0123456789abcdefABCDEF" for c in hex_part):
                    cp = int(hex_part, 16)
                    if 0 <= cp <= 0x10FFFF:
                        out.append(chr(cp))
                    i += 10
                    continue
            if nxt == "x":
                byte_buf = bytearray()
                while i + 3 < n and raw[i] == "\\" and raw[i + 1] == "x":
                    hx = raw[i + 2 : i + 4]
                    if all(c in "0123456789abcdefABCDEF" for c in hx):
                        byte_buf.append(int(hx, 16))
                        i += 4
                    else:
                        break
                if byte_buf:
                    out.append(byte_buf.decode("utf-8", errors="replace"))
                    continue
            if nxt in ('"', "'", "\\", "?"):
                out.append(nxt)
                i += 2
                continue
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def find_log_call_spans(code: str) -> List[Tuple[int, int]]:
    spans: List[Tuple[int, int]] = []
    for m in LOG_CALL_RE.finditer(code):
        start = m.end() - 1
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
        raw_lines = raw_text.splitlines()
        # 使用单遍词法剥离注释，保留字符串内的 "//" 与 "/*"
        code = strip_comments_lexer(raw_text, preserve_lines=True)
        code_lines = code.splitlines()
        log_spans = find_log_call_spans(code)

        line_starts = [0]
        for idx, ch in enumerate(code):
            if ch == "\n":
                line_starts.append(idx + 1)

        for m in TOKEN_RE.finditer(code):
            if m.group("str") is None:
                continue
            pos = m.start()
            if in_any_span(pos, log_spans):
                continue
            lineno = bisect.bisect_right(line_starts, pos)
            line_text = code_lines[lineno - 1] if 0 < lineno <= len(code_lines) else ""
            raw_line = raw_lines[lineno - 1] if 0 < lineno <= len(raw_lines) else ""
            stripped = line_text.lstrip()
            if stripped.startswith(("#include", "#pragma", "#error", "#warning")):
                continue
            if "check_glyphs:ignore" in raw_line:
                continue

            inner = m.group("str")[1:-1]
            decoded = decode_c_string(inner)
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
            root / "templates",
            root / "examples",
        ],
        help="待扫描的 C/H 源码目录或文件列表（默认扫描 templates/ 与 examples/）",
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
