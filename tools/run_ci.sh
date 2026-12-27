#!/usr/bin/env bash
# AICookie 统一仓端到端本地 CI 流水线（兼容 macOS Bash 3.2 `set -u`）

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

printf '=== [1/6] 跨 AI 框技能软链核验 ===\n'
python3 tools/install_skills.py --check

printf '\n=== [2/6] 仓库综合门禁（死链/敏感信息/冲突/禁用词/Bash 3.2） ===\n'
python3 tools/check_repo.py

printf '\n=== [3/6] 字库表与显示字符串缺字扫描 ===\n'
python3 tools/check_glyphs.py

printf '\n=== [4/6] 模拟器 manifest 契约校验 ===\n'
python3 simulator/validate_manifest.py examples/hello-cookie/play.meta.json

printf '\n=== [5/6] fast-build --check-only 与 Starter 脚本自检 ===\n'
bash tools/fast-build.sh --check-only
bash templates/starter-m1/start.sh check

printf '\n=== [6/6] 全量单元测试与 Host C11 编译回放 ===\n'
python3 -m unittest discover -s tests -v

printf '\nrun_ci: PASS\n'
if ! command -v idf.py >/dev/null 2>&1; then
  printf 'Note: Unverified: real ESP-IDF hardware build & flash (idf.py not installed on this machine)\n'
fi
