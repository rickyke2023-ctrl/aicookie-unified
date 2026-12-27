# AICookie 本地浏览器预览器与模拟器（`simulator/`）

零第三方依赖的本地掌机预览与 `manifest` 校验入口，便于创作者在无硬件环境下核验 **320×240 横屏画面、11 键物理映射（无旋钮）、`play.meta.json` / `manifest.json` 契约**。

> **能力边界**：本模块为轻量交互原型预览器（实时运行 `hello-cookie` 像素时钟逻辑并校验元信息与固件契约）；完整的真机 ESP32-S3 WASM 仿真复用 `sz-ai-gameboy/proto/assets/emu/` 思路，后续在团队统一发版时按需接入。**模拟器通过不等于真机硬件验收通过。**

## 启动与校验

```bash
# 1. 启动本地预览器（自动避让空闲端口；Windows 启用 SO_EXCLUSIVEADDRUSE）
python3 simulator/serve.py --port 8765

# 2. 独立校验玩法元数据或发布包 manifest
python3 simulator/validate_manifest.py examples/hello-cookie/play.meta.json
```

## 键盘映射

| 键盘按键 | 掌机按键 | 功能（示例像素时钟） |
| --- | --- | --- |
| 方向键 / `W A S D` | 上 / 下 / 左 / 右 | 调倍速（1x/2x/4x）/ 切主题配色 |
| `K` / `X` / `Space` | A（F4） | 开始 / 暂停 |
| `J` / `Z` | B（F3） | 清零重置 |
| `Q` / `E` | F1 / F2（辅助 1/2） | 模拟同时长按 1.5s 返回提示 |
| `-` / `=` | 侧键 2 / 侧键 1 | 音量调节指示（系统保留） |
