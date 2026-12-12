# Todo: package-hygiene-and-cleanup

- [x] **Task 1**：建立 M4 模块文档并创建 `tests/_paths.py` 路径引导。
- [x] **Task 2**：`git mv` 迁移全部 72 个测试至 `tests/`，精确更新路径引用并通过编译/语法检查。
- [x] **Task 3**：更新校验器、包卫生门禁、运行器、CI、`scripts/test-checkers.sh` 与 `docs/maintainer-workflow.md`。
- [x] **Task 4**：新增 `docs/migrations/local-claude-hooks-cutover.md` 并更新 `docs/troubleshooting.md` 链接。
- [x] **Task 5**：核对插件瘦身指标并跑通全量 `scripts/validate.sh`、独立回归、本机路径扫描与 `Codex delivery-v1` 审查。
- [x] Checkpoint：M4 本地交付核对（`plugins/` 0 测试 + 体积降幅 > 50% + `validate.sh` 全绿 + `Codex delivery-v1` 收口）（gate）

## Skill 使用记录

- `spec-guard:spec-guard-ops`：对照三宿主包体边界与维护者工作流规范。
- `delegate:delegate-review`：按 `delivery-v1` 红线通过 Codex 执行 M4 核心基础设施、门禁、CI 与文档改动只读终审。

## 证据

- **包体瘦身与残留清零**（相对 M3 提交 `ae361923`）：`plugins/spec-guard/` 从 `211` 个文件 / `3943061` 字节（`3850.6 KB`）降至 `139` 个文件 / `1958253` 字节（`1912.4 KB`），净减少 `1984808` 字节（`-50.3%`）；`plugins/spec-guard/` 下 `test_*.py` / `test-*.sh` 残留 `0` 个（`HEAD -> working` 在 `plugins/` 下仅迁移删除 72 份测试，生产代码 0 改动）；`tests/` 含 `63` 个 `test_*.py` + `9` 个 `+x` `test-*.sh` + `_paths.py`。
- **全量与独立回归**：`scripts/validate.sh`（78 步并行回归、含 `scripts/test-checkers.sh` 199 通过 / 0 失败、20/20 `test_verify_and_commit.py`、12/12 `test_pre_push_environment.py` 与 `tests/` `gh --json` 字段扫描）、`tests/test-phase-guard.sh`（521 项）与 `tests/test-verify-artifacts.sh`（148 项）均退出 `0`；`shellcheck -S warning` 在 `scripts/*.sh`、`tests/*.sh`、`evals/*.sh`、`evals/*/*.sh` 零告警（未改动的 `plugins/spec-guard/hooks/*.sh` 含 4 条既有 `SC2034`；本机未装 `ruff`）。
- **跨 Agent 终审与未验证外部边界**：`Codex delivery-v1` 复审（报告 ID `f739a223def9489286595c4e099f1993`，`19/19 reviewed`）确认此前门禁/分类器技术发现已关闭，随后补齐 `test-checkers.sh` 历史报告完整路径断言与 `docs/migrations/local-claude-hooks-cutover.md` 独占 `mktemp` 备份/单命令 Python 选择性 JSON 回滚并复跑验证；CI 远端矩阵（Python 3.9/3.13、`ruff`）与三宿主真机重装/本机 `~/.claude/` 停用留待人工交付时按 Runbook 验收。
