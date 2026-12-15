# 使用流程

这一页讲三件事：新项目怎么从零开始、项目做到一半来了新需求怎么加进能力图、能力图与阶段注入有哪些规则。
名词解释见[设计理念与术语](concepts.md)。

## 新项目：从零到交付

1. **安装约定。** Claude Code 里运行 `/spec-guard:setup-convention`（或加 `--lite` 启用无阻塞轻量模式）；Codex 或 Antigravity（AGY）里对 agent 说「用 `$spec-guard-ops` 在这个项目里安装约定」。
   命令会先 `--dry-run` 预览，你确认后才写文件。默认采用纯 `.agent/config.json` 零 `.md` 接入，写入：

   ```text
   .agent/config.json     # 默认 {"version":1,"workflow":"strict"}（加 --lite 时为 "lite"）
   .agent/state.json      # 仅不存在时创建：{"activeModule":""}，记录当前模块书签
   spec/、tasks/          # 能力图、模块 Spec 与各模块 Plan/todo 目录（不预拷贝空白能力图）
   ```

   如果显式希望在指令文件里留入口提示，可追加 `--with-md`，会在 `AGENTS.md` 末尾加上 4 行瘦指针块（`<!-- BEGIN:spec-guard -->`）。已有旧版 `CLAUDE.md` / `AGENTS.md` 约定块的项目，可用 `--replace` 就地升级（详见[约定块](convention-block.md)）。

2. **写能力图并审阅。** 动笔之前，agent 先在对话里总结需求（目标、给谁用、怎样算成功、限制、不做什么、还没定的），问你
   说完没有，你明确确认后才写（想法还不成形时，先用 agent-skills 的 `idea-refine` 或 `interview-me` 理清）。然后用 agent-skills 的 `/spec`（Codex/AGY 对应 `$spec-driven-development`）写出 `spec/CAPABILITY-MAP.md`：列出模块（kebab-case id）、职责、依赖和一行 `Build order: a → b → c`。
   人工确认模块边界清楚、依赖单向无环，再往下走。

3. **按 Build order 逐个模块推进。** 每个模块依次是：
   - 写 `spec/<模块>.md`（`workflow: "strict"` 下交审，验收标准按 AC1、AC2… 编号，最终验收按编号逐条给证据；`workflow: "lite"` 下写完即可推进）；
   - 用 `/plan`（Codex/AGY 对应 `$planning-and-task-breakdown`）生成 `tasks/<模块>/plan.md` 和 `tasks/<模块>/todo.md`；
   - 用 `/build`（Codex/AGY 对应 `$incremental-implementation`）逐项实现，每完成一项勾掉一项。

4. **切到下一个模块。** 当前模块完成后，agent 按阶段提示把 `.agent/state.json` 的 `activeModule` 改成下一个模块，
   接着写它的 Spec；`workflow: "lite"` 多工作区场景可用 `hooks/lite_cli.py status --project <路径> --json` 与 `delivery-check` 核对交付资产。

整个过程中不用自己记进度，每轮对话开头 hook 都会告诉 agent 现在到了哪一步。

### 检查点、交审与批准

**`strict` vs `lite` 模式：**

- **`workflow: "strict"`（默认）**：保留需求确认、能力图审阅、Spec 交审、Plan 交审、中途 `gate` 与最终验收停点；Plan 里的检查点标 `gate`（停下等你确认）或 `report`（把验证结果记进 todo 后直接继续），中文 todo 写成「最终验收（gate）」「检查点 2（report）」也认。没标级别的中间检查点按 `report`、最后一个检查点（最终验收）按 `gate`，推送与不可逆操作须标 `gate`。
- **`workflow: "lite"`**：跳过中间人工批准停点，按 `todo.md` 连续推进并更新进度，仍在 `BUILDING` 挂载极简实现护栏，并在交付前执行 AI 红线终检与 `hooks/lite_cli.py delivery-check`。

无论哪种模式，遇到测试改不红、Spec 未覆盖且会改变接口或安全边界的决定、高风险不可逆改动或权限被拒时，都会停下来说明现状与选项。任务改到界面时，不论 Plan 是否预计到，agent 都在该任务里打开页面对照预期自验并写清看了什么（附控制台零报错），做不了就记为“UI 未验证”与原因。细则见[共享检查点规则](../plugins/spec-guard/references/workflow-checkpoints.md)。

