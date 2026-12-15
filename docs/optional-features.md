# 可选能力（已退役归档说明）

> **归档提示**：本页原本介绍的「文档治理」「能力历史」以及通过 `agent_relay_probe.py` 探测 `agent-relay` 的桥接逻辑，已于 **`v0.110.0`** 随架构收敛从 `spec-guard` 主干移除。当前插件仅保留本地多模块约定、轻量阶段注入与 `lite_cli.py` 核心能力（见[设计与架构](design.md)与[命令参考](commands.md)）。

## 已剥离项摘要

| 原能力 | 原先作用 | `v0.110.0` 现状 |
|---|---|---|
| 会话协作探测 | 曾通过 `agent_relay_probe.py` 只读检测独立插件 **agent-relay** | 已移除探测脚本与跨插件运行时探测；会话协作与本地备忘录请直接使用 `agent-relay` 插件（迁移历史见[协作拆分迁移说明](migrations/2026-10-07-collaboration-split.md)） |
| 文档治理 | 曾通过 `/spec-guard:documentation-baseline`、`/spec-guard:documentation-impact`、`/spec-guard:documentation-verification` 校验 `docs/DOCUMENTATION-BASELINE.md` 与交付表 | 已整体移除（相关命令与 `references/documentation-*.md` 均已退役），项目文档请按常规审查与提交约定维护 |
| 能力历史 | 曾通过 `/spec-guard:history-integrity` 校验 `spec/history/` 与 `spec/CAPABILITY-HISTORY.json` | 已从插件命令集移除；项目统一使用唯一一张 `spec/CAPABILITY-MAP.md` |
