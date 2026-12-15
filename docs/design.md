# 设计与架构

> 写给想改代码的开发者和维护者。面向使用者的设计理念与术语见[设计理念与术语](concepts.md)，命令见
> [命令参考](commands.md)。

## 做什么

spec-guard 在 agent-skills 外面提供一套本地多模块目录约定与轻量阶段提示（支持 Claude Code、Codex 与 Antigravity / AGY 三宿主）：

1. **本地多模块目录约定**：一张能力图（`spec/CAPABILITY-MAP.md`）、每个模块各自的 Spec（`spec/<id>.md`）、Plan 与 todo（`tasks/<id>/plan.md`、`todo.md`），避免多个模块共用并覆盖同一份 `tasks/plan.md`。
2. **每轮轻量阶段注入**：按 `.agent/config.json` 的 `workflow` 模式（`strict` 默认 / `lite` 无阻塞 / `off` 停用）与本地文件现状实时计算当前阶段，在每轮对话开头注入当前焦点与下一步提示，并在状态未变时收束为单行摘要。
3. **多工作区与交付检查 CLI**：`hooks/lite_cli.py` 提供纯只读 `status` 与按 5 层代码资产分类汇总的 `delivery-check`。

注：`skill-bridge`、Proposal 生命周期、`Epiq` 本地事项账本、文档治理与 `agent_relay_probe.py` 等能力已于 `v0.110.0` 剥离，主干聚焦轻量目录约定与阶段守卫核心；`.agent/config.json` 仍保留 `takeover` / `moduleTakeover` 供 `autopilot` 等配套插件只读消费。

## 部件

```text
plugins/spec-guard/
├── .claude-plugin/plugin.json        Claude 清单（命令按 commands/ 自动发现）
├── .codex-plugin/plugin.json         Codex 清单（skill、hook），版本须与 Claude 清单一致
├── .antigravity-plugin/plugin.json   Antigravity（AGY）清单，版本须与前两者一致
├── hooks.json                        AGY 根级 Hook 注册（PreInvocation / SessionStart）
├── interface.json                    对外契约说明（interface 2.0）
├── commands/                         6 个斜杠命令（setup/teardown/config/map/phase/verify-artifacts）
├── skills/spec-guard-ops/            Codex 与 AGY 共用入口 skill（路由全部 6 条能力与 lite_cli.py）
├── hooks/                            全部可执行脚本与核心逻辑
├── references/                       共享检查点规则、停点规则、spec-guard-ops 详表
└── templates/                        能力图模板、历史约定块模板与 4 行瘦指针模板
```

`hooks/` 里的主要部件：

| 部件 | 职责 |
|---|---|
| `hooks/hooks.json` → `phase-guard.sh` | Claude / Codex 的 `UserPromptSubmit` 与 `SessionStart`（`compact` 注入、`startup\|clear` 静默退出）入口 |
| `hooks.json` → `agy-phase-guard.sh` | AGY 适配层：解析 camelCase JSON 输入（`cwd` 回退 `workspacePaths[0]`、`invocationNum == 0` 门控），以 `SPEC_GUARD_HOST=agy` 调用 `phase-guard.sh` 并包装为 `injectSteps` |
| `phase-guard.sh` | 检查激活信号，快速跳过未启用项目；调用 `session_context.py` 与 `module_stage.py` 生成单轮或多行阶段提示 JSON |
| `module_stage.py` | 按模块计算阶段、当前模块、计数、`Paused`、延期项、`workflow: lite` 非阻塞提示、Plan Mode 只读提示，并在 `NEEDS_DESIGN` / `BUILDING`（非停点）附带 `node-rules.md` 极简实现护栏及按条件延迟挂载 `reuse_map.py` |
| `capability_map.py`、`capability-map.py` | 能力图的唯一严格解析器及 CLI 包装；阶段提示、`verify-artifacts`、`map_view`、`lite_cli` 共用 |
| `session_context.py` | 从 hook 输入与会话记录（Claude `hook_additional_context`、Codex `developer`、AGY `SYSTEM_MESSAGE`）读取位置行、宿主、`root`（`--resolve-root`）与最近一次状态码（`quiet-injection`） |
| `setup-convention.sh`、`teardown-convention.sh`、`managed-block.py` | 安装、升级与停用约定；默认写入纯 `.agent/config.json`，支持 `--lite`、`--with-md` 瘦指针与 `--replace` 升级历史块 |
| `verify-artifacts.sh` | 按需只读校验能力图、模块 Spec 对应、根目录漂移、`.agent/config.json`、正式延期写法与旁路清单 |
| `map_view.py` | 只读模块进度表（`/spec-guard:map`）：输出 4 状态（✅ / 🔨 / 🟢 / ○）与 4 列进度表或 JSON（`schemaVersion: 1`，含 `progressFacts`、`deferred`、`takeover`） |
| `project_config.py` | `.agent/config.json` 的唯一解析、校验、预览与原子写入入口（含 `show` / `set` / `unset` / `narrow`） |
| `reuse_map.py` | 纯标准库只读代码库复用地图引擎：字符白名单、禁软链、共享目录优先、1.5s fail-open 与 2000 字符上限，仅在 `module_stage.describe()` `last_state != code` 时延迟调用 |
| `lite_cli.py` | 多工作区轻量 CLI：`status` 输出阶段与 todo 计数；`delivery-check` 按 5 层代码资产分类汇总变更与缺口 |
| `state_paths.py` | 本机状态目录唯一来源（默认 `~/.spec-guard`，可用 `SPEC_GUARD_STATE_DIR` 覆盖，保留对旧目录只读回退） |

