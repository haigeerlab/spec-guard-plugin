---
description: 将旧版 CLAUDE.md / AGENTS.md 受管约定块无损迁移为纯 .agent/config.json 模式并清理退役键
argument-hint: "[--dry-run] [--confirm] [--accept-removals] [--json]"
allowed-tools: Bash
---

阶段交接、确认或停止前，读取并遵循 `spec-guard-ops` 的共享检查点规则；按实际路径预告下一步，已有授权不重复询问。

默认只做预览，绝不直接写入；先定位插件与项目根目录并预览：

```bash
ROOT="${CLAUDE_PLUGIN_ROOT}"
[ -n "$ROOT" ] || ROOT="${PLUGIN_ROOT:-}"
WHY="宿主没有把插件根目录代入命令，环境里也没有 CLAUDE_PLUGIN_ROOT 或 PLUGIN_ROOT"
if [ -z "$ROOT" ]; then
  if ! command -v codex >/dev/null 2>&1; then
    WHY="${WHY}；也没有 codex 可查询"
  else
    LIST="$(codex plugin list --available --json 2>/dev/null)"; RC=$?
    ROOT="$(printf '%s' "$LIST" | python3 -c '
import json, sys
try:
    plugins = json.load(sys.stdin).get("installed", [])
except (AttributeError, TypeError, ValueError):
    sys.exit(3)
for plugin in plugins:
    if isinstance(plugin, dict) and plugin.get("name") == "spec-guard" and plugin.get("installed") and plugin.get("enabled"):
        source = plugin.get("source")
        path = source.get("path") if isinstance(source, dict) else None
        if isinstance(path, str) and path:
            print(path)
            sys.exit(0)
sys.exit(4)
')"
    case $? in
      0) ;;
      4) WHY="${WHY}；codex plugin list 没有列出已启用且带路径的 spec-guard" ;;
      *) WHY="${WHY}；codex plugin list 查询失败（退出码 ${RC}）或输出无法解析" ;;
    esac
  fi
fi
[ -n "$ROOT" ] || { echo "spec-guard 无法定位插件根目录：${WHY}。这是定位失败，不代表插件未安装。" >&2; exit 2; }
[ -d "$ROOT" ] || { echo "spec-guard 插件根目录不存在：${ROOT}（插件可能刚更新或被移除，重开会话后再试）。" >&2; exit 2; }
FROM="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
PROJECT="$(python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CLAUDE_CODE_SESSION_ID:-}")" || exit 2
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --dry-run
# 如需只读 JSON 预览，附加 --json：
# python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --dry-run --json
```

有项目指向时 `follow` 会跟随到被指向的项目：stderr 出现「本次操作的是被指向的项目」时，回复用户时照原文转述这一句；它退出 2 时照原文报告诊断，不要改用会话目录重试。

原样转述预览输出，说明将移除哪些旧声明块、是否保留了 `<!-- BEGIN:spec-guard-local -->` 本地自定义行、是否为 `.agent/config.json` 补齐 `workflow` 以及是否清除退役键 `autonomyTier` / `moduleAutonomy`；**1 字节不碰 `spec/`、`tasks/` 与 `.agent/state.json`**。

若预览列出 `[needs --accept-removals]` / 需要 `--accept-removals` 的非模板行，先让用户决定移出或确认删除；只有在用户看过预览并明确同意后，才加 `--confirm` 执行落盘（需要 JSON 输出时可附加 `--json`）：

```bash
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --confirm
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --confirm --json
```

若用户明确确认删除预览列出的非模板行，再附加 `--accept-removals`：

```bash
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --confirm --accept-removals
```
