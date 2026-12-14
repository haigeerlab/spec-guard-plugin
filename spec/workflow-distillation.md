# Spec: workflow-distillation

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-capability-evolution-design.md -->

## 目标

为 `spec-guard` 补齐第三层「轻量自我反思、4+1 级自动沉淀分流与本机资产新陈代谢」能力（V3）：在 V1 基础手眼鼻与 V2 全领域感知/学习档案的基础上，当用户在 Antigravity（AGY）、Codex 或 Claude Code 中遇到重复手工操作、多步试错绕弯或显式纠偏后，以极低噪声提供 1 句稀缺沉淀引导与预览确认式脚手架生成（优先转交已装 `kb` 插件的 `kb:save`，或分流为 SOP / `SKILL.md` / 轻量脚本 / MCP 立项摘要草稿并反哺至 `~/.spec-guard/learned-tools/tools.json`）；同时为本机学习档案与轨迹账本补齐 `touch` / `audit` / `prune` 新陈代谢体检与安全清理闭环，确保长期越用越顺手而不臃肿过期。

## 给谁用

- 希望把高频重复操作、复杂排错经验或个人偏好习惯固定成可复用经验/SOP/Skill/脚本的三宿主开发者。
- 已安装或未安装 `kb` 插件、希望避免跨会话“每次像新手重头摸索”或避免“半年后过时条目污染上下文”的使用者（通过 `/spec-guard:distill` 与 `/spec-guard:learned-tools`）。
- 消费 `skill_router.py doctor --json` 与 `interface.json`（`1.32`）诊断健康度的维护与检查工具。

## 使用场景

1. **稀缺反思与显式沉淀触发（FR-5）**：用户完成一轮绕弯排错、重复操作 ≥ 2 次或在对话中纠正了 AI 流程，仅在命中显式复盘/沉淀/踩坑总结语境时，Hook 才注入 1 句轻量引导（带 `<!-- sg-spot: distill-... -->` 4 轮冷却）；普通纯代码与单测对话保持 0 弹窗、0 次 Python 启动。
2. **4+1 级沉淀智能分流与 `kb:save` 联动（FR-5）**：用户通过 `/spec-guard:distill plan`（或由 Agent 按提示调用）评估某条规律的稳定度并选择分级（`kb` / `sop` / `skill` / `script` / `mcp-proposal`）：
   - 选 `kb` 时只读探测本机是否已启用 `kb` 插件：已装则明确给出转交 `kb:save` 的摘要载荷，不另建第二套知识库；未装则给出标准 Markdown 知识条目草稿与安装 `kb` 插件建议。
   - 选 `sop` / `skill` / `script` 时附「开源参考优先」核对提示，生成符合渐进式披露规范的精简骨架预览（所有落盘须用户确认）。
   - 选 `mcp-proposal` 时只输出标准化立项摘要草稿（目标、边界、接口、为何现成 CLI/Skill 不够），绝不在业务会话一键生成重型工程代码。
3. **沉淀结果反哺 V2 学习档案（FR-5 闭环）**：确认沉淀为可复用载体后，可通过 `pattern_journal.py` 记为 `distilled` 并按需联动 `--register-tool` 写入 `~/.spec-guard/learned-tools/tools.json`，让下一次遇到同类触发词时由 V2 快反射直接命中。
4. **轨迹记录、忽略冷却与生命周期追踪（FR-5 / FR-6）**：通过 `pattern_journal.py` 显式管理本机 `~/.spec-guard/pattern-journal/journal.json`（支持 `list` 与预览/`--confirm` 的 `record` / `plan` / `mark-distilled` / `dismiss` / `remove` / `reset`），其中 `dismiss` 默认冷却 30 天（`--days 0` 永久直至移除）。
5. **新陈代谢存活性体检与安全清理（FR-6）**：通过 `learned_tools.py touch --confirm` 显式刷新某条本机工具的 `lastUsedAt` 与 `hitCount`；通过 `learned_tools.py audit`（纯只读）与 `skill_router.py doctor` 识别四类老化信号——`missing-tool`（关联 CLI/MCP/Plugin/Skill 已不存在或禁用）、`stale`（超过默认 90 天未刷新使用）、`expired-dismiss`（已过期冷却记录）与 `overlap`（与当前宿主已启用工具重叠）；最后由 `learned_tools.py prune` 先预览待清理清单，加 `--confirm` 后才执行清理。

## 业务规则和异常情形

