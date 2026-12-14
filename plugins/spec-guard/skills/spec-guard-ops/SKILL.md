---
name: spec-guard-ops
description: 在 Codex 与 Antigravity (AGY) 等无斜杠命令的宿主中运行 Spec Guard 的本地约定（setup/teardown/phase/verify/config/map/review-mark/add-module/proposal 等）、只读验证和文档／历史工具。
---

阶段交接、确认或停止前，读取并遵循[共享检查点规则](../../references/workflow-checkpoints.md)；按实际路径预告下一步，已有授权不重复询问。详细参数与边界说明见[spec-guard-ops 详表](../../references/spec-guard-ops-details.md)。

本 skill 不接管远端 tracker。GitHub/GitLab 的旧任务投影、选择、绑定和交付流程已退役；
不得从 `.agent/state.json` 恢复它们，也不得创建或修改远端对象。

## 解析环境

与命令共用同一段规范引导：Claude 加载时代入 `${CLAUDE_PLUGIN_ROOT}`，Codex 依次回退到 `PLUGIN_ROOT` 与已启用的
插件列表。不猜测缓存版本：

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
FROM="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
PROJECT="$(python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CODEX_THREAD_ID:-}")" || exit 2
```

### Antigravity (AGY) 环境说明

AGY 的 `run_command` 可能不注入 `PLUGIN_ROOT`，或预置为其他已装插件目录。在 AGY 中运行上述引导或 `$ROOT/hooks/...` 脚本前，先按以下方式校验并导出 `PLUGIN_ROOT`（忽略非本插件目录，优先命中 AGY 安装目录）：

```bash
if [ ! -f "${PLUGIN_ROOT:-}/hooks/phase-guard.sh" ]; then
  PLUGIN_ROOT="$(agy plugin list --json 2>/dev/null | python3 -c 'import json,sys; rows=json.load(sys.stdin); print(next((r["path"] for r in rows if isinstance(r,dict) and r.get("name")=="spec-guard" and r.get("enabled") and isinstance(r.get("path"),str)), ""))' 2>/dev/null || true)"
  [ -f "${PLUGIN_ROOT:-}/hooks/phase-guard.sh" ] || PLUGIN_ROOT="$HOME/.gemini/config/plugins/spec-guard"
  export PLUGIN_ROOT
