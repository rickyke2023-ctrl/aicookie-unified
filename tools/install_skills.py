#!/usr/bin/env python3
"""幂等安装并校验跨 AI 框技能相对软链（.agents/skills/<name> -> ../../skills/<name>）。

增强安全与一致性保障：
- 递归校验 skills/<name>/ 下全部子项，拦截任何越出 skills/ 的符号链接；
- Windows 无软链权限时采用副本降级，且 `--check` 会逐文件核验 SHA-256 漂移；
- 拦截 `.agents/skills/` 下任何未知文件、目录或异常软链；
- 幂等执行，不破坏已正确的链接。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Tuple

REQUIRED_SKILLS: Tuple[str, ...] = (
    "aicookie-setup",
    "aicookie-develop",
    "aicookie-build",
    "aicookie-preview",
    "aicookie-publish",
    "plays-archive",
)

DEGRADED_MARKER = ".aicookie-skill-copy"


def repo_root_default() -> Path:
    return Path(__file__).resolve().parent.parent


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def discover_skills(skills_dir: Path) -> List[str]:
    if not skills_dir.is_dir():
        return []
    found = []
    for entry in sorted(skills_dir.iterdir()):
        if entry.is_dir() and (entry / "SKILL.md").is_file() and not entry.is_symlink():
            found.append(entry.name)
    return found


def expected_rel_target(skill_name: str) -> str:
    return os.path.join("..", "..", "skills", skill_name)


def tree_hashes(directory: Path, *, ignore_names: set[str] | None = None) -> Dict[str, str]:
    ignore = ignore_names or set()
    hashes: Dict[str, str] = {}
    for p in sorted(directory.rglob("*")):
        rel = p.relative_to(directory).as_posix()
        if any(part in ignore for part in p.relative_to(directory).parts):
            continue
        if p.is_file() and not p.is_symlink():
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def validate_skill_source(root: Path, skills_dir: Path, name: str) -> List[str]:
    errors: List[str] = []
    src = skills_dir / name
    if not src.exists():
        return [f"缺失权威技能目录: skills/{name}"]
    if src.is_symlink():
        resolved = src.resolve()
        if not is_within(resolved, skills_dir):
            return [f"安全拦截：skills/{name} 符号链接逃逸出 skills/ ({resolved})"]
    if not is_within(src.resolve(), root):
        return [f"安全拦截：skills/{name} 解析路径越出仓库根目录"]
    if not (src / "SKILL.md").is_file():
        errors.append(f"缺失 SKILL.md: skills/{name}/SKILL.md")

    # 递归校验子目录/子文件无越界软链
    for item in sorted(src.rglob("*")):
        if item.is_symlink():
            resolved = item.resolve()
            if not is_within(resolved, skills_dir):
                rel = item.relative_to(root).as_posix()
                errors.append(f"安全拦截：技能内部软链逃逸出 skills/: {rel} -> {resolved}")
            elif not resolved.exists():
                rel = item.relative_to(root).as_posix()
                errors.append(f"技能内部存在悬空软链: {rel}")
    return errors


def check_target_link(dest: Path, skills_dir: Path, name: str) -> Tuple[bool, str]:
    rel_expected = expected_rel_target(name)
    src = skills_dir / name
    if dest.is_symlink():
        raw = os.readlink(dest)
        resolved = (dest.parent / raw).resolve()
        if not is_within(resolved, skills_dir):
            return False, f"逃逸软链: {dest} -> {raw}"
        if Path(raw).as_posix() != Path(rel_expected).as_posix():
            return False, f"软链目标不规范: {raw}（期望 {rel_expected}）"
        if not (resolved / "SKILL.md").is_file():
            return False, f"悬空软链: {dest} -> {raw}"
        return True, "symlink-ok"
    if dest.is_dir() and (dest / DEGRADED_MARKER).is_file() and (dest / "SKILL.md").is_file():
        src_map = tree_hashes(src)
        dst_map = tree_hashes(dest, ignore_names={DEGRADED_MARKER})
        if src_map != dst_map:
            return False, f"降级副本内容与 skills/{name} SHA-256 不一致，请重跑 install_skills.py"
        return True, "copy-fallback-ok"
    if dest.exists():
        return False, f"目标已存在但非有效软链或降级副本: {dest}"
    return False, f"缺失链接: {dest}"


def remove_existing(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def install_skills(
    root: Path,
    *,
    check_only: bool = False,
    force_copy_fallback: bool = False,
    require_required: bool = True,
) -> Tuple[int, List[str]]:
    skills_dir = root / "skills"
    agents_skills_dir = root / ".agents" / "skills"
    messages: List[str] = []
    errors: List[str] = []

    if not skills_dir.is_dir():
        return 1, [f"未找到权威技能目录: {skills_dir}"]

    names = discover_skills(skills_dir)
    if require_required:
        for m in REQUIRED_SKILLS:
            if m not in names:
                errors.append(f"缺失必需技能: skills/{m}/SKILL.md")

    for name in names:
        src_errs = validate_skill_source(root, skills_dir, name)
        if src_errs:
            errors.extend(src_errs)
            continue

        dest = agents_skills_dir / name
        rel_target = expected_rel_target(name)
        ok, status = check_target_link(dest, skills_dir, name)

        if check_only:
            if ok:
                messages.append(f"OK   .agents/skills/{name} ({status})")
            else:
                errors.append(f"FAIL .agents/skills/{name}: {status}")
            continue

        if ok and status == "symlink-ok" and not force_copy_fallback:
            messages.append(f"KEEP .agents/skills/{name} -> {rel_target}")
            continue

        agents_skills_dir.mkdir(parents=True, exist_ok=True)
        if dest.exists() or dest.is_symlink():
            remove_existing(dest)

        if force_copy_fallback:
            shutil.copytree(skills_dir / name, dest, symlinks=False)
            (dest / DEGRADED_MARKER).write_text(f"source=skills/{name}\n", encoding="utf-8")
            messages.append(
                f"COPY .agents/skills/{name} (Windows 无软链降级副本；也可直读 skills/{name}/SKILL.md)"
            )
            continue

        try:
            os.symlink(rel_target, dest, target_is_directory=True)
            messages.append(f"LINK .agents/skills/{name} -> {rel_target}")
        except (OSError, NotImplementedError) as exc:
            shutil.copytree(skills_dir / name, dest, symlinks=False)
            (dest / DEGRADED_MARKER).write_text(f"source=skills/{name}\n", encoding="utf-8")
            messages.append(
                f"COPY .agents/skills/{name} (系统不支持软链: {exc}; 已降级为副本，建议直读 skills/{name}/SKILL.md)"
            )

    # 拦截 .agents/skills/ 中任何未知项（文件、目录或异常软链）
    if agents_skills_dir.is_dir():
        for entry in sorted(agents_skills_dir.iterdir()):
            if entry.name in names:
                continue
            if entry.is_symlink():
                raw = os.readlink(entry)
                resolved = (entry.parent / raw).resolve()
                if not is_within(resolved, skills_dir):
                    errors.append(f"安全拦截：逃逸未知软链 .agents/skills/{entry.name} -> {raw}")
                else:
                    errors.append(f"未知残留软链: .agents/skills/{entry.name} -> {raw}")
            else:
                errors.append(f"未知残留项（不在权威 skills/ 中）: .agents/skills/{entry.name}")

    output = messages + errors
    return (1 if errors else 0), output


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="安装并校验 AICookie 跨 AI 框技能软链")
    parser.add_argument("--root", type=Path, default=repo_root_default(), help="仓库根目录")
    parser.add_argument("--check", action="store_true", help="只检查不修改")
    parser.add_argument(
        "--copy-fallback",
        action="store_true",
        help="模拟 Windows 无软链环境，使用副本优雅降级",
    )
    args = parser.parse_args(argv)

    code, lines = install_skills(
        args.root.resolve(),
        check_only=args.check,
        force_copy_fallback=args.copy_fallback,
    )
    for line in lines:
        print(line)
    if code == 0:
        print("install_skills: PASS")
    else:
        print("install_skills: FAIL", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
