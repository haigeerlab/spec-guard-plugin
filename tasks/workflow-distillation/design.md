# 技术方案: workflow-distillation

需求文档：`spec/workflow-distillation.md`；总体技术方案：`spec/overall/agent-capability-evolution-design.md`。

## 现状调研

- `plugins/spec-guard/hooks/state_paths.py` 已通过 `state_dir(name)` 统一派生本机状态目录（支持 `SPEC_GUARD_STATE_DIR` 覆盖，受 `scripts/check-state-paths.py` 守护）。
- `plugins/spec-guard/hooks/learned_tools.py`（V2）已落地 `~/.spec-guard/learned-tools/tools.json` 的只读加载、安全校验（`allow_abbrev=False`、`O_NONBLOCK | O_NOFOLLOW`、`MAX_STORE_BYTES = 65536`、`.git` 拒绝、共享序列化校验、原子替换读回校验退出码 `4`），并已预留 `lastUsedAt` 与 `hitCount` 字段，但尚无显式 `touch`、`audit`、`prune` 管理子命令。
- `plugins/spec-guard/hooks/sibling_plugins.py` 已提供 `is_plugin_enabled_readonly(project, host, plugin)`，可在零 `subprocess` 下只读探测 `kb` 插件是否在 Claude / Codex / AGY 启用。
- `plugins/spec-guard/hooks/skill_router.py`（接口 `1.31`）已在 `spot` 中合流 Skill + V1 外设 + V2 学习/感知，并扩展了 `doctor --json` 输出；`phase-guard.sh` 在 `SPEC_GUARD_STATE_DIR` 下保持纯 Bash 3.2 快路径。
- `tests/test_project_link.py` `EntryPointsFollow` 校验所有非豁免 `commands/*.md` 是否调用 `project_link.py follow`；全局本机入口（如 `commands/learned-tools.md`）需显式登记豁免。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/pattern_journal.py` | 新增 V3 轨迹账本与 4+1 级沉淀分流、预览/`--confirm` 管理 CLI（经 `state_paths.state_dir("pattern-journal")` 派生路径，只读探测 `kb` 插件与安全联动 `learned_tools.py`） |
| `plugins/spec-guard/hooks/learned_tools.py` | 增量扩展 FR-6：`touch`、`audit`（`missing-tool`/`stale`/`expired-dismiss`/`overlap`）、`prune`（预览/`--confirm`）及统一 `health` 汇总 |
| `plugins/spec-guard/hooks/skill_router.py` | 增量新增 `match_distillation_candidate`、`route_distillation` 接入 `spot`（遵守总预算 `<= 2` 与冷却优先让位），并在 `doctor` 增量返回 `learnedTools.health` 与 `patternJournal` |
| `plugins/spec-guard/hooks/phase-guard.sh` | 新增纯 Bash 3.2 内建 `raw_may_match_distill` 显式语境预筛（零子进程、不预读 `journal.json`） |
| `plugins/spec-guard/commands/distill.md` | 新增全局 `/spec-guard:distill` 命令（不调用 `project_link.py follow`） |
| `plugins/spec-guard/skills/spec-guard-ops/SKILL.md` | 扩展 `## learned-tools`（补充 `touch`/`audit`/`prune`）并新增 `## distill` 对称路由与全部参数 |
| `plugins/spec-guard/skills/skill-bridge/SKILL.md` | 同步 `doctor --json` 新增 `learnedTools.health` 与 `patternJournal` 说明 |
| `plugins/spec-guard/interface.json` | 接口升 `1.32`，扩展 `skillBridge`、`learnedTools`，新增顶层 `workflowDistillation` 声明 |
| `docs/design.md`、`docs/commands.md`、`README.md`、`README.en.md` | 登记 `pattern-journal` 状态布局、命令对照、接口 `1.32` 与隐私/只读说明 |
| `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map,test_project_link}.py`、`tests/test-phase-guard.sh` | 覆盖 V3 CLI、安全边界、`kb:save` 联动、FR-6 体检清理、冷启动零开销与 `distill.md` 全局入口豁免 |

## 实现方案

