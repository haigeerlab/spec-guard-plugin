---
name: spec-guard-ops
description: 在 Codex 与 Antigravity (AGY) 等无斜杠命令的宿主中运行 Spec Guard 本地多模块约定（setup/teardown/phase/verify/config/map）与轻量状态 CLI。
---

阶段交接、确认或停止前，遵循[共享检查点规则](../../references/workflow-checkpoints.md)与[详表](../../references/spec-guard-ops-details.md)。

## 解析环境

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
PROJECT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
```

AGY 兜底：若 `PLUGIN_ROOT` 缺失或未指向本插件，先按 `agy plugin list --json` 导出或回退 `~/.gemini/config/plugins/spec-guard`。

## 轻量模式与多工作区 CLI

```bash
python3 -B "$ROOT/hooks/lite_cli.py" status --project "$PROJECT" --json
python3 -B "$ROOT/hooks/lite_cli.py" delivery-check --project "$PROJECT" --base main [--scope module|milestone|final] --json
```

## setup / teardown

先 `--dry-run` 预览，用户确认后去掉 `--dry-run`（参数：`local`、`--host=claude|--host=codex|--host=agy`、`--lite`、`--with-md`、`--replace`、`--accept-removals`、`--keep-state`）：

```bash
CLAUDE_PROJECT_DIR="$PROJECT" bash "$ROOT/hooks/setup-convention.sh" --host=codex --lite --dry-run
CLAUDE_PROJECT_DIR="$PROJECT" bash "$ROOT/hooks/teardown-convention.sh" --host=codex --dry-run
CLAUDE_PROJECT_DIR="$PROJECT" bash "$ROOT/hooks/teardown-convention.sh" --host=codex
```

## phase / verify / map / config

```bash
SPEC_GUARD_HOST=codex CLAUDE_PROJECT_DIR="$PROJECT" bash "$ROOT/hooks/phase-guard.sh"
CLAUDE_PROJECT_DIR="$PROJECT" bash "$ROOT/hooks/verify-artifacts.sh"
python3 -B "$ROOT/hooks/map_view.py" --project "$PROJECT" [--all] [--json]
python3 -B "$ROOT/hooks/project_config.py" show --project "$PROJECT"
python3 -B "$ROOT/hooks/project_config.py" set --project "$PROJECT" --key workflow --value lite [--module <id>] --confirm
python3 -B "$ROOT/hooks/project_config.py" unset --project "$PROJECT" --key reviewCadence [--module <id>] --confirm
python3 -B "$ROOT/hooks/project_config.py" narrow --project "$PROJECT" --source autopilot --reason "<原因>" [--module <id>] --confirm
```