**交审时你应该看到内容（`strict` 模式）。** agent 把 Spec 或 Plan 交给你审阅时，要在对话正文里给出内容要点，而不只是一句“写好了”加文件链接：
Spec 的目标、边界、关键决策与假设、验收标准、未决问题；Plan 的架构决定、任务与验证方式、检查点、影响面、风险；并说明这次批准
授权它做什么。推荐的答复放在一个可复制的代码块里，回复“继续”不算批准。如果一个模块的 Spec 与 Plan 你总是连着批，可以用
`/spec-guard:config` 把 `reviewCadence` 改成 `combined`：两份一起交、批一次。

**最终验收。** 模块的最后一个 `gate`（最终验收）上，agent 在对话里用表格列出实际改动的文件（状态、文件、行数，取自版本库），
写给人读的文档单独一张表放在最前，并标出超出 Plan 预计的文件；另列本模块的提交（提交号、做了什么、对应任务）和新增的直接依赖。
构建中补改过已批准的 Spec 时，验收消息会附上 Spec 的改动差异。验收通过且下一个模块已在能力图里时，agent 会在同一轮接着写下一份 Spec，不为压缩停下。

**这些规则从哪来。** 交审怎么呈现、最终验收的几张表与极简实现护栏在[停点规则](../plugins/spec-guard/references/node-rules.md)里，
阶段提示到了对应节点直接附上，不常驻约定块。已经装过旧版约定块的项目，升级插件后先预览
`/spec-guard:setup-convention --replace --dry-run`，确认后再替换，约定块才会变短（块在 `AGENTS.md` 加
`--host=codex` 或 `--host=agy`）；安装插件新版本本身不会改写现有的 `CLAUDE.md` 或 `AGENTS.md`。项目自己的规则放进块内的本地段
（`<!-- BEGIN:spec-guard-local -->` … `<!-- END:spec-guard-local -->`），替换时原样保留。

### 过程中的其他情况

**做完的模块要返工时。** 不用在 `tasks/<id>/` 新建旁路清单文件：让 agent 在那个模块的 `tasks/<id>/todo.md` 里追加任务，并在 `plan.md` 补一节说明改什么。
模块会回到进行中，阶段提示如实显示。如果 agent 把返工写进了别的带清单的文件，`/spec-guard:verify-artifacts` 会提醒那些没勾的项不计入阶段。

**需求在开发中途被修改时。** 如果在构建中途修改了已批准的 Spec、Plan 或能力图，agent 会在被改文件末尾的「变更记录」一节追加一行，写明日期、改了什么、原因和来源（谁提出、经什么渠道），再按需交你复审；其他会话提出的修改不代表用户批准。

**延期项。** 如果只剩几项在等待外部条件，经你同意后可以改写成 `- [ ] 延期：<事项>；恢复条件：<条件>`（英文 `- [ ] Deferred: <item>; Resume when: <condition>`）。只剩延期项的模块按已完成计、不挡下游开工，进度表（`/spec-guard:map`）会在表后列出所有延期项与恢复条件。检查点（`gate`/`report`）与空恢复条件不能延期。

### 阶段提示

| 阶段 | 意思 | 下一步 |
|---|---|---|
| `IDLE` | 还没有能力图 | 确认需求后写 `spec/CAPABILITY-MAP.md` |
| `MAP_INVALID` | 能力图格式不对，比如 Build order 不是恰好一行 | 用 `/spec-guard:verify-artifacts` 查原因 |
| `MAP_ONLY` | 有能力图，还没有任何模块 Spec | 写第一个模块的 Spec |
| `NEEDS_SPEC` | 当前模块缺 Spec | 写 `spec/<模块>.md` |
| `NEEDS_PLAN` | 当前模块有 Spec、缺 Plan | 用 `/plan`（Codex/AGY：`$planning-and-task-breakdown`）生成 plan 和 todo |
| `BUILDING` | todo 还有 N 项没勾 | 继续 `/build`（Codex/AGY：`$incremental-implementation`） |
| `MODULE_DONE` | `activeModule` 指向的模块已完成，但还有别的模块没做完 | agent 把 `activeModule` 改成提示里点名的下一个模块（有被暂停的模块时先恢复它） |
| `DONE` | 全部模块都已完成 | 有新需求时先总结并确认需求，再在 `spec/CAPABILITY-MAP.md` 中新增模块；已完成的 `activeModule` 可清除 |
| `UNKNOWN` | 阶段算不出来 | 用 `/spec-guard:verify-artifacts` 查原因 |

