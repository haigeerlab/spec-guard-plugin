# Plan: project-setup-v2

需求 `spec/project-setup-v2.md`、总体方案 `spec/overall/agent-skills-bridge.md`。

## 任务

- [ ] **Task 1**：建立 M3 模块文档（`spec/project-setup-v2.md`、`tasks/project-setup-v2/plan.md`、`tasks/project-setup-v2/todo.md`）。
- [ ] **Task 2**：扩展 `plugins/spec-guard/hooks/project_config.py`（`workflow` 支持 `off|strict|lite`、新增 `skillBridge`、保留退役键 `unset` 兼容），对齐 `plugins/spec-guard/hooks/project_link.py` 与 `phase-guard.sh` 激活判定（含瘦指针识别），并更新 `test_project_config.py` 与 `test_project_link.py`（AC1）。
- [ ] **Task 3**：新建 `plugins/spec-guard/templates/thin-pointer.md`，重构 `plugins/spec-guard/hooks/setup-convention.sh`（默认纯配置零 `.md`、`--lite`、`--with-md` 瘦指针、保留 `--replace`）与 `plugins/spec-guard/hooks/teardown-convention.sh`（纯配置写 `workflow=off` 与旧块拆除双兼容）（AC2, AC3）。
- [ ] **Task 4**：新建 `plugins/spec-guard/hooks/migrate_convention.py` 与 `plugins/spec-guard/commands/migrate-convention.md`，并同步更新 `commands/{setup-convention,teardown-convention,config}.md`、`skills/spec-guard-ops/SKILL.md` 与 `docs/commands.md`（AC4, AC5）。
- [x] **Task 5**：新增并登记 `plugins/spec-guard/hooks/test_migrate_convention.py`，更新 `test-setup-teardown.sh`、`test-agy-hook-entry.sh`、`evals/test-codex-skill-teardown-history.sh`、`test_lite_workflow.py`，跑通全量 `scripts/validate.sh`、本机路径扫描与 `Codex delivery` 只读终检（AC1–AC6）。

## 检查点

- **Checkpoint 1（report）**：纯配置零 `.md` 接入、瘦指针与 `migrate_convention.py` 事务迁移完成后跑通 `test-setup-teardown.sh` 与 `test_migrate_convention.py`，结论记入 `todo.md`。
- **最终验收（gate）**：全量 `scripts/validate.sh`、路径扫描与 `Codex delivery` 只读审查通过后提交（提交 `ae361923`）。
