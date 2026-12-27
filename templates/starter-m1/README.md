# Starter M1 玩法模板

整合 `AICookie-Workshop` 的 M1 基线与 **PR #1 全部 5 项 P0 修复思想**：

1. **P0-1 · macOS Bash 3.2 兼容**：`start.sh` 在 `set -u` 下所有紧邻非 ASCII 字符的变量一律写作 `${var}`，下载失败不再崩 `unbound variable` 吞掉离线包提示。
2. **P0-2 · 预览页身份可辨 + 按钮正名**：`host_runner.py` 暴露 `/meta`（玩法名 + 8 位源码短 `SHA-256`），网页 `<title>`、`<h1>` 与状态栏同步展示，绿色按钮改为「**出包说明（M1）**」并给出精确构建命令。
3. **P0-3 · Windows 独占端口保护**：`host_runner.py` 在 Windows 下启用 `SO_EXCLUSIVEADDRUSE`，杜绝双开复用同一端口串线。
4. **P0-4 · `read_frame()` 3 秒超时保护**：内置 `FrameReader`（单子进程 daemon 读线程 + 有界队列），C 代码若写死循环，自动回收子进程并返回 HTTP `504`，界面清晰提示并支持重置恢复。
5. **P0-5 · 统一术语与防踩坑文档**：全部使用「玩法」，并明确提醒 `.test.json` 回放仅检查当帧新输出（静止帧不要写文字断言）。

## 本地运行

```bash
bash templates/starter-m1/start.sh check
python3 templates/starter-m1/host_runner.py templates/starter-m1/main/play.c --port 0
```