1. **状态目录与 Hook 绝对只读边界**：轨迹账本路径唯一由 `state_paths.state_dir("pattern-journal") / "journal.json"` 派生（默认 `~/.spec-guard/pattern-journal/journal.json`，支持 `SPEC_GUARD_STATE_DIR` 覆盖），绝不向业务项目工作区写入文件。`phase-guard.sh`、`skill_router.py` 与 `sibling_plugins.py` 保持 100% 纯只读、零 `subprocess`、零联网、零 `__pycache__`，**绝不在 Hook 路径写盘更新 `lastUsedAt`、`hitCount` 或自动追加 `journal.json`**；所有写盘仅通过显式 CLI + `--confirm` 完成。
2. **统一安全持久化契约**：`pattern_journal.py` 严格对齐 `learned_tools.py` 的安全防御：所有写子解析器强制 `allow_abbrev=False`（拒绝 `--conf` 等缩写）；`load_journal()` 使用 `O_NONBLOCK | O_NOFOLLOW` + 普通文件校验，拒绝 symlink、超 `MAX_STORE_BYTES`（64 KB）或损坏 JSON 并返回稳定诊断码；写盘前拒绝指向 `.git` 仓库内部的覆盖路径；预览分支与 `--confirm` 分支共用序列化与容量（64 KB / 100 条）校验；写入经同目录非 symlink `.journal.lock` 加 `flock`，按「同目录临时文件 + `fsync` + `os.replace` + 读回一致性校验」原子替换（读回不一致退出码 `4`）。
3. **稀缺触发门控与冷却防打扰**：`phase-guard.sh` 新增纯 Bash 3.2 内建语法的 `raw_may_match_distill()`（绝对零外部命令、不调用 `wc`、不预读 `journal.json` 文本），仅当用户输入命中显式复盘/沉淀/踩坑总结/老出错等语境且未命中普通单测与代码改名排除词时才放行 Python 路由；普通开发、单测及任何包含损坏或摘要含 `"candidate"` 文本的离线账本均保持 0 次 `python3` 启动与 0 次外部子进程派生。`skill_router.py route_distillation()` 在已启动的路由内解析未过冷的 `candidate` 候选与显式沉淀触发，单轮占 Spot 预算 `<= 1`（Skill + V1 + V2 + V3 总条数严格 `<= 2`），且当本轮已有 V1/V2 强提示或 `<!-- sg-spot: distill-... -->` 4 轮冷却未满时保持静默。
4. **4+1 级选型规则与防重复造轮子**：`pattern_journal.py plan` 仅做只读探测（调用 `sibling_plugins` 核对 `kb` 插件的「已启用 / 已安装但禁用 / 未安装」三态），严禁擅自写盘；未传 `--level` 时不做关键词猜测判级，只输出 4+1 分级对照表由模型自主选型：
   - 选 `kb` 时：已启用则只输出 `delegateTo: "kb:save"` 及规范摘要载荷；已安装但禁用则提示先启用 `kb` 并附 Markdown 草稿；未安装则附 Markdown 知识草稿与安装 `kb` 插件建议（三种分支均零写盘、不建第二套知识库）；
   - 选 `sop` / `skill` / `script` 时：均附「开源参考优先」提示，且 `skill` 遵循渐进式披露规范保持精简并经人工确认后写入；
   - 选 `mcp-proposal` 时：只返回立项需求卡文本草稿，明确禁止自动生成工程代码目录。
   - 联动反哺：`mark-distilled --register-tool --confirm` 先写 `learned-tools/tools.json`（受其 64 KB / 100 条与合法性边界约束；失败则提前中止且 `journal.json` 零改动），再原子更新 `journal.json`；若第二步发生 I/O 失败则返回明确部分成功诊断并支持幂等重试。