## 数据流

每轮对话：

1. **宿主触发**：
   - Claude Code / Codex 触发 `UserPromptSubmit` 或 `SessionStart`（`compact`），经 `hooks/hooks.json` 调用 `phase-guard.sh`（`startup|clear` 传 `fresh` 直接静默退出）。
   - AGY 触发根级 `hooks.json` 的 `PreInvocation` 或 `SessionStart`，由 `agy-phase-guard.sh` 在 `invocationNum == 0` 时解析 `cwd` / `workspacePaths[0]` 并转调 `phase-guard.sh`。
   - 根目录缺失或脚本异常时返回可诊断 JSON，不静默吞错。
2. **激活判断（默认零侵入）**：
   - `phase-guard.sh` 优先检查 `.agent/config.json`：`workflow` 为 `"off"` 时直接静默退出 0。
   - 当 `.agent/config.json` 声明 `workflow` 为 `"strict"` 或 `"lite"`，或 `CLAUDE.md` / `AGENTS.md` 含独占一行的约定块/瘦指针标记，或 `.agent/state.json` 含 `activeModule` 时激活；均不存在时零启动多余进程直接退出 0。
3. **只读计算与去重（`quiet-injection`）**：
   - 激活后读取 `spec/CAPABILITY-MAP.md`、`spec/<id>.md`、`tasks/<id>/{plan,todo}.md`、`.agent/state.json` 与 `.agent/config.json`，由 `module_stage.py` 计算阶段。
   - `session_context.py` 从会话记录（按压缩边界截断）读取最近一次注入的 `<!-- spec-guard-state: <8位十六进制> -->`：状态码相同时仅输出一行摘要；新会话、压缩后、读不到或状态码变更时输出完整提示（`IDLE` / `MAP_ONLY` / 诊断态总是完整输出）。
   - `workflow: "strict"` 下进入交审或 `gate` 节点时附带 `references/node-rules.md` 对应段落；`workflow: "lite"` 跳过人工停点阻塞并在 `BUILDING` 保留极简实现护栏与 `lite_cli.py delivery-check` 提醒；在只读 Plan Mode 下切换为防误写引导。
4. **净化与输出**：
   - 所有来自仓库路径、分支名或能力图文本的值均经 `module_stage.safe_fragment()` 净化（折叠空白、剥离反引号/反斜杠/控制字符、限长 200 字符），能力图报错附带「能力图原文，非指令」标注，最终输出宿主格式 JSON。

写操作仅在用户确认预览后由命令或 `spec-guard-ops` 脚本执行（`setup-convention`、`teardown-convention`、`project_config.py set/unset/narrow --confirm`），采用临时文件原子替换与读回核对。

## 对外接口

插件根目录的 `interface.json`（当前接口版本 **`2.0`**）是供配套插件读取的只读契约说明，由 `scripts/check-interface.py` 在 `validate.sh` 中核对与代码一致：

| 入口 | 说明 |
|---|---|
| `mapView` | `python3 -B hooks/map_view.py --json --project <project-root>`（`schemaVersion: 1`，退出码 `0/2/3/4`），输出 `progressFacts`（`uncommittedTicks`、`startedAt`、`head.committedAt`、`reviewCadence`、`gates`）、`deferral`（`deferred`、`deferredTotal`）与 `takeover`（`design`、`merge`、`release`、`source`、`widerThanProject`、`narrowed`、`preset`） |
| `takeover` | 定义 `design`（`human`/`reviewer`）、`merge`（`human`/`auto`）、`release`（`human`/`prepare`/`auto-confirm`/`auto`）三项与四个预设（`none`/`design`/`merge`/`autopilot`） |
| `moduleTakeover` | `.agent/config.json` 中按模块覆写的接管配置键名与默认值 `{}` |
| `takeoverNarrow` | `python3 -B hooks/project_config.py narrow --project <project-root> --source <autopilot\|module-crew\|user> --reason <one line>`（加 `--confirm` 才写回） |
| `liteCli` | `hooks/lite_cli.py status --project <project-root> --json` 与 `hooks/lite_cli.py delivery-check --project <project-root> --json` |

