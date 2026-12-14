---
description: 查看或按预览确认管理本机学习档案（~/.spec-guard/learned-tools/tools.json）：已采纳偏好、冷却记录与新陈代谢体检清理
argument-hint: "<list|adopt|dismiss|remove|reset|touch|audit|prune> [选项] [--confirm] [--json]"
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
python3 -B "$ROOT/hooks/learned_tools.py" list
```

本机学习档案存放在 `~/.spec-guard/learned-tools/tools.json`（可用环境变量 `SPEC_GUARD_STATE_DIR` 覆盖），**不写入任何业务项目仓库**。除只读 `list` 外，所有写操作（`adopt` / `dismiss` / `remove` / `reset`）默认只预览 diff，取得用户明确确认后再追加 `--confirm` 执行原子写与读回核对：

```bash
python3 -B "$ROOT/hooks/learned_tools.py" list [--status <all|adopted|dismissed>] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" adopt --id <id> --domain <domain> --kind <cli|skill|mcp|plugin> --tool <tool> --trigger <词1> [--trigger <词2>] [--note <说明>] [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" dismiss --id <id> --domain <domain> --trigger <词1> [--kind <cli|skill|mcp|plugin>] [--tool <tool>] [--days <0..365>] [--note <说明>] [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" remove --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" reset [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" touch --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" audit [--host <claude|codex|agy|auto>] [--project <路径>] [--stale-days <天数>] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" prune [--category <missing-tool|stale|expired-dismiss|overlap>] [--ids <id1,id2>] [--stale-days <天数>] [--host <claude|codex|agy|auto>] [--project <路径>] [--confirm] [--json]
```

说明：
- `--days 0` 表示永久忽略直至用 `remove` 取消，不传时默认冷却 30 天。
- `audit` 只读检查缺失工具、超期未使用（默认 `> 90` 天）、冷却过期及与官方插件/同域重复冲突；`prune --confirm` 必须显式绑定预览得到的 `--ids`，锁内重算跳过已转健康的条目，且绝不删除磁盘上的用户 Skill / 脚本 / 文档。
- 严禁不经用户确认传 `--confirm`，也严禁在业务仓库中写入本机档案。
