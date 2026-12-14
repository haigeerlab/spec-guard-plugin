# 技术方案: lean-design-and-guard

需求文档：`spec/lean-design-and-guard.md`；总体技术方案：`spec/overall/lean-implementation-design.md`。

## 现状调研

- `plugins/spec-guard/references/doc-skeletons.md` 规定了 `design.md` 与 `small` 档骨架，但「现状调研」「方案取舍」和「做法」缺少已有代码/标准库复用优先与零新抽象最小解默认基准要求。
- `plugins/spec-guard/hooks/module_stage.py` 的 `stop_node()` 仅处理停点节点且在 `workflow: lite` 下被跳过（`node = None`），`node_rules(kind)` 读取 `plugins/spec-guard/references/node-rules.md` 对应 `## ` 段落；`test_stop_rules.py` 与 `test_lite_workflow.py` 分别对 `"停点规则"`/`"Stop rules"` 与 `"交审"` 有严格负向断言。
- `tests/test_workflow_checkpoints.py` 与 `tests/test_stop_rules.py` 已在 `scripts/validate.sh --quick` 覆盖内，适合直接承载红线金丝雀断言而不新增 T4 校验脚本。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/references/doc-skeletons.md` | 细化 `design.md`「现状调研」「方案取舍」与 `small`「做法」（不新增二级标题） |
| `plugins/spec-guard/references/node-rules.md` | `## 最终验收` 补跨 diff 调用方核查；新增 `## 极简实现护栏`（不含 `"交审"`） |
| `plugins/spec-guard/references/workflow-checkpoints.md` | `## 技术方案审查` 与最终验收清单同步最小解基准与跨 diff 调用方核查 |
| `plugins/spec-guard/hooks/module_stage.py` | 抽取 `_read_node_section(title)`，新增 `lean_guard_block()` 并在 `_describe_body()` 挂载 |
| `docs/design.md` | 补充 `NEEDS_DESIGN`/`BUILDING` 节点附带极简实现护栏说明 |
| `tests/{test_workflow_checkpoints.py,test_stop_rules.py,test_lite_workflow.py,test-phase-guard.sh}` | 新增金丝雀不变量测试、`LeanGuardBlock` 回归、`lite` 回归与 `test-phase-guard.sh` 同步 |

## 实现方案

1. **文档与契约层最小增量（Zero Breaking）**：
   - 在 `doc-skeletons.md` 现有说明段中补充复用优先与最小可读实现基准，不改动 `DOC_SECTIONS`；在 `workflow-checkpoints.md` 同步。
   - 在 `node-rules.md` 的 `## 最终验收` 增加字段/签名/格式改动核查 diff 外调用方的要求；在文末新增 `## 极简实现护栏`，包含四级选解梯、四类禁止、改共享逻辑先查全部调用方与 Never Cut 红线（避开 `"交审"` 字符）。
2. **`module_stage.py` 挂载逻辑**：
   - 新增常量 `LEAN_GUARD_TITLE = "极简实现护栏"`（不加入 `NODE_TITLES`），抽取共用只读函数 `_read_node_section(title: str) -> str` 供 `node_rules(kind)` 与 `lean_guard_block()` 复用。
   - 新增 `lean_guard_block(stage: str, node: str | None, review_step: str, role_kind: str | None, zh: bool) -> str`：仅当 `stage in ("NEEDS_DESIGN", "BUILDING")`、`node is None`、`not review_step`、`role_kind != "coordinator"` 且 `_read_node_section` 非空时返回 `"\n\n%s\n\n%s" % (label, section.rstrip("\n"))`，其中 `label` 为 `"极简实现护栏："` 或 `"Lean implementation guard:"`。
   - 在 `_describe_body()` 尾部 `stop` 之后拼接 `guard`。由于 `node is None` 时 `stop` 为空，`stop` 与 `guard` 严格互斥；`describe()` 在 `last_state == code` 时仍返回 1 行 `brief_line()`，不附带护栏正文。
3. **金丝雀与正反回归**：
   - `tests/test_workflow_checkpoints.py` 锁定关键短语存活与禁词检查；`tests/test_stop_rules.py` 覆盖 `NEEDS_DESIGN`/`BUILDING` 中英文、各停点/角色/完成态静默、缺失文件降级与 `quiet-injection` 短路；`tests/test_lite_workflow.py` 与 `tests/test-phase-guard.sh` 覆盖 `lite` 与无标记 `BUILDING` / `NEEDS_DESIGN`。

## 接口和数据改动

- 无接口或配置格式改动（`interface.json` 保持 `1.32`，不新增 `.agent/config.json` 字段或本地状态文件）。

## 风险与回滚

- **停点或 `lite` 现有断言冲突**：通过隔离标题（不用 `"停点规则"`/`"Stop rules"`）、护栏正文避开 `"交审"` 及 `tests/` 全量回归消除。
- **回滚**：还原上述 5 个修改文件及 4 个测试文件即可完整回退，零 T4 变更。

## 方案取舍

- **选项 A（采用）**：在 `module_stage.py` 中用独立 `lean_guard_block()` 按 `stage` 挂载，金丝雀校验放 `tests/`。可同时覆盖 `strict` 与 `lite` 且零 T4 变更。
- **选项 B（放弃）**：放进 `stop_node()` 或新建 `scripts/check-*.py`。前者在 `lite` 下失效，后者会不必要地触发 T4 校验器限制。

## 技术选型

沿用 Python 3.9+ 标准库与既有 `module_stage.py` 节点切片读取机制，零第三方依赖、零写盘、零子进程。

## 架构图

```mermaid
flowchart LR
  NR["node-rules.md<br/>## 极简实现护栏"] --> RNS["_read_node_section()"]
  RNS --> NRU["node_rules(kind)<br/>(停点规则)"]
  RNS --> LGB["lean_guard_block()<br/>(NEEDS_DESIGN / BUILDING)"]
  LGB --> DB["_describe_body()"]
  DB --> D["describe()<br/>(quiet-injection 短路不附带)"]
```

## 目录结构

- `plugins/spec-guard/references/{doc-skeletons.md,node-rules.md,workflow-checkpoints.md}`
- `plugins/spec-guard/hooks/module_stage.py`
- `docs/design.md`
- `tests/{test_workflow_checkpoints.py,test_stop_rules.py,test_lite_workflow.py,test-phase-guard.sh}`

## 数据模型

不新增持久化数据模型；仅在 `node-rules.md` 增加受测试锁定的 `## 极简实现护栏` 文本节。

## 模块接口

- 向同批后续模块 `codebase-reuse-map` 提供清晰的挂载定位：M2 将复用 `module_stage.describe()` 中与 `lean_guard_block()` 一致的节点过滤口径（`stage in ("NEEDS_DESIGN", "BUILDING")`、`node != "final-gate"`、`role_kind != "coordinator"`），并在 `last_state != code` 分支后延迟注入复用地图。
