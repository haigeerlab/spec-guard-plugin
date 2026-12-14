# 总体技术方案：`spec-guard` 防过度设计与极简实现融合

- **对应 PRD**：`spec/overall/lean-implementation-prd.md`
- **适用仓库**：`spec-guard-plugin`（承载插件 `plugins/spec-guard`，当前基线 `v0.107.0` / 接口 `1.32`）
- **覆盖宿主**：Antigravity（AGY） / OpenAI Codex / Claude Code
- **约束基线**：纯 Python 3.9+ 标准库 + macOS Bash 3.2；Hook 纯只读零写盘、无激活项目 0 输出、常规轮次 `quiet-injection` 0 额外开销；公开仓零私有路径；不触碰 `.github/autopilot.yml` 定义的 T4 路径（`scripts/validate.sh`、`scripts/check-*.py`、`scripts/release*.py`）。

## 现状调研

- `plugins/spec-guard/references/doc-skeletons.md`：`design.md` 6/10 节骨架与 `small` 档「做法」当前无复用优先与最小解默认基线说明。
- `plugins/spec-guard/references/node-rules.md` 与 `plugins/spec-guard/hooks/module_stage.py`：`stop_node()` 仅处理停点节点，`node_rules()` 与 `stop_rules_block()` 按 `NODE_TITLES` 切片读取；在 `_describe_body()` 中，`workflow: lite` 下 `node = None`，因此编码极简护栏不能寄生于 `stop_node()`，必须按 `stage in ("NEEDS_DESIGN", "BUILDING")` 独立挂载。
- `module_stage.describe()` 目前先调 `_describe_body()` 再比对 `last_state != code` 决定是否短路返回 1 行 `brief_line()`；后续 M2 复用地图若放进 `_describe_body()` 会导致常规续跑白扫仓库，必须放在 `describe()` 确认 `last_state != code` 之后延迟执行。
- `plugins/spec-guard/hooks/project_config.py` 已具备 `DEFAULTS`、`config-per-key` 逐键容错与 `/spec-guard:config` 预览写入机制。
- `plugins/spec-guard/hooks/agy-phase-guard.sh` 通过 `invocationNum == 0` 门控与 `SessionStart` 保护 AGY Prompt Cache。
- `tests/test_workflow_checkpoints.py` 与 `tests/test_stop_rules.py` 已纳入 `scripts/validate.sh --quick` 与全量校验，可承载金丝雀不变量断言而不触碰 T4 `scripts/check-*.py`。

## 影响面

- **M1（`lean-design-and-guard`）**：`plugins/spec-guard/references/{doc-skeletons.md,node-rules.md,workflow-checkpoints.md}`、`plugins/spec-guard/hooks/module_stage.py`、`docs/design.md`、`tests/{test_workflow_checkpoints.py,test_stop_rules.py,test_lite_workflow.py,test-phase-guard.sh}`。
- **M2（`codebase-reuse-map`）**：`plugins/spec-guard/hooks/reuse_map.py`（新增）、`plugins/spec-guard/hooks/{module_stage.py,project_config.py,verify-artifacts.sh}`、`plugins/spec-guard/commands/config.md`、`plugins/spec-guard/skills/spec-guard-ops/SKILL.md`、`plugins/spec-guard/interface.json`（`1.32` → `1.33`）、`docs/{design.md,commands.md}`、`README.md`、`README.en.md`、`tests/{test_reuse_map.py,test_project_config.py,test_map_view.py,test-phase-guard.sh}`。

## 技术选型

- 100% 沿用 Python 3.9+ 标准库（`pathlib`、`re`、`os`、`stat`、`time`、`subprocess` 仅限受控 `git ls-files` 带超时）与现有 `module_stage.py` 注入链，零第三方依赖、零写盘状态。

## 架构

```mermaid
flowchart LR
    U["用户输入 / SessionStart / Compact"] --> G["phase-guard.sh / agy-phase-guard.sh<br/>激活探测 + AGY invocationNum==0 门控"]
    G --> D["module_stage.describe()<br/>计算阶段状态与 state_key"]
    D --> Q{"last_state == code ?<br/>(quiet-injection)"}
    Q -- "是 (常规续跑)" --> B["返回 1 行 brief_line<br/>0 护栏冗余 · 0 仓库扫描"]
    Q -- "否 (状态切换 / 新会话 / 压缩)" --> FULL["组装完整阶段正文"]
    FULL --> M1{"stage ∈ {NEEDS_DESIGN, BUILDING}<br/>且非停点 / coordinator ?"}
    M1 -- "是" --> GUARD["注入 M1 极简实现护栏<br/>(strict 与 workflow: lite 同享)"]
    M1 -- "否" --> TAIL["附 STATE_MARK 输出"]
    GUARD --> M2{"reuseMap == 'on' ?"}
    M2 -- "是" --> MAP["延迟执行 M2 reuse_map.build_map()<br/>白名单 + 禁 symlink + <=1.5s fail-open"]
    M2 -- "否" --> TAIL
    MAP --> TAIL
```

