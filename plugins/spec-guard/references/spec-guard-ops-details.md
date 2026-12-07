# spec-guard-ops 详细参数与边界说明

本参考承接 `skills/spec-guard-ops/SKILL.md` 各节的详细字段、历史兼容与边界说明；日常入口与命令路由留在 `SKILL.md`。

## setup 与 teardown 细则

- `--replace` 只替换已有块、从不新建；`AGENTS.md` 没有块时脚本退出 1 且不改任何文件（块在 `CLAUDE.md` 时去掉 `--host=codex`／`--host=agy`，都没有时去掉 `--replace`）。
- 块内 `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->` 之间的本地段在 `--replace` 和 `teardown` 后原样保留（teardown 仅去掉本地段标记）；本地段以外不在模板里的行标 `[needs --accept-removals]`，需用户确认后追加 `--accept-removals`。
- 仅空白或折行差异汇总为 `will adjust whitespace or line wrapping: N paragraph(s)`，不需要 `--accept-removals`。
- 已退役的 `build-task-dispatch` 规则段：`--dispatch`／`--no-dispatch` 退出 2；旧块带它时 `--replace` 预览单列 `retired build-task-dispatch rule section will be removed` 并移除整段，不需要 `--accept-removals`。
- 遗留 `.agent/state.json` 是历史记录，不得用 setup 覆盖。teardown 默认将 `.agent/state.json` 改名为 `.agent/state.json.disabled` 以真正停用 hook，不碰 `spec/`、`tasks/`、远端 Issue 与本地事项账本；仅在用户明确要求零足迹模式时加 `--keep-state`。

## map 表格与 JSON 字段

- 表格按开发顺序列出状态（✅ 已完成／🔨 进行中／⏸ 挂起（原因）／⛔ 阻塞：等被挂起的模块／🟢 可以开始／○ 未就绪：缺哪个依赖）、Spec 与 Plan 的审查状态，表头给合计、关键卡点、待批准、下一个 gate 与未合入／未推送的提交数。
- 只剩延期项的模块显示「✅ 已完成（延期 n）」，表后「延期项：」列出恢复条件（JSON：`deferred`、`deferredTotal`）。
- 已完成与未就绪默认折叠，`--all` 全展开；`--json` 给全量不折叠结果（`schemaVersion` 1，契约见 `spec/map-view.md`）。
- 退出码：3 没有能力图，4 能力图或模块文件读不出，2 参数或路径错误。"阻塞"只指被挂起的模块挡住，不反映外部等待。
- 时间与提交字段取自已提交的 git 历史：`lastTickAt`、`suspendedAt`、`firstTickAt`、`tickCommits`、顶层 `history`、`uncommittedTicks`、`startedAt`、`head.committedAt`、顶层 `reviewCadence`、`gates`。只给事实，不判断算不算卡住。

## config 键与错误处理

- `artifactLanguage`：语言标签（如 `zh-CN`、`en`）；恰好为 `zh-CN` 时阶段提示也用中文。
- `reviewCadence`：`separate`（默认）或 `combined`。
- `moduleConcurrency`：`off`（默认）或 `on`，本身不开会话、不建 worktree，也不控制协调会话。0.67.1 及更早版本会把含此键的配置整份判为无效；0.84.0 起忽略不认识的键。
- `takeover`：预设 `none`（默认）、`design`、`merge`、`autopilot`（design=reviewer、merge=auto、release=auto-confirm），或自定义对象 `{"design","merge","release"}`（可带 `"preset"`）。需求确认与新流程 Plan 自动批准不可配。旧值（`plan` 读作 `none`、旧 `merge` 读作新 `merge`，`spec`/`plan` 对新流程不生效）只读不写（`set` 拒绝，`takeover-legacy`）；老流程仍按旧含义读，0.84.0～0.94.0 读到 `design` 只忽略此键。
- `moduleTakeover`：按模块覆写 `takeover`，任一条写错整个键失效。
- `narrow`：`project_config.py narrow --source <autopilot|module-crew|user> --reason <一行> [--module <id>] [--confirm]` 往严里收窄一格，记下 `takeoverNarrowed`；恢复时用 `set` 一次升一格。
- 越界检查：`module_scope.py check --module <id> --format json`（`--base` 可省，默认 Spec 首次提交的父提交）。
- 写入前预览，确认后加 `--confirm`。取值不合法、键不认识或只读键退出 2；文件结构损坏（读不了、JSON 坏、非对象、`version` 非 1）时全部按默认且拒绝写；单键错误仅该键失效；只有不认识键时 `check` 通过并提示 ignored。`show` 提示被 `.gitignore` 忽略时照实转述。

## link-project 与 module-suspend 细则

- `link-project`：不带 `--session` 为目录级指向；多会话共用同目录时传 `--session "$CODEX_THREAD_ID"`（Claude 传 `"$CLAUDE_CODE_SESSION_ID"`；AGY 可传会话 ID 或省略用目录级指向）。`set`/`unset` 拒绝时退出 2：项目不存在、未启用、会话目录已启用、目标即自身、格式无效或无指向文件。
- `module-suspend`：只能挂起有 Plan、todo 且至少一项未勾选的模块；`--reason` 为空、多行、含 `-->` 或超 120 字符时退出 2。挂起后询问是否设提醒，不从对话推断日期。

## review-mark 与 add-module 细则

- `review-mark`：`--target overall --state approved` 只认用户批准（`overall-user-only`）。新流程 normal/important 需求文档需先审一轮，否则 `approved` 拒绝（`requirement-unreviewed`）。
- 一次批准 Spec 与 Plan 或带着开工前 Spec 修订时用 `--target both`，预览给出相对批准基线的累计差异。退出 2 拒绝：不在能力图、文件缺失、标记无效、Spec 未单独批准时单独批 Plan。既有项目不补标记，补记需单独确认。
- `add-module`：当前模块做到一半时默认拒绝，仅在等外部条件插队时加 `--interrupt`。从已接受 Proposal 晋级使用 `--proposal <id> --platform <github|gitlab> --target <target>`，与 `--id` 等互斥；若本地能力图与 `baseCommit` 不一致按提示切分支；若 `spec/<id>.md` 已存在且已批则预览提示阶段为 `NEEDS_PLAN`。写入后按需出用法草案或评估 `moduleConcurrency`。

## proposal 与 history 细则

- `proposal_closeout.py`：完整契约见 `references/proposal-closeout.md`。`verified` 才算完成，`already-closed` 为正常重跑，`partial`/`unknown` 只读对账不重发，`conflict` 交人判断。不读模块 stage/todo，只处理 `accepted` 与 `promoted`。
- `history`：`verify-history.sh` 校验 SHA-256 并拒绝未登记历史目录，无账本报「未验证」并退出 0；`history-migration.py preview` 只读列出可导入证据与冲突，不提供审计、补正或实际导入。
