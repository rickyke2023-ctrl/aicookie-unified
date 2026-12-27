# AICookie 标准发布包工具（`publisher/`）

对标 `FoloToy` 官网 `folotoy-ai-passport-publisher.zip` v1.16.0 的核心契约，将「固件强校验 → 4:3 封面核验（对齐现行 AICookie 线上口径）→ 去工程黑话文案 → `manifest.json` 打包与验签」收敛为一条可重复运行的 CLI 管道。

## 契约字段（`schema/manifest.schema.json`）

- `schema_version`: `1`
- `content_format`: `2`（拆开 `description` / `instructions` / `changelog`）
- `board_compat`: 非空数组，合法值取自 `firmware/bsp/kit.json`（如 `["m1-121-ips"]`）
- `min_launcher_ver`: SemVer 版本串（如 `"1.2.1"`）
- `firmware`: `{ filename, size_bytes, sha256, app_bytes, app_sha256, chip_id, mode, max_bytes }`（`mode="app"` 时 `size_bytes <= 2,621,440`；`mode="merged"` 时 `size_bytes <= 16,777,216` 且 `app_bytes <= 2,621,440`）
- `cover`: `{ filename, format, width, height, size_bytes, sha256, aspect_ratio: "4:3" }`（横版 `≥ 320×240`、`≤ 2 MiB`）

## 用法

```bash
# 生成发布包并写入 manifest.json（内部强制调用 tools/verify_firmware.py）
python3 publisher/build_package.py pack \
  --meta examples/hello-cookie/play.meta.json \
  --firmware /path/to/play.bin \
  --cover examples/hello-cookie/cover-4x3.png \
  --out dist/hello-cookie

# 校验已有发布包完整性
python3 publisher/build_package.py verify --manifest dist/hello-cookie/manifest.json

# 查看未来云端授权码安全接入约定（严禁把授权码放命令行参数）
python3 publisher/build_package.py authorize-hint
```