1. **轨迹账本与 4+1 级分流模块（`pattern_journal.py`）**：
   - 纯 Python 3.9+ 标准库 + `state_paths.py`，零 `subprocess`、零联网。复用 `learned_tools.py` 验证过的安全持久化模型：单文件 `journal.json`（上限 64 KB / 100 条），单条支持 `id`、`signal`（`repeat|workaround|correction`）、`triggers`、`level`（`kb|sop|skill|script|mcp-proposal`）、`status`（`candidate|distilled|dismissed`）、`summary`、`artifactRef`、`cooldownUntil`、`createdAt`、`updatedAt`。
   - `record`/`mark-distilled`/`dismiss`/`remove`/`reset` 均设 `allow_abbrev=False`，默认仅打印预览，加 `--confirm` 先校验非 `.git` 仓库路径再经 `.journal.lock` 加锁原子落盘并读回校验（不一致退出码 `4`）。
   - `plan`（纯只读）：按显式 `--level` 输出结构化引导与极简草稿（未传 `--level` 时不做描述关键词推测，只输出 4+1 分级对照提示由模型按规律稳定度选择）。当 `level == "kb"` 时只读检查 `kb` 插件在当前宿主的三态：`enabled`（输出 `delegateTo: "kb:save"` 载荷）、`disabled`（提示先启用并附 Markdown 草稿）或 `absent`（附 Markdown 草稿与安装提示），三种状态均零写盘；`sop`/`skill`/`script` 输出开源参考优先提醒与精简骨架；`mcp-proposal` 仅输出标准化立项摘要卡片。
   - `mark-distilled --register-tool --confirm`：按「先写 `learned-tools/tools.json` → 再写 `pattern-journal/journal.json`」顺序执行；若第一步因容量或合法性校验拒写则提前中止且两份档案保持未改动，若第一步已落盘而第二步失败则返回明确部分成功诊断，再次以同一 `--id` 重试可幂等收敛。
2. **本机学习档案新陈代谢扩展（`learned_tools.py`）**：
   - `touch --id <id> --confirm`：加锁把指定条目 `hitCount += 1`、`lastUsedAt = utc_now()`、`updatedAt = utc_now()`；不支持未指定的全量批量改写，Hook 永不调用。
   - `audit_store(store, project, host, env_snapshot, policy=None, stale_days=90, now=None)`（纯只读内存计算）：结合 `shutil.which`（CLI）、`sibling_plugins`（MCP/Plugin）与 `env_snapshot`（当前宿主已启用官方插件/MCP/Skill）及 `sensing-policy.json` 领域工具映射把每条归入 `healthy`、`missingTool`、`stale`（`adopted` 且参考时间戳距今 `> stale_days` 天）、`expiredDismiss`（`dismissed` 且 `cooldownUntil <= now`）、`overlap`（覆盖「同域多条有效 `adopted`」与「单条仍可用旧映射对应工具在同域已被当前宿主新启用的官方插件/MCP 覆盖」两类冲突），输出摘要供 `doctor --json` 与 `audit --json` 复用。
   - `prune`：默认只读列出命中分类（默认 `expired-dismiss` + `missing-tool` + `stale`，支持 `--category` / `--id` 过滤）的待清理条目与更新后序列化大小；加 `--confirm` 时先在锁内重新评估当前实时健康状态（仅允许清理仍处于目标非健康/过期分类中的条目；若预览后期间被 `touch` 刷新或新增为 `healthy` 则受保护跳过并给出变更提示），绝不触碰档案外的任何用户磁盘文件。
3. **Hook 门控与路由合流（`phase-guard.sh` + `skill_router.py`）**：
   - `phase-guard.sh`：严格仅用 Bash 3.2 内建语法（零 `wc`、零 `grep` 等外部子进程）在 `raw_may_match_distill()` 中先排除普通单测与 git/格式指令，仅在命中显式复盘/沉淀/踩坑/总反复错等语境词时返回 0 放行；不检查 `journal.json` 文本内容，确保普通纯代码与单测对话在任意 `journal.json` 状态（含损坏或摘要含 `"candidate"`）下都保持 0 次 `python3` 启动与 0 次子进程派生。
   - `skill_router.py`：`spot()` 按「Skill（<= 2）→ V1 感官（余量 <= 1）→ V2 学习/感知（余量 <= 1）→ V3 反思沉淀（仅当余量 >= 1 且本轮未产出强 V1/V2 新发现、且未处于 `distill-*` 冷却与 `dismiss` 冷却时，从 `journal.json` 有效候选或显式语境输出 1 句引导）」合流，总输出 `<= 2`；`doctor()` 在 `learnedTools` 下增附 `health` 摘要并在顶层增附 `patternJournal` 汇总。

## 接口和数据改动

