# AICookie 五层统一架构说明

本仓库 1:1 参照 `FoloToy/ai-passport` 的协作、门禁与沉淀方式，同时**保留 AICookie 自身的「多玩法位 Launcher + 独立 App `.bin` 云推」核心体验优势**（不照搬单游戏全片覆盖模式）。

```mermaid
flowchart LR
  L1["L1 入口与跨框技能\nAGENTS.zh_CN + skills/"] --> L2["L2 BSP 与模板\nfirmware/bsp + starter-m1"]
  L2 --> L3["L3 三道机器强门禁\nverify_firmware / check_glyphs / check_repo"]
  L3 --> L4["L4 预览与打包\nsimulator/ + publisher/"]
  L4 --> L5["L5 纯文本经验库\ndocs/reference/ + plays-archive"]
  L5 -.->|"防重踩"| L1
```

## 每层交接契约

| 层级 | 核心资产 | 机器可校验契约 |
| --- | --- | --- |
| L1 协作 | `AGENTS.zh_CN.md`、`skills/`、`tools/install_skills.py` | 相对软链、无逃逸、6 套技能齐备 |
| L2 硬件与模板 | `firmware/bsp/`、`firmware/partitions/`、`templates/starter-m1/` | `board.json` + `kit.json` 唯一事实源、Bash 3.2 `${var}`、3s 超时保护 |
| L3 门禁 | `verify_firmware.py`、`check_glyphs.py`、`check_repo.py` | `0x0009`、`0xE9`、段不重叠、`≤ 2.50 MB`、`0x8000` MD5 提取、字形覆盖、敏感词与死链 |
| L4 预览与发布 | `simulator/`、`publisher/build_package.py` | `manifest.schema.json`、`board_compat`、`min_launcher_ver`、3:4 封面、SHA-256、去黑话 |
| L5 飞轮 | `docs/reference/`、`skills/plays-archive/` | 纯文本档案，不含 `.bin` 与封面图 |

## 架构取舍：多玩法位 Launcher vs 单游戏全片 Recovery

- **保留多玩法位 Launcher**：一台掌机同时装 4 个用户玩法位（`game_0..3`），每次云推仅传输几百 KB 至 `≤ 2.50 MB` 应用段，创作者只需专注 `play.h` 业务逻辑。
- **吸收 AI Passport 四项底座**：① 断电/坏包回退自愈契约；② 一次性授权发布 Skill（`publisher/`）；③ 增量构建缓存（`fast-build.sh`）；④ 跨端 `manifest.json` + `board_compat` 兼容矩阵。
