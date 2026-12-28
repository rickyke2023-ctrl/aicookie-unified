#!/usr/bin/env bash
# AICookie M1 增量快速构建入口（对标 ai-passport-idf-lite/tools/fast-build.sh）
# 特性：复用构建缓存目录 + IDF_CCACHE_ENABLE=1 + 关闭在线组件校验 + 自动串接 verify_firmware.py
# 兼容 macOS /bin/bash 3.2 (set -u)：所有紧邻非 ASCII 字符的变量一律使用 ${var}
# 诚实边界：本机无 ESP-IDF 时绝不伪造成功；--check-only 硬验工程结构与工具链，正式构建返回 127。

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT_DIR="${REPO_ROOT}/templates/starter-m1"
SOURCE_OVERRIDE=""
PROFILE="m1-121-ips"
MAX_BYTES="2621440"
CHECK_ONLY=0
NO_CCACHE=0

usage() {
  cat <<EOF
用法: tools/fast-build.sh [选项]
  --project <dir>     玩法工程目录（默认 templates/starter-m1，必须含 CMakeLists.txt）
  --source <file>     可选玩法源码文件（覆盖 main/play.c，编译前校验存在）
  --profile <id>      Hardware ID（默认 m1-121-ips，可选 m1-120-tn / m1-120-ips / m1-110-tn）
  --max-bytes <n>     verify_firmware 上限字节数（默认 2621440 = 2.50 MB）
  --no-ccache         禁用 ccache
  --check-only        仅检查工程结构、CMakeLists.txt、profile 与本机工具链状态
  -h, --help          显示帮助
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      PROJECT_DIR="$2"; shift 2 ;;
    --source)
      SOURCE_OVERRIDE="$2"; shift 2 ;;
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

if [[ ! -f "${PROJECT_DIR}/CMakeLists.txt" ]]; then
  printf '工程目录缺少顶层 CMakeLists.txt: %s\n' "${PROJECT_DIR}" >&2
  exit 2
fi

if [[ -n "${SOURCE_OVERRIDE}" && ! -f "${SOURCE_OVERRIDE}" ]]; then
  printf '指定的玩法源码不存在: %s\n' "${SOURCE_OVERRIDE}" >&2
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
if [[ -n "${SOURCE_OVERRIDE}" ]]; then
  CACHE_DIR="${REPO_ROOT}/.aicookie/build-cache/${PROFILE}-${SLUG}-src"
else
  CACHE_DIR="${REPO_ROOT}/.aicookie/build-cache/${PROFILE}-${SLUG}"
fi
IDF_FOUND=0
if command -v idf.py >/dev/null 2>&1; then
  IDF_FOUND=1
fi

if [[ "${CHECK_ONLY}" -eq 1 ]]; then
  printf 'fast-build check-only:\n'
  printf '  project: %s\n' "${PROJECT_DIR}"
  printf '  cmake: OK (%s/CMakeLists.txt)\n' "${PROJECT_DIR}"
  if [[ -n "${SOURCE_OVERRIDE}" ]]; then
    printf '  source: %s\n' "${SOURCE_OVERRIDE}"
  fi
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
if [[ -n "${SOURCE_OVERRIDE}" ]]; then
  # 与 templates/starter-m1 同为 2 层深度，确保 ../../../firmware/bsp 与 ../../firmware/partitions/... 正确解析
  WORK_PROJ="${REPO_ROOT}/.aicookie/work-${PROFILE}-${SLUG}"
  if [[ ! -f "${WORK_PROJ}/CMakeLists.txt" ]]; then
    mkdir -p "${WORK_PROJ}"
    cp -R "${PROJECT_DIR}/." "${WORK_PROJ}/"
  else
    # 增量同步模板结构文件，绝不 rm -rf 破坏构建缓存与标记文件
    mkdir -p "${WORK_PROJ}/main"
    for tpl_file in \
      "CMakeLists.txt" \
      "sdkconfig.defaults" \
      "play.h" \
      "main/CMakeLists.txt" \
      "main/app_main.c" \
      "main/aicookie_m1_adapter.c"; do
      if [[ -f "${PROJECT_DIR}/${tpl_file}" ]]; then
        cp "${PROJECT_DIR}/${tpl_file}" "${WORK_PROJ}/${tpl_file}"
      fi
    done
  fi
  cp "${SOURCE_OVERRIDE}" "${WORK_PROJ}/main/play.c"
  BUILD_PROJ="${WORK_PROJ}"
else
  BUILD_PROJ="${PROJECT_DIR}"
fi

if [[ "${NO_CCACHE}" -eq 0 ]]; then
  export IDF_CCACHE_ENABLE=1
fi

if [[ -d "${BUILD_PROJ}/managed_components" ]]; then
  export IDF_COMPONENT_CHECK_NEW_VERSION=0
  export IDF_COMPONENT_MANAGER=0
fi

printf '开始增量构建（profile=%s, cache=%s）...\n' "${PROFILE}" "${CACHE_DIR}"
idf.py -C "${BUILD_PROJ}" -B "${CACHE_DIR}" -D "IDF_TARGET=esp32s3" -D "SDKCONFIG=${CACHE_DIR}/sdkconfig" -D "AICOOKIE_PROFILE=${PROFILE}" build

# 从 ESP-IDF project_description.json 精确读取 app_bin，排除 ota_data_initial.bin 等干扰产物
APP_BIN="$(python3 - "${CACHE_DIR}" <<'PY'
import json, sys
from pathlib import Path
cache = Path(sys.argv[1])
desc_path = cache / "project_description.json"
if desc_path.is_file():
    desc = json.loads(desc_path.read_text(encoding="utf-8"))
    app_bin = desc.get("app_bin", "")
    if app_bin:
        cand = cache / app_bin
        if cand.is_file():
            print(str(cand))
            sys.exit(0)
sys.exit(1)
PY
)" || APP_BIN=""

if [[ -z "${APP_BIN}" || ! -f "${APP_BIN}" ]]; then
  printf '构建结束但未在 project_description.json 中定位到有效应用 .bin（目录: %s）\n' "${CACHE_DIR}" >&2
  exit 1
fi

python3 "${REPO_ROOT}/tools/verify_firmware.py" "${APP_BIN}" --max-bytes "${MAX_BYTES}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_DIR="${REPO_ROOT}/builds/${STAMP}-${SLUG}"
mkdir -p "${OUT_DIR}"
cp "${APP_BIN}" "${OUT_DIR}/"
printf 'fast-build: PASS -> %s/%s\n' "${OUT_DIR}" "$(basename "${APP_BIN}")"