fi
```

这段以退出码 2 停下时，按它给出的原因转述：插件根目录定位失败不代表插件未安装；`follow` 报的是项目指向失效，不要改用会话目录重试。
`$FROM` 是会话目录，`$PROJECT` 是要操作的项目：会话目录有指向（`.agent/spec-guard-link.json`）时 `follow` 跟随到被指向的项目，
stderr 写明「本次操作的是被指向的项目」，回复用户时照原文转述这一句。下面各节的命令都用 `$PROJECT`。

### 极简无阻塞模式（`workflow: lite`）与多工作区 CLI

可在 `.agent/config.json` 设置 `"workflow": "lite"`，保留能力图、`spec/<id>.md` 与 `tasks/<id>/todo.md` 断点续跑资产的同时将所有中间批准/里程碑停点降级为非阻塞留痕（默认 `"strict"` 保持原有严格行为不变）。多目录统筹场景下不依赖单 `cwd` Hook，直接用显式 `--project` 查询状态与 5 层交付资产对照：

```bash
python3 -B "$ROOT/hooks/lite_cli.py" status --project "$PROJECT" --json
python3 -B "$ROOT/hooks/lite_cli.py" delivery-check --project "$PROJECT" --json
```

## setup

只安装本地多模块目录约定；默认写入 `.agent/config.json`（`"workflow": "strict"`，传 `--lite` 写 `"lite"`）、按需建 `spec/` 与 `tasks/` 与 `.agent/state.json`，**不改写 `CLAUDE.md` / `AGENTS.md`，也不预拷贝空白 `spec/CAPABILITY-MAP.md`**（从干净 `IDLE` 起步）；先用 `--dry-run` 预览，用户确认后去掉 `--dry-run`。仅显式加 `--with-md` 时才写入 4 行中性瘦指针块（`<!-- BEGIN:spec-guard -->`）；AGY 宿主可用 `--host=agy`：

```bash
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/setup-convention.sh" local --host=codex --dry-run
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/setup-convention.sh" local --host=agy --lite --dry-run
```

可选参数：`--with-md`（追加 `AGENTS.md` 瘦指针，不能与 `--replace` 混用）、`--lite`（初始化为无阻塞 `workflow=lite`）。已有声明块要迁移到纯配置模式请优先用下面 `migrate` 一节；仍需就地升级老块时追加 `--replace`（只替换已有块、从不新建；原样转述差异）。块内 `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->` 之间的本地段原样保留；非本地段/模板行标 `[needs --accept-removals]`，由用户决定移进本地段或同意删除后追加 `--accept-removals`；仅空白或折行差异汇总为 `will adjust whitespace or line wrapping: N paragraph(s)`，不需要 `--accept-removals`。`--dispatch`／`--no-dispatch` 已退役（退出 2）；遗留 `.agent/state.json.disabled` 时拒绝新建。

## teardown

移除约定前先确认用户真的要移除，说明会停用纯配置接入（把 `.agent/config.json` 的 `workflow` 设为 `"off"`，保留 `spec/`、`tasks/` 与 `.agent/state.json`）或移除 `AGENTS.md` 里瘦指针/旧声明块（标记外不动；本地段内容保留且去掉标记；非模板手写行需 `--accept-removals`），并在纯旧式项目中将 `.agent/state.json` 改名为 `.agent/state.json.disabled`，随后实际跑 `phase-guard.sh` 验证。不碰 `spec/`、`tasks/`、远端 Issue 与本地事项账本。先 `--dry-run` 预览，原样转述输出：

```bash
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex --dry-run
```

用户明确确认后去掉 `--dry-run` 再运行（AGY 可用 `--host=agy`）：

```bash
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex
```

仅用户明确要求保留激活信号（仅移除块）时加 `--keep-state`；退出码 2 表示未启用约定。

## migrate

将历史 `CLAUDE.md` / `AGENTS.md` 受管声明块无损迁移为纯 `.agent/config.json` 模式并清理退役键（`autonomyTier`、`moduleAutonomy`）；默认只预览，确认后加 `--confirm` 落盘，保留 `<!-- BEGIN:spec-guard-local -->` 本地自定义行，**绝不触碰 `spec/`、`tasks/` 与 `.agent/state.json`**：

```bash
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --dry-run
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --confirm
python3 -B "$ROOT/hooks/migrate_convention.py" --project "$PROJECT" --confirm --accept-removals --json
```

预览列出需要 `--accept-removals` 的非模板行时，停下让用户移入本地段或明确同意删除后才附加 `--accept-removals --confirm`。

## phase and verify

两者均为只读（AGY 中可将 `SPEC_GUARD_HOST` 设为 `agy`）：

```bash
SPEC_GUARD_HOST=codex CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/phase-guard.sh"
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/verify-artifacts.sh"
```

`SPEC_GUARD_HOST=codex`／`agy` 让 phase 的命令提示用对应宿主写法；不带它且带 `CLAUDE_PROJECT_DIR` 的手动运行会按 Claude Code 输出。激活信号为 `CLAUDE.md`／`AGENTS.md` 声明块，或含 `activeModule` 的 `.agent/state.json`；其中的 `tracker` 字段已退役，不再读取或抑制提醒。

## cost report

只读的模块成本与返工报告（Claude 侧 `/spec-guard:cost-report`）：

```bash
python3 -B "$ROOT/hooks/module_cost_report.py" --project "$PROJECT" <module-id> [更多模块] [--prices <价格文件>] [--json]
```

原样转述输出与「无法统计的部分」。退出码 2 是「无法归属」（todo.md 无提交历史）；缺价标「未定价」，不替用户补价格。

## map

只读的模块进度表（Claude 侧 `/spec-guard:map`）：

```bash
python3 -B "$ROOT/hooks/map_view.py" --project "$PROJECT" [--all] [--json]
```

把表格原样给用户，不改写成段落。默认折叠已完成与未就绪，`--all` 全展开，`--json` 给全量机器可读视图。退出码 3 缺能力图，4 读不出，2 参数错误；只报事实，详细字段见详表。

## tracker default

项目默认事项后端存在 `.agent/tracker.json`（只读查看）：

```bash
python3 -B "$ROOT/hooks/tracker_default.py" show --project "$PROJECT" --format json
```

`absent` 不是错误，`invalid` 照实报告，绝不猜测默认值。默认值只预填预览，外部写入仍逐次授权。设置先预览，确认后加 `--confirm`：

```bash
python3 -B "$ROOT/hooks/tracker_default.py" set --project "$PROJECT" --backend github --host github.com --repo owner/name
python3 -B "$ROOT/hooks/tracker_default.py" set --project "$PROJECT" --backend gitlab --host gitlab.example.com --project-id 17
python3 -B "$ROOT/hooks/tracker_default.py" set --project "$PROJECT" --backend local --project-id 01XXXXXXXXXXXXXXXXXXXXXXXX
```

## config

项目配置（Claude 侧 `/spec-guard:config`）存在 `.agent/config.json`，只读汇总：

```bash
python3 -B "$ROOT/hooks/project_config.py" show --project "$PROJECT"
```

`show` 末尾列出本机状态根目录与旧回退位置，照实转述，不建议删除。

- `artifactLanguage`：`zh-CN` 等；仅 `zh-CN` 时阶段提示也用中文。
- `reviewCadence`：`separate`（默认）或 `combined`。
- `moduleConcurrency`：`off`（默认）或 `on`；不控制协调会话（协调会话由 module-crew 的 `coordinator up` 开启）。0.67.1 及更早版本会整份判无效。
- `takeover`：`none`（默认）、`design`、`merge`、`autopilot` 或自定义对象 `{"design","merge","release"}`；旧值只读不写，写入需用户原话。
- `moduleTakeover`：按模块覆盖；`set --key moduleTakeover --module <id> --value <值>`／`unset`。
- 出事收窄：`project_config.py narrow --source <autopilot|module-crew|user> --reason <一行> [--module <id>] [--confirm]`。
- 接管模块越界检查：`module_scope.py check --module <id> --format json`。
- `autonomyTier`、`moduleAutonomy`：已退役，只可 `unset`（或用 `hooks/migrate_convention.py` 一键清理）。
- `workflow`：`off`（停用形态 B 注入，覆盖历史块与 `state.json`）、`strict`（默认）或 `lite`（无阻塞轻量模式）；轻量状态快照与交付检查：`python3 -B "$ROOT/hooks/lite_cli.py" status --project "$PROJECT" --json`、`python3 -B "$ROOT/hooks/lite_cli.py" delivery-check --project "$PROJECT" --base main --json`。
- `skillBridge`：`auto`（默认，形态 A Spot + 形态 B Pipeline）、`pipeline-only` 或 `off`；环境变量 `SPEC_GUARD_SKILL_BRIDGE` 优先。
- `reuseMap`：`on`（默认，在 `NEEDS_DESIGN` / `BUILDING` 状态切换后的完整提示末尾延迟附带只读代码库复用地图）或 `off`（停用扫描与注入）。

设置或取消先预览，确认后才加 `--confirm`（详细规则与兼容性见详表）：

```bash
python3 -B "$ROOT/hooks/project_config.py" set --project "$PROJECT" --key artifactLanguage --value zh-CN
python3 -B "$ROOT/hooks/project_config.py" unset --project "$PROJECT" --key reviewCadence
```

## module-suspend

挂起等待外部条件的已开工模块（Claude 侧 `/spec-guard:module-suspend`）；默认预览，确认后加 `--confirm`：

```bash
python3 -B "$ROOT/hooks/module_suspend.py" --project "$PROJECT" --suspend <module-id> [--reason "<一行>"]
python3 -B "$ROOT/hooks/module_suspend.py" --project "$PROJECT" --resume <module-id> --confirm
```

仅能挂起有 Plan、todo 且至少一项未勾选的模块；恢复不改 `.agent/state.json`。

## link-project

会话目录非项目目录时写 `.agent/spec-guard-link.json`（Claude 侧 `/spec-guard:link-project`）。不带 `--session` 为目录级；多会话共用同目录时传 `--session "$CODEX_THREAD_ID"`。本节用会话目录 `$FROM`、不经 `follow`：

```bash
python3 -B "$ROOT/hooks/project_link.py" show --from "$FROM"
python3 -B "$ROOT/hooks/project_link.py" set --from "$FROM" --project <项目路径>
python3 -B "$ROOT/hooks/project_link.py" set --from "$FROM" --project <项目路径> --confirm
python3 -B "$ROOT/hooks/project_link.py" unset --from "$FROM" --confirm
```

先预览并由用户确认后加 `--confirm`；含本机路径时勿入库。

## review-mark

记录模块 Spec 或 Plan 的批准状态（Claude 侧 `/spec-guard:review-mark`）；默认只预览，确认后加 `--confirm`：

```bash
python3 -B "$ROOT/hooks/review_mark.py" --project "$PROJECT" --module <module-id> --target <spec|plan|both> --state <pending|approved>
python3 -B "$ROOT/hooks/review_mark.py" --project "$PROJECT" --module <module-id> --target spec --state approved --confirm
```

- 接管或验收记录：`--state codex-approved|codex-reviewed --review <文件>`；总体技术方案用 `--target overall --state approved`。
- 需求与技术方案一轮审查：`--target <spec|design> --state host-reviewed --blocking <阻断数>` 或 `--state no-reviewer --reason "<一行原因>"`。

交审时在正文按与 session-protocol 契约一致的交审小项写全（Spec：目标、边界（总是做、先问、不做三档）、要你确认的假设、验收标准、未决问题与附加项文档建议；Plan：架构决定、分几步、会改哪些文件、风险、中途会停下来问你的地方、未决问题），后附“注意：”与“批了会怎样：”，推荐答复放进可复制代码块、一块只答一件事（如“批准”或“批准；Q1 A”，“继续”不会被记为批准）；所装协作插件对在哪里答复另有规定时，以所装协作插件的规定为准，复制块按它的规定放或不放。`approved` 只在用户明确批准后写（未装协作插件时只认当前对话里的明确批准）；Spec 修订需复审或 `--target both` 随 Plan 一起批。

## milestone-mark

用户判定用法草案里程碑通过后记下确认（Claude 侧 `/spec-guard:milestone-mark`）；先按规则跑典型用法摆证据，用户明确判定通过后才 `--confirm`：

```bash
python3 -B "$ROOT/hooks/milestone_mark.py" --project "$PROJECT" --draft spec/usage/<需求>.md --milestone M<n>
python3 -B "$ROOT/hooks/milestone_mark.py" --project "$PROJECT" --draft spec/usage/<需求>.md --milestone M<n> --confirm
```

## checkout-role

`moduleConcurrency` 为 `on` 时标记当前 checkout 角色（Claude 侧 `/spec-guard:checkout-role`）；默认预览，确认后加 `--confirm`：

```bash
python3 -B "$ROOT/hooks/checkout_role.py" show --project "$PROJECT"
python3 -B "$ROOT/hooks/checkout_role.py" set --module <module-id> --project "$PROJECT"
python3 -B "$ROOT/hooks/checkout_role.py" set --coordinator --project "$PROJECT"
python3 -B "$ROOT/hooks/checkout_role.py" clear --project "$PROJECT"
```

## add-module

先判断是不是该开新模块（返工在原模块 `todo.md`/`plan.md` 追加，不新增行为先并入相邻模块）。只在模块检查点使用；若为新提出且未确认的需求，先按共享检查点规则「需求确认」总结并问用户是否说完（单模块需求同一轮附能力图新行预览），再根据用户给的需求上下文提出 id、responsibility、depends-on 与 anchor。当前模块做到一半时需明确 `--interrupt` 插队并由用户确认。

先预览，用户明确确认后加 `--confirm`（参数任一修改均须重新预览）：

```bash
python3 -B "$ROOT/hooks/module-insert.py" --project "$PROJECT" \
  --id <id> --responsibility "<responsibility>" --depends-on <a,b|—> --anchor <after:<id>|end>
