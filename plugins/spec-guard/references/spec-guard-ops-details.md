# spec-guard-ops 详细参数与边界说明

本参考承接 `skills/spec-guard-ops/SKILL.md` 各节的参数细则与边界说明；日常路由留在 `SKILL.md`。

## setup 与 teardown 细则

- 默认纯 `.agent/config.json` 模式（`workflow=strict`，传 `--lite` 写 `lite`），仅按需建 `spec/`、`tasks/`、`.agent/state.json`，不改写 `CLAUDE.md` / `AGENTS.md`，也不预拷贝空白 `spec/CAPABILITY-MAP.md`。
- `--with-md` 显式追加 4 行瘦指针块（`<!-- BEGIN:spec-guard -->`）；`--replace` 只替换已有旧块、从不新建（不能与 `--with-md` / `--lite` 混用）。
- 块内 `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->` 之间的本地段在 `--replace` 与 `teardown` 后保留；非本地段/模板行标 `[needs --accept-removals]`，确认后加 `--accept-removals`。
- 已退役的 `build-task-dispatch` 规则段：`--dispatch`／`--no-dispatch` 退出 2；旧块带它时 `--replace` 自动移除整段。
- `teardown` 在纯配置项目将 `"workflow"` 原子改为 `"off"` 并保留 `spec/`、`tasks/` 与 `.agent/state.json`；历史块项目将 `.agent/state.json` 改名为 `.agent/state.json.disabled`（`--keep-state` 保留激活状态），并实跑 `phase-guard.sh` 验证静默。

## map 表格与 JSON 字段

- 表格按开发顺序列出状态（✅ 已完成／🔨 进行中／🟢 可以开始／○ 未就绪：缺哪个依赖），表头给下一个 `gate` 与未合入／未推送提交数。
- 只剩延期项的模块显示「✅ 已完成（延期 n）」，表后「延期项：」列出恢复条件（JSON：`deferred`、`deferredTotal`）。
- 已完成与未就绪默认折叠，`--all` 全展开；`--json` 给全量结果（`schemaVersion` 1，契约见 `interface.json`）。
- 退出码：3 没有能力图，4 能力图或模块文件读不出，2 参数或路径错误。

## config 键与错误处理

- `artifactLanguage`：语言标签（如 `zh-CN`、`en`）；恰好为 `zh-CN` 时阶段提示也用中文。
- `reviewCadence`：`separate`（默认）或 `combined`。
- `moduleConcurrency`：`off`（默认）或 `on`。
- `takeover` / `moduleTakeover`：预设 `none`／`design`／`merge`／`autopilot` 或自定义 `{"design","merge","release"}`；供 `autopilot` 读取。
- `narrow`：`project_config.py narrow --source <autopilot|module-crew|user> --reason <一行> [--module <id>] [--confirm]` 往严里收窄一格，记下 `takeoverNarrowed`。
- `workflow`：`off`／`strict`／`lite`；`reuseMap`：`on`／`off`。
- `set` / `unset` 先预览差异，确认后加 `--confirm`。取值不合法、键不认识退出 2；文件结构损坏全部按默认且拒绝写；单键错误仅该键失效。
