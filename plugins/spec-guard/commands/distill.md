---
description: 查看或按预览确认管理本机反思沉淀轨迹账本（~/.spec-guard/pattern-journal/journal.json）：4+1 级分流、kb:save 联动与学习档案反哺
argument-hint: "<list|record|plan|mark-distilled|dismiss|remove|reset> [选项] [--confirm] [--json]"
allowed-tools: Bash
---

阶段交接、确认或停止前，读取并遵循 `spec-guard-ops` 的共享检查点规则；按实际路径预告下一步，已有授权不重复询问。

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
python3 -B "$ROOT/hooks/pattern_journal.py" list
```

本机沉淀轨迹账本存放在 `~/.spec-guard/pattern-journal/journal.json`（可用环境变量 `SPEC_GUARD_STATE_DIR` 覆盖），**不写入任何业务项目仓库**。除只读 `list` 与 `plan` 外，所有写操作默认只预览，取得用户明确确认后再追加 `--confirm` 原子写盘并读回核对：

```bash
python3 -B "$ROOT/hooks/pattern_journal.py" list [--status <all|candidate|distilled|dismissed>] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" plan [--id <id>] [--level <kb|sop|skill|script|mcp-proposal>] [--summary <摘要>] [--host <claude|codex|agy|auto>] [--project <路径>] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" record --id <id> --signal <repeat|workaround|correction> --summary <摘要> --trigger <词1> [--level <kb|sop|skill|script|mcp-proposal>] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" mark-distilled --id <id> --level <kb|sop|skill|script|mcp-proposal> [--artifact <引用>] [--register-tool --domain <域> --kind <cli|skill|mcp|plugin> --tool <工具> [--tool-id <tid>] [--trigger <词>] [--note <说明>]] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" dismiss --id <id> [--days <0..365>] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" remove --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" reset [--confirm] [--json]
```

说明：
- `plan` 未传 `--level` 时仅输出 4+1 分级表供 AI 与用户选型，不做关键词猜级；`kb` 级先只读探测 `kb` 插件三态（已启用转交 `kb:save`，禁用/未装出 Markdown 草稿且不建第二套库）；`mcp-proposal` 仅输出立项草稿。
- `mark-distilled --register-tool --confirm` 先写 `learned-tools/tools.json`（受其容量上限保护）再写 `journal.json`，失败不污染账本且同 ID 重试保持幂等。
- 严禁不经用户确认传 `--confirm` 或在业务仓库内写入本机状态。
