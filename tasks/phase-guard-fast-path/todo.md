# Todo: phase-guard-fast-path

- [x] **Task 1**：完成 `spec/CAPABILITY-MAP.md`、`spec/phase-guard-fast-path.md` 与 `tasks/phase-guard-fast-path/{plan,todo}.md` 建档。
- [x] **Task 2**：在 `phase-guard.sh` 与 `skill_router.py` 增加 `SPEC_GUARD_AGY_OUTPUT=1` 直出 AGY `injectSteps` JSON 支持。
- [x] **Task 3**：升级 `agy-phase-guard.sh` 移除末尾二次 `python3` 转换，并实现 `invocationNum != 0` 纯 Bash 零 Python 提前短路。
- [x] **Task 4**：在 `tests/test-agy-hook-entry.sh` 补充直出协议与零 Python 计数回归，并通过全量校验与红线终检。

## 证据

- 全量 `scripts/validate.sh` 78 步并行回归全部通过（`校验通过 ✅`，含 `test_ci_workflow.py` 8 项、`test-agy-hook-entry.sh` 19 项、`test-hook-entry.sh` 7 项）。
- `tests/test-phase-guard.sh` 521 项全绿；`tests/test-verify-artifacts.sh` 148 项全绿；`shellcheck -S warning`、`check_bash32.py`、`frontmatter.py` 与 `version_consistency.py` 零告警通过。
- `autopilot doctor --json` 在 `migration_mode: true` 下与旧 `.github/autopr/*` 等价校验通过（`ok: true`, `repo_ok: true`）。