```

一次插入 2 个及以上模块后，用 `spec-guard-ops` 的 config 看 `moduleConcurrency`，为 `on` 时按「批量插入之后」评估。只写 `spec/CAPABILITY-MAP.md`。

从已接受的 Proposal 晋级（先预览后 `--confirm`）：

```bash
python3 -B "$ROOT/hooks/module-insert.py" --project "$PROJECT" \
  --proposal <id> --platform <github|gitlab> --target <target>
```

## documentation

文档基线、影响和验证（只读）；项目有基线时，最终验收前跑核验并写入验收结果，确认后才改基线、Spec 或 Plan：

```bash
python3 -B "$ROOT/hooks/documentation_baseline.py" --project "$PROJECT" --format json
python3 -B "$ROOT/hooks/documentation_impact.py" --project "$PROJECT" --module <module-id> --format json
python3 -B "$ROOT/hooks/documentation_verification.py" --project "$PROJECT" --module <module-id> --format json
```

## proposal

Proposal 的审查、预检、证明均为只读；只有「收尾」在用户针对这一条 Proposal 明确同意后写收尾记录、改阶段并关闭事项。按需运行：

```bash
python3 -B "$ROOT/hooks/proposal_review.py" --project "$PROJECT" \
  --proposal-id <id> --platform <github|gitlab> --target <target> [--host <host>]
