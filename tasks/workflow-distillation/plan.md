# Plan: workflow-distillation

需求 `spec/workflow-distillation.md`、技术方案 `tasks/workflow-distillation/design.md`、总体方案 `spec/overall/agent-capability-evolution-design.md`。

## 任务

- [x] **Task 1**：新增 `plugins/spec-guard/hooks/pattern_journal.py`，实现基于 `state_paths` 的本机轨迹账本、统一安全持久化、4+1 级沉淀分流（含 `kb:save` 只读联动）与学习档案反哺 CLI（S1, S2）。
- [x] **Task 2**：扩展 `plugins/spec-guard/hooks/learned_tools.py`，新增 FR-6 `touch`、`audit`（`missing-tool` / `stale` / `expired-dismiss` / `overlap`）与预览/`--confirm` `prune` 子命令及只读健康汇总函数（S4）。
- [x] **Task 3**：扩展 `plugins/spec-guard/hooks/skill_router.py` 与 `plugins/spec-guard/hooks/phase-guard.sh`，实现稀缺反思引导合流、`doctor --json` 健康度与轨迹汇总扩展，以及纯 Bash 3.2 零冷启动门控（S3, S4）。
- [x] **Task 4**：新增 `plugins/spec-guard/commands/distill.md`，同步 `spec-guard-ops/SKILL.md`、`skill-bridge/SKILL.md`、`interface.json` (`1.32`)、`docs/design.md`、`docs/commands.md`、`README.md`、`README.en.md`（S5）。
- [x] **Task 5**：更新 `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map,test_project_link}.py` 与 `tests/test-phase-guard.sh`，覆盖 V3 全场景，显式断言 V3 无命中时既有 `spot --json`/`doctor --json` 字段类型、V1/V2 优先顺序、总预算 `<= 2` 与 `skillBridge=off|pipeline-only` 兼容，并隔离 `SPEC_GUARD_STATE_DIR` / `HOME`（S1–S5）。
- [x] **Task 6**：运行全量校验、`test-phase-guard.sh`、`test-agy-hook-entry.sh`、`test-verify-artifacts.sh` 与 Codex `delivery-v2` 终检。

## 检查点

- **Checkpoint 1（report）**：Task 1–3 与对应单测完成后跑通 `python3 -B tests/test_skill_bridge.py` 与 `python3 -B tests/test_state_paths.py`。
- **最终验收（gate）**：全量 `validate.sh`、三套 Shell 回归与 Codex `delivery-v2` 终检通过后汇报用户确认 T4 放行合并与发版。
