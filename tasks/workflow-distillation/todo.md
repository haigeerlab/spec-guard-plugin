# Todo: workflow-distillation

- [x] Task 1：新增 `plugins/spec-guard/hooks/pattern_journal.py`
- [x] Task 2：扩展 `plugins/spec-guard/hooks/learned_tools.py`（`touch`/`audit`/`prune`）
- [x] Task 3：扩展 `plugins/spec-guard/hooks/skill_router.py` 与 `phase-guard.sh`
- [x] Task 4：新增 `commands/distill.md` 并同步 skill、`interface.json` (`1.32`) 与文档
- [x] Task 5：补全 V3 单测、全局命令豁免与回归测试
- [x] Task 6：全量本地校验与 Codex `delivery-v2` 审查终检

## Skill 使用记录

- `spec-guard-ops`：按能力图、文档基线与 `doc-skeletons.md` 规范落盘 `workflow-distillation` 需求、方案、回归与计划。
- `delegate-review`：通过 Codex 对规划文档与交付补丁执行只读审查。

## 证据

- **本地全量验证（代码定版 `9e03cb83` 后）**：
  - `python3 -B tests/test_state_paths.py`：`10 tests in 1.001s OK`
  - `python3 -B tests/test_skill_bridge.py`：`53 tests in 20.351s OK`
  - `/bin/bash scripts/validate.sh`（因 `.git` 临时目录、`~/.codex/sessions` 与 `~/.spec-guard/local-ticket-portability` 沙箱只读受限，在确认其余 75/78 步均于沙箱内通过后对单条命令切换 `BypassSandbox: true` 重跑）：`共 78 步，8 个并行，用时 218.7s，校验通过 ✅`（覆盖全套单测与 `test-phase-guard.sh` / `test-agy-hook-entry.sh` / `test-verify-artifacts.sh` / 接口与命令对称校验）。
- **分项回归记录（前置实现阶段实测，最终全量 `validate.sh` 已再次覆跑）**：
  - `tests/test-phase-guard.sh`：`521 cases passed`
  - `tests/test-agy-hook-entry.sh`：`19 cases passed`
  - `tests/test-verify-artifacts.sh`：`148 cases passed`
  - `tests/test_map_view.py`：`124 tests OK`；`tests/test_workflow_checkpoints.py`：`114 tests OK`；`tests/test_project_link.py`：`42 tests OK`；`tests/test_sg_skill_map.py`：`19 tests OK`
- **Codex 独立只读审查与 2 轮熔断裁决**：
  - `design-v1` Round-2：`5c49969c2d724c268ea8b24e4c252c60.report.json`（3/3 阻断 `resolved`，0 阻断）。
  - `delivery-v2` Round-1：Batch 1 `8cd30710122a486c932b9698b2e8b8ff.report.json`（8 阻断 + 1 建议），Batch 2 `47cdcfe324ee4ab8aaabb178e0b73bb7.report.json`（3 阻断 + 3 建议），已于 `aa65a83b` 全部修复。
  - `delivery-v2` Round-2：Batch 1 `61406e1cf0fe4791bd94ed6bb57cd7c9.report.json`（上轮 8/8 `resolved`，新报 2 项边界阻断），Batch 2 `20174e2467444b1c815f1abb773805de.report.json`（上轮 2/3 `resolved`，剩余 1 项文档行同步 + 新报 1 项单测环境变量隔离 + 1 项建议）。
  - 触发 2 轮熔断后交人裁决并执行 **方案 A**：在 `9e03cb83` 完成 4 项极简收口（`phase-guard.sh` 转义引号回退、`learned_tools.py` 去掉未使用 `path` 参数与默认 `confirm=False`、`docs/design.md` 第 75 行同步、`tests/test_skill_bridge.py` 环境变量与单条目 MCP overlap 隔离）并重跑全量 `scripts/validate.sh` 通过。
