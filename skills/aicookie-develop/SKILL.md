---
name: aicookie-develop
description: 按 AICookie M1 V1.1 硬件唯一事实源新建或续改玩法源码（C11 play.h 契约）、处理 11 键映射、320×240 JD9853 IPS/TN 画面与缺字预防。当用户要求开发新玩法、改关卡、改按键或排查文字变方框时使用。
---

# aicookie-develop

## 先区分任务模式

- **新建玩法**：从 `templates/starter-m1/` 复制起点，先对齐玩法标题、按键说明和 `play.meta.json` 兼容字段（默认 `board_compat: ["m1-121-ips"]`）。
- **续改已有玩法**：先完整读取目标 `.c` 与 `.test.json`，只改用户要求的部分，严禁顺手重写未提及的界面或按键布局。

## 硬件与编码硬边界

1. **禁止依赖触摸或旋钮**：仅使用 8 个玩法按键（上下左右 `GPIO6-9`、A/`F4` `GPIO5`、B/`F3` `GPIO4`、辅助 1/2 `F1`/`F2` 共用 `GPIO3 ADC1_CH2`）。
2. **禁止绑定系统键**：开关机电源键（`GPIO45`）由硬件与系统保留；侧键 1/2（`GPIO0/1`）仅管音量；`F1+F2` 同按 1.5s 触发退出回 Launcher。
3. **屏幕参数**：`320×240` 横屏、`RGB565` 大端（高字节先发）、无硬复位脚、无 MISO；区分 `jd9853-ips`（26 步）与 `jd9853-tn`（25 步），禁止混用旧 ST7789 草案引脚。
4. **字库与缺字预防**：新增或修改任何屏幕上显示的字符后，必须立即执行 `python3 tools/check_glyphs.py`；不要依赖真机不存在的字形。
5. **用词铁律**：界面、注释、文档统一称「玩法」，严禁混用废弃旧词。

## 开发后必跑验证

```bash
python3 tools/check_glyphs.py
python3 -m unittest tests/test_hello_cookie_host.py
python3 tools/check_repo.py
```

交回时按 `AGENTS.zh_CN.md` 四态格式分别报告 `Build` / `Host tests` / `Simulator / Preview` / `Device / Unverified`。
