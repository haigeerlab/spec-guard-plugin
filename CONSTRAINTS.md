# spec-guard-plugin 仓库自治约束（CONSTRAINTS）

## 硬红线（MUST NOT）

- 公开仓严禁提交本机路径、用户名或明文密钥。
- 阶段提示与 Hook 严格只读：不得未授权自动写文件或伪造激活信号，能力图不可读时明确报读失败而非静默放行。
- Proposal 共享事实源只认远端默认分支快照，严禁把其他 worktree 本地文件当作共享事实，且远端凭据严禁进入输出或 git 参数。
- `setup-convention` / `teardown-convention` 未经显式确认不得静默删改项目写入约定块的本地自定义段。
- 已拆至 `agent-relay` 的协作实现与已退役过渡命令严禁回流；不与 `autopilot` 在同一流程槽位重复推送。
- 改动 `.github/`、版本清单、校验或发版脚本等 T4 路径严禁挂载 `--auto` 或跳过人工确认。

## 预算与权衡线（PREFER）

- 仅使用 Python 3.9+ 标准库零依赖并保持 macOS Bash 3.2 兼容。
- 常驻暴露 Skill 控制在 <= 4 个（收口为 `spec-guard-ops`），三宿主（Claude / Codex / AGY）能力与参数路径保持对称。
- 维持单一 `spec/CAPABILITY-MAP.md` 演进，不为单需求另建新图；提交前优先走 `scripts/verify-and-commit.sh` 统一验收。
- 阶段提示维持静默降噪与轻量注入（状态未变仅一行，禁恢复上下文用量/阈值清理提示，复用地图 <= 1.5s / 2000 字符 fail-open）。
- 本文件严格 <= 15 条且 <= 40 行；可机械化进仓内检查器的条目落地后立刻出栈，满额强制一进一出。
