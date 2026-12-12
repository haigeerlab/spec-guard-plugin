# 技术方案: package-hygiene-and-cleanup

需求文档：`spec/package-hygiene-and-cleanup.md`；总体技术方案：`spec/overall/agent-skills-bridge.md`。

## 现状调研

- 实测迁移前 `plugins/spec-guard/` 共 `211` 文件 / `3943061` 字节，其中 72 份测试（`1984808` 字节，占 `50.3%`）随插件分发；并核查全部运行器、门禁脚本、CI 与本机 `~/.claude/hooks/`（`stage-axis-gate.sh` 与 `agent-skills-inject.sh`）引用路径。
- 未改动产品运行时业务行为及用户本机 `~/.claude/` 现网配置。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/test_*`、`plugins/spec-guard/hooks/test-*` | 72 份测试经 `git mv` 迁出至仓库根 `tests/` |
| `tests/_paths.py` | 新增统一路径引导（`REPO_ROOT`/`PLUGIN_ROOT`/`HOOKS_DIR`） |
| `scripts/{validate.sh,verify-and-commit.sh,install-git-hooks.sh,verified_trees.py}` | 全链路测试命令、ShellCheck 数组、`gh --json` 扫描与全套分类同步至 `tests/` |
| `scripts/{check-tests-registered.py,check-acceptance-wired.py,check-doc-regressions-listed.py,check-no-parallel-surface.py,test-checkers.sh,test_verify_and_commit.py,test_pre_push_environment.py}` | 包卫生门禁（禁用 `plugins/` 留存测试）、递归发现、完整路径校验与回归正反例 |
| `.github/workflows/ci.yml`、`.github/pull_request_template.md`、`docs/maintainer-workflow.md` | CI 运行入口与维护者文档同步 |
| `docs/migrations/local-claude-hooks-cutover.md`、`docs/troubleshooting.md` | 新增可移植切换与回滚 Runbook 及排障导航 |

## 实现方案

1. **发布包剥离与路径引导**：通过 `tests/_paths.py` 让迁出后的 72 份测试稳定解析仓库与插件源码，保证 `plugins/spec-guard/` 残留测试为 `0`。
2. **门禁防御闭合**：`check-tests-registered.py` 全目录扫描 `plugins/`（不跳过隐藏目录）拦截任意 `test_*`/`test-*` 回流；`check-acceptance-wired.py` 与 `check-doc-regressions-listed.py` 递归覆盖 `tests/**` 并按完整路径边界校对。
3. **可移植切换 Runbook**：提供基于 `mktemp` 独占备份、同次 `CUTOVER_ID` 绑定归档、冲突预检与单命令 Python 原子选择性 JSON 回滚。

## 接口和数据改动

| 接口/契约 | 改动 | 旧调用方 |
|---|---|---|
| 插件运行时 `interface.json` 与产品脚本 | 无行为变化 | 下游消费方 100% 不受影响 |
| 仓库测试路径与包卫生门禁 | 从 `plugins/spec-guard/hooks/test*` 切至 `tests/` | 维护脚本与 CI 已同步更新 |

## 风险与回滚

- **风险**：新测试放回 `plugins/` 或某门禁漏检 `tests/` 子目录。由新增的 `regpluginleak`/`regpluginacc`/`regpluginhidden`/`accsubdir`/`docsubdir` 正反用例长期守护。
- **回滚**：Git 分支可整体回滚测试迁移；个人环境通过 Runbook 单命令恢复 `~/.claude/hooks/` 与对应两条 hook 配置。

## 方案取舍

- **选项 A（采用）**：`git mv` 整体迁至仓库根 `tests/` 并加 `plugins/` 零测试硬门禁，包体积直接减半。
- **选项 B**：在 `.claude-plugin`/打包脚本做构建期黑名单过滤，容易导致源码与安装包行为不一致，不采用。

## 技术选型

沿用 Python 3.9（`-B`）+ Bash 3.2 与仓库既有验证矩阵，零新依赖。

## 架构图

```mermaid
flowchart LR
  P[plugins/spec-guard/ 生产代码 139 files] ---|0 tests 强制门禁| G[check-tests-registered.py]
  T[tests/ 72 测试 + _paths.py] --> V[validate.sh / CI / pre-push]
  R[docs/migrations/local-claude-hooks-cutover.md] --> H[~/.claude/hooks/.disabled + mktemp 原子回滚]
```

## 目录结构

- `tests/{_paths.py,test_*.py,test-*.sh}`
- `scripts/{validate.sh,check-*.py,test-checkers.sh,verified_trees.py,verify-and-commit.sh}`
- `docs/migrations/local-claude-hooks-cutover.md`、`docs/troubleshooting.md`

## 数据模型

`CUTOVER_ID` 将 `settings.json.bak.<id>` 与 `.disabled/cutover-<id>/` 唯一绑定；回滚脚本按事件与 `matcher` 去重还原被摘除的两条 hook。

## 模块接口

M4 作为收口模块，消费 M1–M3 产出的全部新旧测试，完成从插件目录剥离并交付门禁、Runbook 与本地提交流水线。
