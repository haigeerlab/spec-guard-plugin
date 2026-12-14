# Plan: tool-sensing-learning

需求 `spec/tool-sensing-learning.md`、技术方案 `tasks/tool-sensing-learning/design.md`、总体方案 `spec/overall/agent-capability-evolution-design.md`。

## 任务

- [ ] **Task 1**：新增 `plugins/spec-guard/hooks/learned_tools.py`，经 `state_paths.py` 实现本机学习档案只读加载、安全防护与预览/`--confirm` 管理 CLI（S1）。
- [ ] **Task 2**：新增 `plugins/spec-guard/registry/sensing-policy.json` 并扩展 `plugins/spec-guard/registry/host-profiles.json` 三宿主 `sensingProfile` 模板（S2）。
- [ ] **Task 3**：扩展 `plugins/spec-guard/hooks/sibling_plugins.py`、`plugins/spec-guard/hooks/skill_router.py` 与 `plugins/spec-guard/hooks/phase-guard.sh`，实现全领域反膨胀路由、快反射命中、拒绝冷却抑制、单轮合流、Bash 3.2 预筛与 `doctor` 扩展（S2, S3, S4）。
- [ ] **Task 4**：新增 `plugins/spec-guard/commands/learned-tools.md`，同步 `spec-guard-ops/SKILL.md`、`skill-bridge/SKILL.md`、`interface.json` (`1.31`)、`docs/design.md`、`docs/commands.md`、`README.md`、`README.en.md`（S5）。
- [ ] **Task 5**：更新 `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map}.py` 与 `tests/test-phase-guard.sh`，覆盖 V2 全场景并隔离 `SPEC_GUARD_STATE_DIR`（S1–S5）。
- [ ] **Task 6**：运行全部本地校验、全量 `validate.sh` 与 Codex `delivery-v2` 终检。

## 检查点

- **Checkpoint 1（report）**：核心代码与单测完成后跑通 `python3 -B tests/test_skill_bridge.py` 与 `python3 -B tests/test_state_paths.py`。
- **最终验收（gate）**：全量 `validate.sh`、`test-phase-guard.sh`、`test-verify-artifacts.sh`、`test-agy-hook-entry.sh` 及 Codex `delivery-v2` 终检通过后汇报用户确认合并与发版。
