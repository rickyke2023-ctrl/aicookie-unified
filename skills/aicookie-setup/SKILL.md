---
name: aicookie-setup
description: 首次配置 AICookie 开发环境、校验跨 AI 框技能软链、核对 Python/C11/ESP-IDF 工具链与离线包可用性。当用户刚开始配置环境、切换新电脑或遇到找不到技能/工具报错时使用。
---

# aicookie-setup

## 适用范围

- 首次拉取仓库或更换开发机（macOS / Linux / Windows）。
- 不负责修改业务玩法代码；不擅自下载大体积镜像（>1 GB 前必须征求确认）。

## 执行步骤

1. **安装并核对技能软链**
   ```bash
   python3 tools/install_skills.py
   python3 tools/install_skills.py --check
   ```
   - macOS / Linux 下应创建相对软链 `.agents/skills/<name> -> ../../skills/<name>`。
   - Windows 若未开启开发者模式导致无法创建软链，工具会自动降级并提示直接读取 `skills/<name>/SKILL.md`。

2. **核对主机基础工具**
   - 必需：Python `3.9+`、Bash `3.2+`（macOS 系统默认脚本必须兼容 `${var}` 花括号写法）、C11 编译器（`cc` / `clang` / `gcc`）。
   - 可选（仅真机固件编译需要）：ESP-IDF `6.0.1`（`idf.py`）、`ccache`。

3. **只读自检构建入口**
   ```bash
   ./tools/fast-build.sh --check-only
   python3 tools/check_repo.py
   ```
   - 若本机无 ESP-IDF，保持诚实记录：`Unverified: real ESP-IDF hardware build`，仍可正常完成 Host 编译、回放、预览与打包校验。

4. **离线包优先原则（线下活动 / 弱网环境）**
   - 下载脚本若失败，优先检查脚本同目录是否已有组织者分发的离线 ZIP，严禁循环猛拉打爆公共网络。
