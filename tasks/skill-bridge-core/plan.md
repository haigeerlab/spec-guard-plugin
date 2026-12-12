# Plan: skill-bridge-core

需求 `spec/skill-bridge-core.md`、总体方案 `spec/overall/agent-skills-bridge.md`。

## 任务

- [ ] **Task 1**：创建声明式注册中心 `plugins/spec-guard/registry/skills-catalog.json` 与 `plugins/spec-guard/registry/host-profiles.json`（AC1）。
- [ ] **Task 2**：扩展 `plugins/spec-guard/hooks/sibling_plugins.py` 新增 `detect_agent_skills`、`detect_mcp_servers`、`detect_companions`（零子进程、安全路径与读取上限、MCP 三态与覆盖优先级）（AC3, AC4）。
- [ ] **Task 3**：新建 `plugins/spec-guard/hooks/skill_router.py`（纯函数 `route_spot`、`route_pipeline`、`doctor` 及 `-B` 只读 CLI，路径净化，延迟 `< 30ms`）（AC2, AC4, AC5, AC6）。
- [ ] **Task 4**：新建 `plugins/spec-guard/skills/skill-bridge/SKILL.md`、`plugins/spec-guard/commands/skill-bridge.md`，同步登记 `docs/commands.md`（AC6）。
- [ ] **Task 5**：新建 `plugins/spec-guard/hooks/test_skill_bridge.py`（≥ 32 条黄金样本 + 零子进程/越界软链/超限/MCP三态/冷却/`doctor`/冷启动无 `__pycache__` 单测）并登记进 `scripts/validate.sh`（AC1–AC6）。
- [x] **Task 6**：全量运行 `test_skill_bridge.py` 与 `scripts/validate.sh`，并交 Codex（`delegate:review --profile delivery`）完成 M1 只读红线终检。

## 检查点

- **Checkpoint 1（report）**：注册中心、只读探针与 `skill_router.py` 完成后跑通 `test_skill_bridge.py`（≥ 32 条黄金样本、零 `subprocess`、MCP 三态与 `< 30ms` 延迟），结论记入 `todo.md`。
- **最终验收（gate）**：全量 `scripts/validate.sh` 与 `Codex delivery` 只读审查收口通过后，随 M2 合流提交。
