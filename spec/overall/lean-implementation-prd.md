# 产品需求文档（PRD）：Spec Guard 防过度设计与极简实现能力融合

- **版本**：v1.0（已拍板定稿）
- **日期**：2026-12-15
- **目标载体**：`spec-guard`（基线 `v0.107.0` / 接口 `1.32`，覆盖 Claude Code / Codex / Antigravity 三宿主）
- **生态联动参考**：`delegate`（`v0.19.0` / 接口 `1.11`，含 `design-v1` 与 `delivery-v2` 防过度设计终检）、`autopilot-hub`、`agent-skills`

---

## 1. 背景与核心痛点

### 1.1 现状盘点

`spec-guard` 在过程治理与契约边界上已经高度成熟，涵盖能力图（`spec/CAPABILITY-MAP.md`）、需求确认闸门、需求/方案/回归/Plan 四文档骨架（`plugins/spec-guard/references/doc-skeletons.md`）、回归覆盖矩阵（`S<n> ↔ R<n>`）、越界检查、审批指纹及跨三宿主路由。

但在**“代码实现体量与防过度设计”**维度存在两处空白：
1. **常驻模板与节点规则缺位**：`plugins/spec-guard/templates/claude-block-local.md` 与 `plugins/spec-guard/references/node-rules.md` 中缺少关于 YAGNI、复用已有代码优先、标准库优先、禁止无要求抽象或最小可读实现的约束。
2. **主流程排除了代码精简**：`plugins/spec-guard/references/workflow-checkpoints.md` 将 `code-simplification` 排除在主流程之外；在 `plugins/spec-guard/registry/skills-catalog.json` 中，`code-simplification` 的 `scope` 仅为 `"spot"`，必须由用户主动触发才会介入。

### 1.2 两个深层产品痛点

- **痛点 A：重模板在缺乏反向约束时会反向诱导“过度架构”**
  `flow v2` 的 `design.md` 规定了 6 节（全新项目或全新模块达 10 节）。当模型面对一份正式的架构模板、又缺少“最小实现优先”的显式拉力时，容易为了填满各节而凭空引入多态接口、抽象包装层、预留配置项与可省略的中间层。
- **痛点 B：事后终检无法挽救事前走偏**
  `delegate` 已落地 `delivery-v2` 防过度设计终检，但属于事后减法；一旦编码阶段已围绕冗余抽象把实现和对应单测写完，事后终检通常只能删边角补丁，很难推倒重来改成最小复用方案。

---

## 2. 产品定位、生态分工与 Non-goals

### 2.1 三道防线的生态分工

- **事前预防（`spec-guard` 方案阶段 · M1）**：需求边界由用户锁定，不可擅自砍功能；技术方案以“零新抽象、零新依赖的最小可读实现”作为默认比较基线，强制先做既有代码与标准库复用调研。
- **事中护栏（`spec-guard` 构建阶段 · M1 + M2）**：通过节点级注入机制在进入设计/构建阶段时按需注入极简实现护栏（含跨 diff 调用方核查），并在 M2 通过只读代码库复用地图降低 AI 重复造轮子的概率。
- **事后把关（`delegate` + `spec-guard` 验收）**：由 `delegate` 的 `design-v1` 与 `delivery-v2` 守住架构兼容性与红线减法；跨仓 `decisions` 驳回记忆透传留作后续独立跨仓需求，不纳入本次 `spec-guard-plugin` 单仓立项。

### 2.2 明确 Non-goals（坚决不做）

1. **不做反骨人设与质疑需求模式**：用户确认后的 `spec/<id>.md` 范围和成功标准 `S<n>` 绝对不可由 AI 单方面削减。
2. **不削弱回归测试与质量底线**：不引入“只留一条小 assert / 平凡改动免测”；`regression.md` 的 `S<n> ↔ R<n>` 覆盖及安全/数据/无障碍校验一律保留。
3. **不在 Hook 中写任何状态文件**：严守 `spec-guard` Hook 纯只读不变量，不引入运行时写盘档位切换，也不在非激活项目输出内容。
4. **不复制终端 UI 状态带或自驱开 PR 闭环**：保持三宿主零外部依赖，不与 `delegate`、`autopilot`、`module-crew` 争夺审查、合 PR 与发版职责。
5. **不引入源码级 `shortcut:` 注释规范与独立盘点命令**：所有未完成事项、延期条件与技术债统一沿用现有 `todo.md` 正式延期（`formal-deferral`）与本地/托管事项账本。

---

## 3. 核心需求蓝图（单仓两期）

- **F1（P0 · M1 `lean-design-and-guard`）：技术方案「最小解基准与复用优先」约束**
  - 不新增 `design.md` 必填章节，细化「现状调研」（优先列出本仓可复用模块或标准库/平台原生能力）、「方案取舍」（默认以零新抽象、零新依赖的最小可读实现为基准）及 `small` 档「做法」，明确用不上的设计章节直接写「不涉及」。
- **F2（P0 · M1 `lean-design-and-guard`）：构建阶段「按节点注入的极简实现护栏」**
  - 独立挂接于 `NEEDS_DESIGN` 与 `BUILDING`（同时覆盖 `workflow: strict` 与 `workflow: lite`，停在 `final-gate` 或 `coordinator` 时不刷出），受 `quiet-injection` 控制不在常规续跑轮次重复刷屏；包含四级选解梯、四类禁止、改共享逻辑先查全部调用方（含 `final-gate` 跨 diff 调用方核查）及 Never Cut 硬红线，并在测试套件中用金丝雀断言锁定核心红线不被误删。
- **F3（P1 · M2 `codebase-reuse-map`）：只读轻量「代码库复用地图（Reuse Map）」**
  - 仅在已激活项目进入 `NEEDS_DESIGN` / `BUILDING`（不含 `final-gate` / `coordinator`）且 `quiet-injection` 判定需要完整注入时延迟执行一次；纯 Python 3.9+ 标准库只读扫描、路径字符白名单防注入、禁跟随 symlink、≤1.5s fail-open、≤2000 字符、共享目录优先，支持 `.agent/config.json` `reuseMap: "on" | "off"`（默认 `"on"`）。

---

## 4. 已拍板产品决策

1. **归属层级**：内置进 `spec-guard` 的 `design.md` 骨架与节点规则，不抽成独立外部 Skill。
2. **复用地图触发形态**：M2 做成在 `NEEDS_DESIGN` / `BUILDING` 节点切换、新会话或压缩时（`quiet-injection` 之后）延迟自动注入（≤2000 字符、可配置关闭）。
3. **立项边界**：M1–M2 先锁定 `spec-guard-plugin` 单仓落地；`delegate` 侧 `decisions` 驳回透传作为后续独立跨仓需求另行立项。
4. **源码注释规范**：不引入源码级 `shortcut:` 注释，统一沿用现有 `todo.md` 延期与事项账本。
