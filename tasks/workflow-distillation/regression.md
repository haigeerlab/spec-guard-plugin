# 回归测试文档: workflow-distillation

需求文档 `spec/workflow-distillation.md`，技术方案 `tasks/workflow-distillation/design.md`。

## 用例清单

### R1: 轨迹账本安全持久化、`allow_abbrev=False` 与统一容量校验
- 步骤：运行 `pattern_journal.py` 预览与 `--confirm` 操作，核验 `state_paths.state_dir("pattern-journal")` 路径派生、拒绝 `.git` 仓库内路径、拒绝 `--conf` 缩写（退出码 2）、非普通文件/FIFO/`>=64KB`/symlink 拒绝、预览与确认同口径容量校验、原子写后读回不一致退出码 4 及零 `subprocess`
- 预期：默认预览只输出不写盘，`--confirm` 写入并读回一致，越界与非法缩写稳定拦截且业务仓库 0 新增文件
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R2: 4+1 级沉淀分流、`kb:save` 三态联动与跨档案反哺容错
- 步骤：在三宿主夹具下测试 `pattern_journal.py plan` 未传 `--level` 时仅输出选型对照表、传 `kb` 时覆盖「已启用（只输出 `delegateTo: "kb:save"`） / 已安装但禁用 / 未安装（均给 Markdown 草稿且零写盘）」三态、`sop`/`skill`/`script`（含开源参考复用提示）、`mcp-proposal`（仅立项草稿）；测试 `mark-distilled --register-tool --confirm` 在 `learned-tools` 超容量拒写、模拟第二步写 `journal.json` 失败及幂等重试时的两份档案状态
- 预期：未传 `--level` 不猜级，`kb` 三态全部零写盘不建第二套库，`learned-tools` 拒写时 `journal.json` 零改动且支持幂等重试
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R3: 稀缺反思 Hook 感知、冷却抑制与零子进程/零 Python 冷启动门控
- 步骤：在含损坏 `journal.json` 及摘要含 `"candidate"` 文本的离线夹具下测试普通代码与单测（如 Docker 单测）请求，验证 `phase-guard.sh` 保持 0 次 `python3` 启动且预筛不派生任何外部子进程；再验证显式反思/沉淀语境命中时合流总条数 `<= 2`、`sg-spot` 4 轮冷却、`dismiss` 冷却及 Hook 零写盘、零 `__pycache__`
- 预期：日常与单测对话 0 次 Python 启动、0 外部子进程；显式语境精准合流且冷却期内 0 重复打扰
- 执行方式：command
- 命令：`python3 -B tests/test_skill_bridge.py`
- 证据：运行输出

### R4: 学习档案新陈代谢（`touch`、`audit`、`prune`）与 `doctor` 健康度扩展
- 步骤：构造含正常 `adopted`、单条仍可用旧映射与同域新启用官方插件/MCP 重叠、同域多条有效映射、缺失工具（`missing-tool`）、超 90 天未刷新（`stale`）与过期冷却（`expired-dismiss`）的夹具，测试 `touch --confirm`、只读 `audit`、`prune` 预览后并发插入 `touch` 刷新某条为 `healthy` 再 `--confirm`（确认受保护不被误删且磁盘用户资产零删除）以及 `doctor --json` 增量字段
- 预期：`audit` 精准分类不写盘（含官方插件重叠识别），`prune --confirm` 不误删已转健康的条目与任何磁盘用户文件，`doctor --json` 向后兼容旧字段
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
