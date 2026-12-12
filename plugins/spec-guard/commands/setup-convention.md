---
description: 在当前项目落地本地多 Spec 目录约定（默认纯 .agent/config.json 零 .md 接入）
argument-hint: "[local] [--host=claude|--host=codex|--host=agy] [--lite] [--with-md] [--dry-run] [--replace [--accept-removals]]"
allowed-tools: Bash
---

执行确定性安装脚本；它只支持本地文件式工作流，不会认证或访问远端 tracker。先预览：

```bash
FROM="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PROJECT="$(python3 -B "${CLAUDE_PLUGIN_ROOT}/hooks/project_link.py" follow --from "$FROM" --session "${CLAUDE_CODE_SESSION_ID:-}")" || exit 2
CLAUDE_PROJECT_DIR="$PROJECT" bash "${CLAUDE_PLUGIN_ROOT}/hooks/setup-convention.sh" $ARGUMENTS --dry-run
```

有项目指向时 `follow` 会跟随到被指向的项目：stderr 出现「本次操作的是被指向的项目」时，回复用户时照原文转述这一句；它退出 2 时照原文报告诊断，不要改用会话目录重试。

原样转述预览输出，并等待用户明确确认后，才去掉 `--dry-run` 再运行一次；用户参数里已有 `--dry-run` 时只预览。
缺省模式为纯 `.agent/config.json` 零 `.md` 接入：在 `.agent/config.json` 写入 `"workflow": "strict"`（传 `--lite` 时写 `"lite"`），仅当 `.agent/state.json` 不存在时创建，建 `spec/`、`tasks/`、`.agent/` 目录，**不再改写 `CLAUDE.md` / `AGENTS.md`，也不预拷贝空白 `spec/CAPABILITY-MAP.md`**（项目从干净 `IDLE` 起步）。
- 仅在用户显式要求在指令文件留入口指针时传 `--with-md`：在 `AGENTS.md` 追加 4 行中性瘦指针块（`<!-- BEGIN:spec-guard -->`）。
- 已有旧版 `CLAUDE.md` / `AGENTS.md` 受管声明块要迁移到纯配置模式时，推荐使用 `/spec-guard:migrate-convention`；仍需就地升级老块时使用 `--replace`。
`--replace` 仅替换已有受管声明块、从不新建（不能与 `--with-md` 或 `--lite` 混用）：目标文件里没有块时脚本退出 1、不改任何文件，并提示该在哪一侧运行（块在 `AGENTS.md` 时用 `/spec-guard:setup-convention --replace --host=codex`；两侧都没有块时去掉 `--replace` 新建纯配置约定），原样转述这一行；已有声明块的标记重复、缺失或顺序错误时，脚本拒绝并不改动任何文件。项目自己的规则写进块内的本地段：独占一行的 `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->` 之间的行在 `--replace` 后原样保留在新块末尾（本地段最多一个，标记无效时拒绝）。
`--replace --dry-run` 逐行列出 `will remove:` 与 `will add:`；要删除的行不在现行模板或已退役的派活规则段里时标着 `[needs --accept-removals]`，真正替换会拒绝并不改文件。原样转述这些行，让用户决定把它们移进本地段，还是明确同意删除后加 `--accept-removals` 重跑。
派活规则段已退役：`--dispatch`／`--no-dispatch` 会被拒绝（退出 2，不写文件）。旧块里还带着规则段（首行 `<!-- spec-guard: build-task-dispatch -->`）时，`--replace` 移除整段、不需要 `--accept-removals`，预览单列一行 `retired build-task-dispatch rule section will be removed`，转述时不要省略。
GitHub 与 GitLab tracker 模式已退役，脚本会拒绝它们且不写文件。
若 teardown 留有 `.agent/state.json.disabled`，setup 会在预览阶段拒绝新建空状态；确认要恢复时，先人工核对并将其改回 `.agent/state.json`。两个文件并存时也先人工核对，不自动选择副本。

成功后原样转述脚本输出，并提醒用户提交 `.agent/config.json`（及可选受影响的瘦指针/声明块）、`spec/`、`tasks/` 和 `.agent/state.json`。旧 remote tracker state 是历史记录，不得用本命令覆盖。
