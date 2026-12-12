# Spec: package-hygiene-and-cleanup

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

完成 `spec-guard` 插件包体瘦身与本机散装 Hook 收编（M4），将发布目录内的测试全量迁出至仓库根 `tests/`、建立永久防回流包卫生门禁、并交付可移植安全的本机 Claude 散装 Hook 停用与回滚 Runbook。

## 给谁用

- 插件分发消费者与三宿主安装环境（消除分发包内近半测试体积冗余）。
- 早期手动在 `~/.claude/` 挂接 `stage-axis-gate.sh` / `agent-skills-inject.sh` 的个人用户与仓库维护者。

## 使用场景

- 维护者在仓库运行 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh` 或使用 `scripts/verify-and-commit.sh` 时，全部测试从 `tests/` 执行且不污染 `plugins/` 发布包。
- 若误在 `plugins/` 任何子目录（含隐藏子目录）放回 `test_*` 或 `test-*`，`check-tests-registered.py` 直接阻断。
- 用户完成新版三宿主重装实测后，对照 `docs/migrations/local-claude-hooks-cutover.md` 使用 `mktemp` 独占备份并支持单命令原子选择性 JSON 回滚。

## 业务规则和异常情形

1. **测试全量迁出发布包**：`plugins/spec-guard/hooks/` 下全部 72 个测试文件（63 个 `test_*.py` + 9 个 `test-*.sh`）经 `git mv` 移至仓库根 `tests/`，通过 `tests/_paths.py` 解析 `REPO_ROOT`、`PLUGIN_ROOT`、`HOOKS_DIR`，保留 Git 历史与 `.sh` 可执行位。
2. **门禁、运行器与 CI 全链路同步**：更新 `validate.sh`、`check-tests-registered.py`（增设 `plugins/` 全目录防测试遗留门禁，不跳过隐藏子目录）、`check-acceptance-wired.py`（递归 `tests/**` 并按完整路径边界匹配）、`check-doc-regressions-listed.py`（递归 `tests/**/test*`）、`check-no-parallel-surface.py`、`verified_trees.py`、`verify-and-commit.sh`、`install-git-hooks.sh`、`test-checkers.sh`、`test_verify_and_commit.py`、`test_pre_push_environment.py`、CI 与 `docs/maintainer-workflow.md`。
3. **本机 Claude 散装 Hook 切换 Runbook**：新增 `docs/migrations/local-claude-hooks-cutover.md`（仅用 `~/.claude/...` / `$HOME/.claude/...` 通用路径），写明能力对照、切换前三宿主实测确认、`mktemp` 独占防覆盖备份与单命令 Python 原子选择性 JSON 回滚，并在 `docs/troubleshooting.md` 建立链接。

## 不做什么

- **不改插件产品运行时功能逻辑**：不修改 `plugins/spec-guard/` 下的业务 Hook 行为、模板、命令、Skill 或 `interface.json` 对外契约（仅清理测试文件并收口提交门禁要求的无关未使用局部 shell 变量 `SC2034`）。
- **不自动修改用户本机全局配置**：本模块仅交付可移植 Runbook 与仓库门禁，不直接改动 `~/.claude/settings.json` 或移动 `~/.claude/hooks/` 文件。
- **不执行 `git push` 与版本号发版**：保持本地分支待人工推送发版。

## 成功标准

- **S1（发布包瘦身与零测试残留）**：`plugins/spec-guard/` 残留测试文件数为 `0`（72 份全部迁入 `tests/`），相对 M3 体积下降 **> 50%**；全部 `.sh` 保留 `+x` 且 `tests/*.py` 无冗余 import。
- **S2（门禁与 CI 全链路同步）**：`check-tests-registered.py` 拒绝 `plugins/` 下任意测试（含隐藏子目录与 `*acceptance*`），`check-acceptance-wired.py` / `check-doc-regressions-listed.py` / `check-no-parallel-surface.py` / `verified_trees.py` 均含正反用例并通过，`test_ci_workflow.py` 通过。
- **S3（切换 Runbook 可移植且完备）**：`docs/migrations/local-claude-hooks-cutover.md` 在 `docs/troubleshooting.md` 可达且零本机用户名/绝对路径泄漏。
- **S4（全量验证与跨 Agent 终检全绿）**：`validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh`、`shellcheck` 与 `check-local-paths.py` 全部通过，零 `__pycache__`，通过 `Codex delivery-v1` 审查与本地提交门禁。

## 待定问题

- 远端 GitHub Actions 与三宿主真机停用 `~/.claude/` 旧脚本留待人工提交后按 Runbook 验收。
