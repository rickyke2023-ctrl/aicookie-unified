# AICookie 跨 AI 框标准技能库

本目录是 AICookie 技能的**唯一权威源**。运行 `python3 tools/install_skills.py` 可幂等生成 `.agents/skills/<name> -> ../../skills/<name>` 相对软链，供 Codex / Claude Code / Cursor / WorkBuddy / Antigravity 统一发现。

| 技能 | 职责 | 关键门禁 / 产出 |
| --- | --- | --- |
| [`aicookie-setup`](aicookie-setup/SKILL.md) | 首次环境准备、离线包校验与技能软链检查 | `install_skills.py --check`、`fast-build.sh --check-only` |
| [`aicookie-develop`](aicookie-develop/SKILL.md) | 新建或续改玩法源码、11 键映射、显示与字库安全 | `check_glyphs.py`、Host C11 编译与回放 |
| [`aicookie-build`](aicookie-build/SKILL.md) | 本地增量编译与 `0xE9` / `0x0009` / `≤2.50 MB` 镜像强校验 | `fast-build.sh`、`verify_firmware.py` |
| [`aicookie-preview`](aicookie-preview/SKILL.md) | 本地浏览器预览器启动、双开防冲突、超时保护与交互截图 | `simulator/serve.py`、`templates/starter-m1/host_runner.py` |
| [`aicookie-publish`](aicookie-publish/SKILL.md) | 生成并校验标准发布包 `manifest.json`、3:4 封面与玩家向文案 | `publisher/build_package.py` |
| [`plays-archive`](plays-archive/SKILL.md) | 发布后沉淀纯文本玩法档案至 `docs/reference/`（不含 `.bin` 与封面） | `check_repo.py` |
