# spec-guard

简体中文 | [English](README.en.md)

spec-guard 是 [agent-skills](https://github.com/addyosmani/agent-skills) 的轻量多模块配套插件，支持 Claude Code、Codex 与 Antigravity（AGY）。
当需求拆成能力图和多个模块时，agent-skills 的 `/plan` 会共用同一份 `tasks/plan.md`／`todo.md`，模块之间互相覆盖；spec-guard 让每个模块拥有各自隔离的 `spec/<id>.md`、`tasks/<id>/plan.md` 与 `todo.md`，并在对话开头注入当前所处阶段。

## 使用场景与边界

**适合**：已经在用 agent-skills，需要把大需求拆成多个独立模块，或者需要通过 `workflow: "lite"` 无阻塞推进同时保留断点续跑资产。

**不太需要**：单文件脚本或一次性小改动，agent-skills 自带的单 Spec 流程就够了。

| 问题 | spec-guard 的做法 |
|---|---|
| 多个模块共用一份 `tasks/plan.md`，第二个模块起互相覆盖 | 多模块目录约定：一张能力图，每个模块各自的 Spec、Plan、todo |
| agent 不知道现在该做哪个模块、做到哪一步 | 自动注入当前阶段，例如「`NEEDS_PLAN`：去给 `billing` 写 plan」 |
| 压缩或换会话后丢失推进位置 | 状态与进度落在 `spec/`、`tasks/`、`.agent/` 本地文件，重开即接上 |

边界：

- 安装后**不会自动生效**，只在运行过 `setup-convention` 的项目里工作；其他项目完全静默。
- 阶段提示与 `map`、`phase`、`verify-artifacts`、`lite_cli.py` 均为纯本地只读，不联网、不访问远端 tracker。
- 写配置或安装/拆除约定均先预览，经你明确确认后执行。

## 核心概念

- **能力图** `spec/CAPABILITY-MAP.md`：一张表列出全部模块、职责与依赖，外加一行 Build order（构建顺序）。
- **模块**：能力图里的一行。每个模块有 `spec/<模块>.md`（Spec）和 `tasks/<模块>/plan.md`、`todo.md`。
- **阶段**：spec-guard 根据这些文件推断当前进度（`IDLE`、`MAP_ONLY`、`NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING`、`MODULE_DONE`、`DONE`），状态变更或压缩后注入完整说明，其余轮次只给一行摘要。
- **工作流模式**：`.agent/config.json` 支持 `"workflow": "strict"`（默认，保留阶段停点）、`"lite"`（无阻塞轻量模式，仅保留资产断点续跑与交付对照）和 `"off"`（停用注入）。

术语与架构见[设计理念与术语](docs/concepts.md)和[设计与架构](docs/design.md)。

## 前置条件

- 已安装 [agent-skills](https://github.com/addyosmani/agent-skills) 插件（提供 `/spec`、`/plan`、`/build` 与对应 skill）；
- `bash`、`git`、`python3`（3.9 及以上，macOS 自带的即可）；
- 宿主：Claude Code、Codex（CLI 或桌面 App）或 Antigravity（AGY）。

## 快速开始

**1. 安装插件**

| Claude Code | Codex | Antigravity（AGY） |
|---|---|---|
| `/plugin marketplace add haigeerlab/spec-guard-plugin` | `codex plugin marketplace add haigeerlab/spec-guard-plugin --ref v0.111.2` | `agy plugin install <本地克隆>/plugins/spec-guard`（或将 `plugins/spec-guard` 链接／复制到 `~/.gemini/config/plugins/spec-guard`） |
| `/plugin install spec-guard@spec-guard-marketplace` | `codex plugin add spec-guard@spec-guard-marketplace` | 原生加载 `plugins/spec-guard/.antigravity-plugin/plugin.json`、`skills/` 与根级 `hooks.json` |
| 开新会话，在 `/hooks` 里查看并信任 spec-guard 的 `UserPromptSubmit` 与两项 `SessionStart` hook | Codex 0.164 起：在命令行版 `codex` 的 `/hooks` 里批准 spec-guard 的 3 个 hook，再开新会话 | 开新会话即可；`PreInvocation` 与 `SessionStart` 经 `./hooks/agy-phase-guard.sh` 自动注入阶段提示 |

Codex 的 `--ref` 填[最新发布版](https://github.com/haigeerlab/spec-guard-plugin/releases)的版本号。

**2. 在项目里启用**

| Claude Code | Codex | Antigravity（AGY） |
|---|---|---|
| 运行 `/spec-guard:setup-convention`（或加 `--lite`），看预览，确认后写入 | 对 agent 说“用 spec-guard-ops 在这个项目里安装约定”，看预览，确认后写入 | 对 agent 说“用 spec-guard-ops 在这个项目里安装约定”，看预览，确认后写入（`--host=agy --lite`） |

默认写入纯 `.agent/config.json`（不改写 `CLAUDE.md` / `AGENTS.md`）；需要显式入口指针时可传 `--with-md`（详见[约定块](docs/convention-block.md)）。

**3. 开始一个多模块项目**

用 agent-skills 的 `/spec` 写能力图，然后逐个模块写 Spec、用 `/plan` 生成计划、用 `/build` 实现。每一步该做什么，阶段提示会告诉 agent。

## 核心命令一览（6 条）

| 命令（Claude Code） | 作用 |
|---|---|
| `/spec-guard:setup-convention` | 在项目里安装本地多模块约定（支持 `--lite`、`--with-md`、`--replace`、`--dry-run`） |
| `/spec-guard:teardown-convention` | 停用或移除约定，保留你的 `spec/` 和 `tasks/` |
| `/spec-guard:phase` | 查看当前阶段、当前模块与建议的下一步 |
| `/spec-guard:verify-artifacts` | 校验能力图、模块 Spec、配置、延期写法与旁路清单 |
| `/spec-guard:config` | 查看或设置项目配置（`workflow`、`artifactLanguage`、`reviewCadence`、`takeover`、`reuseMap` 等） |
| `/spec-guard:map` | 只读模块进度表（支持 `--all`、`--json`，含进度事实、延期项与 `takeover`） |

Codex 与 AGY 通过 `spec-guard-ops` skill 调用同一组脚本，并附带 `hooks/lite_cli.py`（`status` / `delivery-check`）用于多工作区状态与 5 层交付资产检查。完整参数见[命令参考](docs/commands.md)。

## 运行效果与自检

启用后，发一句话给 agent，它会在上下文里看到类似这样的阶段提示：

```text
## spec-guard local workflow

Current stage: **NEEDS_PLAN**

- Capability map: present
- Current module: `billing` (next in Build order)
- Modules 3 · Specs 2 · Plans 1 · In progress 0 · Done 1

Suggested next step: create `tasks/billing/plan.md` and `tasks/billing/todo.md` (for example with `/plan`).
```

自检：

- 运行 `/spec-guard:phase`，能看到同样的阶段信息；
- 运行 `/spec-guard:verify-artifacts`，结果应为通过；
- 在没运行过 setup 的项目里，hook 静默退出且不会在日常对话中注入额外提示。

## 更新与卸载

- **更新**：Claude Code 执行 `claude plugin marketplace update spec-guard-marketplace` 后更新插件并重开会话；Codex 更新 `ref` 后执行 `codex plugin marketplace upgrade` 并在 `/hooks` 重新批准 3 个 hook；AGY 重新运行 `agy plugin install` 并开新会话。
- **卸载**：先在项目里运行 `/spec-guard:teardown-convention`（保留 `spec/` 与 `tasks/`），再从宿主卸载插件。

## 数据与隐私

- **只读与离线**：Hook 与全部 6 条命令仅读取当前项目的 `spec/`、`tasks/`、`.agent/` 与本地 git 状态，不联网、不读取对话正文、无遥测上报。
- **对外接口**：`plugins/spec-guard/interface.json`（v2.0）仅保留 `mapView`、`takeover`、`moduleTakeover`、`takeoverNarrow` 与 `liteCli` 契约，供 `autopilot` 等配套插件读取。

## 在 haigeerlab AI Harness 中的联动

spec-guard **可独立安装使用**，没有强绑定其他仓库；在完整的 haigeerlab AI Engineering Harness 生态中，它负责**槽位 1 的多模块架构与断点续跑扩展**：

- **与 `agent-skills`、`autopilot` 的边界**：小需求或普通单模块业务仓只需单装 [autopilot-hub](https://github.com/haigeerlab/autopilot-hub)（自带 4 步前置门禁、二连败熔断与 `t4-guard`），无需引入多模块目录；当项目演进为跨周多模块工程时，再叠加 `spec-guard` 提供能力图与 `spec/<id>.md` / `tasks/<id>/` 隔离。同仓同时接入 `autopilot` 时按 `strict-min` 协同，且**不与 `autopilot` 在同一流程槽位重复推送**。
- **生态仓库一览**：
  - **[autopilot-hub](https://github.com/haigeerlab/autopilot-hub)**（中枢治理）：统一规则注入、设计门禁、Diff 去油、PR 闭环与远端 `t4-guard`。
  - **[spec-guard-plugin](https://github.com/haigeerlab/spec-guard-plugin)**（本仓 · 槽位 1 扩展）：面向多模块大项目的能力图、`spec/<id>.md` / `tasks/<id>/` 隔离与 `workflow: "lite"` 交付检查。
  - **[kb-plugin](https://github.com/haigeerlab/kb-plugin)**（槽位 0 / 4）：本机个人经验知识库（`/kb:ask`、`/kb:save`、`/kb:compile`、`/kb:lint`）。
  - **[delegate-plugin](https://github.com/haigeerlab/delegate-plugin)**（槽位 3）：跨后端只读审查（Codex / Claude Code / AGY）与明确授权的通用委托执行。
  - **[agent-relay](https://github.com/haigeerlab/agent-relay)**（可选独立侧翼 · 稳定维护）：同一台 Mac 上跨宿主会话信箱与 `agent-relay memo` 本地备忘录。
- **历史归档仓**（不再接入新需求）：[module-crew](https://github.com/haigeerlab/module-crew)（已冻结归档）与 `session-protocol`（本地纯消息契约归档）。

## 文档导航

- **核心真源（L1）**：[产品需求文档（PRD）](docs/PRD.md) · [架构说明](docs/ARCHITECTURE.md) · [术语与字典](docs/GLOSSARY.md) · [状态机与流转](docs/FLOWS-AND-STATES.md) · [架构决策记录（ADR）](docs/decisions/README.md)
- [上手：走完第一个模块](docs/getting-started.md) · [使用流程](docs/workflow.md) · [命令参考](docs/commands.md)
- [约定块](docs/convention-block.md) · [故障排查](docs/troubleshooting.md) · [设计与架构](docs/design.md)
- [贡献指南](CONTRIBUTING.md) · [安全策略](SECURITY.md) · [更新日志](CHANGELOG.md)

> **使用者导航提示**：使用者只需看本页与 `docs/`；仓内 `spec/` 保留本仓研发模块合同，历史一次性流水与已完结 `tasks/` 已清理（留存于 Git）。

## 许可

[MIT](LICENSE)
