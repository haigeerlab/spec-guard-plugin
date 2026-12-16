# 上手：走完第一个模块

这一页用一个虚构的小项目，从安装约定一路走到第一个模块验收通过，每一步都展示 agent 收到的阶段提示，让你知道会发生什么、
哪些事要你来做。安装插件和前置条件见 [README](../README.md#快速开始)；每个阶段的含义见[使用流程](workflow.md#阶段提示)。

下面的输出按当前版本（`v0.110.0`）实际输出整理（路径已替换为 `<项目目录>`，到了停点时末尾附的停点规则原文用一句话代替）。
例子的产物语言是 `zh-CN`，所以提示是中文；没设或设成别的语言时提示是英文。阶段名（`IDLE`、`MAP_ONLY`、`BUILDING` 这些）在两种语言里都一样、
不翻译：`/spec-guard:map --json` 的 `stage` 字段用的也是这些名字，其他插件按它们读，中英文项目对照排查时也对得上。

## 先弄清：`/spec` 和能力图是什么关系

agent-skills 的 `/spec` 在需求能拆成几块时会先做 Phase 0：列出模块、职责、依赖和构建顺序，也就是能力图。spec-guard 把目录位置定死：

- 能力图固定是 `spec/CAPABILITY-MAP.md`，整个项目只有这一张；
- 里面恰好一张表头为 `Module id`、`Responsibility`、`Depends on` 的模块表，外加一行 `Build order: a → b → c`；
- 每个模块的 Spec 放 `spec/<模块 id>.md`，Plan 与 todo 放 `tasks/<模块 id>/`，不在项目根放 `SPEC*.md`。

Spec、Plan、todo 的写法照上游：Spec 按 `spec-driven-development`，Plan 与 todo 按 `planning-and-task-breakdown`，spec-guard 不另给模板。
它只多认这几样写法，下面的例子里都会出现：

- 检查点档位：Plan 与 todo 里的 `Checkpoint N（gate）`／`（report）`，见[使用流程](workflow.md#检查点交审与批准)；
- 延期写法：todo 里的 `- [ ] 延期：<事项>；恢复条件：<条件>`，见[术语](concepts.md#术语)的「延期项」；
- 不建 todo 的声明：`plan.md` 里独占一行的 `<!-- spec-guard: no-todo -->`，见[使用流程](workflow.md#阶段提示)。

Codex 与 Antigravity（AGY）里没有这些斜杠命令，使用 `$skill` 语法调用对应 skill（或直接用自然语言描述目标）：

| Claude Code | Codex / AGY |
|---|---|
| `/spec` | `$spec-driven-development` |
| `/plan` | `$planning-and-task-breakdown` |
| `/build` | `$incremental-implementation`（配合 `$test-driven-development`） |
| `/spec-guard:*` | `$spec-guard-ops` |

下文命令示例以 Claude Code 为例。

## 例子：记事工具 note-app

一个给自己用的命令行记事工具，拆成三个模块：`note-store`（存储）→ `note-api`（搜索与排序）→ `note-cli`（命令行）。下面只走第一个模块。

### 1. 安装约定

Claude Code 里运行 `/spec-guard:setup-convention`（如果要用无阻塞轻量模式可加 `--lite`），看过 `--dry-run` 预览后确认；Codex / AGY 里对 agent 说「用 `$spec-guard-ops` 在这个项目里安装约定」。
默认采用纯 `.agent/config.json` 零 `.md` 接入，不修改 `CLAUDE.md` / `AGENTS.md`，也不预拷贝空白能力图。写入后的输出：

```text
═══ Spec Guard local convention ═══
  ✅ created .agent/config.json (workflow=strict)
  ✅ created .agent/state.json (local only)
Next: create spec/CAPABILITY-MAP.md when ready to plan modules, then write module specs and local task lists (mode: .agent/config.json workflow=strict).
Optional: set the artifact language with /spec-guard:config (Codex: spec-guard-ops config).
Review cadence: `separate` (default) reviews the Spec, then the Plan, one approval each -- for work with many decisions or high risk;
  `combined` presents the Spec and the Plan together for one approval -- for small, fast steps. Set it with the same config command.
```

接着用 `/spec-guard:config` 把 `artifactLanguage` 设为 `zh-CN`（先预览，确认后 `--confirm`）。此时还没有 `spec/CAPABILITY-MAP.md`，阶段处于 `IDLE`。

### 2. 写能力图并审阅

你说出需求，agent 先总结一遍、问你说完没有；你确认后，它用 `/spec` 写能力图 `spec/CAPABILITY-MAP.md` 交给你审阅。例子的能力图：

```markdown
# Capability Map: note-app

## 目标

一个本地记事工具：在命令行里记下、列出和搜索笔记，数据存在本机文件里，给自己用。

## 模块

| Module id | Responsibility | Depends on |
|---|---|---|
| note-store | 把笔记存成本机 JSON 文件，提供增、查、列出 | — |
| note-api | 在存储之上提供按关键字搜索与按时间排序 | note-store |
| note-cli | 命令行入口：`note add`、`note list`、`note find` | note-api |

Build order: note-store → note-api → note-cli
```

能力图落盘后阶段变成 `MAP_ONLY`：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **MAP_ONLY**

- 能力图: 已有
- 模块 Spec: 没有
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: 先跟用户确认第一个模块的需求已说完，再在 `spec/` 下写第一份模块 Spec 并交审。
```

你批准能力图后，agent 在 `.agent/state.json` 里把 `activeModule` 设为第一个模块 `note-store`。这时跑 `/spec-guard:verify-artifacts`：

```text
  ✅ 能力图存在
  ✅ 没有根目录 spec 漂移
  ✅ 能力图通过严格解析
  ✅ 项目配置有效

结果: 4 通过 · 0 警告 · 0 失败
```

### 3. 写第一个模块的 Spec 并交审

agent 写 `spec/note-store.md`，验收标准按 AC1、AC2… 编号：

```markdown
# Spec: note-store

## 目标

把笔记存成本机的一个 JSON 文件，给上层模块提供增加、按 id 读取、列出全部三种操作。

## 边界

- 总是做：写文件前先写临时文件再改名，避免写到一半损坏。
- 先问：要改存储格式时。
- 不做：搜索与排序（归 note-api）、命令行（归 note-cli）、多机同步。

## 假设

1. 数据文件放在 `~/.note-app/notes.json`，单用户使用。
2. 笔记 id 用递增整数。

## 验收标准

- AC1：`add(text)` 返回新笔记的 id，再次启动后仍能读到。
- AC2：`get(id)` 读不存在的 id 时返回空，不抛异常。
- AC3：`list()` 按创建顺序返回全部笔记。
- AC4：写入中途中断时，原文件内容不损坏。

## 变更记录
```

Spec 文件一出现，阶段就算到了 `NEEDS_PLAN`；在 `workflow: "strict"` 下，阶段提示附上「Plan 交审」停点规则（若为 `workflow: "lite"` 则跳过阻塞直接推进）：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **NEEDS_PLAN**

- 能力图: 已有
- 当前模块: `note-store`（activeModule）
- 模块 3 · Spec 1 · Plan 0 · 进行中 0 · 已完成 0
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: 写 `tasks/note-store/plan.md` 和 `tasks/note-store/todo.md`（例如用 `/plan`；前提是用户已批准 Spec）。

停点规则（Plan 交审）：……（这里附上停点规则里「Plan 交审」一节的原文，此处省略）
```

在 `strict` 模式下，agent 会在对话里把 Spec 的目标、边界、假设、验收标准逐项摆给你看，推荐的答复放在一个可复制的代码块里，等你明确回复「批准」后再往下写 Plan。

### 4. 写 Plan 与 todo 并交审

你批准 Spec 后，agent 用 `/plan` 生成 `tasks/note-store/plan.md` 与 `todo.md`。检查点标 `report`（把结果记进 todo 后直接继续）或 `gate`（停下等你），最后一个检查点是最终验收：

```markdown
# Plan: note-store

依据 `spec/note-store.md`。

## Task List

### Task 1：读写 JSON 文件（AC1、AC3）
- 验证：单元测试先红后绿。

### Task 2：按 id 读取（AC2）
- 验证：单元测试覆盖不存在的 id。

### Checkpoint 1（report）：跑全部单元测试
- 结果记入 todo，直接继续。

### Task 3：临时文件加改名的安全写入（AC4）
- 验证：模拟中途中断，原文件不变。

### Checkpoint 2（gate）：最终验收
- 逐条给 AC 证据、改动文件与提交；你批准后才算完成。
```

```markdown
# Todo: note-store

- [ ] Task 1：读写 JSON 文件（AC1、AC3）
- [ ] Task 2：按 id 读取（AC2）
- [ ] Checkpoint 1（report）：跑全部单元测试
- [ ] Task 3：临时文件加改名的安全写入（AC4）
- [ ] Checkpoint 2（gate）：最终验收
```

### 5. 开始实现与单行摘要

todo 一出现，阶段进入 `BUILDING`，阶段提示写出下一个要停下的 `gate` 检查点（非停点轮次还会附上极简实现护栏与可选的复用地图）：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **BUILDING**

- 能力图: 已有
- 当前模块: `note-store`（activeModule）
- 模块 3 · Spec 1 · Plan 1 · 进行中 1 · 已完成 0
- 下一个 gate: Checkpoint 2（gate）：最终验收 — todo 里第一个未勾选的 `gate` 检查点。
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: 继续用 `/build` 构建 `note-store`：`tasks/note-store/todo.md` 里还有 5 个未勾选项。

<!-- spec-guard-state: 776626c9 -->
```

`Checkpoint 1（report）` 不会停下：agent 把测试结果记进 todo 就继续。状态没变时，下一轮 hook 只给一行摘要：

```text
spec-guard: BUILDING · `note-store` · 未勾选 5 · 分支 `main`（状态未变，完整说明见此前的阶段提示） <!-- spec-guard-state: 776626c9 -->
```

随时想看完整内容，运行 `/spec-guard:phase`。

### 6. 最终验收

前面的任务都勾完后，只剩最终验收这一项。在 `strict` 模式下阶段提示附上「最终验收」的停点规则，agent 停下来，把逐条 AC 的证据、改动文件表和提交表摆给你：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **BUILDING**

- 能力图: 已有
- 当前模块: `note-store`（activeModule）
- 模块 3 · Spec 1 · Plan 1 · 进行中 1 · 已完成 0
- 下一个 gate: Checkpoint 2（gate）：最终验收 — todo 里第一个未勾选的 `gate` 检查点。
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: 继续用 `/build` 构建 `note-store`：`tasks/note-store/todo.md` 里还有 1 个未勾选项。

停点规则（最终验收）：……（这里附上停点规则里「最终验收」一节的原文，此处省略）
```

### 7. 你批准验收，模块完成

agent 勾上最后一项并提交，阶段变为 `MODULE_DONE`：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **MODULE_DONE**

- 能力图: 已有
- 当前模块: `note-store`（activeModule）
- 模块 3 · Spec 1 · Plan 1 · 进行中 0 · 已完成 1
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: `note-store` 已完成；Build order 中下一个未完成的模块是 `note-api`（NEEDS_SPEC）。开始构建前把 activeModule 设为它。

<!-- spec-guard-state: 39a9b8f9 -->
```

这时 `/spec-guard:map` 的 4 状态 4 列进度表输出：

```text
Capability Map: note-app · 3 个模块 · ✅ 1 🔨 0 🟢 1 ○ 1 · 2026-12-15 11:46
未合入主线：判断不了；未推送：判断不了

| 位 | 模块 | 作用 | 状态 |
|---|---|---|---|
| 1 | note-store | 把笔记存成本机 JSON 文件，提供增、查、列出 | ✅ 已完成 |
| 2 | note-api | 在存储之上提供按关键字搜索与按时间排序 | 🟢 可以开始 |
| 3 | 1 个未就绪 | | ○ |
```

图例（✅ 已完成、🔨 进行中、🟢 可以开始、○ 未就绪）见[命令参考](commands.md#spec-guardmap)。已完成与未就绪的模块默认折叠，
所以 `note-cli` 只显示成「1 个未就绪」；加 `--all` 全部展开。表头的「判断不了」是因为这个临时项目没有远端，
分支也没有上游；推送过、设了上游之后，会写出未合入主线与未推送的提交数。

### 8. 进入下一个模块

验收获批后，agent 把 `activeModule` 改成 `note-api`，接着写它的 Spec，不再停下问「要不要开始」：

```text
## spec-guard local workflow

位置: 分支 `main` · worktree `<项目目录>`。请用户审阅或确认时，向用户说明这个位置。

当前阶段: **NEEDS_SPEC**

- 能力图: 已有
- 当前模块: `note-api`（activeModule）
- 模块 3 · Spec 1 · Plan 1 · 进行中 0 · 已完成 1
- 产物语言: `zh-CN` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。

建议下一步: 写 `spec/note-api.md` 并交审。

停点规则（Spec 交审）：……（这里附上停点规则里「Spec 交审」一节的原文，此处省略）
```

之后的模块照第 3～7 步重复。

## 你做什么，agent 自动做什么

| 事情 | 谁来做 | 你要输入命令吗 |
|---|---|---|
| 在项目里安装约定 | 你（或让 agent 跑） | 是：`/spec-guard:setup-convention`（Codex / AGY 说「用 `$spec-guard-ops` 在这个项目里安装约定」） |
| 确认需求说完 | agent 总结，你确认 | 否，回复「说完了」或补充 |
| 批准能力图、Spec、Plan（`strict` 模式） | 你 | 否，回复交审消息里推荐的那句话；「继续」不算批准 |
| 勾 todo | agent，每做完一项勾一项 | 否 |
| 切换 `activeModule` | agent，按阶段提示改 | 否 |
| 已批准的文件被改时记「变更记录」 | agent，再按需交你复审 | 否 |
| 最终验收 | agent 列证据，你批准（`lite` 模式按交付检查收口） | 否，回复「验收通过」这类明确的话 |
| 推送、开 PR | agent，只在有明确授权或 Plan 的 `gate` 写明时 | 否 |

## 配置开关：什么时候调

| 配置项 | 该开 | 别开 | 怎么开 |
|---|---|---|---|
| `workflow: "lite"` | 多工作区快速推进、希望跳过中间人工停点并保留断点资产与交付对照 | 需要每阶段逐个交审把关 | `/spec-guard:setup-convention --lite` 或 `/spec-guard:config` 设为 `lite` |
| `reviewCadence: "combined"` | 小模块迭代希望 Spec 与 Plan 一起审、一次批准 | 决策多、范围边界容易有分歧的模块 | `/spec-guard:config` 把 `reviewCadence` 设为 `combined` |
| `takeover` / `moduleTakeover` | 配合 `autopilot` 自动流转技术方案审查、合并或发布准备 | 单人全手工把关的场景 | `/spec-guard:config` 设置 `takeover` 或 `moduleTakeover` |

> 上表注意：实际使用时若只需人工把关，保持默认 `takeover: "none"` 即可。

## 只用 agent-skills、不装 spec-guard 会碰到什么

- 几个模块共用一份 `tasks/plan.md` 和 `todo.md`，容易互相覆盖或失去焦点。
- 每轮对话 agent 都要重新摸索现在做到哪个模块、哪一步，没有人告诉它。
- 做到一半冒出的新需求没有固定的能力图拓扑校验，也缺少轻量跨工作区交付检查。

项目只有一个模块、或者只是一次性的小改动时，这些都不是问题，用 agent-skills 自带的单 Spec 流程就够了。设计理由见[设计理念与术语](concepts.md)。
