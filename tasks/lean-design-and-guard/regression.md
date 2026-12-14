# 回归测试文档: lean-design-and-guard

需求文档 `spec/lean-design-and-guard.md`，技术方案 `tasks/lean-design-and-guard/design.md`。

## 用例清单

### R1: 文档骨架与检查点规则最小解基准
- 步骤：运行 `tests/test_workflow_checkpoints.py` 与 `tests/test_sg_design_outline.py`，核验 `doc-skeletons.md`、`workflow-checkpoints.md`、`node-rules.md` 已包含复用调研与最小可读实现基准及跨 diff 调用方核查，且不破坏既有 `design` 大纲判定
- 预期：全部断言通过，零新增必填章节冲突
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_workflow_checkpoints.py tests/test_sg_design_outline.py`
- 证据：运行输出

### R2: 极简实现护栏正反注入、缺失降级与 `quiet-injection` 隔离
- 步骤：运行 `tests/test_stop_rules.py`（`LeanGuardBlock`），核验 `NEEDS_DESIGN` 与 `BUILDING`（中英文）注入 `极简实现护栏：` / `Lean implementation guard:`，核验 `final-gate`、`mid-gate`、`spec-review`、`plan-review`、`design-review`、`MODULE_DONE`、`DONE`、`coordinator`、`NODE_RULES` 缺失及 `quiet-injection` 短路均不附加该块
- 预期：所有正反分支及降级行为精准命中
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_stop_rules.py`
- 证据：运行输出

### R3: `workflow: lite` 模式下护栏生效且不带停点关键词
- 步骤：运行 `tests/test_lite_workflow.py` 与 `tests/test-phase-guard.sh`，核验 `workflow: lite` 下 `BUILDING` 输出携带 `极简实现护栏：` 且不含 `"交审"`，以及 `phase-guard.sh` 下 `NEEDS_DESIGN` 与无标记 `BUILDING` 注入预期一致
- 预期：`lite` 与 Shell Hook 集成测试全绿
- 执行方式：command
- 命令：`python3 -B -m unittest tests/test_lite_workflow.py && /bin/bash tests/test-phase-guard.sh`
- 证据：运行输出

### R4: 全量校验与 Python 3.9 兼容检查
- 步骤：运行 `/bin/bash scripts/validate.sh`、`/bin/bash tests/test-verify-artifacts.sh` 与 `/usr/bin/python3` 兼容单测，并核对无 T4 改动与无私有路径
- 预期：全量校验与所有单测退出码 0
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2, R3 |
| S3 | R1, R2, R3 |
| S4 | R4 |

## 受影响的老功能

### R5: 既有停点规则、角色视图与文档产物校验零退化
- 步骤：运行 `tests/test_stop_rules.py` 原有用例、`tests/test-phase-guard.sh` 与 `tests/test-verify-artifacts.sh`，验证既有 `StopNode`、`DesignReviewNode`、`PlanAutoNode`、`NodeRules`、`Describe`、`DocumentationCheckLine` 及多模块 `flow v2` 校验全部通过
- 预期：既有回归用例全部绿灯
- 执行方式：command
- 命令：`/bin/bash tests/test-phase-guard.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出
