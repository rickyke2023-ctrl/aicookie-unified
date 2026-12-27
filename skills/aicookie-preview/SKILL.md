---
name: aicookie-preview
description: 启动 AICookie 本地浏览器预览器或 Starter 主机运行器，核验 320×240 画面、11 键映射、多窗口端口防冲突与单帧超时保护。当用户需要试玩、验收界面排版或排查卡死/串线时使用。
---

# aicookie-preview

## 两条本地预览入口

1. **统一掌机模拟器预览（`simulator/`）**
   ```bash
   python3 simulator/serve.py --port 0
   ```
   - 浏览器打开终端打印的 `http://127.0.0.1:<port>/`。
   - 支持加载 `examples/hello-cookie/play.meta.json` 并实时校验 `manifest` 合规性；支持鼠标点按 11 键与键盘映射（方向键、`Z`/`J`=B、`X`/`K`/Space=A）。

2. **Starter C 源码主机预览（`templates/starter-m1/host_runner.py`）**
   - 自动分配空闲端口（Windows 启用 `SO_EXCLUSIVEADDRUSE` 防复用串线）；显式指定 `--port` 若已被占用则直接报错退出码 `2`。
   - `/meta` 返回当前玩法名与 8 位短 `SHA-256`，网页 `<title>`、`<h1>` 与状态条同步显示，避免多开分不清版本。
   - `FrameReader` 提供 **3 秒单帧超时保护**：若 C 代码死循环，自动回收子进程并返回 HTTP `504`，界面明确提示检查死循环且支持重置恢复。

## 视觉与行为验收要点

- 回放用例 `.test.json` 仅校验当帧新输出，静止帧不要强写文字断言。
- 涉及界面或排版改动时，务必用浏览器截图并亲眼检查元素无遮挡、无截断、按键与标签一一对应。
- 明确标注：`Simulator / Preview` 通过 **不等于** 真机硬件验收通过。
