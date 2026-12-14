# Spec: tool-sensing-learning

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-capability-evolution-design.md -->

## 目标

为 `spec-guard` 补齐第二层「全领域任务前感知与本机学习档案」能力（V2）：打破仅覆盖前端或预装 5 项外设的限制，当用户在 Antigravity（AGY）、Codex 或 Claude Code 中处理 Cloudflare、Figma、Linear、Supabase、Docker、Kubernetes、Android 等跨领域任务或询问插件/MCP/CLI 选型时，以纯只读 Hook 按「原生/已有 CLI → 已装停用/未鉴权 → 社区市场新装（开源参考优先）」三段式反膨胀序给出 1 行精准引导；并通过 `~/.spec-guard/learned-tools/tools.json` 记住用户已采纳或明确拒绝的推荐，实现快反射命中、冷却期零重复打扰与零业务仓库污染。

## 给谁用

- 使用 AGY、Codex 或 Claude Code 开展全栈、云原生、设计协作、移动端、数据库或工单等跨领域任务的开发者（无论是否安装 `agent-skills`）。
- 希望管理本机已采纳工具偏好与拒绝冷却记录的使用者（通过 `/spec-guard:learned-tools` 与 `spec-guard-ops`）。
- 下游读取 `skill_router.py doctor --json` 或 `interface.json`（`1.31`）的诊断工具。

## 使用场景

1. **反工具膨胀第 1 步（已有轻量 CLI 直接用）**：用户要求部署 Cloudflare Workers 或操作 GitHub / Kubernetes，本地 `PATH` 已存在 `wrangler`、`gh` 或 `kubectl`，Hook 只读探测命中后直接提醒优先使用既有 CLI，不推荐同类冗余 MCP。
2. **反工具膨胀第 2 步（已装禁用/未鉴权先启用）**：用户要求操作 Figma 或 Linear，本机无对应 CLI 且宿主配置中目标 MCP 处于 `disabled` 状态，Hook 提醒先询问用户启用/鉴权，而不是推荐重新安装；若已配置则引导直接复用（AGY 下提醒工具列表为空时检查 Authenticate）。
3. **反工具膨胀第 3 步 + 开源参考优先（真缺口按宿主市场/开源查缺）**：以上皆无且任务涉及陌生平台、工作流封装或工具推荐时，按三宿主薄壳差异引导先查官方市场或 GitHub 开源实现避免闭门造车，向用户说明推荐项、痛点与不装时的降级路径，由用户拍板后再安装或记入本机档案，严禁静默安装。
4. **已采纳工具快反射（`adopted`）**：用户此前通过 `learned_tools.py adopt --confirm` 采纳了某条领域→工具映射，后续命中触发词时由 Hook 在只读核验该工具就绪状态后直接输出快反射引导（区分就绪与缺失/禁用）。
5. **拒绝冷却防刷屏（`dismissed`）**：用户对某域或推荐项执行 `learned_tools.py dismiss --confirm` 后，冷却期（默认 30 天，`--days 0` 为永久直至 `remove`）内同类触发保持 0 重复推荐；冷却过期或经 `remove --confirm` 取消忽略后恢复感知。
6. **透明查看与预览确认管理**：通过 `commands/learned-tools.md` 或 `spec-guard-ops` 的 `learned-tools` 一节执行 `list`、`adopt`、`dismiss`、`remove`、`reset`，写操作一律先预览再 `--confirm`。

## 业务规则和异常情形

