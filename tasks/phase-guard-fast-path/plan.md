# Plan: phase-guard-fast-path

需求 [phase-guard-fast-path.md](../../spec/phase-guard-fast-path.md)。

## 任务

- [x] **Task 1**：完成 `spec/CAPABILITY-MAP.md`、`spec/phase-guard-fast-path.md` 与 `tasks/phase-guard-fast-path/{plan,todo}.md` 建档。
- [x] **Task 2**：在 `phase-guard.sh` 与 `skill_router.py` 增加 `SPEC_GUARD_AGY_OUTPUT=1` 直出 AGY `injectSteps` JSON 支持（保持 `SPEC_GUARD_AGY_OUTPUT` 未设时 Claude/Codex 输出完全不变）。
- [x] **Task 3**：升级 `agy-phase-guard.sh` 移除末尾二次 `python3` 包装进程，并为 `invocationNum != 0` 增加纯 Bash 安全 `fast` 零 Python 短路。
- [x] **Task 4**：在 `tests/test-agy-hook-entry.sh` 补充 `SPEC_GUARD_AGY_OUTPUT=1` 与 `invocationNum=1` 零 Python 短路计数回归，并跑通全量检验与 Slot 3 红线终检。

## 检查点

- [x] **最终验收（gate）**：全量 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh`、`tests/test-agy-hook-entry.sh` 全部通过，更新 `todo.md` 证据并经 Slot 3 红线终检无阻断后随 Stage 3A 提交 PR。
