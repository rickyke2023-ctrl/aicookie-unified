# AICookie 统一开发入口（AGENTS.zh_CN）

> 本文件是面向所有 AI 编码助手（Codex / Claude Code / Cursor / WorkBuddy / Antigravity）的**唯一精炼入口**。先读本页底线与路由表，再按任务按需读取对应文件，严禁一上来塞入整仓上下文。

## 1. 硬件与产品唯一事实源（严禁凭记忆猜测）

发生文档与代码冲突时，按以下优先级裁决（高 → 低）：

1. **量产实测规格与 `AICookie-M1-Firmware` 锁定快照**（`firmware/bsp/board.json`、`firmware/bsp/kit.json`）
2. **板级权威头文件**（`firmware/bsp/aicookie_board_pins.h`、`firmware/bsp/aicookie_keys.h`、`firmware/bsp/aicookie_display.h`）
3. **分区表 CSV**（`firmware/partitions/partitions-m1-12x.csv` 为 1.2.x 当前 14 项布局；`partitions-m1-110.csv` 仅限旧版 1.1.0 兼容）
4. **模板与门禁代码**（`templates/starter-m1/`、`tools/verify_firmware.py`）
5. **README 与示例说明**

### 已冻结硬约束（改动前必须经团队拍板）

- **目标芯片**：仅允许 **ESP32-S3**（`chip_id = 0x0009`），外挂 **16 MiB Flash**、**8 MiB Octal PSRAM**。C3（`0x0005`）/ C5 一律拒收。
- **屏幕**：2.8 寸级（2.83" BOE `GV028QVQ-N81` IPS 或 2.8" IVO `C028SN21` TN）**320×240 横屏 SPI**，驱动 **JD9853**，RGB565 大端（高字节先发），40 MHz，**无触摸**。
- **11 键物理输入（无旋钮）**：
  - 玩法可用 8 键：上下左右（GPIO6/7/8/9）、A/F4（GPIO5）、B/F3（GPIO4）、F1+F2 / 辅助键 1+2（共用 GPIO3 `ADC1_CH2` 分压，同按 1.5s 请求返回 Launcher）。
  - 系统保留 3 键：侧键 1/2 管音量（GPIO0/1）、开关机电源键（GPIO45，玩法严禁绑定）。
- **扩展与电池**：音频 ES8311（I²C `0x18`，SCL=41/SDA=42；I²S MCLK=16/BCLK=17/WS=18/DOUT=21/DIN=15，PA_MUTE=44（功放使能））；三轴加速度计 STK8321（I²C `0x0F`）预留；NFC 仅被动标签（主控不可读）；电池 **750 mAh**（ADC GPIO10，充电检测 GPIO2）。
- **包体与分区门禁**：单个玩法应用段上限 **`≤ 2.50 MB`（`2,621,440 B`）**（`templates/starter-m1/` 保守预算 `2,400,000 B`）；支持独立 `app.bin` 与包含 `0x8000` 分区表的合并 `.bin` 自动提取首个非 `factory` 应用位（如 `game_0`）。
- **用词铁律**：对外文案、UI、文档与注释统一叫「**玩法**」，**严禁**出现「作品」「槽」<!-- check_repo:allow-term -->（统一改称「玩法」「玩法位 / 分区位 / 构建目录」）。
- **安全与隐私底线**：严禁提交密钥、Token、私钥、真实手机号、设备备份或私有 `.bin` 至 Git；禁止把测试模拟或主机回放误报为真机验收通过。

## 2. 跨 AI 框必需技能（`skills/` 为唯一权威源）

所有技能由 `tools/install_skills.py` 幂等链接到 `.agents/skills/<name> -> ../../skills/<name>`（Windows 不支持软链时按提示直读 `skills/<name>/SKILL.md`）：

| 技能名 | 触发场景 | 权威路径 |
| --- | --- | --- |
| `aicookie-setup` | 首次配置环境、检查工具链与离线包 | `skills/aicookie-setup/SKILL.md` |
| `aicookie-develop` | 新建或续改玩法逻辑、按键、画面与字体 | `skills/aicookie-develop/SKILL.md` |
| `aicookie-build` | 执行本地增量编译、镜像校验与故障定位 | `skills/aicookie-build/SKILL.md` |
| `aicookie-preview` | 启动本地浏览器预览/模拟器并核验交互 | `skills/aicookie-preview/SKILL.md` |
| `aicookie-publish` | 生成与校验发布包 `manifest.json`、4:3 封面与去黑话说明 | `skills/aicookie-publish/SKILL.md` |
| `plays-archive` | 发布后回流纯文本玩法经验档案至 `docs/reference/` | `skills/plays-archive/SKILL.md` |

## 3. 按任务加载上下文（路由表）

| 任务类型 | 修改前先读 |
| --- | --- |
| 任意代码修改 | 本文件 + 目标目录相邻源文件 |
| 硬件引脚、屏驱（TN/IPS）、按键、电池、音频 | `firmware/bsp/README.md`、`firmware/bsp/board.json`、`firmware/bsp/aicookie_board_pins.h` |
| 分区布局与 2.50 MB 上限校验 | `firmware/partitions/partitions-m1-12x.csv`、`tools/verify_firmware.py` |
| 新建/续改 M1 玩法或修复预览模板 | `templates/starter-m1/README.md`、`templates/starter-m1/play.h`、`examples/hello-cookie/README.md` |
| 浏览器预览/模拟器与 manifest 校验 | `simulator/README.md`、`simulator/validate_manifest.py` |
| 打包上架与封面/文案审核规则 | `publisher/README.md`、`publisher/schema/manifest.schema.json`、`skills/aicookie-publish/SKILL.md` |
| 仓库整合、迁移历史与陈超评审 | `docs/2026-12-28-旧9仓整合统一方案与迁移对照表.md` |
| 经验归档与避坑查询 | `docs/reference/README.md` |

## 4. 三道机器强门禁与全链路校验

```bash
python3 tools/install_skills.py --check   # 校验跨 AI 框技能软链
python3 tools/check_repo.py               # 死链 / 敏感信息 / 冲突标记 / 禁用词 / Bash 3.2 变量边界 / 关键目录
python3 tools/check_glyphs.py             # 字库表 vs 源码显示字符串缺字扫描（跳过日志调用）
python3 tools/verify_firmware.py <file>   # 芯片 0x0009 / 魔数 0xE9 / 段不重叠 / ≤2.50MB / 0x8000 提取 / SHA-256
./tools/run_ci.sh                         # 一键跑完静态门禁 + 打包校验 + 主机 C 单测 + 完整单元测试
```

## 5. 四态交接格式（严禁混用）

每次任务交回必须明确区分以下四态，没跑过的项目显式标 `Unverified`：

- `Build`：主机编译 / 门禁 / 打包命令裸退出码（无 ESP-IDF 时显式写 `Unverified: real ESP-IDF hardware build`）
- `Host tests`：`./tools/run_ci.sh` 与 C 回放单测结果
- `Simulator / Preview`：本地浏览器预览与截图核验结果
- `Device / Unverified`：真机烧录、IPS/TN 实屏、音频、F1+F2 退出是否实测（未测必须列为 `Unverified`）
