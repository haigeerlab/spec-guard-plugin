# 回归测试文档: tool-sensing-learning

需求文档 `spec/tool-sensing-learning.md`，技术方案 `tasks/tool-sensing-learning/design.md`。

## 用例清单

### R1: 本机学习档案 CLI、原子写与安全边界
- 步骤：运行 `learned_tools.py` 预览/确认操作，校验 `state_paths` 路径派生、非 `--confirm` 零写盘、`--confirm` 原子写+读回核对、symlink 拒绝、超容量校验、零 `subprocess` 与项目仓库零文件新增
- 预期：默认预览只输出不建文件，`--confirm` 写入并读回一致，非法/越界输入稳定退出码 2
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R2: 反工具膨胀三段式探测序与三宿主开源参考引导
- 步骤：在 AGY/Codex/Claude 夹具下分别测试已有本机 CLI（`wrangler`/`gh`/`kubectl`）、无 CLI 但 MCP `disabled`/`configured`、三宿主真缺口引导及开源参考优先文案，核对 `sensing-policy.json` 正则编译与零私有路径
- 预期：已有 CLI 时不推冗余 MCP；disabled 时提示启用/鉴权；真缺口按宿主生成市场/配置引导并禁止静默安装
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R3: 学习档案快反射、词边界与拒绝冷却抑制
- 步骤：验证 `adopted` 条目就绪与缺失/禁用两态命中、ASCII 词边界（`cf` 不误命中 `config`）、`dismissed` 冷却期内 0 重复提示、过期或 `remove` 取消后恢复感知
- 预期：快反射精确就绪分级；冷却期内完全抑制重复推销
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R4: 单轮合流上限、冷却复用、冷启动门控与 `doctor` 扩展
- 步骤：测试 Skill + V1 + V2 合流上限 `<= 2`、有 V1 外设时不叠出泛化感知、`sg-spot` 4 轮冷却复用、`phase-guard.sh` 普通对话 0 次 `python3` 启动、`doctor --json` 返回 `learnedTools` 且兼容旧字段
- 预期：合流条数与冷却行为符合契约，普通代码对话 0 多余 Python 冷启动
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R5: 状态路径、命令对称、接口校验与全量门禁
- 步骤：运行 `state_paths` 测试及仓库全部校验器与 `validate.sh`
- 预期：`check-state-paths.py`、`check-interface.py`、`check-command-parity.py`、`check-command-table.py`、`test-codex-command-roots.sh` 及全量 `validate.sh` 全部退出码 0
- 执行方式：command
- 命令：`/bin/bash scripts/validate.sh`
- 证据：运行输出

## 成功标准对照

| 成功标准 | 用例 |
|---|---|
| S1 | R1, R5 |
| S2 | R2 |
| S3 | R3 |
| S4 | R4 |
| S5 | R5 |

## 受影响的老功能

### R6: 既有 `skill-bridge`、V1 感官路由与阶段提示零退化
- 步骤：分别运行 `tests/test-phase-guard.sh`、`tests/test-agy-hook-entry.sh` 与 `tests/test-verify-artifacts.sh` 三套 Shell Hook 回归确认 V1 感官路由与既有阶段门控在未启用 V2 学习档案时保持原有行为
- 预期：三套脚本全绿
- 执行方式：command
- 命令：`/bin/bash tests/test-phase-guard.sh && /bin/bash tests/test-agy-hook-entry.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出
