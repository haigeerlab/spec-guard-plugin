# spec-guard 产品需求文档（PRD）

> **文档状态**：现行真源（对应 `spec-guard` `v0.111.0`，对外接口 `interface.json` `2.0`）
> **最后核对**：2026-12-22（基线提交 `4fc300c8`）

---

## 1. 产品定位与愿景

`spec-guard` 是面向 [agent-skills](https://github.com/addyosmani/agent-skills) 的**轻量多模块本地目录约定与阶段提示插件**，支持 Claude Code、Codex 与 Antigravity（AGY）。

当大需求被拆成能力图与多个模块时，原生单 Spec 流程会反复覆盖同一份 `tasks/plan.md` 与 `todo.md`。`spec-guard` 通过 `spec/CAPABILITY-MAP.md` 与按模块隔离的 `spec/<id>.md`、`tasks/<id>/plan.md`、`tasks/<id>/todo.md`，结合纯本地只读阶段注入，让跨周多模块工程在上下文压缩或新开会话后仍可精确接续。

---

## 2. 目标与边界

### 2.1 做什么

- **多模块目录隔离约定**：围绕 5 列/标准能力图 `spec/CAPABILITY-MAP.md` 与模块隔离目录组织规格、计划与任务清单，支持正式延期标记（`- [ ] 延期：<项>；恢复条件：<条件>`）。
- **三宿主轻量阶段注入**：通过 Hook 推断 7 种阶段（`IDLE`、`MAP_ONLY`、`NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING`、`MODULE_DONE`、`DONE`），在状态变化或压缩后注入完整引导，其余轮次仅输出单行摘要。
- **双工作流模式**：支持 `"workflow": "strict"`（默认，保留阶段停点）、`"lite"`（无阻塞轻量推进，保留断点续跑资产与 `lite_cli.py` 5 层交付资产检查）及 `"off"`（停用注入）。
- **6 条核心命令与只读能力视图**：提供 `setup-convention`、`teardown-convention`、`phase`、`verify-artifacts`、`config`、`map`，并通过 `interface.json`（`2.0`）对外暴露 `mapView`、`takeover`、`moduleTakeover`、`takeoverNarrow` 与 `liteCli`。
- **里程碑与 `MS-Final` 收口提醒**：结合 `milestone_hints.py` 在模块完成或全部完成时输出收口提示。

### 2.2 绝不做什么

- **绝不静默激活**：未运行过 `setup-convention` 的仓库完全静默退出，零额外提示注入。
- **纯本地、纯离线**：所有 Hook 与核心命令只读当前仓库本地文件与 git 状态，不联网、不读取对话正文、无遥测上报。
- **不维护外部托管事项系统或跨宿主胶水探测**：v0.110.0 起已收敛移除外部桥接、Proposal 生命周期与 `agent_relay_probe.py` 等重型外围模块。
- **不取代 `autopilot-hub` 的治理与 PR 门禁**：小需求或单模块仓库只需单装 `autopilot-hub`；同时接入时按 `strict-min` 协同，且不在同一流程槽位重复推送。
- **不删除用户的 `spec/` 与 `tasks/`**：执行 `teardown-convention` 时始终保留用户规格与任务资产。
- **不替代人工拍板**：安装、拆除约定与写配置均先预览，经用户明确批准后执行。

---

## 3. 目标用户与生态定位

- **适用**：已经使用 `agent-skills`、需要把跨周大需求拆解为多个独立模块或希望启用 `workflow: "lite"` 保留断点续跑资产的仓库。
- **不适用**：单文件脚本、一次性小补丁或普通单模块业务仓（直接用 `autopilot-hub` 即可）。
- **AI Engineering Harness 定位**：槽位 1 的多模块扩展插件（可完全独立安装使用）。

---

## 4. 核心用户旅程

1. **启用约定**：运行 `/spec-guard:setup-convention`（或 `--lite`，Codex/AGY 通过 `spec-guard-ops`）预览并确认写入 `.agent/config.json`（默认不改写 `CLAUDE.md` / `AGENTS.md`，传 `--with-md` 才追加指针块）。
2. **编写能力图与推进模块**：按 Build order 逐模块创建 `spec/<id>.md`、`tasks/<id>/plan.md` 与 `todo.md`，阶段提示自动指引下一步。
3. **日常核验与进度总览**：随时运行 `/spec-guard:phase`、`/spec-guard:map --json` 或 `/spec-guard:verify-artifacts` 检查一致性；`lite` 模式可运行 `lite_cli.py status|delivery-check --json`。
4. **安全停用**：运行 `/spec-guard:teardown-convention` 移除约定配置并完整保留 `spec/` 与 `tasks/`。

---

## 5. 文档导航

- 架构与模块分层：[ARCHITECTURE.md](ARCHITECTURE.md)（历史设计详参 [design.md](design.md)）
- 术语、阶段、配置键与退出码字典：[GLOSSARY.md](GLOSSARY.md)
- 状态机与业务流转：[FLOWS-AND-STATES.md](FLOWS-AND-STATES.md)
- 架构决策记录（ADR）：[decisions/README.md](decisions/README.md)
- 上手、工作流、命令参考与排障：[getting-started.md](getting-started.md) · [workflow.md](workflow.md) · [commands.md](commands.md) · [troubleshooting.md](troubleshooting.md) · [convention-block.md](convention-block.md)
