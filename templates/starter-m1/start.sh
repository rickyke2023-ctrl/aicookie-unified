#!/usr/bin/env bash
# AICookie Starter M1 入口脚本（修复 macOS Bash 3.2 `set -u` 变量边界问题）
# 所有紧邻中文或全角标点的变量一律采用 ${var} 形式。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"

fail() {
  printf '错误：%s\n' "$1" >&2
  exit 1
}

fetch_archive() {
  local url="$1"
  local archive="$2"
  local dest="$3"
  local status="000"

  if [[ "${AICOOKIE_FAKE_FETCH_STATUS:-}" != "" ]]; then
    status="${AICOOKIE_FAKE_FETCH_STATUS}"
    fail "下载未完成（HTTP ${status}）。请确认网络，或把组织者提供的 ${archive} 放在 start.sh 旁边后重试。"
  fi

  if [[ -f "${SCRIPT_DIR}/${archive}" ]]; then
    cp "${SCRIPT_DIR}/${archive}" "${dest}"
    printf '已复用同目录离线包：%s\n' "${archive}"
    return 0
  fi

  if status="$(/usr/bin/curl -q -fLsS --connect-timeout 15 --retry 1 --max-time 600 \
    --proto '=https' --proto-redir '=https' -w '%{http_code}' -o "${dest}" "${url}")"; then
    return 0
  fi
  fail "下载未完成（HTTP ${status}）。请确认网络，或把组织者提供的 ${archive} 放在 start.sh 旁边后重试。"
}

cmd="${1:-check}"
case "${cmd}" in
  check)
    printf 'starter-m1 check: bash=%s\n' "${BASH_VERSION}"
    python3 "${REPO_ROOT}/tools/check_glyphs.py" --sources "${SCRIPT_DIR}/main"
    printf 'starter-m1 check: PASS\n'
    ;;
  fetch-test)
    # 供自动化回归测试验证 Bash 3.2 下载失败报错链路（不联网）
    archive_name="${2:-AICookie-M1-offline.zip}"
    tmp_out="$(mktemp)"
    trap 'rm -f "${tmp_out}"' EXIT
    fetch_archive "https://invalid.local/${archive_name}" "${archive_name}" "${tmp_out}"
    ;;
  preview)
    src="${2:-${SCRIPT_DIR}/main/play.c}"
    shift 2 || true
    python3 "${SCRIPT_DIR}/host_runner.py" "${src}" "$@"
    ;;
  bin)
    if [[ $# -ge 2 && -n "${2}" ]]; then
      src="${2}"
      [[ -f "${src}" ]] || fail "指定的玩法源码不存在（${src}）。"
      "${REPO_ROOT}/tools/fast-build.sh" --project "${SCRIPT_DIR}" --source "${src}" --max-bytes 2400000
    else
      "${REPO_ROOT}/tools/fast-build.sh" --project "${SCRIPT_DIR}" --max-bytes 2400000
    fi
    ;;
  *)
    fail "未知子命令（${cmd}）。支持：check | preview [play.c] | bin"
    ;;
esac
