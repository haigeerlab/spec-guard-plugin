# Plan: skill-bridge-hooks

需求 `spec/skill-bridge-hooks.md`、总体方案 `spec/overall/agent-skills-bridge.md`。

## 任务

- [ ] **Task 1**：建立 M2 模块文档（`spec/skill-bridge-hooks.md`、`tasks/skill-bridge-hooks/plan.md`、`tasks/skill-bridge-hooks/todo.md`）。
- [ ] **Task 2**：扩展 `plugins/spec-guard/hooks/session_context.py`，支持 AGY `transcript.jsonl` 解析、`spot_cooldown_ids` 4 轮冷却窗、`--spot-cooldown` CLI 与 `agy` 宿主识别（AC2）。
- [ ] **Task 3**：扩展 `plugins/spec-guard/hooks/skill_router.py`，新增单进程 Hook 输入/输出模式（`--hook-input`、`--hook-output`）、`.agent/config.json` 读取与 `- Skill：` 同轮双轨去重，保障未命中不扫磁盘（AC2, AC3）。
- [ ] **Task 4**：升级 `plugins/spec-guard/hooks/agy-phase-guard.sh`（`invocationNum == 0` 门控与冷启动 `-B`）与 `plugins/spec-guard/hooks/phase-guard.sh`（统一 `workflow` 激活判定、Spot 快路径与双轨合流去重）（AC1, AC3）。
- [ ] **Task 5**：改造 `plugins/spec-guard/hooks/module_stage.py` 移除硬编码 `SKILL_TABLE` 接入 `route_pipeline()`，升级 `plugins/spec-guard/interface.json` 至 `1.29`，同步更新 `scripts/check-interface.py`、`scripts/test-checkers.sh` 与 `docs/design.md`（AC4, AC5）。
- [x] **Task 6**：更新并扩充 `test_session_context.py`、`test-agy-hook-entry.sh`、`test-phase-guard.sh`、`test_sg_skill_map.py`、`test_map_view.py`，跑通全量 `scripts/validate.sh` 与 `Codex delivery` 只读终检（AC1–AC6）。

## 检查点

- **Checkpoint 1（report）**：AGY `invocationNum==0` 门控、三宿主 4 轮冷却、`phase-guard.sh` 双轨合流与 `interface.json 1.29` 完成后跑通全部 Hook 回归与 `check-interface.py`，结论记入 `todo.md`。
- **最终验收（gate）**：全量 `scripts/validate.sh`、独立回归与 `Codex delivery` 只读审查通过后提交（提交 `21cf2680`）。