1. **状态目录与安全边界**：本机学习档案路径唯一由 `state_paths.state_dir("learned-tools") / "tools.json"` 派生（默认 `~/.spec-guard/learned-tools/tools.json`，支持 `SPEC_GUARD_STATE_DIR` 测试/高级覆盖），插件本身绝不向业务项目工作区写入任何文件。Hook（`skill_router.py` / `phase-guard.sh`）保持 100% 纯只读、零 `subprocess`、零联网，并沿用入口的 `PYTHONDONTWRITEBYTECODE=1` / `-B` 禁止生成 `__pycache__` 字节码；绝不在 Hook 中更新 `lastUsedAt` 或 `hitCount`。
2. **文件校验与防逃逸**：`learned_tools.load_store()` 只读加载时拒绝 symlink 路径、超过 `MAX_STORE_BYTES`（64 KB）或格式非法的 JSON，保留有效条目并截断超过 `MAX_ENTRIES`（100）条的尾部，异常时返回安全空结构与固定诊断码，不崩溃、不建目录、不写盘；`--confirm` 写入时采用「同目录临时文件 + `fsync` + `os.replace` + 读回校验」原子写（读回不一致退出码 `4`）。
3. **Model-Forward 精简策略注册表**：新增 `plugins/spec-guard/registry/sensing-policy.json`（只保留通用动作词、泛化工具词与 ~15 个代表性领域锚点），不维护上百个 SaaS 的庞大静态正则词典；`host-profiles.json` 为 `agy` / `codex` / `claude` 新增 `sensingProfile`（含 `learnedReady`、`learnedMissing`、`cliPresent`、`mcpConfigured`、`mcpDisabled`、`discover` 中英双语模板）。
4. **词边界与冲突保护**：学习档案触发词对 ASCII 字母数字词首尾施加词边界约束（`(?<![a-z0-9_])...(?![a-z0-9_])`），防止 `"cf"` 误命中 `"config"`；仅在 `globalExcludePatterns` 与 `excludePatterns` 未拦截时生效。路由时先求得有效期内的 `active_dismissed_matches`，并从本轮 `adopted` 候选与 `discover` 感知中过滤掉同一 `id` 或同一 `domain` 的项，确保冷却期内不被同域/同 ID 条目绕过或重复推销。
5. **单轮合流与零多余冷启动**：`skill_router.py spot` 按「Skill（<= 2）→ V1 感官外设（剩余预算 <= 1）→ V2 学习/感知（剩余预算 <= 1）」合流，总输出严格 `<= 2` 条；当本轮已命中 V1 感官外设时不再追加泛化 `discover` 感知（显式 `adopted` 条目若尚有预算则允许补位）；所有输出条目 ID 为 kebab-case（`learned-<id>` / `sensing-<domain>`），无缝复用 `<!-- sg-spot: ... -->` 的 4 轮冷却；`phase-guard.sh` 仅在无 `agent-skills` 且命中纯 Bash 3.2 预筛或存在含 `"adopted"` 的学习档案时启动 `python3`，普通纯代码对话保持 0 次 `python3` 启动。
6. **接口与三宿主命令对称**：`interface.json` 增量升为 `1.31`（扩展 `skillBridge` `doctor` 输出的 `learnedTools` 摘要，并新增顶层 `learnedTools` 入口声明）；新增 `commands/learned-tools.md` 并同步 `skills/spec-guard-ops/SKILL.md` 的 `## learned-tools` 节（参数名逐一对齐）、`docs/commands.md`、`docs/design.md` 及中英 `README`。

## 不做什么

- **不维护全网所有 SaaS/工具的静态词典**：长尾领域识别与社区搜索交给模型自主判断，不在注册表堆叠易过期规则。
- **不在 Hook 中写盘或更新热度统计**：不在 Hook 路径更新 `lastUsedAt` / `hitCount`（留待显式 `adopt` 命令或 V3 轨迹流程）。
- **不实现 V3 自我反思、4+1 级自动沉淀落盘与 `doctor` 过期清理写操作**（留待 `workflow-distillation`）。
- **不修改任何 T4 受保护文件**（`scripts/validate.sh`、`scripts/check-*.py`、`plugins/*/.{claude,codex,antigravity}-plugin/plugin.json` 等）。
- **不静默安装软件包、扩展或修改宿主配置**。

## 成功标准

- **S1（本机学习档案与安全隔离）**：`learned_tools.py` 通过 `state_paths.state_dir("learned-tools")` 管理 `tools.json`，支持 `list` 与预览/`--confirm` 的 `adopt`/`dismiss`/`remove`/`reset`，强制拒绝非法 ID/参数、symlink 与超容量写入，原子写后读回核对，业务仓库 0 新增文件且 0 `subprocess` 调用。
- **S2（反工具膨胀三段式探测序与开源参考优先）**：本机 `PATH` 已有轻量 CLI（如 `wrangler`、`gh`、`kubectl`）时直接提示用 CLI；无 CLI 且 MCP 为 `disabled` 时提醒启用/鉴权；已配置时引导直接使用；真缺口按 AGY/Codex/Claude 三宿主薄壳提示优先查官方市场/CLI/GitHub 开源实现且明确禁止静默安装。
- **S3（快反射命中与拒绝冷却抑制）**：`adopted` 条目在三宿主下精准命中（含 ASCII 词边界防误伤）并反映当前就绪/缺失状态；`dismissed` 条目在 `cooldownUntil` 有效期内（或 `--days 0` 永久）保持 0 重复提示，过期或 `remove` 后恢复。
- **S4（单轮合流、冷却复用与冷启动零开销）**：Skill + V1 + V2 同轮输出上限 `<= 2` 条；已有 V1 外设时不叠出泛化感知；`learned-*` / `sensing-*` 复用 `sg-spot` 4 轮冷却；未装 `agent-skills` 且无 `adopted` 档案时，普通代码/单测对话保持 0 次 `python3` 启动。
- **S5（接口、命令对称与全量门禁全绿）**：`interface.json` 升为 `1.31` 且 `skill_router.py doctor` 输出兼容旧字段并增量展示 `learnedTools`；`commands/learned-tools.md` ↔ `spec-guard-ops` 参数对称、`docs/commands.md`、`docs/design.md` 与检查器全过，仓库全量测试与 Hook 回归全绿。

## 待定问题

- 无未决需求问题。
