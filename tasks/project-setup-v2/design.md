# 技术方案: project-setup-v2

需求文档：`spec/project-setup-v2.md`；总体技术方案：`spec/overall/agent-skills-bridge.md`。

## 现状调研

- 梳理 `project_config.py`、`project_link.py`、`setup-convention.sh`、`teardown-convention.sh` 与 `managed-block.py` 对老块及退役键的处理方式。
- 未改动 `templates/claude-block-local.md` 与业务目录 `spec/`、`tasks/` 的既有用户内容。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/project_config.py`、`plugins/spec-guard/hooks/project_link.py` | 扩展 `workflow`（`off|strict|lite`）与 `skillBridge`；对齐激活判定 |
| `plugins/spec-guard/templates/thin-pointer.md` | 新增 4–5 行中性瘦指针模板 |
| `plugins/spec-guard/hooks/setup-convention.sh`、`plugins/spec-guard/hooks/teardown-convention.sh` | 重构默认纯配置零 `.md` 模式与原子事务回滚 |
| `plugins/spec-guard/hooks/migrate_convention.py`、`plugins/spec-guard/commands/migrate-convention.md` | 新增老项目声明块无损一键迁移与命令 |
| `plugins/spec-guard/commands/{setup-convention,teardown-convention,config}.md`、`plugins/spec-guard/skills/spec-guard-ops/SKILL.md`、`docs/commands.md` | 对齐命令说明、Skill 路由与用户文档 |

## 实现方案

通过共享配置事务层确保写盘失败时完整回滚：`setup-convention.sh` 默认写 `.agent/config.json`（`workflow=strict|lite`）与最小 `.agent/state.json`；`teardown-convention.sh` 对纯配置设置 `workflow="off"`；`migrate_convention.py` 前置全检通过后才借助 `managed-block.py` 摘除双侧受管旧块并保留 `spec-guard-local`。

## 接口和数据改动

| 接口/产物 | 改动 | 旧调用方 |
|---|---|---|
| `.agent/config.json` | 支持 `workflow` (`off|strict|lite`) 与 `skillBridge` (`auto|pipeline-only|off`) | 未迁移项目按默认回退继续工作 |
| `/spec-guard:migrate-convention` | 新增迁移 CLI/命令（默认 `--dry-run`） | 老项目无损兼容 |

## 风险与回滚

- **风险**：老项目 `AGENTS.md` / `CLAUDE.md` 内自定义内容误删。采用全量前置校验 + 保留 `<!-- BEGIN:spec-guard-local -->` + 事务快照回滚防御。
- **回滚**：执行 `setup-convention --replace` 或从事务失败提示的快照恢复。

## 方案取舍

- **选项 A（采用）**：默认纯 `.agent/config.json` 配置接入，零 `.md` 污染且保留可选 `--with-md`。
- **选项 B**：强制在每个项目根注入数十行 `AGENTS.md`/`CLAUDE.md` 声明块，污染上游文档且迁移成本高，不采用。

## 技术选型

使用 Bash + Python 3.9 标准库与现有 `managed-block.py` 复用实现。

## 架构图

```mermaid
flowchart LR
  S[setup-convention] --> C[.agent/config.json: workflow+skillBridge]
  S -- --with-md --> TP[templates/thin-pointer.md]
  M[migrate_convention.py] --> MB[managed-block.py 摘除旧模板]
  M --> C
  T[teardown-convention] --> OFF[workflow=off 保留 spec/tasks]
```

## 目录结构

- `plugins/spec-guard/hooks/{project_config.py,project_link.py,setup-convention.sh,teardown-convention.sh,migrate_convention.py}`
- `plugins/spec-guard/templates/thin-pointer.md`
- `plugins/spec-guard/commands/migrate-convention.md`、`tests/test_migrate_convention.py`

## 数据模型

`.agent/config.json` 持久化 `version: 1`、`workflow` 与正交 `skillBridge`，`project_config.py` 对退役键保留只读告警与 `unset` 清理能力。

## 模块接口

M3 为 M4（`package-hygiene-and-cleanup`）提供纯配置零入侵接入契约与一键老项目迁移入口，使 Claude 全局散装 Hook 下线后项目侧无需重装 `.md` 声明块即可完整生效。
