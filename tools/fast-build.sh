#!/usr/bin/env bash
# AICookie M1 增量快速构建入口（对标 ai-passport-idf-lite/tools/fast-build.sh）
# 特性：复用构建缓存目录 + IDF_CCACHE_ENABLE=1 + 关闭在线组件校验 + 自动串接 verify_firmware.py
# 兼容 macOS /bin/bash 3.2 (set -u)：所有紧邻非 ASCII 字符的变量一律使用 ${var}
# 诚实边界：本机无 ESP-IDF 时绝不伪造成功；--check-only 仅验证目录与门禁，正式构建返回 127。

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_DIR="${REPO_ROOT}/templates/starter-m1"
PROFILE="m1-121-ips"
MAX_BYTES="2621440"
CHECK_ONLY=0
NO_CCACHE=0

usage() {
  cat <<EOF
用法: tools/fast-build.sh [选项]
  --project <dir>     玩法工程目录（默认 templates/starter-m1）
  --profile <id>      Hardware ID（默认 m1-121-ips，可选 m1-120-tn / m1-120-ips / m1-110-tn）
  --max-bytes <n>     verify_firmware 上限字节数（默认 2621440 = 2.50 MB）
  --no-ccache         禁用 ccache
  --check-only        仅检查工程结构、profile 与本机工具链状态（不触发 ESP-IDF 编译）
  -h, --help          显示帮助
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      PROJECT_DIR="$2"; shift 2 ;;
    --profile)
      PROFILE="$2"; shift 2 ;;
    --max-bytes)
      MAX_BYTES="$2"; shift 2 ;;
    --no-ccache)
      NO_CCACHE=1; shift ;;
    --check-only)
      CHECK_ONLY=1; shift ;;
    -h|--help)
      usage; exit 0 ;;
    *)
      printf '未知参数: %s\n' "$1" >&2
      usage >&2
      exit 2 ;;
  esac
done

case "${PROFILE}" in
  m1-121-ips|m1-120-tn|m1-120-ips|m1-110-tn) ;;
  *)
    printf '不支持的 Hardware ID: %s\n' "${PROFILE}" >&2
    exit 2 ;;
esac

if [[ ! -d "${PROJECT_DIR}" ]]; then
  printf '工程目录不存在: %s\n' "${PROJECT_DIR}" >&2
  exit 2
fi

if [[ ! -f "${REPO_ROOT}/firmware/bsp/kit.json" ]]; then
  printf '缺失硬件清单: %s/firmware/bsp/kit.json\n' "${REPO_ROOT}" >&2
  exit 2
fi

if [[ ! -f "${REPO_ROOT}/tools/verify_firmware.py" ]]; then
  printf '缺失固件校验门禁: %s/tools/verify_firmware.py\n' "${REPO_ROOT}" >&2
  exit 2
fi

SLUG="$(basename "${PROJECT_DIR}")"
CACHE_DIR="${REPO_ROOT}/.aicookie/build-cache/${PROFILE}-${SLUG}"
IDF_FOUND=0
if command -v idf.py >/dev/null 2>&1; then
  IDF_FOUND=1
fi

if [[ "${CHECK_ONLY}" -eq 1 ]]; then
  printf 'fast-build check-only:\n'
  printf '  project: %s\n' "${PROJECT_DIR}"
  printf '  profile: %s\n' "${PROFILE}"
  printf '  cache_dir: %s\n' "${CACHE_DIR}"
  printf '  max_bytes: %s\n' "${MAX_BYTES}"
  if [[ "${IDF_FOUND}" -eq 1 ]]; then
    printf '  idf.py: found (%s)\n' "$(command -v idf.py)"
  else
    printf '  idf.py: NOT FOUND (Unverified: real ESP-IDF hardware build & flash)\n'
  fi
  printf 'fast-build --check-only: PASS\n'
  exit 0
fi

if [[ "${IDF_FOUND}" -eq 0 ]]; then
  printf '错误：未检测到 ESP-IDF 工具链（idf.py）。\n' >&2
  printf '本脚本绝不伪造编译成功。\n' >&2
  printf '请先安装 ESP-IDF 6.0.1 并 source export.sh，或运行 ./tools/fast-build.sh --check-only 仅做只读检查。\n' >&2
  printf '提示：当前盘余较紧时请勿盲目拉取大型 Docker 镜像。\n' >&2
  exit 127
fi

mkdir -p "${CACHE_DIR}"

if [[ "${NO_CCACHE}" -eq 0 ]]; then
  export IDF_CCACHE_ENABLE=1
fi

# managed_components 已就绪时关闭在线组件版本校验，缩短二次构建
if [[ -d "${PROJECT_DIR}/managed_components" ]]; then
  export IDF_COMPONENT_CHECK_NEW_VERSION=0
  export IDF_COMPONENT_MANAGER=0
fi

printf '开始增量构建（profile=%s, cache=%s）...\n' "${PROFILE}" "${CACHE_DIR}"
idf.py -C "${PROJECT_DIR}" -B "${CACHE_DIR}" -D "AICOOKIE_PROFILE=${PROFILE}" build

APP_BIN="$(find "${CACHE_DIR}" -maxdepth 1 -name '*.bin' ! -name 'bootloader.bin' ! -name 'partition-table.bin' | head -n 1 || true)"
if [[ -z "${APP_BIN}" || ! -f "${APP_BIN}" ]]; then
  printf '构建结束但未找到应用 .bin 产物（目录: %s）\n' "${CACHE_DIR}" >&2
  exit 1
fi

python3 "${REPO_ROOT}/tools/verify_firmware.py" "${APP_BIN}" --max-bytes "${MAX_BYTES}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="${REPO_ROOT}/builds/${STAMP}-${SLUG}"
mkdir -p "${OUT_DIR}"
cp "${APP_BIN}" "${OUT_DIR}/"
printf 'fast-build: PASS -> %s/%s\n' "${OUT_DIR}" "$(basename "${APP_BIN}")"
