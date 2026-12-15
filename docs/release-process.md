# 发布流程

发布的完成标准不是 Git 已推送，而是 marketplace 中安装的插件副本与已发布内容一致。

## PR 节奏

`main` 受分支保护，每个改动都要经 PR 与 CI，所以 PR 的切分决定了合并次数：

1. **一个模块一个 PR。** Spec、Plan、代码、文档与 CHANGELOG 在同一个 PR 里；需要发版时，版本号改动（下节第 1、2 条）
   放在这个 PR 的最后一个提交，不再另开发版 PR。合并后在合并提交上打 tag。
2. **一个需求跨多个模块时，一个需求发一次版**：只在最后一个模块的 PR 里改版本号。在此之前合并的模块让 `main` 的代码
   领先于已发布版本：Codex 钉在 tag 上不受影响，Claude 的 marketplace 源是 `main` 上的 `./plugins/spec-guard`，但按版本号
   判断是否更新，版本号不变时不会拉到中间状态。
3. **发版后只开一个收尾 PR**：发布证据、该模块最后一个检查点的勾与零星更正，在全部宿主核对完成后一次提交，不拆成几个。
   不要把它们留到下一个模块的 PR，也不要只留在本地，避免随 worktree 丢失。
4. **合并由用户在对话里决定**：agent 问“可以合并吗”，用户回“合并”后，agent 先看 PR 状态：
   必需检查 `CI required` 已通过（`mergeStateStatus` 为 `CLEAN`）时执行 `gh pr merge --squash`；还没跑完时执行
   `gh pr merge --auto --squash`，由 GitHub 等它通过后合并；agent 核实已合并（第 5 条）再告诉用户合并提交。agent 不自己等 CI（不用 `--watch`、定时或循环），等用户叫或宿主通知。下面一种情况除外。
   用户已于 2026-10-13 给出长期授权：发版后的收尾 PR 同时满足“只改
   `docs/releases/` 下的文件与该模块 `todo.md` 末尾的一行”和“CI 通过”时，维护它的 agent 可以自行合并；多改了任何别的
   文件就照常按上面问用户。
5. **PR 是否已合并由 agent 自己核对**：用户不必回来说“已合并”；agent 在继续之前单独一步确认 PR 的 `merged` 为真、
   `main` 指向它的合并提交，再做打 tag 等后续动作。核对不通过就停下来说明，不往下做。

## 发布前

1. 确认 Claude、Codex 与 Antigravity（AGY）三份 manifest（`plugins/spec-guard/.claude-plugin/plugin.json`、
   `plugins/spec-guard/.codex-plugin/plugin.json`、`plugins/spec-guard/.antigravity-plugin/plugin.json`）的版本一致
   （且 AGY manifest 仅包含规范允许的顶层字段），并把中英两份 README（`README.md`、`README.en.md`）里 Codex 安装命令
   的 `--ref` 改成新版本；`check-manifests.py` 与 `check-readme-sync.py` 会拦下不一致。
2. 按用户影响更新 `CHANGELOG.md`。
3. 若存在破坏性行为变更，先在 `docs/migrations/` 提供迁移指南。
4. 运行 `/bin/bash scripts/validate.sh` 与受改动面影响的聚焦测试，并确认 `agy plugin validate --json ./plugins/spec-guard` 返回 0 个错误。
5. 若修改 Codex 或 AGY manifest、hook 或技能，运行 `/bin/bash evals/codex-plugin-smoke.sh --selftest` 与
   `/bin/bash tests/test-agy-hook-entry.sh`。
6. 最终待发布提交还须在 macOS 用系统 `/bin/bash` 跑上述完整校验，以及
   `tests/test-phase-guard.sh` 和
   `tests/test-verify-artifacts.sh`。记录运行主机与结果；
   Ubuntu CI 不能替代 macOS Bash 3.2 验证，无法运行时标为未验证。

## 发布（合并之后）

> **流程演进（`v0.110.0`）**：旧版 `scripts/release.py` 与 `scripts/release-evidence.py` 已随 `v0.110.0` 收口清理（PR `#574`）退役，不再手工生成 `docs/releases/v*-*.json` 证据PR；现行发版统一由 `autopilot` 插件的 `solo-release` 与 GitHub Release 工作流 `.github/workflows/release-tag.yml` 驱动。

合并之后按以下确定性流程完成发布与三宿主核对：

| 步 | 执行方式 | 做什么 | 谁授权 |
|---|---|---|---|
| 1 | 核对合并提交 | 确认 PR 已合并、`origin/main` 指向合并提交、CI 全绿、四份清单版本与 README `--ref` 一致、目标 tag 尚不存在 | 只读核对 |
| 2 | 推送附注 tag `v<版本>`（或调用 `autopilot solo-release`） | 触发 `.github/workflows/release-tag.yml`：校验 tag 指向默认分支合并提交、从 `CHANGELOG.md` 截取发布说明、基于 `git archive` 生成 `spec-guard-v<版本>.tar.gz`、写入 `ARTIFACT-MANIFEST.json` 并前后两次运行 `python3 -B scripts/release-package.py validate` 核验后发布 GitHub Release | 维护者授权 |
| 3 | 三宿主本机升级与核验 | • Claude Code：`claude plugin marketplace update` 与 `claude plugin update`<br>• Codex：更新 `~/.codex/config.toml` 中对应 `ref` 后执行 `codex plugin marketplace upgrade`<br>• AGY：执行 `agy plugin install <本地克隆>/plugins/spec-guard` 并运行 `agy plugin validate --json ./plugins/spec-guard` 核验 | 维护者本机执行 |
| 4 | 桌面重开与 hook 授权 | 如更新了 Codex hook，在新开命令行 `codex` 会话 `/hooks` 中重新批准 `spec-guard` 并重开桌面客户端使新版本生效 | 用户本人 |

打包方法（由 `.github/workflows/release-tag.yml` 固定，写在这里备查）：`git archive --prefix=spec-guard-v<版本>/ <合并提交> .claude-plugin plugins/spec-guard`，加 `ARTIFACT-MANIFEST.json`（`schemaVersion` 1、`artifactKind` `spec-guard-plugin`、版本、四份清单路径：`.claude-plugin/marketplace.json` 及 Claude / Codex / AGY 三份 `plugin.json`），用 Python `tarfile` 打成 `spec-guard-v<版本>.tar.gz`（不会带出 macOS `._*` 扩展属性文件）。gzip 带时间戳，同一提交重打出的包与已发布资产字节不同，比对时按解压后的文件树与 `scripts/release-package.py validate` 结果为准。

如果开发分支与安装副本版本不同，先判定是“待发布候选”还是“本地分支落后于发布线”。不要仅为消除版本差异改 manifest；应在独立的合并或发布任务中决定版本与变更来源。
