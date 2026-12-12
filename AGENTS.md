# AGENTS.md

本仓库的 agent 配置见 [CLAUDE.md](CLAUDE.md)。

作用域：配置在**本仓库**（spec-guard 插件源码）工作的 agent，
不是给使用者复制到自己项目里的。使用者需要的是
`plugins/spec-guard/templates/claude-block-*.md`，由 `/setup-convention` 写入。

> `spec/CAPABILITY-MAP.md` 是整个插件唯一的能力图；新需求经 Proposal 按锚点插入模块，不另建图。
> `.agent/state.json` 只是本地 active-module 上下文，不是 Proposal 状态。
- Proposal 共享事实只来自远端默认分支；GitHub/GitLab 仅可作为只读 Proposal Issue 来源。
- Proposal 不调用旧 tracker bridge，不创建或修改 Issue、PR、分支、任务或 `.agent/state.json`。
- 退役 Spec 与 Plan 位于 `docs/retirements/`，不加入当前能力图。
- 提交代码优先使用 `bash scripts/verify-and-commit.sh -- -m "<信息>"`，通过后自动记录 `verified-trees`，推送时供 pre-push 复用、避免重复全跑。

<!-- shared:begin -->
## autopilot 授权与职责边界（WORKFLOW-LITE）

- 低风险 PR（已过本机全量测试与独立红线终检 0 阻断、不改 `.github/` / 权限 / 密钥 / 发版版本号、无需人工 UI 验收）开完 PR 直接执行 `gh pr merge <PR#> --auto --squash --delete-branch`（CI 已绿则直接 `--squash --delete-branch`）。
- 现行轻量工作流、T4 人工边界及历史授权正文见 [docs/boundaries-and-auth.md](docs/boundaries-and-auth.md)。
<!-- shared:end -->
