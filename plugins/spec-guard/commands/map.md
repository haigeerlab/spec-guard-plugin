---
description: 只读的模块进度表：按开发顺序看每个模块的状态、进度与关键卡点；可输出 JSON
argument-hint: "[--all] [--json]"
allowed-tools: Bash
---

阶段交接、确认或停止前，读取并遵循 `spec-guard-ops` 的共享检查点规则；按实际路径预告下一步，已有授权不重复询问。

只读：读能力图、各模块的 Spec／Plan／todo、`.agent/state.json` 与本地 git 引用，不写文件、不联网、不 fetch。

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
python3 -B "$ROOT/hooks/map_view.py" --project "$PROJECT" $ARGUMENTS
```

**把表格原样给用户**（它本身就是给人看的），不要改写成段落或另做总结；用户问到某一行再解释。

- 表头：合计、下一个 `gate`、还没合进主线与还没推送的提交数（"判断不了"表示没有远端或上游，不是 0）。
- 状态：✅ 已完成；🔨 进行中（写 Spec／写 Plan／已勾数/总数）；🟢 可以开始（只表示依赖都已完成）；○ 未就绪：缺哪个依赖。
- 进行中一格带"距今多久"（上次勾选多久前），取自已提交的 git 历史；工作区比 HEAD 多勾了几项时，再加"N 项勾选未提交（最后一次提交多久前）"。JSON 里对应 `uncommittedTicks`、`startedAt`、`head.committedAt`、`reviewCadence`、`gates`（todo 里 `gate` 检查点总数与已勾数）和 `takeover`。
- 只剩延期项（`- [ ] 延期：<事项>；恢复条件：<条件>`）的模块显示「✅ 已完成（延期 n）」且不折叠，下游照常可以开始；表后「延期项：」一节逐条列出模块、事项与恢复条件。JSON 里是每个模块的 `deferred` 与顶层 `deferredTotal`。
- 已完成与未就绪的模块默认折叠；`--all` 全部展开。
- `--json` 给全量、不折叠的机器可读结果（`schemaVersion` 1，契约见插件根目录 `interface.json`），供其他插件读取；给用户看时用表格。
- 退出码：3 表示这个项目没有能力图（没启用多模块约定），4 表示能力图或模块文件读不出（先跑 `/spec-guard:verify-artifacts`），2 是参数或项目路径错误。
