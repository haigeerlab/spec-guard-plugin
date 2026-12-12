# 回归测试文档: skill-bridge-core

需求文档 `spec/skill-bridge-core.md`，技术方案 `tasks/skill-bridge-core/design.md`。

## 用例清单

### R1: 注册中心与正则合法性
- 步骤：加载 `skills-catalog.json` 与 `host-profiles.json`，校验 26 项覆盖、`claude`/`codex`/`agy` 三宿主画像及正则编译
- 预期：全部 26 项合法、无本机路径泄漏
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R2: Spot 黄金样本正负触发与零子进程探测
- 步骤：运行 32+ 中英正/负黄金样本、patch `subprocess.run`、越界软链、`64 KB` 超限、MCP 三态与 `< 30ms` 延迟断言
- 预期：负样本 0% 误触发、正样本命中与 MCP 三态条件降级均通过
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R3: Pipeline 路由、冷却过滤与 `doctor` 自检
- 步骤：测试 `route_pipeline` 各位置输出、`cooldown_ids`/`exclude_ids` 过滤及 `skill_router.py doctor --json`
- 预期：返回完整 `schemaVersion: 1` 自检 JSON 与正确提示
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R4: 全量命令与仓库门禁校验
- 步骤：运行仓库全量检验含命令对称性、`check-command-names` 与本地路径扫描
- 预期：全量校验退出 0
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1 |
| S2 | R2 |
| S3 | R2 |
| S4 | R3, R4 |

## 受影响的老功能

### R5: 既有兄弟插件探测与普通仓默认行为保持兼容
- 步骤：运行兄弟插件与前置命令表测试确认无退化
- 预期：既有探测逻辑与命令注册行为与改前一致
- 执行方式：command
- 命令：`python3 -B tests/test_sibling_plugins.py`
- 证据：运行输出