python3 -B "$ROOT/hooks/proposal_promotion_proof.py" --project "$PROJECT" \
  --proposal-id <id> --platform <github|gitlab> --target <target> [--host <host>] [--prove]
python3 -B "$ROOT/hooks/proposal_submit.py" --project "$PROJECT" \
  --draft spec/proposals/<id>.md --platform <github|gitlab>
```

`proposal_submit.py` 先预览 diff、revision 与 baseline，确认后加 `--confirm` 只重写草稿。

### 收尾（第四步的后半段）

同一次运行内证明为 `proved` 后，先预览并原样转述结果（含 backend、精确目标、`revision`、事项编号、`promotionCommit` 与收尾记录全文），取得该条 Proposal 的明确同意后才 `--confirm` 关闭：

```bash
python3 -B "$ROOT/hooks/proposal_closeout.py" preview --project "$PROJECT" \
  --proposal-id <id> --backend <local|github|gitlab> --target <target> --output <preview.json>
python3 -B "$ROOT/hooks/proposal_closeout.py" close --project "$PROJECT" --preview <preview.json> --confirm
python3 -B "$ROOT/hooks/proposal_closeout.py" scan --project "$PROJECT" --backend <local|github|gitlab> --target <target>
```

## history

能力历史仅用于未迁完的旧布局项目（Claude 侧 `/spec-guard:history-integrity`），均为只读：

```bash
/bin/bash "$ROOT/hooks/verify-history.sh" "$PROJECT"
python3 "$ROOT/hooks/history-migration.py" preview "$PROJECT"
```

历史快照与旧 state 是证据，不是恢复旧 tracker 工作流的授权。

## learned-tools

管理本机学习档案（`~/.spec-guard/learned-tools/tools.json`，不写入业务仓库，兼容 Claude 侧 `/spec-guard:learned-tools`）：`list` 与 `audit` 为只读；其余操作默认仅预览，取得用户确认后再加 `--confirm` 原子写盘并读回核对（`prune --confirm` 须绑定预览 `--ids`，且绝不删磁盘上的用户资产）：

```bash
python3 -B "$ROOT/hooks/learned_tools.py" list [--status <all|adopted|dismissed>] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" adopt --id <id> --domain <domain> --kind <cli|skill|mcp|plugin> --tool <tool> --trigger <词> [--note <说明>] [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" dismiss --id <id> --domain <domain> --trigger <词> [--kind <cli|skill|mcp|plugin>] [--tool <tool>] [--days <0..365>] [--note <说明>] [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" remove --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" reset [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" touch --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" audit [--host <claude|codex|agy|auto>] [--project <路径>] [--stale-days <天数>] [--json]
python3 -B "$ROOT/hooks/learned_tools.py" prune [--category <missing-tool|stale|expired-dismiss|overlap>] [--ids <id1,id2>] [--stale-days <天数>] [--host <claude|codex|agy|auto>] [--project <路径>] [--confirm] [--json]
```

## distill

管理本机沉淀轨迹账本与 4+1 级分流（`~/.spec-guard/pattern-journal/journal.json`，不写入业务仓库，兼容 Claude 侧 `/spec-guard:distill`）：`list` 与 `plan` 只读；其余写入操作默认仅预览，经用户明确确认后再追加 `--confirm`：

```bash
python3 -B "$ROOT/hooks/pattern_journal.py" list [--status <all|candidate|distilled|dismissed>] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" plan [--id <id>] [--level <kb|sop|skill|script|mcp-proposal>] [--summary <摘要>] [--host <claude|codex|agy|auto>] [--project <路径>] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" record --id <id> --signal <repeat|workaround|correction> --summary <摘要> --trigger <词> [--level <kb|sop|skill|script|mcp-proposal>] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" mark-distilled --id <id> --level <kb|sop|skill|script|mcp-proposal> [--artifact <引用>] [--register-tool --domain <域> --kind <cli|skill|mcp|plugin> --tool <工具> [--tool-id <tid>] [--trigger <词>] [--note <说明>]] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" dismiss --id <id> [--days <0..365>] [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" remove --id <id> [--confirm] [--json]
python3 -B "$ROOT/hooks/pattern_journal.py" reset [--confirm] [--json]
```
