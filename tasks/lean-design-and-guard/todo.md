# Todo: lean-design-and-guard

- [x] Task 1：更新 `doc-skeletons.md`、`node-rules.md`、`workflow-checkpoints.md` 与 `docs/design.md`
- [x] Task 2：在 `module_stage.py` 实现并挂载 `lean_guard_block()`
- [x] Task 3：补齐金丝雀测试与正反回归（`test_workflow_checkpoints.py` / `test_stop_rules.py` / `test_lite_workflow.py` / `test-phase-guard.sh`）
- [x] Task 4：运行全量验证与独立只读红线终检
- [x] 最终验收（gate）：核对零 T4 改动与零私有路径后本地提交 `feat/lean-design-and-guard`

## 证据

- `PYTHONPATH=tests /usr/bin/python3 -B -m unittest tests/test_stop_rules.py tests/test_lite_workflow.py tests/test_workflow_checkpoints.py tests/test_sg_design_outline.py`：168 tests OK（Python 3.9）。
- `/bin/bash tests/test-phase-guard.sh`：522 cases passed。
- `/bin/bash tests/test-verify-artifacts.sh`：148 cases passed。
- `/bin/bash scripts/validate.sh`：全量 78 步通过（含 `check-interface.py`、`check-tests-registered.py`、`check-local-paths.py`、`check-bash32.py` 与全部单测/文档回归）。
- 槽位 3 独立只读终检（`code-reviewer`）：`0 blocking`（确认 `module_stage.py` 只读边界、Python 3.9 / Bash 3.2 兼容、零 T4 改动与零本机私有路径泄漏）。

## Skill 使用记录

- `spec-guard-ops`：按能力图、文档骨架与流程契约落盘 M1 规格、方案、回归与计划。
- `code-review-and-quality`：交付前通过独立只读 `code-reviewer` 执行红线终检。