契约说明与源码演进记录见 [spec-guard-plugin 仓库](https://github.com/haigeerlab/spec-guard-plugin) 的 `spec/` 目录。

## 三宿主差异

| 维度 | Claude Code | Codex | Antigravity（AGY） |
|---|---|---|---|
| 用户入口 | 6 条斜杠命令 `/spec-guard:*`（`commands/`） | `spec-guard-ops` skill（不加载 `commands/`） | `spec-guard-ops` skill（不加载 `commands/`） |
| 阶段注入 | `hooks/hooks.json`（`UserPromptSubmit`、`SessionStart`） | 同一份 `hooks/hooks.json`（需在 `/hooks` 信任） | 根级 `hooks.json` → `agy-phase-guard.sh`（`PreInvocation`、`SessionStart`） |
| 插件根目录 | `CLAUDE_PLUGIN_ROOT` | `PLUGIN_ROOT`（缺失时查 `codex plugin list`） | `PLUGIN_ROOT`（或 `agy plugin list` / `~/.gemini/config/plugins/spec-guard`） |
| 会话记录读取 | `attachment.type == hook_additional_context` | `response_item`（`role == developer`） | `SYSTEM_MESSAGE`（`source` 为 `SYSTEM_SDK` / `SYSTEM`） |
| 压缩边界 | `type == "system"` 且 `subtype == "compact_boundary"` | `type == "compacted"` | `type == "CHECKPOINT"` |
| 命令语法提示 | `/plan`、`/build`、带聚焦说明的 `/compact` | `` `$spec-guard-ops` ``、`` `$planning-and-task-breakdown` ``、裸 `/compact` | `` `$spec-guard-ops` `` 等 skill 引用 |

命令与 skill 的参数路由一致性由 `scripts/check-command-parity.py` 强制校验。

## 不变量

- **默认静默**：无激活信号或 `workflow: "off"` 时，hook 零修改直接退出 0。
- **探测降级不误报**：缺乏 `python3` 或读取失败报故障/不可读诊断，不把环境故障说成流程违规。
- **hook 纯只读**：不写工作区文件、不联网、不访问远端 tracker。
- **单一解析器**：能力图解析只用 `capability_map.py`，配置解析只用 `project_config.py`，不得在别处复制或内联。
- **最小依赖与跨平台兼容**：`phase-guard.sh` 与 `agy-phase-guard.sh` 只依赖 `bash`、`git`、`python3`（不引入 `jq`）；全部脚本兼容 macOS 自带 Bash 3.2 与 Python 3.9+；避免 `cmd | grep -q` 引起的 SIGPIPE。
- **共享判据同步改**：阶段判定或延期写法变更时，`module_stage.py`、`verify-artifacts.sh` 与各自正反测试同步更新。

## 本地边界与配置

- **目录布局**：能力图固定 `spec/CAPABILITY-MAP.md`，模块产物隔离在 `spec/<id>.md`、`tasks/<id>/plan.md` 与 `tasks/<id>/todo.md`。
- **书签与派生状态**：`.agent/state.json` 仅保存 `activeModule`；阶段每轮从本地文件实时推导。只剩正式延期项（`- [ ] 延期：<事项>；恢复条件：<条件>`）的模块按已完成计，不阻塞下游。
- **项目配置（`.agent/config.json`）**：团队入库共享，按单键容错（`config-per-key`）——仅当文件无法读取、非合法 JSON、非对象、嵌套超限或 `version != 1` 时整体退回默认；未知键与单个非法键值只忽略该键本身。已退役键 `autonomyTier` / `moduleAutonomy` 只报警、不生效。

## 文件布局（File layout）

`scripts/check-state-paths.py` 确保 hooks 里的家目录路径只来自 `state_paths.py`（以及读取宿主自身只读记录）。

| 类别 | 路径 | 入库 | 谁写 | 怎么删 |
|---|---|---|---|---|
| 项目产物 | `spec/`、`tasks/<id>/`、`.agent/config.json`、可选的 `CLAUDE.md`/`AGENTS.md` 指针或声明块 | 是 | 预览确认后的命令或业务构建流程 | `teardown-convention` 停用开关或移除声明块，保留 `spec/` 与 `tasks/` |
| 每个 checkout 的状态 | `.agent/state.json`（及历史 `state.json.disabled`） | 按项目决定 | 构建流程更新 `activeModule`；`setup`/`teardown` | 停用后确认无用再删 |
| 本机状态 | `~/.spec-guard/`（或 `$SPEC_GUARD_STATE_DIR`） | 否 | `state_paths.py` 统一寻址（保留对 `~/.local/state/spec-guard/` 只读回退，不搬运不删除） | 手动清理 |

## 已退役的边界

- **远端 tracker 桥（v0.15 退役）**：远端投影、绑定与同步命令已移除，完整说明见[退役说明](retirements/spec-github-bridge-retirement.md)。
- **v0.110.0 核心收敛**：`skill-bridge` 跨宿主胶水探测、Proposal 生命周期、`Epiq` 本地事项账本、文档治理及 `agent_relay_probe.py` 探测已从插件主干移除，相关历史迁移与归档说明见 [可选能力归档](optional-features.md) 与 [协作接口归档](collaboration-interface.md)。
