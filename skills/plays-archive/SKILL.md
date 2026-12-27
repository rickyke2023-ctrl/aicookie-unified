---
name: plays-archive
description: 在玩法发布或活动复盘后，将可复用的纯文本玩法档案与避坑经验归档到 docs/reference/<slug>/（严禁提交 .bin、封面图或私人凭据）。当用户要求总结玩法经验、沉淀避坑条目或提交参考档案时使用。
---

# plays-archive

## 归档铁律（对标 AI Passport `docs/reference/` 飞轮）

1. **只收纯文本经验**：每条档案放 `docs/reference/<play-slug>/README.zh_CN.md`，仅记录文字与轻量 Mermaid/ASCII 图。
2. **严禁入库内容**：禁止提交 `.bin` / `.elf` 编译产物、封面大图、设备序列号、私钥、手机号或未脱敏群聊记录。
3. **统一术语**：全文使用「玩法」，禁用废弃旧词。

## 推荐档案模板

- 玩法名、归档日期、适用 Hardware ID（如 `m1-121-ips`）与 Launcher 版本
- 按键分配（含 `F1+F2` 1.5s 退出验证状态）
- 画面与性能实测（帧率、应用段字节数、IPS/TN 色差观察）
- 踩坑与修法（例如：缺字、死循环超时、按键消抖、音频静音）
- 已验证 vs `Unverified` 边界

## 提交前门禁

```bash
python3 tools/check_repo.py
```
