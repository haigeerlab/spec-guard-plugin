# Plan: package-hygiene-and-cleanup

需求 `spec/package-hygiene-and-cleanup.md`、总体方案 `spec/overall/agent-skills-bridge.md`。

## 任务

- [x] **Task 1**：建立 M4 模块文档（`spec/package-hygiene-and-cleanup.md`、`tasks/package-hygiene-and-cleanup/plan.md`、`tasks/package-hygiene-and-cleanup/todo.md`）并创建共享路径引导 `tests/_paths.py`（AC1）。
- [x] **Task 2**：通过 `git mv` 将 `plugins/spec-guard/hooks/` 下全部 72 个测试（63 个 `test_*.py` + 9 个 `test-*.sh`）迁至 `tests/`，精确定位并改写内部 `HOOKS_DIR` / `PLUGIN_ROOT` / `REPO_ROOT` 引用，核验全部 64 个 `.py`（`py_compile` + AST 无冗余导入）与 9 个 `.sh`（`bash -n` + `+x`）（AC1）。
- [x] **Task 3**：同步更新全部校验器（含 `check-tests-registered.py` 禁止 `plugins/` 留存测试的包卫生门禁）、运行器、`scripts/test-checkers.sh`、`.github/workflows/ci.yml`、`.github/pull_request_template.md` 与 `docs/maintainer-workflow.md`（AC2）。
- [x] **Task 4**：新增可移植本机 Claude 散装 Hook 下线切换 Runbook `docs/migrations/local-claude-hooks-cutover.md`，并在 `docs/troubleshooting.md` 添加导航入口（AC3）。
- [x] **Task 5**：核对发布包体积下降 > 50% 且 `plugins/` 测试数为 0，全量跑通 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh`、静态检查、本机路径泄漏全扫及 `Codex delivery-v1` 终审（AC1–AC4）。

## 检查点

- **Checkpoint 1（report）**：72 份测试迁出与全链路门禁改线完成后跑通 `scripts/test-checkers.sh` 与 `scripts/validate.sh`，结果记入 `todo.md`。
- **最终验收（gate）**：全量 5 套件校验与 `Codex delivery-v1` 收口通过后走 `scripts/verify-and-commit.sh` 本地提交，保留三宿主重装与本机 `~/.claude/` 停用交由人工验收。
