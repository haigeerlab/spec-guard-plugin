# 回归测试文档: skill-bridge-hooks

需求文档 `spec/skill-bridge-hooks.md`，技术方案 `tasks/skill-bridge-hooks/design.md`。

## 用例清单

### R1: AGY `invocationNum == 0` 门控与冷启动零写入
- 步骤：分别用 `PreInvocation`（`invocationNum=0`、缺失/`null`、`1`、`2`、无 Python 分支）及 `SessionStart` 测试 `agy-phase-guard.sh`
- 预期：仅首次/缺失/`null` 放行，非零输出 `{}` 退出 0，`__pycache__` 为 0
- 执行方式：command
- 命令：`/bin/bash tests/test-agy-hook-entry.sh`
- 证据：运行输出

### R2: 跨三宿主 4 轮冷却与压缩复位
- 步骤：测试 Claude `hook_additional_context`、Codex `developer` 与 AGY `SYSTEM_MESSAGE` 下 `<!-- sg-spot: ... -->` 提取与 4 轮截断
- 预期：压缩边界即复位，忽略用户正文伪造，默认 3 行输出不变
- 执行方式：command
- 命令：`python3 -B tests/test_session_context.py`
- 证据：运行输出

### R3: `phase-guard.sh` Spot 快路径与双轨去重
- 步骤：测试形态 A 高置信命中、短输入/禁用 0 Python 启动、形态 B 同轮 Pipeline/Spot 去重与 `workflow=off` 覆盖
- 预期：按三宿主与 MCP 状态差异化注入，零双轨重复
- 执行方式：command
- 命令：`/bin/bash tests/test-phase-guard.sh`
- 证据：运行输出

### R4: 动态 Pipeline 接入与 `interface.json 1.29` 校验
- 步骤：验证 `module_stage.skill_line()` 动态生成与 `interface.json 1.29` `skillBridge` 契约校验
- 预期：校验与技能映射全部退出 0
- 执行方式：command
- 命令：`python3 -B tests/test_sg_skill_map.py && python3 -B scripts/check-interface.py`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2 |
| S3 | R3 |
| S4 | R4 |

## 受影响的老功能

### R5: `/map --json` 既有字段与 `skillLog` 契约向后兼容
- 步骤：运行 `test_map_view.py` 核对 `map_view.build()` 全部既有字段及 `skillLog` 解析
- 预期：下游依赖契约 100% 不变
- 执行方式：command
- 命令：`python3 -B tests/test_map_view.py`
- 证据：运行输出
