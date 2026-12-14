# Plan: lean-design-and-guard

需求 `spec/lean-design-and-guard.md`、技术方案 `tasks/lean-design-and-guard/design.md`、总体方案 `spec/overall/lean-implementation-design.md`。

## 任务

- [x] **Task 1**：更新 `plugins/spec-guard/references/{doc-skeletons.md,node-rules.md,workflow-checkpoints.md}` 与 `docs/design.md`，落盘最小解方案基准、`## 极简实现护栏`（不含 `"交审"`）及 `## 最终验收` 跨 diff 调用方核查（S1, S2）。
- [x] **Task 2**：在 `plugins/spec-guard/hooks/module_stage.py` 提取 `_read_node_section()` 并实现 `lean_guard_block()`，挂载到 `_describe_body()`，确保同时覆盖 `strict` 与 `workflow: lite` 且与停点/`coordinator`/`quiet-injection` 互斥（S2）。
- [x] **Task 3**：在 `tests/test_workflow_checkpoints.py`、`tests/test_stop_rules.py`、`tests/test_lite_workflow.py` 与 `tests/test-phase-guard.sh` 补齐红线金丝雀不变量测试与正反回归（S3）。
- [x] **Task 4**：运行全量 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh`、macOS Python 3.9 兼容测试及独立只读红线终检（S4）。

## 检查点

- **Checkpoint 1（report）**：Task 1–3 完成后跑通 `python3 -B -m unittest tests/test_workflow_checkpoints.py tests/test_stop_rules.py tests/test_lite_workflow.py tests/test_sg_design_outline.py`。
- **最终验收（gate）**：全量 `validate.sh`、两套 Shell 回归与独立只读终检通过后更新 `todo.md` 并本地提交。
