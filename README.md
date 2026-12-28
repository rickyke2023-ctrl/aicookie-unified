# AICookie Unified（深圳掌机统一独立仓原型）

面向创作者、硬件工程师与 AI 编码助手的 **AICookie 统一仓原型**——1:1 参照 `FoloToy/ai-passport` 的 5 层协作与门禁架构，将此前分散在 `AICookie-Go` 组织 9 个仓库中的开发规范、技能、BSP 契约、M1 模板、本地预览器、发布打包器与机器门禁收拢进单一可验证骨架。

> **当前定位**：个人公开原型仓 [`rickyke2023-ctrl/aicookie-unified`](https://github.com/rickyke2023-ctrl/aicookie-unified)（供团队与 AI 审阅挑刺，拍板后再转正 `AICookie-Go/AICookie`）。已接入公开 MIT `game-sdk-v0.2.0` 组件并通过 ESP-IDF 6.0.1 CI 真实 `.bin` 编译与门禁校验；实体样机烧录签收待插真机。不替代私有后端/小程序/量产 Launcher 主工程与私钥。

## 五层架构总览

```mermaid
flowchart TD
  L1["L1 · 单入口与跨框 AI 技能\nAGENTS.zh_CN.md + skills/ + .agents/skills/"] --> L2["L2 · 模板、BSP 与极速构建\nfirmware/bsp/ + templates/starter-m1/ + fast-build.sh"]
  L2 --> L3["L3 · 三道机器强门禁\nverify_firmware.py + check_glyphs.py + check_repo.py"]
  L3 --> L4["L4 · 预览与标准发布包\nsimulator/ + publisher/build_package.py"]
  L4 --> L5["L5 · 经验库飞轮\ndocs/reference/ + plays-archive"]
  L5 -.->|"沉淀避坑"| L1
```

## 快速开始（零大体积依赖，仅需 Python 3.9+ / Bash 3.2+ / C11 编译器）

```bash
# 1. 安装并校验跨 AI 框技能软链
python3 tools/install_skills.py
python3 tools/install_skills.py --check

# 2. 跑通完整本地 CI 流水线（门禁 + 模板 + 示例 C 回放 + 发布包 + 模拟器 + 单测）
./tools/run_ci.sh

# 3. 启动本地浏览器预览器（含 320×240 掌机外壳、11 键映射与 manifest 校验）
python3 simulator/serve.py --port 8765

# 4. 对示例玩法生成标准发布包（仅校验流程，不上传）
python3 publisher/build_package.py --help
```

> 若本机未安装 ESP-IDF 6.0.1 工具链，`tools/fast-build.sh --check-only` 会完成环境与目录自检；直接运行 `tools/fast-build.sh` 会如实返回非零退出码并给出安装指引，**绝不伪造编译成功**。

## 核心目录导览

| 目录 / 文件 | 作用 |
| --- | --- |
| [`AGENTS.zh_CN.md`](AGENTS.zh_CN.md) | 唯一 AI 入口（硬件事实源优先级、路由表、必需技能、四态交接） |
| [`skills/`](skills/README.md) | 5 套核心中文技能 + `plays-archive` 纯文本归档规范 |
| [`firmware/bsp/`](firmware/bsp/README.md) | `WLX-TMDCJ-M1 V1.1` 引脚、JD9853 IPS/TN、11 键与分区表基线 |
| [`templates/starter-m1/`](templates/starter-m1/README.md) | 整合 Workshop M1 基线与 PR #1 五项 P0 修复思想的玩法模板 |
| [`examples/hello-cookie/`](examples/hello-cookie/README.md) | 真实可编译运行的示例玩法（像素时钟 + A/B/方向键 + 4:3 封面） |
| [`simulator/`](simulator/README.md) | 零依赖本地浏览器预览器与 `manifest` 契约校验 |
| [`publisher/`](publisher/README.md) | 标准发布包 `manifest.json` 生成与校验 CLI（兼容 `board_compat` / `min_launcher_ver` / SHA-256 / 4:3 封面） |
| [`tools/`](tools/) | 技能安装器、三道强门禁、`fast-build.sh`、`run_ci.sh` |
| [`docs/2026-12-28-旧9仓整合统一方案与迁移对照表.md`](docs/2026-12-28-旧9仓整合统一方案与迁移对照表.md) | **周一与陈超开会拍板专用**：9 仓逐一去留、公私边界、PR #1 状态与迁移步骤 |
| [`docs/reference/`](docs/reference/README.md) | 纯文本玩法经验库飞轮与首篇档案 `demo-pixel-clock` |
| [`tests/`](tests/) | 完整自动化单元测试与主机 C 回放测试套件 |

## 核心硬件与用词底线

- 芯片：**ESP32-S3**（`0x0009`），单玩法应用段 **`≤ 2.50 MB`（`2,621,440 B`）**，支持 `0x8000` 分区表合并包自动提取。
- 屏幕与按键：2.8 寸级 **320×240 SPI**（JD9853 IPS/TN，无触摸），**11 键无旋钮**（侧键管音量，电源键保留），三轴 STK8321 预留，NFC 被动标签，电池 750 mAh。
- 统一术语：对外统一叫「**玩法**」。

## 许可证

[MIT](LICENSE)
