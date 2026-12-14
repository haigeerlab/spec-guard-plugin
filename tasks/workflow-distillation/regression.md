# 回归测试文档: workflow-distillation

需求文档 `spec/workflow-distillation.md`，技术方案 `tasks/workflow-distillation/design.md`。

## 用例清单

### R1: 轨迹账本安全持久化、`allow_abbrev=False` 与统一容量校验
- 步骤：运行 `pattern_journal.py` 预览与 `--confirm` 操作，核验 `state_paths.state_dir("pattern-journal")` 路径派生、拒绝 `.git` 仓库内路径、拒绝 `--conf` 缩写（退出码 2）、非普通文件/FIFO/`>=64KB`/symlink 拒绝、预览与确认同口径容量校验、原子写后读回不一致退出码 4 及零 `subprocess`
- 预期：默认预览只输出不写盘，`--confirm` 写入并读回一致，越界与非法缩写稳定拦截且业务仓库 0 新增文件
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R2: 4+1 级沉淀分流、`kb:save` 联动与学习档案反哺
- 步骤：在三宿主夹具下分别测试 `pattern_journal.py plan` 的 `kb`（已装 vs 未装 `kb` 插件）、`sop`、`skill`、`script`、`mcp-proposal`（仅输出立项摘要而不建代码工程），以及 `mark-distilled --register-tool --confirm` 联动写入 `~/.spec-guard/learned-tools/tools.json` 并在容量受限时正确拒写
- 预期：已装 `kb` 时准确给出 `delegateTo: "kb:save"`，`mcp-proposal` 仅输出草稿，联动写入受 `learned_tools.py` 容量与原子安全边界约束
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R3: 稀缺反思 Hook 感知、预算约束、冷却抑制与零开销门控
- 步骤：验证 `phase-guard.sh` 在无 `agent-skills` 且无未抑制候选、无沉淀语境的普通代码/单测（如 Docker 单测）保持 0 次 `python3` 启动；显式反思/沉淀语境命中时合流总条数 `<= 2`、`sg-spot` 4 轮冷却生效、`dismiss` 冷却抑制有效且 Hook 零写盘、零 `__pycache__`
- 预期：日常开发 0 打扰、0 Python 冷启动；命中时精准合流并在冷却期内抑制重复提示
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R4: 学习档案新陈代谢（`touch`、`audit`、`prune`）与 `doctor` 健康度扩展
- 步骤：构造含正常 `adopted`、缺失工具（`missing-tool`）、超过 90 天未使用（`stale`）、过期冷却（`expired-dismiss`）与重叠条目的夹具档案，测试 `touch --confirm` 计数更新、只读 `audit` 分类、默认 `prune` 只预览不改文件、`prune --confirm` 原子清理（且不删磁盘上任意用户资产文件）及 `doctor --json` 增量字段
- 预期：`audit` 精准分类不写盘，`prune` 预览与确认行为严格区分，用户资产零误删，`doctor --json` 向后兼容旧字段
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R5: 状态路径、命令对称、全局入口例外与全量门禁
- 步骤：运行 `tests/test_state_paths.py`、`tests/test_project_link.py`、`tests/test_map_view.py`、`tests/test_sg_skill_map.py` 与全量 `scripts/validate.sh`（覆盖 `interface.json` `1.32`、`commands/distill.md` ↔ `spec-guard-ops` 参数对称、`docs/commands.md`、`check-state-paths.py`）
- 预期：全部测试与校验器通过，退出码 0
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

### R6: V1 感官外设、V2 领域学习路由与既有阶段门控零退化
- 步骤：运行 `tests/test-phase-guard.sh`、`tests/test-agy-hook-entry.sh` 与 `tests/test-verify-artifacts.sh` 验证原有阶段守卫、V1 感官桥接、V2 领域感知及各宿主 `Homes`/状态隔离在 V3 接入后保持完全兼容
- 预期：三套脚本全绿
- 执行方式：command
- 命令：`/bin/bash tests/test-phase-guard.sh && /bin/bash tests/test-agy-hook-entry.sh && /bin/bash tests/test-verify-artifacts.sh`
- 证据：运行输出
