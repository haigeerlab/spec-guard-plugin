# Plan: codebase-reuse-map

需求 `spec/codebase-reuse-map.md`、技术方案 `tasks/codebase-reuse-map/design.md`、总体方案 `spec/overall/lean-implementation-design.md`。

## 任务

- [x] **Task 1**：新增只读代码库复用地图引擎 `plugins/spec-guard/hooks/reuse_map.py`（Python 3.9+ 标准库、多语言符号抽取、共享目录优先、安全白名单、禁 symlink、1.5s fail-open、<=2000 字符）（S1）。
- [x] **Task 2**：接入 `plugins/spec-guard/hooks/project_config.py`（`reuseMap` 配置键）、`plugins/spec-guard/hooks/module_stage.py`（`describe()` 延迟挂载 `_reuse_map_block()`）与 `plugins/spec-guard/interface.json`（`1.32` → `1.33`）（S2, S3）。
- [x] **Task 3**：同步 `commands/config.md`、`skills/spec-guard-ops/SKILL.md`、`docs/{design,commands}.md`、`README.md` 与 `README.en.md`（S3）。
- [x] **Task 4**：补齐 `tests/test_stop_rules.py`（`MODULE_DONE` 断言与 `ReuseMapTests`）、`tests/test_project_config.py`、`tests/test_map_view.py`、`tests/test_sg_skill_map.py` 与 `tests/test-phase-guard.sh`（S4）。
- [x] **Task 5**：运行独立只读 `code-reviewer` 终检与全量 `validate.sh`、`test-phase-guard.sh`、`test-verify-artifacts.sh` 及 Python 3.9 兼容复验（S4）。

## 检查点

- **Checkpoint 1（report）**：Task 1–4 完成后跑通目标 Python 3.9 单元测试。
- **最终验收（gate）**：全量验证与独立只读终检通过后更新 `todo.md` 并本地提交，视 M1 PR 合并状态推进 M2 PR。