5. **新陈代谢只读诊断与确认清理边界**：`learned_tools.py audit` 默认只读，不修改任何条目，结合 `sensing-policy.json` 领域映射、本地 `PATH` CLI 及 `env_snapshot` 当前宿主已启用官方插件/MCP/Skill 输出分类健康报告（`healthy` / `missingTool` / `stale` / `expiredDismiss` / `overlap`，其中 `overlap` 涵盖「同域多条有效映射」与「单条仍可用旧映射与同域新启用官方插件/MCP 重叠」）；`touch --confirm` 只更新显式指定的 `id`；`prune` 默认只预览将要删除/清理的条目（支持按分类或指定 `--id` 过滤），加 `--confirm` 时先在锁内重算实时健康态并保护已刷新为 `healthy` 的条目不被误删，仅清理仍命中目标非健康/过期分类的条目且**绝不删除磁盘上任何用户的 `SKILL.md`、SOP 文档、脚本文件或 `kb` 条目**。`skill_router.py doctor --json` 在 `learnedTools` 下增量增加 `health` 摘要，并在顶层增量增加 `patternJournal` 摘要。
6. **接口演进与命令对称**：`interface.json` 增量升为 `1.32`（扩展 `skillBridge` `doctor` 字段，新增 `learnedTools` 的 `touch`/`audit`/`prune` 子命令说明，新增顶层 `workflowDistillation` 入口声明）。新增全局命令 `plugins/spec-guard/commands/distill.md`（本机全局入口不依赖 `project_link.py follow`，并在 `tests/test_project_link.py` 登记例外），同步更新 `skills/spec-guard-ops/SKILL.md`、`skills/skill-bridge/SKILL.md`、`docs/design.md`、`docs/commands.md` 与中英 `README`。

## 不做什么

- **不做每轮对话后的“总结机器”**：未达显式反思/沉淀语境或冷却未解冻时保持 100% 静默。
- **不在 Hook 内自动写 `journal.json`、`lastUsedAt` 或自动生成/写入 `SKILL.md`**：所有持久化与脚手架落盘必经用户预览确认。
- **不自建第二套知识库、向量库或常驻后台统计守护进程**：知识沉淀优先联动本机 `kb` 插件的 `kb:save`。
- **不生成重型 MCP Server / 插件工程代码**：`mcp-proposal` 仅输出标准化立项草稿。
- **不清理或修改用户磁盘上的手写 Skill / 脚本 / 文档**：FR-6 `prune` 仅作用于 `~/.spec-guard/learned-tools/tools.json` 中的机器档案记录。
- **不触碰 `scripts/*`、`plugins/*/.{claude,codex,antigravity}-plugin/plugin.json` 或 `.github/**` 等无关 T4 文件**（仅 `interface.json` 增量升 `1.32`，PR 合并按 T4 人工批准流程处理）。

## 成功标准

- **S1（轨迹账本与统一安全持久化）**：`pattern_journal.py` 经 `state_paths.state_dir("pattern-journal")` 管理 `journal.json`，支持 `list` 与预览/`--confirm` 的 `record` / `plan` / `mark-distilled` / `dismiss` / `remove` / `reset`；强制 `allow_abbrev=False`、symlink/FIFO/`>=64KB`/`.git` 内部路径拒绝、预览与确认统一容量校验、原子替换读回校验（不一致退出 4）、0 `subprocess` 且项目仓库 0 新增文件。
- **S2（4+1 级分流、`kb:save` 联动与学习档案反哺）**：`plan` 正确区分 `kb`（已启用 `kb` 插件时输出 `kb:save` 导流而不重复建库）、`sop`、`skill`、`script`、`mcp-proposal`（仅立项草稿并附开源参考提示）；`mark-distilled --register-tool --confirm` 能安全联动写入 `learned-tools/tools.json` 且遵守其安全与容量上限。
- **S3（稀缺 Hook 感知与冷静抑制）**：`phase-guard.sh` 在非沉淀语境的普通代码/单测对话（即使存在损坏或摘要含 `"candidate"` 的 `journal.json`）保持 0 次 `python3` 启动与 0 次外部子进程派生；命中显式复盘/沉淀语境时在总预算 `<= 2` 下合流输出 1 句 `distill-*` 引导且支持 `sg-spot` 4 轮冷却与 `dismiss` 冷却抑制；Hook 100% 只读零写盘、零 `__pycache__`。
- **S4（新陈代谢存活性体检与安全清理）**：`learned_tools.py touch --confirm` 准确更新 `hitCount`/`lastUsedAt`；只读 `audit` 在三宿主夹具下精准识别 `missing-tool`、`stale`（`> 90d`）、`expired-dismiss` 与 `overlap`（含单条仍可用旧映射与新启用官方插件/MCP 重叠）；`prune` 默认只预览、`--confirm` 在锁内重算实时健康态（不误删并发刷新为 `healthy` 的条目且不删磁盘上用户资产）。
- **S5（接口、命令对称、文档与全量门禁通过）**：`interface.json` 升为 `1.32` 且 `doctor` 输出兼容既有字段并增量含 `learnedTools.health` 与 `patternJournal`；`commands/distill.md` ↔ `spec-guard-ops` 参数对称、`docs/{design,commands}.md` 与中英 `README` 隐私边界同步，全量测试、状态路径检查与 Hook 回归全绿。

## 待定问题

- 无未决需求问题。
