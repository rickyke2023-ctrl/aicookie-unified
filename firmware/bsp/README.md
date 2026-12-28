# AICookie M1 BSP 契约（唯一事实源快照）

本目录记录 `WLX-TMDCJ-M1 V1.1` 的已核验板级引脚、屏幕面板差异与接口头文件契约。上游权威维护仓为 `AICookie-Go/AICookie-Workshop`（`v0.6.0` / `game-sdk-v0.2.0`，MIT 协议）。本仓 `firmware/components/game_sdk/` 已完整接入公开 `game-sdk-v0.2.0` 驱动组件，并通过 ESP-IDF 6.0.1 CI 真实 `.bin` 编译与门禁校验；实体样机烧录签收待插真机。

> **高危提示**：早期 `aicookie-starter` / `aicookie-launcher-s3` 曾使用 `ST7789` 草案引脚（`SCLK=12, MOSI=11, CS=10, DC=9, UP=21...`），与量产 M1 完全冲突，混用必导致黑屏与按键失灵。一律以本目录头文件与 `board.json` 为准。

## 选包与面板矩阵（源自 `kit.json`）

| Hardware ID | Launcher | 面板与控制器 | 分区布局 | 说明 |
| --- | --- | --- | --- | --- |
| **`m1-121-ips`** | **1.2.1** | BOE `GV028QVQ-N81` · JD9853 IPS（26 步） | 14 项（`partitions-m1-12x.csv`） | **当前默认目标** |
| `m1-120-tn` | 1.2.0 | IVO `C028SN21` · JD9853 TN（25 步） | 14 项（`partitions-m1-12x.csv`） | 12/24 工厂包 |
| `m1-120-ips` | 1.2.0 | BOE `GV028QVQ-N81` · JD9853 IPS（26 步） | 14 项（`partitions-m1-12x.csv`） | 样机变体记录 |
| `m1-110-tn` | 1.1.0 | IVO `C028SN21` · JD9853 TN（25 步） | 10 项（`partitions-m1-110.csv`） | 旧布局兼容 |

## 关键事实核对

- **主控**：ESP32-S3（`chip_id = 0x0009`），16 MiB Flash，8 MiB Octal PSRAM。
- **屏幕**：320×240 横屏 SPI（40 MHz），RGB565 大端（高字节先发），`CS=11, SCLK=12, DC=13, MOSI=14, BL=43`，无 MISO、无硬复位脚、无触摸。
- **11 键（无旋钮）**：上/下/左/右 `GPIO6/7/8/9`、B/`F3` `GPIO4`、A/`F4` `GPIO5`、辅助 1/2（`F1`/`F2` 共用 `GPIO3 ADC1_CH2` 分压，同按 1.5s 返回 Launcher）、侧键 1/2 管音量（`GPIO0`/`GPIO1`）、电源键（`GPIO45`，玩法禁绑）。
- **音频 / 电池 / 预留传感器**：ES8311（I²C `0x18`，`SCL=41/SDA=42`；I²S `MCLK=16/BCLK=17/WS=18/DOUT=21/DIN=15`，`PA_MUTE=44`）；750 mAh 电池（`BAT_SENSE=10 ADC1_CH9`，`CHGB_DET=2`）；STK8321 三轴预留（I²C `0x0F`）；NFC 仅被动标签。
- **容量上限口径说明**：平台云端强门禁为 **`2,621,440 B`（`2.50 MB`）**；`templates/starter-m1/` 出包工具预留更保守的 `2,400,000 B` 工程预算（均小于 14 项分区单个 `game_N` 物理尺寸 `0x2d7000 = 2,977,792 B`）。
- **说明**：12/16 历史二进制反推笔记曾误记 RGB565 小端；2026-12-26 `AICookie-M1-Firmware/hardware/README.md` 已权威确认 **RGB565 高字节先发（大端）**。
