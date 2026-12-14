# Plan: sensory-tooling-bridge

需求 `spec/sensory-tooling-bridge.md`、总体方案 `spec/overall/agent-capability-evolution-design.md`。

## 任务

- [x] **Task 1**：新增 `plugins/spec-guard/registry/capabilities-catalog.json` 并扩展 `plugins/spec-guard/registry/host-profiles.json` 三宿主 `capabilityProfiles`（S1, S2）。
- [x] **Task 2**：扩展 `plugins/spec-guard/hooks/sibling_plugins.py`（`resolve_mcp_alias_state`）与 `plugins/spec-guard/hooks/skill_router.py`（`load_capabilities`、`match_capability_candidates`、`route_capabilities`、`spot` 合流去重及 `doctor` 外设体检）（S1, S2, S3, S4, S5）。
- [x] **Task 3**：扩展 `plugins/spec-guard/hooks/phase-guard.sh`（纯 Bash 3.2 `raw_may_match_capability` 预筛）允许无 `agent-skills` 时触发感官外设路由并保住普通对话 0 Python 启动（S3）。
- [x] **Task 4**：升级 `plugins/spec-guard/interface.json` 至 `1.30`，同步 `docs/design.md`、`README.md`、`README.en.md` 与版本断言测试（S5）。
- [x] **Task 5**：在 `tests/test_skill_bridge.py` 补全 `SensoryToolingBridgeTests` 全矩阵单测（S1–S5）。
- [x] **Task 6**：运行全量 `validate.sh`、Hook 回归、本机实机 `doctor` 与 Codex 审查终检。

## 检查点

- **Checkpoint 1（report）**：核心代码与单测完成后跑通 `python3 -B tests/test_skill_bridge.py`。
- **最终验收（gate）**：全量 `validate.sh`、`test-phase-guard.sh`、`test-verify-artifacts.sh`、`test-agy-hook-entry.sh` 及 `code-reviewer` 0 阻断通过后提交到本地分支。
