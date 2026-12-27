#!/usr/bin/env python3
"""AICookie 仓库综合强门禁（对标 AI Passport check_repo.py + PR #1 Shell 检查）。

检查项：
1. 关键目录与入口文件完整性；
2. Markdown 相对链接死链检查；
3. 敏感信息正则（GitHub Token / AWS Key / sk- / 授权码 / 私钥头 / 手机号）；
4. Git 冲突标记（<<<<<<< / ======= / >>>>>>>）；
5. 统一术语禁用词扫描（对外统一叫「玩法」，拦截两个已禁用旧词；支持严格行内 `check_repo:allow-term` 豁免）；
6. Shell 脚本 macOS Bash 3.2 `set -u` 变量边界风险（`$var` 紧贴非 ASCII 字符）。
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

REQUIRED_PATHS = (
    "AGENTS.zh_CN.md",
    "AGENTS.md",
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

# 使用 Unicode 转义保存禁用词，避免脚本自身命中扫描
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
        # 不扫描 .agents/skills 软链内部（避免与 skills/ 重复）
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
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for raw_target in MD_LINK_RE.findall(line):
            target = raw_target.strip("<>")
            if not target or target.startswith(("#", "http://", "https://", "mailto:", "file://", "data:")):
                continue
            path_part = target.split("#", 1)[0].split("?", 1)[0]
            if not path_part:
                continue
            resolved = (md_file.parent / path_part).resolve()
            if not resolved.exists():
                rel = md_file.relative_to(root)
                issues.append(f"[LINK] {rel}:{lineno}: 死链 -> {target}")
    return issues


def check_repo(root: Path, *, check_structure_flag: bool = True) -> Tuple[int, List[str]]:
    issues: List[str] = []
    if check_structure_flag:
        issues.extend(check_structure(root))

    for f in iter_repo_files(root):
        if f.suffix.lower() not in TEXT_SUFFIXES:
            continue
        rel = f.relative_to(root)
        rel_posix = rel.as_posix()
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        is_test_file = rel.parts[0] == "tests"
        is_self = rel_posix == "tools/check_repo.py"

        # 1. Markdown 死链
        if f.suffix.lower() == ".md":
            issues.extend(check_markdown_links(root, f, text))

        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.lstrip()
            # 2. Git 冲突标记（跳过测试夹具本身）
            if not is_test_file and not is_self and CONFLICT_RE.match(line):
                issues.append(f"[CONFLICT] {rel_posix}:{lineno}: 残留 Git 冲突标记")

            # 3. 敏感信息正则（含代码块内部；跳过测试夹具本身）
            if not is_test_file and not is_self and "check_repo:allow-secret" not in line:
                for label, pattern in SECRET_PATTERNS:
                    if pattern.search(line):
                        issues.append(f"[SECRET] {rel_posix}:{lineno}: 疑似敏感信息 ({label})")

            # 4. 禁用词（跳过 tests/ 和脚本自身，支持严格行内注释豁免）
            if not is_test_file and not is_self and "check_repo:allow-term" not in line:
                for term, hint in FORBIDDEN_TERMS:
                    if term in line:
                        issues.append(f"[TERM] {rel_posix}:{lineno}: 禁用词「{term}」（{hint}）")

            # 5. Shell 脚本 Bash 3.2 set -u 风险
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
