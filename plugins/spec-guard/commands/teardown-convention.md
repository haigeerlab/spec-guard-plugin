---
description: 从当前项目移除 spec-guard 的约定（保留你的 spec 和 plan 内容）
argument-hint: "[--host=claude|--host=codex|--host=agy] [--dry-run] [--keep-state] [--accept-removals]"
allowed-tools: Bash
---

移除本项目的 spec-guard 约定。先预览将改动的内容，说明会发生什么；
**只有用户看过预览并明确确认，才能实际拆除**。

## 执行

**每次都先运行 `--dry-run`，原样展示预览**。这是插件里唯一会删除受管声明块或停用配置的操作；不要自行模拟脚本行为。若用户已带 `--dry-run`，直接用原参数运行脚本，只展示预览并停止，不重复追加该选项。否则用原参数加 `--dry-run` 预览，并记下本次解析出的目标项目路径 `PREVIEWED_PROJECT`。以下命令仅用于**原参数未含 `--dry-run`**的情况：

```bash
FROM="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PREVIEWED_PROJECT="$(python3 -B "${CLAUDE_PLUGIN_ROOT}/hooks/project_link.py" follow --from "$FROM" --session "${CLAUDE_CODE_SESSION_ID:-}")" || exit 2
CLAUDE_PROJECT_DIR="$PREVIEWED_PROJECT" bash "${CLAUDE_PLUGIN_ROOT}/hooks/teardown-convention.sh" $ARGUMENTS --dry-run
```

有项目指向时 `follow` 会跟随到被指向的项目：stderr 出现「本次操作的是被指向的项目」时，回复用户时照原文转述这一句；它退出 2 时照原文报告诊断，不要改用会话目录重试。

预览失败时停止，不执行拆除。用户看过具体预览并明确确认后，先核对当前解析的项目路径仍等于 `PREVIEWED_PROJECT`（若指向已变化则停止执行，先对新目标重新 `--dry-run` 预览并重新取得确认），再用相同的原参数去掉 `--dry-run` 执行一次，再原样转述脚本输出：

```bash
CURRENT_PROJECT="$(python3 -B "${CLAUDE_PLUGIN_ROOT}/hooks/project_link.py" follow --from "$FROM" --session "${CLAUDE_CODE_SESSION_ID:-}")" || exit 2
[ "$CURRENT_PROJECT" = "$PREVIEWED_PROJECT" ] || { echo "项目指向已从 ${PREVIEWED_PROJECT} 变更为 ${CURRENT_PROJECT}；请先对新目标重新预览并确认后再执行。" >&2; exit 2; }
CLAUDE_PROJECT_DIR="$PREVIEWED_PROJECT" bash "${CLAUDE_PLUGIN_ROOT}/hooks/teardown-convention.sh" $ARGUMENTS
```

## 它做什么

| 动作 | 说明 |
|---|---|
| 纯配置项目（`.agent/config.json` 含 `workflow=strict|lite`） | 原子将 `"workflow"` 设为 `"off"`，保留 `spec/`、`tasks/` 与 `.agent/state.json` 原名；若含 `AGENTS.md` 瘦指针块（`<!-- BEGIN:spec-guard -->`）一并移除 |
| 历史声明块项目（`CLAUDE.md` / `AGENTS.md`） | 删受管 `BEGIN`/`END` 标记间内容（标记外正文不动，回收安装时追加的单个边界分隔空行；原文件若无末尾换行，拆除后保留规范的末尾换行；本地段内容留在原位置）；无 active `workflow` 时把 `.agent/state.json` 改名为 `.agent/state.json.disabled` |
| 实际跑一遍 `phase-guard.sh` 验证 | 确认形态 B Hook 已静默（不注入任何内容） |

块内本地段（独占一行的 `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->` 之间）的行留在块原来的位置，只去掉这两行标记，不需要任何参数。块里本地段以外、又不属于现行模板、瘦指针或派活规则段的行，预览会逐行列出 `will remove:` 并标 `[needs --accept-removals]`，真正拆除会拒绝（退出 1），原样转述这些行并等待用户移进本地段或明确确认加 `--accept-removals`。

**不碰**：`spec/`、`tasks/` 里的内容（那是用户的规格和计划），以及远端 Issue 与本地事项账本。
`--keep-state` 保留 `workflow` / `state.json` 不停用（仅移除约定块时用）。退出码 2 表示本项目未启用约定。
