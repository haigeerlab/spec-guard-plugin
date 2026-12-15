# 可选能力

下面两项都**默认关闭**。不启用就不会运行，也不需要装它们的依赖。它们都不改变[使用流程](workflow.md)里的主流程。
原来的协作信箱已收敛至独立插件 **agent-relay**（现一并承接本地备忘录），见[会话协作](#会话协作已移到-agent-relay)。

| 能力 | 解决什么问题 | 适合谁 | 需要什么 |
|---|---|---|---|
| [文档治理](#文档治理) | 说清楚哪些文档是项目的依据，以及每个模块对它们做了什么改动 | 文档本身也要交付、要审查的项目 | 无额外依赖 |
| [能力历史](#能力历史) | 核验旧版本归档下来的能力图和产物有没有被改动 | 从旧版 spec-guard 升级、留有归档的项目 | 无额外依赖 |

## 会话协作（已移到 agent-relay）

同一台 Mac 上 Claude Code、Codex 与 Antigravity 会话之间的协作信箱及本地备忘录（`agent-relay memo`）均已拆至独立插件
**agent-relay**：只想让会话互相通信与记录待办的项目不必再装 Spec Guard 的工作流。Spec Guard 只通过
`agent_relay_probe.py` 检测它是否可用，未安装时工作流照常运行。原先转交过去的过渡命令已于 0.54.0 移除，
请直接使用 agent-relay 的 `/agent-relay:collaboration`。安装与旧数据迁移见
[迁移说明](migrations/2026-10-07-collaboration-split.md)。

## 文档治理

**解决的问题：** 需求文档、架构文档、使用手册很容易和实现脱节。文档治理不去猜文档有没有过期，而是要求你**明确声明**：

1. **基线**（`/spec-guard:documentation-baseline`）：在 `docs/DOCUMENTATION-BASELINE.md` 里列出哪些文档是项目的依据，
   以及每份文档的状态；
2. **影响**（`/spec-guard:documentation-impact`）：每个模块的 Spec 里写一张表，说明它对每份依据文档是遵循、补全、
   修改还是不涉及；
3. **核验**（`/spec-guard:documentation-verification`）：交付前只读检查这些声明是否都已收口。Plan 写了交付表的模块，最终验收前要在同一份 Plan 里
   补一张 `Documentation outcome` 表，写明每项实际交付了什么；没有这张表，核验第一行就会点名缺表。有基线时，最终验收那一轮的
   阶段提示多一行「文档核验」，提示验收前跑核验并把结果写进验收消息。核验按基线状态区分：现状类 `update` 须自本模块 Spec
   首次提交以来确被改过；`target` 文档只列增删行数，有删除行时提醒须单独批准；外部文档标未核验（`unverified`）；git 查不了时
   为 `unknown`。

没有 `docs/DOCUMENTATION-BASELINE.md` 的项目视为未启用，不会收到任何提醒。

**不做什么：** 不扫描代码，也不推断文档内容是否过期；核验通过只说明声明已经收口，不代表文档内容正确。

**详细说明：** [基线](../plugins/spec-guard/references/documentation-baseline.md)、
[影响](../plugins/spec-guard/references/documentation-impact.md)、
[核验](../plugins/spec-guard/references/documentation-verification.md)

## 能力历史

**解决的问题：** 旧版 spec-guard 每批需求开一张新能力图，旧图归档在 `spec/history/`、`tasks/history/`，
由 `spec/CAPABILITY-HISTORY.json` 记录每个文件的 SHA-256。能力历史用来核验这些归档没有被改动。

**使用：** `/spec-guard:history-integrity`（Codex 为 `spec-guard-ops` 的 history 一节），两件事都只读：

- `verify`（默认）：核对归档文件逐字未改，并拒绝未登记的历史目录；
- `migration-preview`：旧项目导入历史前先预览可导入的证据与冲突。

verify 通过不说明账本里的字段都对；事件时间 `at` 是迁移时抄下的原值，不作为时间证据。审计与追加补正已去掉，
账本里已有的补正记录照常校验。

现在每个项目只用一张能力图，不再产生新的归档。没有 `spec/CAPABILITY-HISTORY.json` 的项目用不到这项能力。
