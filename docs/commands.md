# 命令参考

spec-guard 在 Claude Code 里以斜杠命令提供 6 条核心命令；Codex 与 Antigravity（AGY）通过 `spec-guard-ops` skill 调用同一组本地脚本，对照见文末的[命令对照](#命令对照)。

几条共同规则：

- **先预览，确认后才写。** 会写文件的命令默认只预览；看过预览、明确确认后才带 `--confirm` 或去掉 `--dry-run` 再跑一次。
- **原样转述。** 命令输出由 agent 原样转述给你，被拒绝时说明是哪条校验失败，不自行改参数重试。
- **定位失败不等于没安装。** 找不到插件根目录时，命令会说明是哪一步查询失败并退出 2。

## 约定与阶段

### `/spec-guard:setup-convention`

参数：`[local] [--host=claude|--host=codex|--host=agy] [--lite] [--with-md] [--dry-run] [--replace [--accept-removals]]`

在当前项目安装本地多模块约定：默认采用纯 `.agent/config.json` 零 `.md` 模式——写入 `"workflow": "strict"`（传 `--lite` 写 `"lite"`）、建 `spec/`、`tasks/`、`.agent/`、按需建 `.agent/state.json`，**不改写 `CLAUDE.md` / `AGENTS.md`，也不预拷贝空白 `spec/CAPABILITY-MAP.md`**（从干净 `IDLE` 起步）。

- 先 `--dry-run` 预览，确认后再正式运行。
- `--lite`：初始化为无阻塞轻量模式（`workflow: "lite"`）。
- `--with-md`：显式在 `AGENTS.md` 追加 4 行中性瘦指针块（`<!-- BEGIN:spec-guard -->`）。
- `--replace`：就地更新已有的 `CLAUDE.md` / `AGENTS.md` 受管声明块（只替换已有块、从不新建，保留 `spec-guard-local` 本地段）。
- 已有 `.agent/state.json.disabled` 时拒绝新建空状态，先人工核对后改回原名。

### `/spec-guard:teardown-convention`

参数：`[--host=claude|--host=codex|--host=agy] [--dry-run] [--keep-state] [--accept-removals]`

停用或移除约定，并实际验证阶段钩子不再注入；`spec/`、`tasks/` 原样保留。

- 每次先 `--dry-run` 预览。
- 纯配置项目（`.agent/config.json` 含 `workflow=strict|lite`）：将 `"workflow"` 原子改为 `"off"`（保留 `spec/`、`tasks/` 与 `.agent/state.json`），若存在 `AGENTS.md` 瘦指针块一并移除。
- 历史声明块项目：移除对应宿主（`CLAUDE.md` / `AGENTS.md`）约定块，保留本地段行；无 active `workflow` 时将 `.agent/state.json` 改名为 `state.json.disabled`。
- `--keep-state` 仅移除声明块、不关闭激活状态；退出码 2 表示未启用约定。

### `/spec-guard:phase`

查看当前阶段、当前模块、全局计数与建议的下一步，总是给完整内容。没有输出表示这个项目没装约定。

每轮自动注入的阶段提示平时只有一行：`spec-guard: <阶段> · <模块> · <未勾选数> · <分支>`，表示状态和上一次完整提示时相同。
新会话、压缩之后、读不到会话记录、状态变了、进入停点（`strict` 下的交审、`gate`、最终验收）那一轮，以及出诊断时，给完整内容。

| 阶段 | 含义 |
|---|---|
| `IDLE` | 还没有能力图 |
| `MAP_ONLY` | 新建的有效能力图，还没有模块 Spec 和任务 |
| `NEEDS_SPEC` | 当前模块缺 `spec/<id>.md` |
| `NEEDS_PLAN` | 当前模块有 Spec，缺 `tasks/<id>/plan.md` |
| `BUILDING` | 当前模块的 `todo.md` 还有未勾选项 |
| `MODULE_DONE` | `activeModule` 指向的模块已完成，但能力图里还有别的模块没完成 |
| `DONE` | 每个模块都有 Plan 且没有未勾选项 |
| `MAP_INVALID` | 能力图无法按严格规则解析 |
| `UNKNOWN` | 阶段无法计算（例如任务文件读不了） |

优先恢复 `.agent/state.json` 的有效 `activeModule`，再看未完成待办，最后按 Build order 选择待建设模块。
已清理任务的项目如果全图标记 `PASS`，只报告已有标记，不重做验收。已有模块 Spec 却没有活动指针、
状态或任务记录时，提示指定目标模块。以上提示不影响独立产物校验。其他可能出现的行：
`Location:`（分支与 worktree）、`Paused:`（插队时被暂停的模块）、`Project config`（配置无效或有键被忽略）。

### `/spec-guard:verify-artifacts`

校验已落地的产物，逐项给出 ✅／⚠️／❌：

| 检查 | 不通过时 |
|---|---|
| 能力图存在并通过严格解析（唯一模块表、Build order、依赖） | ❌（没有能力图只给 ⚠️） |
| `spec/` 下每个模块 Spec 都在能力图里 | ❌ |
| 项目根目录没有 `SPEC*.md` | ❌ |
| `.agent/config.json` 有效 | 文件无效 ❌；只有不认识的键 ⚠️（已忽略）；有已退役的 `autonomyTier`／`moduleAutonomy` ⚠️；`moduleTakeover` 里有能力图上没有的模块 ⚠️ |
| 有 Plan 没 todo 的模块 | ⚠️（按已完成计） |
| 正式延期写法（`延期：…；恢复条件：…`） | 格式不对或检查点延期 ❌；疑似自由文本延期 ⚠️ |
| 任务目录里 `plan.md`、`todo.md` 以外文件的未勾选项 | ⚠️（不计入阶段） |
| `state.json` 里残留已退役的 `tracker` 字段 | ⚠️ |

- ❌ 是问题，逐条说明原因和改法，确认后再改；⚠️ 只是提醒，不影响退出码。
- 退出码 2：项目目录无法进入。没有能力图只给 ⚠️。

### `/spec-guard:config`

查看或设置项目配置 `.agent/config.json`（入库，三宿主共用）：

| 键 | 取值 | 默认 |
|---|---|---|
| `artifactLanguage` | 语言标签，如 `zh-CN`、`en` | 未设置 |
| `reviewCadence` | `separate`／`combined` | `separate` |
| `moduleConcurrency` | `off`／`on` | `off` |
| `designReview` | `off`／`on` | `off`（兼容保留键） |
| `takeover` | 预设 `none`／`design`／`merge`／`autopilot`，或自定义三项（可带 `preset`） | `none` |
| `moduleTakeover` | 模块 id → 同 `takeover` 的值 | 未设置 |
| `takeoverNarrowed` | 系统托管的收窄记录（仅由 `narrow` 维护，不可直接 `set`/`unset`） | 未设置 |
| `projectSections` | 文档 → 追加章节名列表（兼容保留键） | 未设置 |
| `workflow` | `off`／`strict`／`lite` | `strict` |
| `skillBridge` | `auto`／`pipeline-only`／`off` | `auto`（已退役兼容保留） |
| `reuseMap` | `on`／`off` | `on` |

`workflow` 设为 `off` 时停用形态 B 注入（覆盖旧块与 `state.json`），设为 `lite` 时启用无阻塞轻量模式（跳过中间人工批准停点，多工作区与交付检查可用 `hooks/lite_cli.py` 的 `status` / `delivery-check` 子命令）；`strict` 保持完整门禁。`reuseMap`（默认 `on`）控制在 `BUILDING` 非停点且 `quiet-injection` 状态变更后的完整阶段提示末尾附带只读代码库复用地图。`takeover` / `moduleTakeover` 供 `autopilot` 读取；出事时 `autopilot` 可调用 `narrow` 往严里收一格并记下 `takeoverNarrowed`。

不带参数时 `show`；`set`／`unset` 先预览差异，`--confirm` 才写。取值不合法时退出 2、不写文件。

## 报告与多工作区 CLI

### `/spec-guard:map`

参数：`[--all] [--json]`

只读的模块进度表：按开发顺序列出每个模块的作用与状态（✅ 已完成、🔨 进行中、🟢 可以开始（依赖都已完成）、○ 未就绪：缺哪个依赖）；表头给下一个 `gate`、未合入主线与未推送的提交数。进行中一格带上次勾选距今多久与未提交勾选数；JSON 给全量字段（`schemaVersion` 1，契约见插件根目录 `interface.json`），可用 `--project <路径>` 从项目外调用。已完成与未就绪默认折叠，`--all` 全部展开。退出码：3 没有能力图，4 能力图或模块文件读不出，2 参数或路径错误。

### `hooks/lite_cli.py`

```bash
python3 -B hooks/lite_cli.py status --project <路径> --json
python3 -B hooks/lite_cli.py delivery-check --project <路径> [--module <id>] [--base <ref>] --json
```

在多工作区或 `workflow=lite` 场景下，不依赖当前工作目录 Hook，显式按 `--project` 查看能力图与 todo 进度，或按 5 层代码资产分类汇总交付变更与缺口。

能力图存在但无法读取或解析时，`status` 退出码为 1。`delivery-check` 仍返回 0，在 `warnings` 首项说明原因。无法确认范围时，`todo.open` 和 `todo.done` 为 `null`，表示数量未知。指定模块且能读到该模块的待办时，仍可查看局部计数。

## 命令对照

Codex 与 AGY 不加载斜杠命令，通过 `spec-guard-ops` skill 调用对应脚本，同样先预览再确认写入：

| 功能 | Claude Code | Codex / AGY（通过 `spec-guard-ops`） |
|---|---|---|
| 安装或移除约定 | `/spec-guard:setup-convention`、`/spec-guard:teardown-convention` | 「用 spec-guard-ops 在这个项目里安装约定」／「移除这个项目的约定」 |
| 查看阶段、校验产物 | `/spec-guard:phase`、`/spec-guard:verify-artifacts` | 「用 spec-guard-ops 查看阶段」／「用 spec-guard-ops 校验产物」 |
| 查看或设置项目配置 | `/spec-guard:config` | 「用 spec-guard-ops 查看项目配置」／「用 spec-guard-ops 把 workflow 设为 lite」 |
| 模块进度表 | `/spec-guard:map` | 「用 spec-guard-ops 看模块进度表」 |
