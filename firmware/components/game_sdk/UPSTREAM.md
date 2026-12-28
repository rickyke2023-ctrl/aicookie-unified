# Upstream Source: `game_sdk`

- **来源仓库**：`AICookie-Go/AICookie-Workshop`
- **发布标签**：`v0.6.0`（发行包 `AICookie-M1-v0.6.0.zip`，内置 `sdk/m1/game_sdk/`）
- **组件版本**：`game-sdk-v0.2.0`
- **许可证**：MIT
- **目标硬件**：`WLX-TMDCJ-M1 V1.1`（ESP32-S3 / JD9853 IPS & TN / 11 键无旋钮 / 16 MiB Flash / 8 MiB Octal PSRAM）

## 本地变更记录

1. `launcher_eeprom.h`：仅将注释中的 3 处旧用词调整为「玩法位号 / 活动玩法位 / 玩法位」，以通过本仓 `tools/check_repo.py` 术语门禁；函数签名、结构体与二进制行为保持原样。
2. 其余 16 个文件原样自 `sdk/m1/game_sdk/` 迁入，未修改驱动逻辑。

## 编译期宏要求

构建本组件时必须且只能二选一传入：

- `AICOOKIE_LCD_JD9853_IPS=1`（对应 `m1-121-ips` / `m1-120-ips`）
- `AICOOKIE_LCD_JD9853_TN=1`（对应 `m1-120-tn` / `m1-110-tn`）
