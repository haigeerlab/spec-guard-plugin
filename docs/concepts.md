# 设计理念与术语

## spec-guard 在做什么

[agent-skills](https://github.com/addyosmani/agent-skills) 给了 agent 一套从需求到交付的工作流：`/spec` 写规格，
`/plan` 拆任务，`/build` 逐项实现。它默认一个项目只有一份 `SPEC.md` 和一份 `tasks/plan.md`。项目一旦拆成多个模块，
就会出现三类问题：

- 多个模块共用一份 `tasks/plan.md` 和 `todo.md`。即使 `/plan` 检测到未完成任务会停下来确认，它仍然没有模块概念，第二个模块起要么频繁被打断，要么容易把计划与任务混写在一起；
- agent 不知道现在该做哪个模块、处在哪一步，每轮都要重新摸索；
- 多工作区或轻量推进（`workflow: "lite"`）下，缺少统一的断点续跑位置与 5 层交付检查视角。

spec-guard 不替代 agent-skills，只在它外面补上三样东西：一个多模块的目录约定、每轮对话开头的阶段提示，以及面向轻量/多工作区场景的 `map` 与 `lite_cli.py`。

管的范围是一个项目目录：一张能力图、一份 `.agent/config.json` 与 `.agent/state.json`。前后端分在两个仓库时，各装一份、各有各的能力图，spec-guard 不跨仓库汇总进度。

## 设计原则

| 原则 | 具体表现 | 为什么 |
|---|---|---|
| 默认不生效 | 项目没有激活信号（或 `workflow: "off"`）时，hook 完全静默 | 装了插件不应打扰与它无关的项目 |
| 纯配置零入侵默认接入 | 默认只写 `.agent/config.json`、`spec/`、`tasks/`、`.agent/state.json`，不修改 `CLAUDE.md` / `AGENTS.md` | 保持用户项目指令文件整洁；需要显式指针时再传 `--with-md` |
| 只报告事实，不替你动手 | hook 纯只读；写入仅在命令预览并经用户确认后执行 | 避免在未经确认的轮次悄悄修改项目状态或工作区 |
| 探测失败就降级，不误报 | 缺 `python3` 或能力图读不到时明确报告故障或不可读，不说「未启用」或「流程断了」 | 把环境问题说成流程违规，会让人不再信任提示 |
| 一个项目一张能力图 | 模块按 `Build order` 推进，每个模块产出完全隔离 | 两张图会给出冲突的「现在该做什么」 |

## 术语

| 术语 | 含义 |
|---|---|
| 能力图 | `spec/CAPABILITY-MAP.md`。列出项目的所有模块、各自职责、依赖关系和 `Build order`。每个项目同一时间只有一张 |
| 模块 | 能力图里的一行，一块可以单独验收的能力。id 用 kebab-case，定下后不改名 |
| Build order | 能力图里的一行 `Build order: a → b → c`，规定模块的推进顺序 |
| 模块 Spec | `spec/<模块>.md`，这个模块的需求与验收标准 |
| Plan / todo | `tasks/<模块>/plan.md` 与 `tasks/<模块>/todo.md`，每个模块各自一份，互不覆盖 |
| activeModule | `.agent/state.json` 里记录的当前模块书签，`/build` 只从它的 todo 取任务。阶段每轮从 `spec/` 与 `tasks/` 实时算出，丢了只会退化为按 Build order 取第一个未完成模块 |
| 阶段 | 每轮对话开头注入的状态，如 `IDLE`、`MAP_ONLY`、`NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING`、`MODULE_DONE`、`DONE`。完整列表见[使用流程](workflow.md#阶段提示) |
| 工作流模式（`workflow`） | `.agent/config.json` 的 `workflow` 键：`strict`（默认，保留停点规则与交审）、`lite`（无阻塞轻量模式，跳过中间人工停点，保留极简护栏与 `lite_cli.py delivery-check`）、`off`（强制停用注入） |
| 批准节奏（`reviewCadence`） | `.agent/config.json` 的 `reviewCadence`：`separate`（默认，Spec 与 Plan 分开批）或 `combined`（Spec 与 Plan 一起交审一次批准；遇到新决策、范围不清或高风险改动时退回 `separate`） |
| 暂停（`Paused`） | 当前模块之外、todo 既有已勾又有未勾项的模块（例如中途切走先做别的模块）。阶段提示每轮带 `Paused: …`，当前模块做完后 `MODULE_DONE` 会优先点名回到第一个被暂停的模块 |
| 延期项 | todo 里写成 `- [ ] 延期：<事项>；恢复条件：<条件>`（英文 `- [ ] Deferred: <item>; Resume when: <condition>`）的未勾选项：不算未完成，只剩延期项的模块按已完成计、下游可以开始；进度表列出每项与恢复条件。检查点（`gate`/`report`）与空恢复条件不能延期 |
| 进度表（`map`） | `/spec-guard:map`：按 Build order 输出 4 状态（✅ 已完成、🔨 进行中、🟢 可以开始、○ 未就绪）与 4 列（位、模块、作用、状态）的只读表；`--json` 输出 `schemaVersion: 1` 机器可读结构（含 `progressFacts`、`deferred`、`takeover`） |
| 变更记录 | 已批准的 Spec、Plan 或审阅过的能力图被修改时，在文件末尾「变更记录」追加一行（日期、改了什么、原因、来源）。其他会话提出的修改不等于用户批准 |
| 检查点 | todo 里以 `Checkpoint` 或 `检查点` 开头、或冒号前标了级别的待办项，例如 `Checkpoint 1（report）`、`最终验收（gate）`。级别分 `gate` 与 `report` |
| gate | `strict` 模式下停下等你确认的检查点。没标级别时，todo 里最后一个检查点（最终验收）按 `gate`；推送与不可逆操作须标 `gate`。实现阶段的阶段提示用 `Next gate` 写出下一个（`lite` 下写作 `下一个门禁项` 且不阻塞） |
| report | 不停下的检查点：agent 把验证结果记进 todo 后直接继续。没标级别的中间检查点按 `report` |
| 激活信号 | hook 出声的条件（前提是 `.agent/config.json` 的 `workflow` 不为 `"off"`）：`.agent/config.json` 含 `workflow: "strict" \| "lite"`、`CLAUDE.md` / `AGENTS.md` 含独占一行的声明块或瘦指针标记，或 `.agent/state.json` 含 `activeModule` |
| 停点规则 | 交审呈现要点、验收表格与极简实现护栏，保存在 `plugins/spec-guard/references/node-rules.md`；`strict` 模式下到了对应节点由阶段提示附上对应一节，极简实现护栏同时在 `BUILDING`（含 `lite`）自动挂载 |
| 接管档位（`takeover`） | `.agent/config.json` 的 `takeover`（预设 `none`、`design`、`merge`、`autopilot` 或自定义 `{"design","merge","release"}`）与按模块覆写的 `moduleTakeover`。`spec-guard` 负责存储、校验与 `narrow` 收窄，由 `autopilot` 等配套插件读取执行 |
| 代码库复用地图（`reuseMap`） | `.agent/config.json` 的 `reuseMap`（默认 `"on"`）：在 `NEEDS_DESIGN` / `BUILDING` 完整阶段提示末尾附带 `<=2000` 字符的只读共享目录顶层公开符号地图，减少重复造轮子；常规 `quiet-injection` 短行零扫描、零写盘 |
