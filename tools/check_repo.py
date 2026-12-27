#!/usr/bin/env python3
"""AICookie 仓库综合强门禁（对标 AI Passport check_repo.py + PR #1 Shell 检查）。

检查项：
1. 关键目录与入口文件完整性；
2. 禁止仓内提交 `.bin` / `.elf` 编译产物；`docs/reference/` 仅允许 `.md` 纯文本档案；
3. Markdown 相对链接死链检查（剥离行内反引号、强制解析结果落在仓库根内防逃逸）；
4. 敏感信息正则（含代码块内部：GitHub Token / AWS Key / sk- / 授权码 / 私钥头 / 手机号）；
5. Git 冲突标记（<<<<<<< / ======= / >>>>>>>）；
6. 统一术语禁用词扫描（支持严格行内 `check_repo:allow-term` 豁免）；
7. Shell 脚本 macOS Bash 3.2 `set -u` 变量边界风险（`$var` 紧贴非 ASCII 字符）。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Tuple

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    "builds",
    "build",
    "dist",
    "out",
    "local",
    ".aicookie",
    "node_modules",
    ".worktrees",
}

TEXT_SUFFIXES = {
    ".md",
    ".txt",
    ".py",
    ".sh",
    ".ps1",
    ".c",
    ".h",
    ".js",
    ".css",
    ".html",
    ".json",
    ".csv",
    ".svg",
    ".yaml",
    ".yml",
}

BANNED_BINARY_SUFFIXES = {".bin", ".elf"}

REQUIRED_PATHS = (
    "AGENTS.zh_CN.md",
    "AGENTS.md",
    "CLAUDE.md",
    "README.md",
    "skills",
    "firmware/bsp",
    "firmware/partitions",
    "templates/starter-m1",
    "examples/hello-cookie",
    "simulator",
    "publisher",
    "tools",
    "docs/reference",
    "tests",
)

FORBIDDEN_TERMS = (
    ("\u4f5c\u54c1", "请统一改用「玩法」"),
    ("\u69fd", "请统一改用「玩法位 / 分区位 / 构建目录」"),
)

SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("GitHub Token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("API Key (sk-)", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Publish Grant Code", re.compile(r"\b(?:fapc|aicc)_[A-Za-z0-9_-]{16,}\b")),
    ("Private Key Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("Mainland Phone Number", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
)

CONFLICT_RE = re.compile(r"^(?:<{7}|={7}|>{7})(?:\s|$)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SHELL_UNBRACED_RE = re.compile(r"(?<!\\)\$([A-Za-z_][A-Za-z0-9_]*)([^\x00-\x7f])")


def repo_root_default() -> Path:
    return Path(__file__).resolve().parent.parent


def iter_repo_files(root: Path) -> List[Path]:
    result: List[Path] = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if len(rel.parts) >= 2 and rel.parts[0] == ".agents" and rel.parts[1] == "skills":
            continue
        if p.is_file() and not p.is_symlink():
            result.append(p)
    return result


def check_structure(root: Path) -> List[str]:
    issues: List[str] = []
    for item in REQUIRED_PATHS:
        if not (root / item).exists():
            issues.append(f"[STRUCT] 缺失关键路径: {item}")
    return issues


def check_markdown_links(root: Path, md_file: Path, text: str) -> List[str]:
    issues: List[str] = []
    root_resolved = root.resolve()
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = INLINE_CODE_RE.sub("", line)
        for raw_target in MD_LINK_RE.findall(cleaned):
            target = raw_target.strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://", "data:")):
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            resolved = (md_file.parent / path_part).resolve()
            rel = md_file.relative_to(root)
            try:
                resolved.relative_to(root_resolved)
            except ValueError:
                issues.append(f"[LINK] {rel}:{lineno}: 链接越出仓库根目录 -> {target}")
                continue
            if not resolved.exists():
                issues.append(f"[LINK] {rel}:{lineno}: 死链 -> {target}")
    return issues


def check_repo(root: Path, *, check_structure_flag: bool = True) -> Tuple[int, List[str]]:
    issues: List[str] = []
    if check_structure_flag:
        issues.extend(check_structure(root))

    for f in iter_repo_files(root):
        rel = f.relative_to(root)
        rel_posix = rel.as_posix()

        # 禁收 .bin / .elf 二进制产物
        if f.suffix.lower() in BANNED_BINARY_SUFFIXES:
            issues.append(f"[BINARY] {rel_posix}: 禁止向仓库提交 {f.suffix.lower()} 编译产物")
            continue

        # docs/reference/ 仅允许 .md 纯文本档案
        if len(rel.parts) >= 2 and rel.parts[0] == "docs" and rel.parts[1] == "reference":
            if f.suffix.lower() != ".md":
                issues.append(f"[ARCHIVE] {rel_posix}: docs/reference/ 仅允许提交 .md 纯文本档案")
                continue

        if f.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        is_test_file = rel.parts[0] == "tests"
        is_self = rel_posix == "tools/check_repo.py"

        if f.suffix.lower() == ".md":
            issues.extend(check_markdown_links(root, f, text))

        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()

            if not is_test_file and not is_self and CONFLICT_RE.match(line):
                issues.append(f"[CONFLICT] {rel_posix}:{lineno}: 残留 Git 冲突标记")

            if not is_test_file and not is_self and "check_repo:allow-secret" not in line:
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(line):
                        issues.append(f"[SECRET] {rel_posix}:{lineno}: 疑似敏感信息 ({label})")

            if not is_test_file and not is_self and "check_repo:allow-term" not in line:
                for term, hint in FORBIDDEN_TERMS:
                    if term in line:
                        issues.append(f"[TERM] {rel_posix}:{lineno}: 禁用词「{term}」（{hint}）")

            if f.suffix.lower() == ".sh" and not stripped.startswith("#"):
                for var, ch in SHELL_UNBRACED_RE.findall(line):
                    issues.append(
                        f"[SHELL] {rel_posix}:{lineno}: ${var}{ch} 须改为 ${{{var}}}{ch}（兼容 macOS Bash 3.2）"
                    )

    return (1 if issues else 0), issues


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AICookie 仓库综合强门禁")
    parser.add_argument("--root", type=Path, default=repo_root_default(), help="仓库根目录")
    parser.add_argument("--no-structure", action="store_true", help="跳过关键目录检查")
    args = parser.parse_args(argv)

    code, issues = check_repo(args.root.resolve(), check_structure_flag=not args.no_structure)
    if code == 0:
        print("check_repo: PASS")
    else:
        for item in issues:
            print(f"  {item}", file=sys.stderr)
        print(f"check_repo: FAIL ({len(issues)} issue(s))", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
