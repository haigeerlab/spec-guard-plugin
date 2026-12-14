# Spec: lean-design-and-guard

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/lean-implementation-design.md -->

## 目标

为 `spec-guard` 内置「防过度设计与极简实现」事前方案基准与事中按节点护栏（M1）：在 `design.md` 与 `small` 档骨架建立零新抽象、复用已有代码与标准库优先的最小解基准，并通过 `module_stage.py` 在 `NEEDS_DESIGN` 与 `BUILDING` 节点（同时覆盖 `workflow: strict` 与 `workflow: lite`，避开 `final-gate` 与 `coordinator`）按需注入紧凑极简实现护栏及跨 diff 调用方核查，同时以测试金丝雀断言锁住 Never Cut 安全与验证底线。

## 给谁用

- 在 `workflow: strict`（`flow v2` `normal`/`important`）下起草 `design.md`、实施构建与做最终验收的开发者及 AI 代理。
- 在 `workflow: lite` 或 `small`/`bug` 档下进行轻量迭代与缺陷修复的开发者及 AI 代理。
- 依赖三宿主（Claude Code / Codex / Antigravity）一致规则分发与不变量校验的插件维护者。

## 使用场景

1. **起草技术方案 `design.md` 或 `small` 档「做法」**：AI 按更新后的 `doc-skeletons.md` 与 `workflow-checkpoints.md`，在「现状调研」优先列明仓库已有可复用模块或标准库/平台原生能力，在「方案取舍」默认以零新抽象、零新依赖的最小可读实现为基线，用不上的章节直写「不涉及」。
2. **进入 `NEEDS_DESIGN` 或 `BUILDING` 阶段写码**：无论项目采用 `workflow: strict` 还是 `workflow: lite`，`module_stage.py` 在非停点且非 `coordinator` 场景下自动附上 `极简实现护栏：`（英文 `Lean implementation guard:`），受 `quiet-injection` 控制不在状态未变轮次重复刷屏。
3. **停在 `final-gate` 做最终验收**：停在 `final-gate` 时不再重复刷出构建护栏，而是在 `## 最终验收` 与共享规则中提示改动触及字段名、函数签名或数据格式时须核查 diff 之外未改调用方。
4. **后续维护修改规则文本**：`tests/test_workflow_checkpoints.py` 金丝雀断言确保核心选解梯与 Never Cut 红线不被误删，且护栏正文不含干扰 `lite` 断言的关键字。

## 业务规则和异常情形

1. **文档骨架零破坏扩展**：`doc-skeletons.md` 不新增任何必填二级标题，不修改 `module_stage.DOC_SECTIONS`，保持既有 `verify-artifacts` 与 `test_sg_design_outline.py` 完全兼容。
2. **`workflow: lite` 独立挂载与停点互斥**：`module_stage.py` 在 `lite` 模式下将 `stop_node()` 置为 `None`，故极简护栏函数 `lean_guard_block()` 独立于 `stop_node()`，按 `stage in ("NEEDS_DESIGN", "BUILDING")`、`node is None`、`not review_step`、`role_kind != "coordinator"` 判定挂载。
3. **关键词与前缀隔离**：`node-rules.md` 新增 `## 极简实现护栏` 不加入 `NODE_TITLES`；注入块标题用 `极简实现护栏：` / `Lean implementation guard:`，绝不用 `停点规则` / `Stop rules`；`## 极简实现护栏` 正文绝不出现 `"交审"`，确保既有停点回归与 `test_lite_workflow.py` 不被误伤。
4. **Never Cut 红线与缺失文件降级**：护栏明确禁止以极简为由削减已批准 Spec 范围、信任边界校验、防数据丢失处理、安全防护、无障碍要求、回归用例或缩略交审卡片与表格；当 `NODE_RULES` 缺失或不可读时，`lean_guard_block()` 安全返回空字符串，绝不阻断阶段注入。
5. **接口与 T4 边界**：本模块保持 `interface.json` `1.32` 不变，不引入 `shortcut:` 源码注释，不触碰 `scripts/validate.sh`、`scripts/check-*.py`、`scripts/release*.py` 等 T4 路径。

## 不做什么

- 不在本模块实现只读代码库复用地图 `reuse_map.py` 与 `.agent/config.json` `reuseMap` 开关（留归下一模块 `codebase-reuse-map`）。
- 不修改 `delegate` 侧 `decisions` 驳回透传（留作后续独立跨仓需求）。
- 不削弱 `regression.md` 用例要求，不引入运行时写盘档位切换或 `shortcut:` 源码注释规范。

## 成功标准

- **S1（方案最小解基准落盘）**：`plugins/spec-guard/references/doc-skeletons.md` 与 `workflow-checkpoints.md` 已在「现状调研」「方案取舍」及 `small`「做法」明确最小可读实现基准与复用优先要求，且不新增必填章节、`verify-artifacts` 零报错。
- **S2（节点极简护栏与跨 diff 调用方核查）**：`plugins/spec-guard/references/node-rules.md` 新增 `## 极简实现护栏`（不含 `"交审"`）并在 `## 最终验收` 补跨 diff 调用方核查；`module_stage.py` 复用 `_read_node_section()` 实现 `lean_guard_block()`，在 `NEEDS_DESIGN`/`BUILDING`（含 `workflow: lite`）正确注入且在停点/`coordinator`/`MODULE_DONE`/`DONE`/`quiet-injection` 短路时保持不附加。
- **S3（金丝雀不变量与正反回归）**：`tests/test_workflow_checkpoints.py`、`tests/test_stop_rules.py`、`tests/test_lite_workflow.py` 与 `tests/test-phase-guard.sh` 覆盖核心红线不变量、各阶段正反条件及缺失文件降级。
- **S4（全量门禁通过与零 T4 触碰）**：全量 `scripts/validate.sh`、`tests/test-phase-guard.sh`、`tests/test-verify-artifacts.sh` 及 Python 3.9 兼容运行全部通过，无 T4 路径改动、无本机绝对路径泄露。

## 待定问题

- 无未决需求问题。
