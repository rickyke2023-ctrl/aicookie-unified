---
name: aicookie-publish
description: 使用 publisher/build_package.py 为 AICookie 玩法生成并校验标准发布包（manifest.json、固件 SHA-256、4:3 封面、board_compat、min_launcher_ver 与玩家向说明文案）。当用户准备提交审核、打包分享或排查上架驳回时使用。
---

# aicookie-publish

## 发布包必备契约（对标 AI Passport Publisher v1.16.0）

1. **硬件与固件字段**：
   - `board_compat`：数组，如 `["m1-121-ips"]`（防不同面板/板型误刷）。
   - `min_launcher_ver`：最低 Launcher 版本，如 `"1.2.1"`。
   - `firmware`：经 `tools/verify_firmware.py` 校验通过的 `.bin`，附精确 `size_bytes` 与 `sha256`（`≤ 2,621,440 B`）。
2. **封面硬规则**：
   - 严格 **4:3 横版**（PNG / JPEG / WebP，≥ `320×240`，宽×高比例允许误差 ≤ 1.5%），单图 `≤ 2 MB`（对齐现行 AICookie 线上唯一事实源；二期若切换 3:4 海报需三端统一拍板）。
   - **提交前必须亲眼打开封面文件确认不是占位图或「生成中」提示图**。
3. **文案去工程味纪律（`content_format=2`）**：
   - 拆开三段：`description`（是什么、为什么好玩）、`instructions`（怎么按、怎么退出）、`changelog`（仅本次变更）。
   - **禁用黑话**：玩家向简介与说明严禁出现 `ESP32`、`JD9853`、`ES8311`、`I2C`、`SPI`、`LVGL`、`GPIO`、`Octal PSRAM`、`SHA-256` 等底层术语。
4. **授权与安全原则**：
   - 未来接入云端一次性授权码（`create_once` / `update_once`）时，授权码只能通过 stdin 传入，严禁写入代码仓库、日志或命令行历史。

## 打包与校验命令

```bash
python3 publisher/build_package.py pack \
  --meta examples/hello-cookie/play.meta.json \
  --firmware /path/to/hello-cookie.bin \
  --cover examples/hello-cookie/cover-4x3.png \
  --out dist/hello-cookie-pkg

python3 publisher/build_package.py verify --manifest dist/hello-cookie-pkg/manifest.json
```
