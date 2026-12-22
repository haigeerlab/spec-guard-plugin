# spec-guard 架构说明（ARCHITECTURE）

> **设计原则**：`Python >= 3.9` 纯标准库 + `Bash 3.2` 兼容，零第三方运行时依赖，纯本地只读离线。
> **最后核对**：2026-12-22（基线提交 `4fc300c8`）

---

## 1. 目录拓扑与分层

```text
.claude-plugin/marketplace.json        marketplace 清单
plugins/spec-guard/
  .claude-plugin/plugin.json           Claude Code 清单 (0.111.0)
  .codex-plugin/plugin.json            Codex 清单
  .antigravity-plugin/plugin.json      AGY 原生清单
  hooks.json                           AGY 根级 Hook 配置
  interface.json                       对外接口声明 (2.0)
  commands/                            6 条 Claude Code 命令入口
  skills/                              spec-guard-ops (Codex / AGY 入口)
  templates/                           消费者仓库模板与约定块源文件
  references/                          节点规则与按需参考文档 (node-rules.md 等)
  hooks/                               核心判定与 Hook 脚本 (Bash + Python)
scripts/                               仓库静态门禁与验证器 (validate.sh, check-*.py)
tests/                                 回归测试套件 (test-phase-guard.sh 等)
evals/                                 元数据、打包与宿主 smoke 自检
```

### 1.1 `plugins/spec-guard/hooks/` 核心模块职责

| 模块 | 职责 |
|---|---|
| `phase-guard.sh` / `agy-phase-guard.sh` | Hook 入口壳；`has_workflow` 探测 `.agent/config.json`（兼容 `CLAUDE.md`/`AGENTS.md` 声明块与 `.agent/state.json` `activeModule`），按宿主格式输出阶段提示 JSON |
| `capability_map.py` | 解析并校验 `spec/CAPABILITY-MAP.md`（模块表、依赖无环、Build order） |
| `module_stage.py` | 只读推断 `NEEDS_SPEC`..`DONE`（及错误态 `MAP_INVALID`/`UNKNOWN`）、正式延期（`DEFERRED_TAIL`）、检查点（`gate`/`report`）与未勾项统计 |
| `milestone_hints.py` | 生成模块完成与整体完成的里程碑 / `MS-Final` 收口提醒 |
| `project_config.py` | 唯一解析与写入 `.agent/config.json` 的模块（防软链、上限 `64 KiB`、原子临时文件替换、固定错误码词表） |
| `map_view.py` | 输出只读模块进度表与 `interface.json` `mapView` JSON（含 `progressFacts`、`deferral`、`takeover`） |
| `lite_cli.py` | `workflow: "lite"` 无阻塞模式入口：`status`、`delivery-check`、5 层交付资产归类与 Hook 摘要 |
| `session_context.py` | 判定状态变化与上下文压缩后的完整注入 vs 单行摘要 |
| `reuse_map.py` | 处理项目内 `reuseMap` 复用映射读取 |
| `state_paths.py` | 统一计算本机状态根目录（`SPEC_GUARD_STATE_DIR` 或 `~/.spec-guard`）与旧目录整体回退 |
| `managed-block.py` | 仅在用户显式传 `--with-md` 时安全管理约定块 |

---

## 2. 三宿主 Hook 激活机制

| 宿主 | Hook 事件 | 入口与输出方式 |
|---|---|---|
| Claude Code | `UserPromptSubmit`、`SessionStart` | `phase-guard.sh` |
| Codex | `/hooks` 批准的 3 个 Hook | `phase-guard.sh`（通过 `SPEC_GUARD_HOST=codex` 适配命令文案） |
| Antigravity（AGY） | `PreInvocation`、`SessionStart` | `agy-phase-guard.sh` 设置 `SPEC_GUARD_AGY_OUTPUT=1 SPEC_GUARD_HOST=agy` 并输出 `injectSteps` JSON |

- 所有宿主共用同一套 `module_stage.py`、`project_config.py` 与 `session_context.py` 判定内核，仅在展示命令提示时按 `COMMANDS` 映射切换文案。

---

## 3. 对外契约（`plugins/spec-guard/interface.json` `2.0`）

| 契约块 | 命令 / 键 | 作用 |
|---|---|---|
| `mapView` | `python3 -B hooks/map_view.py --json --project <root>` | 只读进度视图（`schemaVersion: 1`，含 `uncommittedTicks`、`startedAt`、`reviewCadence`、`gates`、`deferred`、`takeover`） |
| `takeover` | 维度 `design`/`merge`/`release` 与预设 | 声明接管权限值域供 `autopilot` 等读取 |
| `moduleTakeover` | `.agent/config.json` `moduleTakeover` | 按模块粒度声明权限上限（默认 `{}`） |
| `takeoverNarrow` | `python3 -B hooks/project_config.py narrow --project <root> --source <src> --reason <line>` | 支持 `autopilot` / `module-crew` / `user` 收紧接管档位 |
| `liteCli` | `hooks/lite_cli.py status\|delivery-check --project <root> --json` | 提供轻量工作流状态与 5 层交付检查快照（内部另有 `hook-summary` 子命令供 Hook 调用） |

---

## 4. 安全与离线边界

1. **严格防软链与有界读取**：`project_config.py` 使用 `O_NOFOLLOW | O_NONBLOCK` 与 `fstat` 校验普通文件，限制 `MAX_BYTES = 65536`、`MAX_DEPTH = 64`。
2. **错误不回显仓库敏感原文**：`.agent/config.json` 解析问题仅输出固定词表诊断码，绝不把仓库文件中的任意键名、值或解析错误原样注入模型上下文。
3. **本机状态单一入口**：所有本机状态路径必须经过 `hooks/state_paths.py`，由 `scripts/check-state-paths.py` 静态拦截散落家目录写入。
4. **模板同步与防回退门禁**：`scripts/validate.sh` 强制运行 `check-readme-sync.py`、`check-command-table.py`、`check-decision-supersession.py`、`check-interface.py`、`check-local-paths.py`、`check-bash32.py`、`check-grep-pipe.py` 与 `test_workflow_checkpoints.py`（统一术语约束）。
5. **v0.110.0 收敛边界**：外围重型桥接、Proposal 流程、本地事项账本及 `agent_relay_probe.py` 已从主干移除，历史记录保留在 Git 中。
