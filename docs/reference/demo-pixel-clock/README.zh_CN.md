# 玩法档案：像素时钟（`demo-pixel-clock`）

- **归档日期**：2026-12-28
- **源码位置**：`examples/hello-cookie/hello_cookie.c`
- **适用 Hardware ID**：`m1-121-ips`（默认）、`m1-120-tn`
- **最低 Launcher 版本**：`1.2.0`
- **当前验证状态**：`Host C11 + 回放单测 PASS`；`ESP-IDF 6.0.1 真机构建与实屏/音频/退出 Unverified`

## 按键与交互分配

| 按键 | 功能 |
| --- | --- |
| `A`（F4 / GPIO5） | 开始 / 暂停计时 |
| `B`（F3 / GPIO4） | 清零并回到暂停态 |
| `UP / DOWN`（GPIO6 / 7） | 倍速调节（1x / 2x / 4x） |
| `LEFT / RIGHT`（GPIO8 / 9） | 配色切换（绿底液晶 / 深空灰 / 琥珀色） |
| `F1 + F2`（GPIO3 分压） | 系统保留，同按 1.5s 返回 Launcher |

## 关键避坑记录

1. **缺字预防**：界面文案包含中文（「像素时钟」「运行中」「已暂停」「倍速」「主题」「绿底液晶」「深空灰」「琥珀色」「开始」「暂停」「重置」），必须先登记至 `firmware/bsp/aicookie_font_ascii.h`，每次改字后跑 `python3 tools/check_glyphs.py`。
2. **回放断言时机**：`hello_cookie.test.json` 按「当前帧输出」校验；若在真实固件中采用局部脏矩形刷新，应确保静止帧不重复要求未重绘的文本命令。
3. **IPS vs TN 配色对比**：绿底液晶主题（`0xB6A6` 底 / `0x11C2` 字）在 TN 侧视下对比度可能偏弱，真机首测时须同时在 `m1-121-ips` 与 `m1-120-tn` 核对可视角度。
4. **单包体积预算**：示例逻辑本身极小，待有 ESP-IDF 工具链后补充实测 `.bin` 字节数与帧率。
