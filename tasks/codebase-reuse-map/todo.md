# Todo: codebase-reuse-map

- [x] Task 1：新增 `plugins/spec-guard/hooks/reuse_map.py`
- [x] Task 2：更新 `project_config.py`、`module_stage.py` 与 `interface.json`（`1.33`）
- [x] Task 3：同步 `commands/config.md`、`SKILL.md`、`docs/` 与 `README*.md`
- [x] Task 4：补齐单元与端到端回归测试（`test_stop_rules.py` / `test_project_config.py` / `test_map_view.py` / `test_sg_skill_map.py` / `test-phase-guard.sh`）
- [x] Task 5：运行全量验证与独立只读红线终检
- [x] 最终验收（gate）：核对零 T4 改动与零私有路径后提交 `feat/codebase-reuse-map`

## 证据

- `PYTHONPATH=tests /usr/bin/python3 -B -m unittest tests/test_stop_rules.py tests/test_project_config.py tests/test_lite_workflow.py tests/test_workflow_checkpoints.py tests/test_map_view.py tests/test_sg_skill_map.py tests/test_python_compat.py`：全部通过（Python 3.9，覆盖 `ReuseMapTests`、`WorkflowAndSkillBridge.test_reuse_map_config` 与 `LeanGuardBlock`）。
- `/bin/bash tests/test-phase-guard.sh`：525 cases passed（含新增 `part_34` 端到端回归）。
- `/bin/bash tests/test-verify-artifacts.sh`：148 cases passed。
- `/bin/bash scripts/validate.sh`：全量校验通过（含 `check-interface.py`、`check-readme-sync.py`、`check-local-paths.py`、`check-bash32.py`、`check-tests-registered.py`、`check-state-paths.py` 与 Python 3.9 兼容检查）。
- 槽位 3 独立只读终检（`code-reviewer`）：`0 blocking`（确认 `reuse_map.py` 安全白名单、禁软链穿透、`quiet-injection` 零导入零扫描、逐键容错、零 T4 改动与零本机私有路径泄漏）。

## Skill 使用记录

- `spec-guard-ops`：按能力图与 `flow v2` 骨架落盘 `codebase-reuse-map` 规格、方案、回归与任务计划。
- `code-review-and-quality`：交付前通过独立只读 `code-reviewer` 执行红线终检。