| 接口/产物 | 说明 | 旧调用方 |
|---|---|---|
| `interface.json` (`1.31` → `1.32`) | `skillBridge` `doctor` 增量含 `learnedTools.health` 与 `patternJournal`；`learnedTools` 增量列 `touch`/`audit`/`prune`；新增顶层 `workflowDistillation` | 向后兼容，1.x 不破坏 |
| `skill_router.py spot --json` | 增量新增 `"distillation": [...]` 列表（无命中时为空 `[]`） | 保留旧字段与总条数 `<= 2` |
| `~/.spec-guard/pattern-journal/journal.json` | 轨迹与沉淀候选 JSON（`schemaVersion: 1`，`entries: [...]`） | 仅本机状态目录，项目仓库无改动 |

## 风险与回滚

- **日常开发误弹窗烦人**：通过窄化显式复盘/沉淀语境正则、仅在余量允许且无其它新感知时触发、`sg-spot` 4 轮冷却及 `dismiss` 30 天/永久抑制四重收窄；可通过 `skillBridge=off|pipeline-only` 一键关闭。
- **新陈代谢误删用户资产**：`prune` 物理上仅删 `~/.spec-guard/learned-tools/tools.json` 内的 JSON 记录（默认只预览、`--confirm` 写盘），完全不触及项目或宿主的 `SKILL.md` / 文档 / 脚本；`audit` 保持只读。
- **回滚**：移除 `pattern_journal.py`、`commands/distill.md`，还原 `learned_tools.py`、`skill_router.py`、`phase-guard.sh`、`host-profiles.json`（无需改若未改）/ `SKILL.md` / `interface.json`（`1.32 -> 1.31`）与测试/文档即可完整退回 V2。

## 方案取舍

- **选项 A（采用）**：沿用 V2 验证过的纯标准库 JSON 状态文件 + 预览/`--confirm` 显式写入 + Hook 100% 只读 + 联动本机 `kb:save` 的最小闭环，避免一切外部依赖与后台进程。
- **选项 B（放弃）**：每次对话结束自动写盘统计或后台跑 LLM 总结脚本。违背 Hook 毫秒级零网络零写盘底线且极易造成数据膨胀与误沉淀，故放弃。

## 技术选型

Python 3.9+ 标准库（`argparse`、`contextlib`、`datetime`、`fcntl`、`json`、`os`、`pathlib`、`re`、`shutil`、`stat`、`tempfile`）+ macOS Bash 3.2 内建语法，零第三方依赖、零 `subprocess`、零联网。

## 架构图

```mermaid
flowchart LR
  IN["用户输入"] --> PG["phase-guard.sh\n纯 Bash 3.2 raw_may_match_distill (0子进程)"]
  PG --> SR["skill_router.py spot / doctor"]
  PJ["pattern_journal.py (只读 load_journal)\n~/.spec-guard/pattern-journal/journal.json"] --> SR
  LT["learned_tools.py\n(audit / touch / prune)"] --> SR
  KB["sibling_plugins\n三态探测 (enabled / disabled / absent)"] --> PLAN["pattern_journal.py plan (4+1级分流)"]
  PLAN -- "kb已启用" --> KBS["引导转交 kb:save (零写盘)"]
  PLAN -- "kb禁用/未装" --> KBD["Markdown知识草稿 (零写盘)"]
  PLAN -- "sop/skill/script/mcp-proposal" --> SKEL["开源参考提示 + 精简草稿"]
  PLAN -- "mark-distilled --register-tool --confirm" --> LT
```

## 目录结构

- `plugins/spec-guard/hooks/{pattern_journal.py,learned_tools.py,skill_router.py,phase-guard.sh}`
- `plugins/spec-guard/commands/distill.md`
- `plugins/spec-guard/skills/{spec-guard-ops,skill-bridge}/SKILL.md`
- `plugins/spec-guard/interface.json`
- `docs/{design,commands}.md`、`README.md`、`README.en.md`
- `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map,test_project_link}.py`、`tests/test-phase-guard.sh`

## 数据模型

- **`journal.json`（`schemaVersion: 1`）**：`entries` 每条含 `id`（kebab-case `1..64`）、`signal`（`repeat|workaround|correction`）、`level`（`kb|sop|skill|script|mcp-proposal`）、`status`（`candidate|distilled|dismissed`）、`triggers`（`1..12`）、`summary`（净化文本 `<= 240`）、`artifactRef`（可选引用/名称 `<= 160`）、`cooldownUntil`（UTC 或 `null`）、`createdAt`、`updatedAt`。
- **`learned_tools.py` `audit` 输出**：`summary: {total, adopted, dismissed, healthy, missingTool, stale, expiredDismiss, overlap}` 与按分类列出的条目详情清单。
