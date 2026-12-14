# 回归测试文档: sensory-tooling-bridge

需求文档 `spec/sensory-tooling-bridge.md`，技术方案 `tasks/sensory-tooling-bridge/design.md`。

## 用例清单

### R1: 外设目录、三宿主画像与别名解析
- 步骤：加载 `capabilities-catalog.json` 与 `host-profiles.json`，校验 5 项外设、正则编译、三宿主 `capabilityProfiles` 与 `resolve_mcp_alias_state` 优先级
- 预期：5 项完整、三宿主四态模板完备、无本机私有信息
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R2: 三宿主路由、去重、冷却与无 `agent-skills` 独立运行
- 步骤：测试 AGY/Codex/Claude 在已装/禁用/未装场景下的路由输出、与 `agent-skills` 去重、负样本零误触发、4 轮冷却及无 `agent-skills` 时 `phase-guard.sh` 与 `agy-phase-guard.sh` 的行为
- 预期：正样本精准命中、普通排错保持 0 次 `python3` 启动、去重与冷却生效
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R3: `doctor` 体检扩展与接口一致性
- 步骤：校验 `skill_router.py doctor --json` 及文本输出包含 `capabilities` / `capabilitySummary` 且兼容旧字段，运行 `check-interface.py`
- 预期：向后兼容且接口检查通过
- 执行方式：command
- 命令：`python3 -B scripts/check-interface.py`
- 证据：运行输出

### R4: 仓库全量检查与 Hook 回归
- 步骤：运行全量校验与三套 Hook 回归脚本
- 预期：全部退出码 0
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2 |
| S3 | R2 |
| S4 | R2 |
| S5 | R3, R4 |

## 受影响的老功能

### R5: 既有 `skill-bridge` 与阶段注入零退化
- 步骤：运行 Hook 入口与全量 `skill-bridge` 既有回归确认原有行为与冷启动门控无退化
- 预期：`test-phase-guard.sh`、`test-agy-hook-entry.sh` 与 `test-verify-artifacts.sh` 全绿
- 执行方式：command
- 命令：`/bin/bash tests/test-phase-guard.sh`
- 证据：运行输出
