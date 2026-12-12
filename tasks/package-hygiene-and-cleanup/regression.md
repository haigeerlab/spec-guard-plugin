# 回归测试文档: package-hygiene-and-cleanup

需求文档 `spec/package-hygiene-and-cleanup.md`，技术方案 `tasks/package-hygiene-and-cleanup/design.md`。

## 用例清单

### R1: 发布包 72 份测试迁出与 Python/Shell 全量语法通过
- 步骤：核对 `plugins/spec-guard/` 下 0 测试残留、体积降幅 > 50%，并检查 `tests/*.py`（含 `test_python_compat.py`）与 `+x` 脚本
- 预期：`plugins/` 测试数为 0，全部脚本可编译、可解析且保留 `+x`
- 执行方式：command
- 命令：`python3 -B tests/test_python_compat.py && python3 -B scripts/check-tests-registered.py`
- 证据：运行输出

### R2: 包卫生、验收递归与文档回归门禁全绿
- 步骤：运行 `scripts/test-checkers.sh`（覆盖 `plugins/` 隐藏目录遗留测试、`tests/` 退役并行测试、同名嵌套验收与子目录文档回归）与 `test_verify_and_commit.py`
- 预期：全部正反用例通过，无遗漏或误放行
- 执行方式：command
- 命令：`/bin/bash scripts/test-checkers.sh && python3 -B scripts/test_verify_and_commit.py`
- 证据：运行输出

### R3: Runbook 链接可达性与本机路径零泄漏
- 步骤：检查 `docs/troubleshooting.md` 到 `docs/migrations/local-claude-hooks-cutover.md` 的链接并执行本机路径扫描
- 预期：链接有效且全仓 tracked 与 untracked 文件零本机用户名/绝对路径泄漏
- 执行方式：command
- 命令：`python3 -B scripts/check-local-paths.py && python3 -B tests/test_hosted_ticket_entry.py`
- 证据：运行输出

### R4: 仓库全量检查、独立回归与提交前门禁全绿
- 步骤：依次运行仓库全量校验、`phase-guard`、`verify-artifacts` 及提交前自检
- 预期：全部退出 0 且无 `__pycache__`
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh && /bin/bash tests/test-phase-guard.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2 |
| S3 | R3 |
| S4 | R4 |

## 受影响的老功能

### R5: 提交钩子、Pre-push 环境与文档回归检查保持完整
- 步骤：运行 Pre-push 环境测试与仓库 `verify-artifacts.sh` 检查
- 预期：所有已有提交流程与工件门禁照常通过
- 执行方式：command
- 命令：`python3 -B scripts/test_pre_push_environment.py`
- 证据：运行输出