有 Plan 但没有 `todo.md` 的模块按已完成计（历史上已交付的模块常是这种写法，所以判据不变）。`DONE` 汇总会显示这类模块的数量，可用 `/spec-guard:verify-artifacts` 查看具体模块。已交付、有意不建 todo 的模块，可在 `plan.md` 里加独占一行的 `<!-- spec-guard: no-todo -->` 声明，阶段提示与 `verify-artifacts` 就不再提它。

阶段**不是存起来的状态，而是每轮实时算出来的**：模块清单与顺序取自 `spec/CAPABILITY-MAP.md`，每个模块处在哪一步只看 `spec/<模块>.md`、`tasks/<模块>/plan.md`、`tasks/<模块>/todo.md` 是否存在以及 todo 里还有几个未勾选项（正式延期项除外）。`.agent/state.json` 只存 `activeModule` 书签。

hook 是否出声由激活信号决定：`.agent/config.json` 的 `workflow`（`"off"` 优先级最高且强制停用；`"strict"` / `"lite"` 启用）、`CLAUDE.md` / `AGENTS.md` 里独占一行的声明块或瘦指针标记，或含 `activeModule` 的 `.agent/state.json`。都不存在时完全静默。

当前模块取 `.agent/state.json` 的 `activeModule`，没设置时按 Build order 取第一个没完成的模块。它必须是 kebab-case 的 module id；写成别的会被报为无效并回退到 Build order（hook 仍然激活）。
注入文本里来自仓库的值都经过净化，详见[决策记录](decisions/2026-10-04-phase-context-sanitization.md)。
状态和上一轮完整提示相同时，每轮只注入一行 `spec-guard: <阶段> · <模块> · <未勾选数> · <分支>`，这是正常的；
随时想看完整状态，用 `/spec-guard:phase`。需要释放上下文时自己发 `/compact`（Codex 发裸 `/compact`，Claude 可带重点说明）或 `/clear`。
存在被暂停的模块（current 之外 todo 做到一半的模块）时，`NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING`、`MODULE_DONE` 下会多一行 `Paused: …`。

## 已有项目：加新需求

项目做到一半冒出新需求时，确认需求说完后直接更新 `spec/CAPABILITY-MAP.md`（按依赖关系插入对应位置并更新 `Build order` 一行），随后运行 `/spec-guard:verify-artifacts` 校验表格、依赖与拓扑顺序无误，再按正常的 Spec → Plan → Build 推进。

如果需要把做到一半的模块暂时搁置去先做新模块，只需在能力图里把新模块加进去并把 `.agent/state.json` 的 `activeModule` 设为新模块；原本做到一半的模块会自动出现在每轮的 `Paused:` 行里，等新模块完成后 `MODULE_DONE` 会提示切回它。

## 能力图的规则

- **每个项目只有一张在用的能力图**，路径固定为 `spec/CAPABILITY-MAP.md`。阶段提示和产物校验都只认这一张。
- **表头与构建顺序必须严格符合规范**：恰好一张表头包含 `Module id`、`Responsibility`、`Depends on` 的模块表，以及一行 `Build order: a → b → c`（同批逗号分隔也可）。
- **和当前项目无关的独立产品**，另开一个项目，用它自己的能力图。

## 命令对照

全部命令的参数、输出，以及 Claude Code 与 Codex / AGY 的对照，见[命令参考](commands.md)。

## 移除

`/spec-guard:teardown-convention`（先加 `--dry-run` 预览）用于停用或移除约定：

- 纯配置项目（`.agent/config.json` 含 `workflow: "strict" | "lite"`）：将 `"workflow"` 原子改为 `"off"`，同时移除可能存在的 `AGENTS.md` 4 行瘦指针块，保留 `spec/`、`tasks/` 与 `.agent/state.json`。
- 历史声明块项目：移除 `CLAUDE.md` / `AGENTS.md` 中的约定块（保留 `spec-guard-local` 本地段），并将 `.agent/state.json` 改名为 `.agent/state.json.disabled`（除非传了 `--keep-state`）。
- 移除后会立即执行一次 `phase-guard.sh` 验证静默，确认没有残留激活信号。
