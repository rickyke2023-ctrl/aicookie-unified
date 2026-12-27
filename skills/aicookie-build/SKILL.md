---
name: aicookie-build
description: 执行 AICookie M1 增量编译与 ESP32-S3 固件强门禁校验（芯片 0x0009、魔数 0xE9、段不重叠、≤2.50 MB、0x8000 分区表合并包自动提取与 SHA-256 校验）。当用户需要编译 .bin、提速二次构建或排查镜像拒收原因时使用。
---

# aicookie-build

## 核心命令

1. **增量编译入口（复用缓存 + `ccache` + 关在线校验）**
   ```bash
   ./tools/fast-build.sh --project templates/starter-m1 --profile m1-121-ips
   ```
   - 无 ESP-IDF 环境时仅运行 `--check-only` 检查目录与门禁，工具会明确报缺 `idf.py` 并退出非零，**严禁伪造 `.bin` 或报告编译通过**。
   - 构建缓存复用 `.aicookie/build-cache/<slug>/`，交付物独立拷贝至 `builds/<timestamp>-<slug>/` 保持可追溯。

2. **固件强门禁校验（任意上传 / 烧录前必跑）**
   ```bash
   python3 tools/verify_firmware.py path/to/play.bin --expect-sha256 <hex>
   # 若按 starter 保守预算收紧至 2,400,000 B：
   python3 tools/verify_firmware.py path/to/play.bin --max-bytes 2400000
   # 若为包含 0x8000 分区表的合并包，脚本会自动校验 MD5 并提取首个非 factory 应用段
   ```

3. **必须拦截的异常**
   - 非 ESP32-S3（如 C3 `0x0005`、C5）直接拒绝；
   - 镜像魔数不是 `0xE9` 或文件截断直接拒绝；
   - 分区或内存段重叠、分区表 MD5 错误直接拒绝；
   - 单个玩法应用段超过 `2,621,440 B`（`2.50 MB`）直接拒绝；
   - `SHA-256` 与 `manifest.json` 不一致直接拒绝。

4. **面板组合提醒**
   - `m1-121-ips`（14 项分区 + BOE IPS 26 步）与 `m1-120-tn` / `m1-110-tn`（IVO TN 25 步）**不可混用**，出包前确认实物 Hardware ID。