## 目录结构

- `plugins/spec-guard/references/{doc-skeletons.md,node-rules.md,workflow-checkpoints.md}`
- `plugins/spec-guard/hooks/{module_stage.py,project_config.py,reuse_map.py}`
- `plugins/spec-guard/interface.json`
- `docs/{design.md,commands.md}`、`README.md`、`README.en.md`
- `tests/{test_workflow_checkpoints.py,test_stop_rules.py,test_lite_workflow.py,test_reuse_map.py,test-phase-guard.sh}`
- 本机状态目录 `~/.spec-guard/` 不新增任何状态文件。

## 数据模型

- **M1 `node-rules.md` 章节模型**：新增独立 `## 极简实现护栏` 小节，由 `module_stage.py` 按章节标题读取，不加入 `NODE_TITLES` 与 `stop_node()`；正文严格避免引入影响 `lite` 回归断言的停点关键词（如 `"交审"`）及 `"停点规则"`/`"Stop rules"` 前缀。
- **M2 `.agent/config.json` 配置键**：`"reuseMap": "on" | "off"`（默认 `"on"`），沿用 `config-per-key` 逐键容错。
- **M2 `reuse_map.py` 输出契约**：纯文本块（标题行 + `<dir>/: sym1, sym2, ...`），硬上限 `2000` 字符，不参与 `state_key()` 的 `facts` 哈希计算。

## 实现方案

1. **M1（`lean-design-and-guard`）**：
   - 在 `doc-skeletons.md` 的 `design.md`「现状调研」「方案取舍」与 `small` 档「做法」补充复用优先与最小可读实现默认基准（零新增必填节）；在 `workflow-checkpoints.md` 同步技术方案最小解基准与最终验收跨 diff 调用方核查；
   - 在 `node-rules.md` 的 `## 最终验收` 补充跨 diff 未触及调用方核查，并在末尾新增 `## 极简实现护栏`；
   - 在 `module_stage.py` 提取 `_read_node_section(title)` 供 `node_rules()` 与新增的 `lean_guard_block(stage, node, review_step, role_kind, zh)` 共用，仅在 `stage in ("NEEDS_DESIGN", "BUILDING")` 且 `node is None`、无待复审阻断 `review_step`、非 `coordinator` 时附加护栏块（标题 `极简实现护栏：` / `Lean implementation guard:`）；
   - 在 `tests/test_workflow_checkpoints.py`、`tests/test_stop_rules.py`、`tests/test_lite_workflow.py` 与 `tests/test-phase-guard.sh` 补齐金丝雀不变量与正反回归。
2. **M2（`codebase-reuse-map`）**：
   - 新增纯标准库 `reuse_map.py`（优先 `git ls-files` 带 `0.5s` 超时，非 git 降级有限深度不跟软链遍历、`SAFE_PATH` 路径白名单、共享目录优先、单文件 ≤64 KB 正则抽顶层符号、`deadline = time.monotonic() + 1.5` fail-open、硬上限 `2000` 字符）；
   - 在 `module_stage.describe()` `last_state != code` 之后按条件延迟挂载 `reuse_map.build_map()`，并在 `project_config.py` / `interface.json`（`1.32` → `1.33`）登记 `reuseMap`。

## 接口和数据改动

- **M1**：`interface.json` 保持 `1.32` 不变，无新增配置键或持久化文件。
- **M2**：`interface.json` 增量升至 `1.33`（向后兼容扩展 `reuseMap` 契约）；`.agent/config.json` 新增可选键 `"reuseMap": "on" | "off"`（缺省为 `"on"`）。

## 风险与回滚

- **安全与性能风险**：通过 `SAFE_PATH` 白名单防止恶意文件名注入 Prompt，禁用 symlink 遍历防止目录环挂死，`1.5s` 超时严格 fail-open，且只在 `quiet-injection` 状态变更后触发以保障常规轮次零开销。
- **质量误伤风险**：金丝雀测试锁定 Never Cut 红线不被误删；`final-gate` 下自动隐藏构建护栏以免干扰验收卡片。
- **关闭与回滚**：M2 可经 `.agent/config.json` `"reuseMap": "off"` 一键关闭；M1/M2 均不碰 T4 文件，可独立回退对应文件与测试。

## 方案取舍

- **护栏挂载点**：选用独立 `lean_guard_block()` 按 `stage` 挂载而非塞入 `stop_node()`——后者在 `workflow: lite` 下因 `node = None` 会完全失效。
- **复用地图执行时机**：放在 `describe()` `last_state != code` 之后且不进 `state_key()` `facts`——避免 `brief_line()` 常规轮次白扫仓库或破坏 Prompt Cache 稳态。
- **金丝雀校验落点**：落入 `validate.sh --quick` 必跑的 `tests/` 套件，而非新建命中 T4 的 `scripts/check-*.py`。
