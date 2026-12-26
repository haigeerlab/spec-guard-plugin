# Changelog

## [0.111.2] - 2026-12-26

### 修复

- 阶段提示优先保留活跃任务和未完成待办。没有活跃工作的历史模块已标记 PASS 时，清理任务目录后不再提示重建历史计划。
- strict 与 lite 对历史状态、待办冲突及最后一项待办完成后的状态同步使用相同判断。独立产物校验保持原有规则。

## [0.111.1] - 2026-12-26

### 修复

- 能力图表格保留转义竖线和空依赖列，避免职责描述中的竖线造成列错位。
- 能力图读取失败时，`delivery-check` 在 `warnings` 首项说明原因，仍返回 0。范围无法确认时，`todo.open` 和 `todo.done` 返回 `null`。读取计数的脚本应先判断空值，避免把未知数量当作零。

## [0.111.0] - 2026-12-21

### 新增与协同对齐

- **对齐 5 列能力图、里程碑与 `MS-Final` 收口提醒及 `delivery-check` 分级联动（PR `#583`）。**
  - `capability_map.py` 按列名动态解析可选 `Milestone` / `Status` 列，与 `arch-harness init --profile strict` 生成的 5 列能力图无缝互通，保持 3 列表 100% 兼容。
  - `module_stage.py` 在 `MODULE_DONE` 里程碑收口、`DONE`（`MS-Final`）全软件终验及 `Status` 列未同步 `PASS` 时补充只读提醒（不改 `stage` 枚举名、保持 `quiet-injection` 去重）。
  - `lite_cli.py delivery-check` 新增可选 `--scope module|milestone|final`，只读探测 `.harness/manifest.json` 与 `docs/TEST-PLAN.md`（未改 `interface.json` 2.0）。

### 重构

- **拆分 `milestone_hints.py` 收敛单文件体量（PR `#584`）。** 将新增只读探测与里程碑/`MS-Final` 文案抽离为独立纯标准库小模块（`lite_cli.py` 降至 476 行、`module_stage.py` 净减至 776 行），行为与文案完全不变。

## [0.110.1] - 2026-12-16

### 重构与清理

- **收口 `workflow=lite` 热路径至 `lite_cli.py` 并清理退役脚本（PR `#574`）。** 移除 `spec-digest.py` 及旧发版/旧校验脚本（`release.py`、`release-evidence.py`、`check-*.py` 等），精简热路径执行链路并补充 `test_lite_workflow.py` 回归测试。
- **同步 `v0.110.0` 文档体系并清理退役死代码（PR `#576`）。** 移除退役的 `session_context.py`，并同步精简 `docs/`、`commands/` 与 `module_stage.py` 残留。

### 工程治理与校验

- **为 `release-tag` 与打包校验补齐 Antigravity（AGY）清单检查（PR `#575`）。**
- **新增仓库根目录自治约束文件 `CONSTRAINTS.md`（PR `#577`）。**

## [0.110.0] - 2026-12-15

### 架构收敛与瘦身

- **裁撤 18 个休眠命令并收敛 `spec-guard` 至 lite 核心（PR `#571`）。** 接口升至 **2.0**（精简至 `<3 KB`）。
  - 仅保留 6 个核心命令（`setup-convention`、`teardown-convention`、`config`、`map`、`phase`、`verify-artifacts`）并同步精简 `SKILL.md` 体积，同时保留 `.agent/config.json` `takeover` / `moduleTakeover` 只读兼容字段供 `autopilot-hub` 消费。
- **剥离 `Epiq` 本地事项账本与 `ticket` 技能（PR `#570`）。**
  - 移除独立事项账本 MCP 依赖与 `ticket` / `hosted-ticket-workflow` / `local-ticket-ledger-ops` / `local-ticket-portability` 技能及对应 34 个 MCP 入口。
- **剥离 `skill-bridge` 并移除 `PreInvocation` 关键词扫描与跨宿主探测（PR `#568`）。**
  - 日常对话不再触发 `sg-spot` 误注入与跨仓插件探测，仅在存在地图或激活配置时零噪音运行。

### 能力与治理同步

- **在技术方案审查与复审引导中联动 `delegate --decisions-file`（PR `#569` 引入，已于同版本 PR `#571` 裁撤，现行代码不包含该联动）。**
- **升级 `autopilot-hub` 工作流引用钉至 `6670ce8`（PR `#572`）。**

## [0.109.0] - 2026-12-15

### 新增与能力演进

- **调整 `strict + autopilot` 停点为里程碑粒度并放行同里程碑内普通模块连续推进（PR `#565`）。**
  - `milestone_blocking()` 改为仅 `workflow: "lite"` 返回 `False`，`strict + autopilot` 下归属可读用法草案里程碑的非重要普通模块免去逐模块确认与单模块 `final-gate` 停点，统一在里程碑末尾 `milestone-stop` 验收，同时完整保留 `overall_wait()`、`important`、`T3/T4`、`mid-gate` 与 `scope_overreach()` 急停红线；同步更新 `map_view.py`、`interface.json`、`workflow-checkpoints.md` 与 `node-rules.md`。

### 修复与体验优化

- **三宿主融合减法修债、降噪与 Plan Mode 只读防撞墙（PR `#564`）。**
  - 清理 `plugins/spec-guard/registry/host-profiles.json` 未消费字段与本机环境偏好，修复 Codex Skill 调用模板 `@{id}` → `${id}`。
  - 在 `plugins/spec-guard/hooks/skill_router.py` 渲染 `overrides.note`、收窄 `sensing-policy.json` / `phase-guard.sh` V2 预筛（移除 `droid` 与裸 `\bpr\b` 误触且保留常规单测/Git Spot 路由），并在 `.github/autopilot.yml` 或 `.gitlab/autopilot.yml` 生效时抑制重复 `distill-reflect`。
  - 在 `phase-guard.sh` 与 `module_stage.py` 识别 Claude `permission_mode == "plan"` 切换只读 Plan Mode 防撞墙文案，并为 AGY / Codex 补充两阶段 `宿主 Plan Mode` 提示。

## [0.108.0] - 2026-12-15

### 新增与能力演进

- **落地防过度设计与极简实现护栏（`lean-design-and-guard`，M1）。**
  - 细化 `plugins/spec-guard/references/doc-skeletons.md`（`design.md`「现状调研」「方案取舍」与 `small` 档「做法」，默认以零新抽象、零新依赖的最小可读实现作为比较基线，无新增必填章节）与 `workflow-checkpoints.md`。
  - 在 `plugins/spec-guard/references/node-rules.md` 新增 `## 极简实现护栏`（四级选解梯、四类禁止、改共享签名/字段前跨 diff 核查全部调用方与 Never Cut 红线）并同步补充 `## 最终验收` 跨 diff 调用方核查提示；在 `plugins/spec-guard/hooks/module_stage.py` 新增 `lean_guard_block()`，按阶段独立挂载至 `NEEDS_DESIGN` / `BUILDING`（兼容 `workflow: strict` 与 `workflow: lite`，排除 `final-gate` 与 `coordinator`），并补充金丝雀不变量回归测试（PR `#560`）。
- **新增只读轻量代码库复用地图与 `reuseMap` 开关（`codebase-reuse-map`，M2）。** 接口从 **1.32** 升至 **1.33**。
  - 新增纯 Python 3.9+ 标准库只读引擎 `plugins/spec-guard/hooks/reuse_map.py`（受控 `git ls-files -z` / 有限深度 `os.scandir` 降级、`SAFE_PATH`/`SAFE_SYMBOL` 字符白名单、`os.lstat` + `O_NOFOLLOW` 禁软链、64 KiB/文件上限、共享目录优先排序、`<=1.5s` 超时 fail-open、`<=2000` 字符硬预算、零写盘缓存）。
  - 在 `plugins/spec-guard/hooks/project_config.py` 新增可选配置键 `reuseMap`（`"on" | "off"`，默认 `"on"`，沿用 `config-per-key` 容错），在 `module_stage.py` `describe()` 中仅于非静默轮次（`last_state != code` 且无 `state_extra`）延迟注入且不进入 `state_key()` 哈希。
  - 同步更新 `plugins/spec-guard/interface.json`（`1.33`）、`commands/config.md`、`skills/spec-guard-ops/SKILL.md`、`docs/design.md`、`docs/commands.md`、中英 `README`、能力图及对应安全/性能/集成回归测试（PR `#562`）。

### 工程治理与维护

- **升级 `autopilot-hub` 工作流引用钉至 `831acbf`（PR `#561`）。**
  - 同步更新 `.github/workflows/{autopilot-rules.yml,ci.yml,release-tag.yml,t4-guard.yml}` 全部 6 处 hub SHA 引用，引入文档产物不计入规模升档与非 T4 路径规模升档封顶 T3 修复。

## [0.107.0] - 2026-12-14

### 新增与能力演进

- **新增 V3 轻量反思、4+1 级沉淀分流与本机新陈代谢（`workflow-distillation`）。** 接口从 **1.31** 升至 **1.32**。
  - 新增 `plugins/spec-guard/hooks/pattern_journal.py`（基于 `state_paths.py` 管理 `~/.spec-guard/pattern-journal/journal.json`，`O_NONBLOCK|O_NOFOLLOW`、64 KiB / 100 条上限校验、预览/`--confirm` 门禁与同锁联动 `learned_tools.upsert_adopted_locked`）与命令 `/spec-guard:distill`（`plugins/spec-guard/commands/distill.md`），提供 `kb`/`sop`/`skill`/`script`/`mcp-proposal` 4+1 级沉淀分流；三宿主只读探测 `kb` 插件状态（`enabled` 时转交 `kb:save`，`disabled`/`absent` 时输出本地 Markdown 草稿）。
  - 扩展 `plugins/spec-guard/hooks/learned_tools.py`（新增 `touch`、`audit` 检查 `missing-tool`/`stale`/`expired-dismiss`/`overlap`，以及 `--ids` 绑定且在锁内重算健康态的预览/`--confirm` `prune`）、`sibling_plugins.py`（三宿主插件只读启用态探测）、`skill_router.py`（`match_distillation_candidate`、`route_distillation`、单轮合流预算 `<= 2` 与 `doctor` 拓展）及 `phase-guard.sh`（纯 Bash 3.2 `raw_may_match_distill`、`JSON \uXXXX` 日常单测零启动预筛与转义引号防截断回退）。
  - 同步更新 `plugins/spec-guard/interface.json`（`1.32`）、`skills/spec-guard-ops/SKILL.md`、`skills/skill-bridge/SKILL.md`、`docs/design.md`、`docs/commands.md`、中英 `README`、能力图及对应全量回归测试（PR `#558`）。

## [0.106.0] - 2026-12-14

### 新增与能力演进

- **新增 V2 全领域行前感知、3 步反膨胀选型引导与本机学习档案（`tool-sensing-learning`）。** 接口从 **1.30** 升至 **1.31**。
  - 新增 `plugins/spec-guard/hooks/learned_tools.py`（经 `state_paths.py` 管理本机 `~/.spec-guard/learned-tools/tools.json`，默认预览/`--confirm` 门禁、`allow_abbrev=False`、`O_NONBLOCK` + `O_NOFOLLOW`、64 KiB 容量校验、拒绝 `.git` 仓库内路径及原子写入读回一致校验）与命令 `/spec-guard:learned-tools`（`plugins/spec-guard/commands/learned-tools.md`）。
  - 新增 `plugins/spec-guard/registry/sensing-policy.json` 并扩展 `plugins/spec-guard/registry/host-profiles.json` 三宿主 `sensingProfile` 模板，扩展 `sibling_plugins.py`、`skill_router.py` 与 `phase-guard.sh`（纯 Bash 3.2 预筛 + `unit test` 相邻匹配与学习档案零 Python 快路径），实现全领域行前感知、3 步反膨胀选型引导、领域记忆快反射、拒绝冷却抑制、单轮合流与 `doctor` 诊断扩展。
  - 同步更新 `plugins/spec-guard/interface.json`（`1.31`）、`skills/spec-guard-ops/SKILL.md`、`skills/skill-bridge/SKILL.md`、`docs/design.md`、`docs/commands.md`、中英 `README` 隐私边界说明及对应单测/回归测试（PR `#556`）。

## [0.105.0] - 2026-12-14

### 新增与能力演进

- **新增感官外设桥接能力与跨宿主路由（`sensory-tooling-bridge`）。** 接口从 **1.29** 升至 **1.30**。
  - 新增 `plugins/spec-guard/registry/capabilities-catalog.json` 并扩展 `plugins/spec-guard/registry/host-profiles.json` 三宿主 `capabilityProfiles`，统一覆盖 `user-browser`、`browser-devtools`、`desktop-control`、`browser-preview`、`docs-lookup` 五项感官与外设能力及安全边界话术。
  - 扩展 `plugins/spec-guard/hooks/sibling_plugins.py`（`resolve_mcp_alias_state` 区分 `configured > disabled > unknown > absent`）与 `plugins/spec-guard/hooks/skill_router.py`（`load_capabilities`、`match_capability_candidates`、`route_capabilities`、`spot` 合流及 Pipeline↔Spot 跨通道同轮去重，并扩展 `doctor` 输出 `capabilities` / `capabilitySummary`）。
  - 扩展 `plugins/spec-guard/hooks/phase-guard.sh` 纯 Bash 3.2 `raw_may_match_capability` 快速预筛，即使未安装 `agent-skills` 也可独立按需触发感官外设路由，同时保持普通对话与概念问答 0 次 Python 启动。
- **沉淀宿主能力演进总体规划（V1–V4）。**
  - 新增总体 PRD `spec/overall/agent-capability-evolution-prd.md`、总体技术方案 `spec/overall/agent-capability-evolution-design.md` 与 `spec/sensory-tooling-bridge.md`（均通过 Codex 审查）。

## [0.104.4] - 2026-12-13

### 优化与架构收敛

- **合并 Antigravity（AGY）Hook 热路径，消除冗余子进程开销（`phase-guard-fast-path`）。** 接口保持 **1.29** 不变。
  - 在 `plugins/spec-guard/hooks/phase-guard.sh` 与 `plugins/spec-guard/hooks/skill_router.py` 支持内部环境变量 `SPEC_GUARD_AGY_OUTPUT=1`，直接输出 AGY `{"injectSteps":[{"systemMessage":{"systemMessage":...}}]}` JSON（未设置时保持 Claude Code / Codex `hookSpecificOutput` 完全不变），彻底移除 `plugins/spec-guard/hooks/agy-phase-guard.sh` 末尾的二次 Python 输出转换进程。
  - 在 `plugins/spec-guard/hooks/agy-phase-guard.sh` 为确定的非零 `invocationNum`（`invocationNum != 0` 且非 `null`）普通小负载增加纯 Bash 零 Python 提前短路（`fast` 模式），遇到模糊、转义或超长负载自动交回 `python3` 完整解析，并在 `tests/test-agy-hook-entry.sh` 补充直出协议与零 Python 计数回归测试。
- **加法接入 Autopilot v2 治理与守卫工作流（Stage 3A，保持 `migration_mode: true`）。**
  - 新增 `.github/autopilot.yml`（精确对齐 `.github/autopr/*` 风险档位与 `checks.full`）、`.github/CODEOWNERS`、`.github/workflows/t4-guard.yml` 与 `.github/workflows/autopilot-rules.yml`，并将全部 workflow 的 `autopilot-hub` 引用升钉至 `438d413`。

## [0.104.3] - 2026-12-12

### 修复

- **对称放行 AGY `antigravity/mcp_config.json -> config/mcp_config.json` 反向软链。** 接口保持 **1.29** 不变。
  - 在 `plugins/spec-guard/hooks/sibling_plugins.py` 中对 `~/.gemini/antigravity/mcp_config.json` 与 `~/.gemini/config/mcp_config.json` 均对称使用 `(agy_home, agy_app_dir)` 允许根目录集合并结合 `seen_real` 去重，彻底消除实际环境下 `antigravity/mcp_config.json` 指向 `config/mcp_config.json` 时 `skill_router doctor --host agy` 仍报 `unreadable:antigravity/mcp_config.json` 的问题；外部越界软链仍保持拦截。

## [0.104.2] - 2026-12-12

### 修复与体验优化

- **探针权限降级与 AGY 全局 MCP 软链兼容（`state_paths.py`、`sibling_plugins.py`）。** 接口保持 **1.29** 不变。
  - 为 `state_paths.py` 的 `state_dir()` 与 `sibling_plugins.py` 的 `.claude.json` 探测补充 `.exists()` 的 `OSError` / `PermissionError` 优雅降级，避免受限沙箱环境报错。
  - 在 `sibling_plugins.py` 中允许 AGY 全局 `mcp_config.json` 兼容 `~/.gemini/antigravity/mcp_config.json` 及 `~/.gemini/config/mcp_config.json` 同源软链（保留外部越界软链拦截与路径去重），消除 `skill_router doctor --host agy` 的 `unreadable:mcp_config.json` 误报。
- **收紧 `security-and-hardening` 中文路由触发词（`skills-catalog.json`）。**
  - 为英文动作/域词补齐含 `-` 的词边界并收紧中文域词至安全语境复合词，消除「审批授权」「长期授权」「权限边界」「`--skip-check`」等日常治理语句的误触发。
- **`proposal_closeout.py scan` 已关闭项短路与列表复用。**
  - 在 `build_preview()` 与 `_close_locked()` 中对 `tracker.closed is True` 提前短路返回 `already-closed`，不再执行昂贵的远端 `prover()` 证明；`scan()` 复用单次 `adapter.list_issues()` 结果，将全仓扫描从数分钟降至秒级。
- **维护者工作流文档补充。**
  - 在 `AGENTS.md` 补充优先使用 `bash scripts/verify-and-commit.sh` 以复用 `verified-trees` 跳过 `pre-push` 重复全跑的约定。

## [0.104.1] - 2026-12-12

### 修复与自举迁移

- **放宽宿主全局配置文件读取上限至 `512 KiB`（`#549`）。** 接口保持 **1.29** 不变。
  - 在 `plugins/spec-guard/hooks/sibling_plugins.py` 新增 `MAX_HOST_CONFIG_BYTES = 524288` 并应用于三宿主全局配置读取点（`settings.json`、`installed_plugins.json`、`config.toml`、`config.json`、`mcp_config.json` 等），修复 Claude Code `~/.claude/settings.json` 超过 `64 KiB` 时被误判为 `unreadable:settings.json` 导致 `skill_router` 探针误报缺失的问题，同时保留项目级小配置 `64 KiB` 上限。
- **本仓自用 `AGENTS.md` 迁移至纯 `.agent/config.json` 零 `.md` 接入模式（`#548`）。**
  - 通过 `migrate_convention.py` 摘除 `AGENTS.md` 遗留旧约定块并同步更新 `CLAUDE.md` 与 `tests/test_workflow_checkpoints.py` 断言。

## [0.104.0] - 2026-12-12

### 新增与破坏式升级

- **跨三宿主 `agent-skills` 按需融合层与动态双轨路由（`skill-bridge-core` / `skill-bridge-hooks`）。** 接口升至 **1.29**。
  - 新增声明式注册中心 `plugins/spec-guard/registry/{skills-catalog.json,host-profiles.json}`、三宿主零子进程只读探针（`sibling_plugins.py`）、纯函数路由引擎 `skill_router.py` 及自检命令 `/spec-guard:skill-bridge`。
  - 升级 `phase-guard.sh`、`agy-phase-guard.sh`（`PreInvocation` 仅首次 `invocationNum == 0` 门控与 `-B` 冷启动零写入）、`session_context.py`（跨三宿主只读 4 轮 `<!-- sg-spot: ... -->` 冷却）与 `module_stage.py`（移除硬编码 `SKILL_TABLE` 改用 `route_pipeline()`）。
- **形态 B 纯配置零 `.md` 接入重构与无损一键迁移（`project-setup-v2`）。**
  - `setup-convention.sh` 默认采用纯 `.agent/config.json`（`workflow: strict|lite` + 正交 `skillBridge`）零 `.md` 接入，显式 `--with-md` 写入 4–5 行中性瘦指针（`templates/thin-pointer.md`）；`teardown-convention.sh` 对纯配置项目改设 `workflow="off"` 保留 `spec/` 与 `tasks/`。
  - 新增 `migrate_convention.py` 与 `/spec-guard:migrate-convention`（默认 `--dry-run`，`--confirm` 落盘），无损摘除双侧历史声明块、原样保留 `<!-- BEGIN:spec-guard-local -->`、补齐 `workflow` 并移除退役死键。
- **发布包瘦身与本机 Claude 散装 Hook 收编（`package-hygiene-and-cleanup`）。**
  - 将全部 72 份测试迁出发布目录至仓库根 `tests/`（发布包体积降低 50.3%），并在 `scripts/check-tests-registered.py` 增设 `plugins/` 零测试硬门禁。
  - 新增可移植切换手册 [docs/migrations/local-claude-hooks-cutover.md](docs/migrations/local-claude-hooks-cutover.md)，指导在三宿主实测通过后安全备份停用 `~/.claude/hooks/` 中的 `stage-axis-gate.sh` 与 `agent-skills-inject.sh`，并支持单命令选择性 JSON 回滚。

## [0.103.1] - 2026-12-10

### 修复与工具链

- 为 `sibling_plugins.py` 与 `agent_relay_probe.py` 补齐 Antigravity（AGY）宿主支持，并修复 Codex 多版本缓存目录保守判定（`#543`）。
- 精简本地账本技能、新增 `scripts/check-shared-sections.py` 与 Skill frontmatter 校验，放宽 `test_session_context` 并发防抖（`#541`、`#542`）。
- 升钉 `autopilot-hub` 至 `6c715d4` 并接入 `ubuntu-24.04` 静态门禁（`ruff` + `bash32` + `frontmatter`）与源码导入净修（`#544`）。

## [0.103.0] - 2026-12-09

### 新增

- **`workflow: lite` 无阻塞极简模式与跨工作区 `lite_cli.py`（`#539`）。** 接口保持 **1.28** 不变。
  - 在 `.agent/config.json` 新增 `workflow` 配置项（`strict` | `lite`，默认 `strict` 保持原有严格检查点、里程碑阻塞与 `state_key` 不变）。
  - 启用 `workflow: lite` 时保留能力图、`spec/<id>.md` 与 `tasks/<id>/todo.md` 断点续跑资产，将中间批准、里程碑与越界等停点降级为非阻塞留痕，并屏蔽矛盾的交审/等待批准提示。
  - 新增不依赖单目录 Hook 的多工作区 CLI `plugins/spec-guard/hooks/lite_cli.py`（`status` / `delivery-check --project <dir>`），支持 5 层代码资产分类汇总、`active_module` / `MODULE_ID` 安全校验与 `--base` 参数注入防护。

### 文档

- 完成多宿主项目约定文件瘦身及单人发版、AI 红线验收规则接入（`#538`）。

## [0.102.0] - 2026-12-08

### 新增

- **第一版 Antigravity（AGY）原生插件支持（`#533`）。**
  - 新增 `plugins/spec-guard/.antigravity-plugin/plugin.json`、插件根目录 `plugins/spec-guard/hooks.json` 与 `plugins/spec-guard/hooks/agy-phase-guard.sh`，匹配 AGY camelCase 事件契约并在 `PreInvocation` 自动注入阶段提示。
  - 更新 `phase-guard.sh`、`module_stage.py`、`session_context.py`、`project_link.py`、`setup-convention.sh`、`teardown-convention.sh`、`local_ledger_adapters.py` 支持 `agy` 与 `install-agy`。
  - 更新 `spec-guard-ops` 等技能：优先通过 `agy plugin list` 解析插件根目录，并校验目标 `PLUGIN_ROOT` 核心脚本存在，避免受宿主 `run_command` 预设其他插件 `PLUGIN_ROOT` 影响。

### 文档

- 写入 S113 职责边界（共享段第 1～5 小节，README 简短版，`#524`）及补录 `v0.101.0` 发版证据（`#532`）。

## [0.101.0] - 2026-11-27

### 新增

- **固定关卡点名 skill，记录给汇报读（sg-skill-map，自动驾驶模块 7）。** 接口升到 **1.28**，只加字段。
  - 新流程模块在需求文档先审一轮、需求确认、总体技术方案、写技术方案与送审、构建、最终验收这几处，阶段提示各出一行「- Skill：…」，点名要用的 skill（照总体技术方案 7.1 的对照表）；
    能力图、质量底线、出事自动修、发版、上线之后，以及情境触发（画图、数据迁移、登录权限、浏览器验证、性能、文档：先在已装插件里找）写进共享规则新增的「skill 对照」一节。
  - 用过的 skill 记进 todo 的 `## Skill 使用记录`（英文 `## Skill log`），每行 `- 关卡：skill、skill`，找不到写「没有现成的 skill，按常规做法来」；`/map --json` 每个模块新增 `skillLog` 解析这一节（老流程为 `null`）。
  - 到最终验收记录还是空的，阶段提示多一行提醒、verify-artifacts 警告，不判失败、不挡合并。老流程模块不受影响。

### 修复

- **接口说明里 `takeover` 的一句旧说法。** `interface.json` 的 `takeover.notes` 还写着「重要需求的技术方案一律交用户」，和 1.27 起「按档位、重要需求不再强制」矛盾；改正说明文字，行为不变（#530，模块 5 返工）。

## [0.100.0] - 2026-11-27

### 变更

- **技术方案按三种情况给大纲（sg-design-outline，自动驾驶模块 6）。** 接口不变（仍是 1.27）。
  - **全新项目或全新模块**：需求文档恰好有一行格式正确、路径有效的 `overall-design` 行时，技术方案在六节之外还要有「技术选型」「架构图」「目录结构」「数据模型」四节（英文标题见骨架），
    缺一节 verify-artifacts 判失败，用不上的写「不涉及」。图用 Mermaid 这类文本格式。**有 `overall-design` 行、已写好技术方案的模块（在途或已完成）升级后要补这四节。**
  - **重要需求**：「方案取舍」少于两种做法（按列表项数）时提醒，不判失败。
  - **一次插入多个模块**：技术方案缺「模块接口」一节或这一节没有内容时提醒，不判失败；没有直接接口写「无直接接口」并说明原因。
  - 两种提醒在 `NEEDS_REGRESSION` 的阶段提示里各占一行，verify-artifacts 一直报。
  - 以 `<!-- spec-guard: overall-design` 开头却写坏的行，现在判为无效、由检查报出（之前被当成没有这一行）。

## [0.99.0] - 2026-11-27

### 变更

- **审查规则按自动驾驶第一版调整（sg-review-rules，自动驾驶模块 5）。** 接口升到 **1.27**，只加字段与取值，老流程模块行为不变。
  - **需求文档先审一轮**：生效档位 normal／important 的新流程需求（含被规则抬升的 bug、small），交用户确认前要有一条审查记录——
    delegate 审（`review-mark --target spec --state codex-reviewed`）、宿主全新子会话审（`--state host-reviewed --blocking N`，要先把结论写进「外部审查意见」）、
    或写明没有审查者（`--state no-reviewer --reason "<一行原因>"`）。没有记录时 `--state approved` 拒绝（`requirement-unreviewed`）；只记一轮（`requirement-review-recorded`）。
    确认停点与确认预览给出审查以来的改动（去掉批准标记与「外部审查意见」一节比较）。**正在走流程、还没确认的新流程需求升级后要先补一条记录**，写明原因即可放行。
  - **技术方案只在三种高风险时送审**：影响面碰风险路径（`risk-path`）、「接口和数据改动」有实际内容（`irreversible`）、影响面列了依赖清单或锁文件（`new-dependency`），
    加上 `designReview: on`。「影响面列了已有文件」「没写出路径」不再送审。读不到风险清单时阶段提示写明 `risk-path` 未检查。
  - **谁批技术方案只看档位**：`design=reviewer` 时重要需求也由第二审查者放行；`takeover.designForcedBy` 从此恒为 `null`。技术方案也可用宿主子会话（`host-reviewed`）或
    「没有审查者」（`no-reviewer`）记一轮，轮次行写 `report=none`；**0.98.0 及以前读到这种行会按损坏报**，团队都升级后再用。
  - **新流程的重要需求只看风险路径**：不再因同批插入多个模块、跨模块而判为重要需求；老流程照旧。
  - `/map --json` 每个模块加 `requirementReview`；`designApproval` 加 `reason`、`reasons`、`riskList`，`rounds` 每轮加 `reportSha256`。
  - 配合方：autopilot-hub 的巡检已改为在 `takeover.design` 为 `reviewer` 时认审查者放行；module-crew 随后跟进。

## [0.98.0] - 2026-11-27

### 新增

- **关卡流程按自动驾驶第一版调整（sg-gate-flow，自动驾驶模块 4）。** 接口升到 **1.26**，只加字段，老流程模块与没升级的调用方行为不变。
  - **预设 `autopilot`**：技术方案交第二审查者、合并自动、发布 `auto-confirm`。它**不是**出厂默认（出厂仍是 `none`），要在 `takeover` 或 `moduleTakeover` 里写明才生效；
    自定义对象可带 `"preset"` 从某个预设起改，例如 `{"preset":"autopilot","release":"human"}`。收窄阶梯为 `autopilot` → `merge` → `design` → `none`。
    `/map --json` 的 `takeover` 加 `preset`。0.97.x 及更早读到这些值会判无效、退回下一层（只会更严），团队都升级后再设。
  - **做完自动发版吗**：档位把发布交给 autopilot（`auto-confirm`／`auto`）时，需求确认时多问一句；答是在需求文档写 `<!-- spec-guard: release-preauth yes -->`，
    它在批准指纹里，确认后改动即失效。`/map --json` 的 `takeover.releasePreauth` 给 `true`／`false`／`null`；作废条件（碰 T4、升主版本号）由 autopilot 判。
  - **总体技术方案关卡**：全新项目或全新模块的需求，在需求确认时定下要，模块需求文档写 `<!-- spec-guard: overall-design spec/overall/<名字>.md -->`；
    能力图批准后、模块开工前写这份方案，只由用户批（`review-mark --target overall`），没批时阶段提示停在这一关。`/map --json` 每个模块加 `overallDesign`，verify-artifacts 查标记、文件与批准。
  - **里程碑在 autopilot 档不阻塞**：里程碑里每个模块都是 `autopilot` 时只报「已完成，未确认」、写进汇报，`milestoneStop` 加 `blocking: false`；其余档位逐字照旧。
  - **连着做之前先说一句**：新流程模块要不停地连着做几步时，阶段提示要求先用一句话告诉用户接下来做什么。

### 变更

- **远端合并改为两种情况。** 共享规则里「合并永远由用户在对话里决定」换成模块 1 用户批过的措辞：新流程模块、档位合并是 `auto`、仓库长期授权的条件都满足时交给 autopilot；
  其余照旧由用户在对话里说「合并」，问合并时写明 PR 当前的 head 提交，之后有新提交要重新问。发版一句按用户决定（O1 A）收窄为：档位把发布交给 autopilot 的由它执行，
  `release` 是 `human` 的照旧在用户确认后由会话执行。在 autopilot 的必需检查加上之前，各仓库实际仍全部走人工路。
- **新增「出事处理」一节，开 PR 以后同一原因最多修两次。** 适用所有档位：PR 上测试暴露的代码问题、合并前验证没过、审查有阻断，同一原因修两次还不行就停下交用户；
  修的过程中不改已有测试与回归用例；等得明显过久要说。构建中本地的失败照旧自己修、不计次数。

## [0.97.1] - 2026-11-26

### 修复

- **新流程模块自己的文档不再被判成 T4（plan-auto-approve 返工）。** 风险路径清单把 `spec/**`、`tasks/**`、`.agent/**` 列为 T4 时，新流程模块一写完需求文档，
  阶段提示就报「改到 T4 文件」，不是重要需求的模块都停在中途 gate。现在判 T4 时不算本模块自己的 `spec/<id>.md` 与 `tasks/<id>/` 下的 design、regression、plan、todo，
  也不算能力图和 `.agent/state.json`；`.agent/config.json`（接管档位）、用法草案、别的模块的文档、`tasks/<id>/` 下的其他文件和风险清单本身照旧算。
  重要需求判定同样不把边界与影响面里写的本模块文档（含整个 `tasks/<id>/`）当风险路径。只改新流程模块，老模块与接口（1.25）不变。

## [0.97.0] - 2026-11-26

### 移除

- **阶段提示里的上下文边界提示（remove-context-hint）。** 原来模块之间上下文达到窗口 70% 时多一行「模块边界: 本会话上下文约 N k token…」，
  让 agent 给出 `/compact` 或 `/clear`。用户反馈它常在离额度还远时就弹出、误导人，决定去掉。数字本身取自宿主写进会话记录的用量；提前弹出
  至少有两处是 spec-guard 自己造成的：70% 只是建议线，Claude 的会话记录没有窗口大小、读数过 200k 时按 1000k 估算。这一行连同只为它存在的
  上下文读数、窗口估算与无人值守判断一并删除；压缩后的阶段恢复、位置行、收件记账提醒与其他提示不变。需要释放上下文时随时自己发 `/compact` 或 `/clear`。
- **退役的 `autonomyTier`、`moduleAutonomy` 接口与 `/map --json` 的 `autonomy` 字段（takeover-config 返工）。** 它们 0.91.0（接口 1.15）起就已退役、只留一版过渡；
  功能盘点核对过 autopilot、module-crew、decision-inbox 的代码，都不再读。现在 `interface.json` 删掉这三个条目，接口升到 **1.25**（次版本：module-crew 读 spec-guard 接口时要求主版本一致）；
  `project_config` 里只为这个字段算档位的 `module_tier` 等函数一并删除。配置文件里还留着这两个键时照旧：不生效、`show` 标已退役、verify-artifacts 只警告、
  不能 `set`、可以 `unset` 删掉。

### 修复

- **返工分支同步过默认分支后，越界检查不再误报（rework-scope-baseline）。** 0.96.2 起返工从返工开始的提交算起，但把默认分支 merge 进返工分支、
  或返工分几个 PR 合并（中间夹着别的模块）时，别的模块的文件仍被算成本模块越界。现在返工时再取 HEAD 与默认分支的 merge-base，
  它更新时就从它算起，只比较还没进默认分支的改动，提示写明「已扣除默认分支上的提交」；返工自己越界照样报。rebase 本来就不受影响（补了回归）；
  直接在默认分支上返工时不扣除；第一次开工的模块不变。

## [0.96.2] - 2026-11-26

### 修复

- **老模块返工时越界检查不再误报别的模块的改动（rework-scope-baseline）。** 越界检查与 T4 检查原来从模块最初开工前算起，在已完成的模块上返工时，
  中间合进来的别的模块的文件全被算成本模块越界（regression-doc-check 那次返工报了 16 个，实际只改了边界内 9 个）。现在返工时从返工开始的提交算起
  （todo 全部勾完之后、第一个重新出现未勾选项的提交；还没提交时与 HEAD 比较），提示写明从哪个提交算起；返工自己越界照样报。
  第一次开工的模块判定不变；模块开工前的档位（防止补丁给自己放宽）与技术方案「碰了老文件」的判定仍按最初开工前算。

## [0.96.1] - 2026-11-26

### 修复

- **bug 修完补回归用例不再要求重新确认需求（regression-doc-check 返工，M3 实跑发现）。** 新流程 `bug` 档的需求文档，批准指纹不再算「回归用例」一节的内容（标题保留）：
  修完往这一节补用例，已确认的需求保持「已确认」，阶段提示不再让 agent 重新复述需求、verify-artifacts 不再报「批准后已修订」。改复现步骤、预期结果照旧要重新确认；
  小改动的用例开工前随需求一起审，照旧算进指纹。0.96.0 及更早写下的批准标记在内容不变时照样有效。

## [0.96.0] - 2026-11-26

### 变更

- **回归测试文档检查（regression-doc-check，S110 M3）。** 新流程回归用例的格式定下来：`### R<n>: <标题>` 加步骤、预期、执行方式（`command`／`script`／`ai-operate`／`manual`）、命令、证据；
  需求文档的每条成功标准 `S<n>` 都要在对照表里有用例；技术方案影响面列了老文件时「受影响的老功能」至少一条用例。bug／small 的用例写在需求文档的「回归用例」一节（bug 修完补一条）。
  verify-artifacts 判失败、阶段提示列出问题；新的只读入口 `hooks/regression_view.py --json`（`--ref` 读某个提交上的版本，每条用例带内容 sha256；`--usage` 读多模块需求的联调回归 `spec/usage/<需求>.regression.md`，它不再被当作用法草案）。
  `projectSections` 声明的章节不能只有标题。`interface.json` 1.23 加 `regressionView`。用法草案 dev-flow-v2 的 U1～U3 三处字面按实现改正。
- **合并前验证的通过标准（verification-criteria，S110 M3）。** 新流程模块合并前由非作者照回归文档执行，报告格式 `spec-guard.verification/v1`（`references/verification-report.md`）；
  新脚本 `hooks/verification.py`：`author` 记下写代码的会话（阶段提示会给出命令），`check` 只读判断报告是否成立（每条用例都有结果、`manual` 有用户原话、`fail` 属于四类并附证据、结论与用例一致、执行者不是作者、patchId 等于当前补丁、回归文档没变），`record` 成立才把结论写进公共 git 目录。
  `/map --json` 每个模块加 `verification`、顶层加 `usageVerification`（接口 1.24）；阶段提示在最终 gate 写明验证状态；合并是 auto 的新流程模块以当前、通过的结论算过最终 gate，不再走 Codex 最终验收（`review-mark --target acceptance` 对新流程模块拒绝）。老流程模块不变。

## [0.95.0] - 2026-11-25

### 变更

- **CI 按《插件开发规范》v1.3 改写（plugin-spec-compliance）。** workflow 名改为 `CI`；新增 `python`（3.9、3.13）、`plugin`
  （`claude plugin validate --strict` 与 `scripts/check-frontmatter.py`）两个任务和汇总任务 `CI required`，主干保护改为只要求它；
  顶层 `permissions: {}`、checkout 不留凭据、action 钉完整 SHA、每个检查任务末尾 `git diff --exit-code`；新增 `.github/dependabot.yml`（只更新 GitHub Actions，每月，cooldown 7 天）。
- Claude 清单去掉 Claude Code 不认的 `requires` 字段（只是一句说明，依赖 agent-skills 见 README），marketplace 清单补 `description`，两者通过 `--strict`。
- `scripts/check-local-paths.py` 在 Python 3.9 上可导入。LICENSE 版权行改为 `haigeerlab`。
- **CI 的 ShellCheck 改为下载钉住版本的官方发布包（ci-shellcheck-pin）。** 原来用的 npm 包 `shellcheck@4.1.0` 下载前会匿名请求 GitHub API 查最新版，共享 runner IP 被限流时返回 403、PR 合不进去，装的也不是钉住的版本；现在下载 v0.11.0 的 Linux 包、核对 sha256 后使用。
- **合并改为由用户在对话里决定、会话执行（merge-flow-f3，《插件开发规范》v1.5 F3）。** 共享检查点规则原来写「合并永远由用户进行」，
  现在改为：用户明确说「合并」后 agent 才执行；先看 PR 状态：必需检查已全部通过时直接合并（GitHub：`gh pr merge`），还没跑完时用平台的自动合并（GitHub：`gh pr merge --auto`；检查已通过时 GitHub 会拒绝 `--auto`），平台不支持自动合并时等检查全部通过再合；
  合并后核实已合并、记下合并提交再告诉用户。任何 Plan 都不能代替用户这句话；协调会话本地合并例外的三个条件不变，`merge: auto` 不变。
  `docs/release-process.md`、README、`spec/usage/dev-flow-v2.md` 同步。
- **最终验收一结束就问合并，会话不自己等 CI（merge-ask-no-wait，《插件开发规范》v1.7）。** 共享检查点规则在 F3 那段之后新增一段：
  验收消息里合成一问「验收通过、合并吗？」，不等 CI；开 PR 后宿主有 PR 监控时提议、用户批准才开；不用 `--watch`、定时或循环自己等 CI，
  要等就请用户跑完叫一声；下次被叫醒先核实已合并再告诉用户。最终验收停点与 `docs/release-process.md` 同步。
- **技术方案审查（design-review，S110 M2）。** 新流程 `normal`／`important` 模块写完技术方案后，按规则定由谁放行：重要需求由用户批；
  影响面列了开工前已有的文件（或写不出路径）、项目开了 `designReview` 时交第二审查者审，最多两轮、第二轮只核对上一轮，两轮仍有阻断或没有可用审查者就交用户。
  review-mark 加 `--target design`（`reviewer-approved`／`reviewer-reviewed`，轮次行记厂商、是否同厂商、判据与报告 sha256）；`/map --json` 加 `designApproval`（接口 1.20）。
- **新流程 Plan 写完即自动批准（plan-auto-approve，S110 M2）。** 不交人也不交 AI；review-mark 对新流程 Plan 拒绝（`plan-auto`）；构建中照查越界
  （并行边界加技术方案影响面）与 T4 路径，命中就停在中途 gate；Plan 的预先声明对新流程不授权任何路径；`/map --json` 的 Plan 批准人与路线多了 `auto`（接口 1.21）。
- **接管档位重定义（takeover-redefine，S110 M2）。** `takeover`／`moduleTakeover` 改为 `design`（`human`／`reviewer`）、`merge`、`release` 三项，
  预设 `none`／`design`／`merge`；需求与新流程 Plan 不可配。`design=human`（默认）时每份技术方案都由用户批，第二审查者的放行只作意见。
  旧值只读不写：`plan` 读作 `none`、旧 `merge` 读作新 `merge`，老流程模块仍按旧含义读谁批 Spec、Plan；`set` 拒收旧写法（`takeover-legacy`），
  `show` 给生效值与提示；收窄阶梯 `merge` → `design` → `none`。`/map --json` 的 `takeover` 给生效值（重要需求的 `design` 为 `human`，`designForcedBy`），
  `spec`、`plan` 两项标为 deprecated、下一版删除（接口 1.22）。**升级注意**：没设档位的项目，新流程模块不需要审的技术方案也会停下等你批；
  原来用 `takeover=plan` 的项目，想沿用「AI 代批」请在对话里说一句改成 `design`。0.84.0～0.94.0 读到 `design` 只忽略这个键，团队都升级后再设。

## [0.94.0] - 2026-11-24

S110 开发流程改版的 M1：新流程的文档骨架与项目追加章节（flow-doc-skeletons、project-sections）。接口 1.17 → 1.18。老模块（需求文档没有 `flow v2` 标记）的行为与输出不变。

### 新增

- **新流程模块的文档骨架。** 需求文档 `spec/<id>.md` 写一行 `<!-- spec-guard: flow v2 tier=bug|small|normal|important -->`，之后按档位写技术方案 `tasks/<id>/design.md`、
  回归测试文档 `tasks/<id>/regression.md` 与只留任务的 Plan；`bug`、`small` 合成一份需求文档（含回归用例一节）。各文档的章节见插件的 `references/doc-skeletons.md`（中英各一套）。
  规则判为重要需求时，档位写得再低也按 `important` 处理。
- **两个新阶段。** 新流程模块在需求文档之后依次是 `NEEDS_DESIGN`、`NEEDS_REGRESSION`，阶段提示指出要写的文件与骨架；档位写错或低于规则判定时多一行说明。
- **`/map --json`。** 每个模块加 `tier`（老模块为 null），`step` 新增 `design`、`regression`，表格显示「写技术方案」「写回归文档」；接口说明在 `mapView.flow`。
- **verify-artifacts。** 新流程模块后面的文档已写而前面的缺失、已有文档缺骨架章节时判失败（中英章节名都认，内容可以是「不涉及」）。
- **项目追加章节。** `.agent/config.json` 的 `projectSections` 声明项目特有的章节，例如 `{"design": ["浏览器兼容"]}`；新流程模块的对应文档必须带上，阶段提示写到那份文档时列出。

## [0.93.0] - 2026-11-23

review-rounds-in-map（autopilot 合规监测的数据补充）：`/map --json` 给出每轮 Codex 审查的事实。接口 1.16 → 1.17。

### 变更

- **`/map --json` 每个模块加 `reviewRounds`。** `{"spec": [...], "plan": [...]}`，每轮 `{"round", "blocking", "sha256"}`，按文件顺序，取自 review-mark 写在
  「外部审查意见」一节的轮次行；`sha256` 是这一轮被审的 Spec 或 Plan 内容的 sha256 前 12 位（与审查报告 `scope.files` 里该文件的值对应，不是报告文件的哈希；轮次行一直只记这么多）。文件不存在或没有轮次行为 `[]`，修订前的轮次照样列出。
  只给事实、不给结论：调用方拿它配合 `reviewApprovedBy`、`codexRoute` 自己核对 Codex 批准确有审查报告、审了两轮仍有阻断的已转人批。表格视图不变。

## [0.92.0] - 2026-11-22

codex-route-guard（S106 后续）：Codex 批准与验收的兜底与共享。接口 1.15 → 1.16。

### 变更

- **写 Codex 批准之前先按接管设置判定。** `review-mark --state codex-approved` 在读审查报告之前先跑 `codex_route`：模块接管没把这一步给 Codex、
  Spec 判为重要需求、或 Plan 的「预先声明」有内容（或格式不对）时拒绝，原因码 `codex-route-takeover`／`codex-route-important`／`codex-route-pre-declared`，
  文件不动；改用 `--state codex-reviewed` 记下这一轮，交用户批。原来只靠调用方自己照抄规则，抄错就会写出一个本该人批的 codex-approved。
- **`/map --json` 每个模块加 `codexRoute`。** `{"spec", "plan"}` 两项，`null` 表示 Codex 可以批，否则为上面三种原因之一；与兜底检查是同一个判定，
  其他插件直接读它，不必再抄规则。
- **Codex 最终验收记录改放公共 git 目录。** 在 linked worktree 里记的验收，主 checkout 和其他 worktree 的 `/map --json` 与阶段提示也读得到；
  最终 gate 仍只在记录的提交是本 checkout 的 HEAD 或其祖先时算已过。旧位置的记录照样读，新位置优先，不迁移、不删除。

## [0.91.3] - 2026-11-22

codex-final-acceptance 的 M3 后修订（autopr-design 沙盒演练 2 发现）。接口不变（interface 1.15）。

### 变更

- **最终验收交 Codex 时附上它看不到的信息。** 合并自动的模块到最终 gate 时，建议下一步要求在交给 `/delegate:review` 的任务说明里列出流程文件
  （能力图、用法草案、`.agent/config.json`、`.agent/state.json`，取自越界检查的同一份清单），写明它们不算实现范围，并附上 autopilot 检查证据里
  每条检查的命令、退出码、`output_sha256` 与 `tail`。原来 Codex 看不到这两点，第 1 轮常判阻断或留下「测试结果待核实」，白花一轮额度。
  spec-guard 仍不调 delegate、不读证据内容。

## [0.91.2] - 2026-11-22

M3 停点第二次返工（codex-final-acceptance，S101）：用安装后的 0.91.1 重跑「自动接管」发现的问题。接口不变（interface 1.15）。

### 修复

- **给 Codex 的建议写理由不再让批准失效。** 规则要求 Codex 审过、只有建议类意见时，在「外部审查意见」一节逐条写一句理由；原来写完，Spec 或 Plan 的
  `codex-approved` 就读作「批准后已修订」，`/map --json` 的 `reviewApprovedBy` 变成 `null`。现在 Codex 批准的指纹不算这一节；0.91.0／0.91.1
  记下的批准照样认。
- **最终 gate 写出审查范围的起点。** 合并自动的模块到最终 gate 时，建议下一步直接写出本模块开工前的提交号（`--base <提交>`），不用 agent 自己推算。
- 设档位时的退役键提醒，只有一个键时英文用单数。

## [0.91.1] - 2026-11-22

M3 停点返工（codex-final-acceptance，S101）：用安装后的 0.91.0 实跑「自动接管」发现的问题。接口不变（interface 1.15，只在已有说明里补了取值含义）。

### 修复

- **档位调整不再让模块做不了 Codex 最终验收。** 接管模块开工后，autopilot 收窄档位、或你再调回来，都会改 `.agent/config.json`；越界检查原来把它算作
  这个模块越界，阶段提示停下、`review-mark --target acceptance` 也拒绝。现在它和能力图、用法草案一样记为 `flow`，不算越界；记 `activeModule` 的 `.agent/state.json` 同样（autopr-design 沙盒演练发现）。
  `CLAUDE.md`／`AGENTS.md` 与 `.github/autopr/risk-paths.json` 照旧算越界：先提交约定、配置与清单，再提交 Spec。
- **补丁不能给自己开自动合并。** 配置不算越界之后，Codex 最终验收另核对本模块开工前的提交里合并也已是 auto；开工后才放宽的模块拒绝
  （`acceptance-not-auto-at-base`），由你验收。
- **设档位时提醒已退役的键。** 文件里还有 `autonomyTier`／`moduleAutonomy` 时，`/spec-guard:config` 设 `takeover` 的预览多一行：它们已退役、不生效，
  可用 unset 删除（原来只有 `config show` 标出）。
- **Plan 不交 Codex 时写明原因。** 档位让 Codex 批 Plan、但 Plan 的「预先声明」有内容或格式不对时，批准行写明按规则由用户批、不交 Codex，
  不再只说「等用户审阅」。

## [0.91.0] - 2026-11-22

本版 7 个模块：自动接管（S101）的 takeover-config、takeover-narrow、codex-approval、important-requirement、takeover-scope-check、
codex-final-acceptance，以及中途插入的 usage-draft-gate（S102）。`interface.json` 1.14 → 1.15。不设接管档位的项目，除缺用法草案的多模块批次外，阶段提示输出不变。

### 新增

- **接管档位 `takeover`／`moduleTakeover`**（takeover-config）。`.agent/config.json` 按项目或模块定 Spec、Plan、合并、发布四项各由人做还是交给
  AI：预设 `none`、`plan`、`merge`，或逐项自定义。`/spec-guard:config` 先预览、用户原话确认才写，放宽一次一档。`/map --json` 每个模块加
  `takeover`（四项与来源）。
- **只许收窄的写入口 `narrow`**（takeover-narrow）。autopilot、module-crew 出事时把档位往严里改一格并记下来源与原因，不要用户原话；
  收窄过的档位恢复时一次只升一格。`/map --json` 报收窄记录，接口加 `takeoverNarrow`。
- **Codex 批准 Spec 与 Plan**（codex-approval）。档位里这一项是 codex 时，`review-mark --state codex-approved|codex-reviewed --review <delegate 报告>`
  只认完成且有结论的 Codex 报告，按 `scope.files` 的 sha256 核对被审文件，缺严重程度按阻断；每轮在「外部审查意见」记一行，两轮仍有阻断交用户。
  阶段提示只在档位允许时把 `codex-approved` 当已批准；「预先声明」有内容的 Plan 不论档位都由用户批。`/map --json` 加 `reviewApprovedBy`。
- **重要需求按规则判定**（important-requirement）。同批插入的多个模块、跨模块（并行边界写了公共类别或与别的模块独占路径重叠）、碰
  `.github/autopr/risk-paths.json` 里 T3／T4 路径，任一条成立就是重要需求：Spec 先用 `interview-me` 拷问、由用户批，Codex 的批准不算数。
  单模块需求的需求确认与能力图预览合成一轮。`/map --json` 加 `important`。
- **接管模块也做越界检查**（takeover-scope-check）。档位里任一项不是 human 的模块，构建中改到 Spec 并行边界与已批准的 Plan 预先声明之外的文件，
  阶段提示停下交用户；没写并行边界也停。`module_scope.py check` 对接管模块不再因开关没开退出，`--base` 可省（默认本模块 Spec 第一次提交的父提交），
  结果加 `declared` 与 `base`。能力图与用法草案不算越界。
- **合并自动的模块由 Codex 做最终验收**（codex-final-acceptance）。到最终 gate 时，`review-mark --target acceptance --state codex-approved --review <最终补丁的 Codex 报告>`
  核对三样：Codex 审到 HEAD、无阻断、Spec 与工作区一致；autopilot 在 HEAD 上的检查证据（`~/.autopilot/evidence/<owner>__<repo>/<HEAD>.json`，
  `autopilot.check-evidence/v1`，非作者跑、全部退出 0）；工作区干净、没有越界。齐了把记录写在 git 目录的 `spec-guard/acceptance/<id>.json`，
  不进提交；记录的提交是 HEAD 或其祖先时阶段提示当最终 gate 已过，合并后再补勾。`/map --json` 加 `acceptance`。拟回告不自动发出。
- **多模块批次先出用法草案**（usage-draft-gate，S102）。一次插入 2 个及以上模块却没有用法草案时，`verify-artifacts` 报出来，阶段提示在写第一份
  Spec 前要求先出草案；`add-module` 插入同一批第 2 个模块后提醒。

### 变更

- **`autonomyTier`、`moduleAutonomy` 退役**，不映射到接管档位：文件里还有时不生效，`/spec-guard:config` 标为已退役，可用 unset 删除。
- **「自治档位与底线」按勾选项**：能力图永远由用户批；Spec、Plan 按档位；重要需求的 Spec 与「预先声明」有内容的 Plan 由用户批；最终验收由用户做，
  合并自动的模块按 Codex 最终验收规则；测试改不红、Spec 没覆盖的决定、高风险不可逆改动、接管模块越界必停。
- README 中英加「自动接管」一段。
- 家目录检查放行只读的 `~/.autopilot`（autopilot 自己的检查证据）。

## [0.90.1] - 2026-11-20

本版 1 个模块：compact-hint-gate（S99）。接口不变（interface 1.14），阶段提示输出不变。

### 修复

- **验收后不再无条件提示 `/compact`。** 「验收后接着写下一份 Spec」与「最终验收」的停点规则原来要求验收消息里提示可先 `/compact`，这句提示
  不看上下文用量；上下文才 19% 时 agent 说「上下文已经很长」并结束本轮，打断了接着写的下一份 Spec。现在删去这句，压缩提醒只靠阶段提示在
  上下文达到窗口 70% 时给出的边界行；规则写明验收后在同一轮接着写、不结束本轮，阶段提示没给读数时不说上下文很长、不建议压缩。
- **用户随时可以自己压缩，agent 不为此停下。** 连续构建一段原来写「用户在场时，边界提示照常由用户决定压缩还是清空」，容易被读成要停下来等，
  改为「用户随时可以自己发 `/compact` 或 `/clear`，agent 不为此停下」。`docs/workflow.md` 同步。

## [0.90.0] - 2026-11-20

本版 1 个模块：pre-build-spec-batch（autopr 需求 1b 第一步）。接口不变（interface 1.14）。

### 变更

- **开工前的 Spec 修订攒到 Plan 交审一次批。** Spec 已批准、Plan 还没批准（NEEDS_PLAN，或 BUILDING 且 Plan 待批准）时改了 Spec，阶段提示不再
  让 agent 停下、先不写 Plan：批准一行写明基线提交，建议下一步换成「记进变更记录、照常写 Plan、交审时原样附上 Spec 相对基线的累计差异、
  用 `review-mark --target both` 一起记下」，附「Plan 交审」的停点规则。修订削弱已批准的验收标准（E1）、做了 Spec 没覆盖的决定（E2）、
  碰到 Spec 的 Boundaries 里「先问」的项（E3）、高风险或不可逆（E4）时当场停。第一次批准、构建中与最终验收的规则不变。
- **基线从 git 取**：Spec 最近 50 个提交里指纹与批准标记一致的那一版。取不到（批准后没提交就改）时照旧当场复审，阶段提示写明原因；
  git 读不了时写「基线未判定」，不当成没有基线。共享检查点规则因此加一条：Spec 获批后先提交再改。
- **`review-mark`**：记 Spec 批准且 Spec 读作「批准后已修订」时，预览先打印相对基线的累计差异；取不到基线时写明原因并要求给用户看全文。
  `--target plan` 在 Spec 已修订时照旧拒绝，提示改用 `--target both`。

## [0.89.0] - 2026-11-20

本版 1 个模块：module-autonomy（autopr 需求 1a「项目定上限，需求定实际」）。`interface.json` 1.13 → 1.14（只新增 `moduleAutonomy` 入口与
`mapView.autonomy`）。

### 新增

- **按模块的自治档位 `moduleAutonomy`。** `.agent/config.json` 新增对象键（模块 id → `strict`／`standard`／`relaxed`），没设的模块随
  项目的 `autonomyTier`。`/spec-guard:config` 用 `set --key moduleAutonomy --module <id> --value <档位>` 一次改一个模块，`unset`
  带 `--module` 去掉一个、不带去掉整个键；先预览、`--confirm` 才写，写入要用户原话。任一条写错（id 不是 kebab-case、档位不在三档里）
  整个键失效，所有模块回到项目档位。模块档位宽于项目档位时预览多一行提醒，spec-guard 不截断，按上限截断由读取它的插件做。
  spec-guard 自己的阶段提示、停点与底线不随它变，取什么值都不注入阶段提示。
- **`/spec-guard:map --json` 每个模块加 `autonomy`**：`tier`、`source`（`moduleAutonomy`／`autonomyTier`／`default`／
  `default (config invalid)`）、`widerThanProject`。文字版不变；判据只有 `project_config.module_tier`。
- **verify-artifacts**：`moduleAutonomy` 里有能力图上没有的模块 id 时每个报一条 ⚠️，不判失败；写错时随项目配置判 ❌。

### 变更

- `interface.json` 的 `mapView.milestoneStop.meaning`、共享检查点规则「里程碑停点」与 `docs/commands.md` 写明：停点期间按 `/map`
  派活的调用方不开任何新模块，不论属于哪个里程碑或草案（0.88.0 的说明写成「不开后一个里程碑的模块」，比阶段提示的实际行为窄；
  字段与判据不变）。

### 升级须知

- 0.67.1 及更早的 spec-guard 会把含 `moduleAutonomy` 的配置整份判为无效，0.68.0～0.88.0 只忽略这个键并警告；团队都升级后再设置。
- 读 `/map --json` 的插件（module-crew、autopr）：只新增字段，旧读取方忽略即可。

## [0.88.0] - 2026-11-19

本版 1 个模块（S89 第二个里程碑）：milestone-stop。`interface.json` 1.12 → 1.13（只新增 `mapView.milestoneStop`）。

### 新增

- **里程碑停点。** 用法草案的一个里程碑的模块都已完成、草案里还没有它的确认记录时，阶段提示在计数后多一行「里程碑停点」，
  建议下一步换成：先不开下一个模块，按这个里程碑的典型用法实际跑一遍、把命令与输出交给用户判定，并附「里程碑停点」的停点规则。
  「当前阶段」一行不变；能力图全部完成时最后一个里程碑同样停；草案读不了只写一行原因、不判停点。没有草案的项目提示逐字不变。
- **`/spec-guard:milestone-mark`。** 用户判定通过后记下确认：先预览，`--confirm` 才在草案的 Milestones 表之后写一行
  `<!-- spec-guard: milestone M<n> confirmed <模块, …> -->`。拒绝：里程碑不存在、有模块没完成、前面还有没确认的里程碑。
  确认后里程碑又加了模块，记录失效，新模块做完后会再停一次。
- **`/spec-guard:map` 报里程碑停点**：文字版多一行，`--json` 顶层加 `milestoneStop`（无停点为 `null`；草案读不了为
  `{"error": "unreadable", ...}`，不报成 `null`）。按 `/map` 派活的调用方停点期间不开后一个里程碑的模块；其余字段不变。
- 共享检查点规则「用法草案」一节加「里程碑停点」：停下时交什么、通过与不通过各怎么做；停点在发版后用安装后的版本跑。

### 变更

- **`/spec-guard:verify-artifacts` 检查确认记录**：写坏或指向不存在的里程碑判失败，确认后模块变了只提醒。
  同一模块归了两个里程碑时只报「重复归属」一条，不再连带报 Build order 顺序。
- **用法草案检查出错时说明原因**：`verify-artifacts` 不再丢掉 `usage_draft.py` 的报错，「未验证」提醒带上报错的最后一行；
  `spec/usage-draft.md` 补写能力图读不了时的 `unverified` 状态（0.87.0 起代码已如此）。

### 文档

- README 新增一节「多模块需求：用法草案与里程碑停点」；术语表加「里程碑停点」；命令参考、流程说明与命令表同步。

## [0.87.0] - 2026-11-19

本版 1 个模块（S89 第一个里程碑）：usage-draft。`interface.json` 不变（1.12）。

### 新增

- **用法草案。** 一个需求拆成 2 个及以上模块时，能力图审阅同一轮默认给出 `spec/usage/<需求>.md`：入口清单（入口、做什么、归哪个模块）、
  两三个典型用法、里程碑（每个里程碑对应几个典型用法，最后一个跑通全部；Build order 按里程碑排）。交审时写拆分核对的结论；
  属于草案的模块在 Spec 交审时标出对外接口与草案是否一致；能力图全部完成时 README 从草案展开。规则见共享检查点规则「用法草案」一节，
  模板 `templates/USAGE.md`。单模块需求不出，能力图格式不变。
- **`/spec-guard:verify-artifacts` 检查用法草案的结构**（只在有 `spec/usage/` 时出现）：三节与表格写对、用法与里程碑对得上、
  里程碑里的模块在能力图上且只归一个里程碑、入口的模块在本草案的里程碑里、Build order 不把后一个里程碑的模块排到前面；
  里程碑里的模块没有入口只提醒。判据在新脚本 `hooks/usage_draft.py`。
- **`/spec-guard:add-module` 预览提示锚点所在的里程碑**，并提醒把新模块加进对应草案的里程碑表；不改草案，没有草案时输出不变。

### 文档

- 术语表加「用法草案」「里程碑」；`docs/commands.md`、`docs/workflow.md` 与 README 命令表同步。

## [0.86.7] - 2026-11-09

本版 1 个模块（S51、S68）：map-extra-columns。`interface.json` 不变（1.12）。

### 修复

- **能力图模块表有额外列时，`/spec-guard:add-module` 也能插入。** 能力图允许在 `Depends on` 之后再加列（例如「本轮状态」），
  但插入时新行固定只写三格，插入后通不过严格校验，预览报「模块表存在不完整的行」，带额外列的项目用不了 add-module（含 `--proposal` 晋级）。
  现在新行按表头列数补齐、额外列留空，预览写明 ``额外列 `本轮状态` 留空，需要时自己填``。三列能力图的输出不变。

### 文档

- `/spec-guard:map` 的「可以开始」（JSON 里的 `ready`）写明只表示依赖都已完成，不代表本轮要做；本轮做哪些由项目自己排
  （命令说明、`docs/commands.md`、术语表）。

## [0.86.6] - 2026-11-04

本版 1 个模块：outcome-table-invalid。`interface.json` 不变（1.12）。

### 修复

- **`Documentation outcome` 表写坏时，`/spec-guard:documentation-verification` 报 `invalid`，不再抛堆栈。** 原来表只有表头、缺分隔行、
  分隔行写错或某一行格数不对时，命令行打出 Python 堆栈（`ImpactError`），没有按约定输出 `{"state": "invalid", "error": …}` 并退出 1。
  现在与其他结构错误一样处理，报错文字不变；表格格式要求不变（空表仍然无效）。

## [0.86.5] - 2026-11-04

本版 1 个模块（S80）：doc-outcome-hint。`interface.json` 不变（1.12）。

### 修复

- **文档核验在 Plan 没有 outcome 表时点名缺表。** 原来 Plan 里一张 `Documentation outcome` 表都没有时，核验只对每个关注点各报一行
  `<concern> has no declared documentation outcome`，和表里漏了一行看不出区别，文档其实都改过也像是没交付。现在 `attention` 第一行写明
  `tasks/<id>/plan.md has no Documentation outcome table`，并指出格式出处；逐项提示照旧，`attention`／`ready` 的判定不变。

### 文档

- `documentation-impact` 的 Documentation delivery 一节写明最终验收前要在同一份 Plan 补 `Documentation outcome` 表，并给出空模板；
  文档链的 Plan 交审、最终验收两步，`optional-features` 与 `/spec-guard:documentation-verification` 说明同步。

## [0.86.4] - 2026-11-04

本版 1 个模块（S71）：user-docs-gaps。只改文档与命令说明，插件行为不变；`interface.json` 不变（1.12）。

### 文档

- 能力图模板「审阅记录」一节加注释、术语表加一条：这是第一次审能力图时的自查清单，勾不勾都行，工具不校验，批准以对话里的答复为准。
- `activeModule` 由谁改统一成一个说法：agent 按阶段提示直接改 `.agent/state.json`，用户也可以自己改，没有专门的命令（`add-module`、`phase`、`spec-guard-ops`、使用流程、排障）。
- `setup-convention` 的参数行补 `--host=codex`，`teardown-convention` 补 `--host=claude|--host=codex`，并说明什么时候用。
- 安装包里的命令与技能对插件仓库 `docs/` 的 5 处引用改成 GitHub 链接，装好后也点得开。
- 写明 `interface.json` 的契约路径相对源码仓库；写明 spec-guard 管一个项目目录，分仓时各装一份，跨仓接口写在提供方的 Spec 里。
- 「关键卡点」的短描述补上「只算挂起造成的阻塞」（README 中英、`docs/commands.md`、`/spec-guard:map`）。
- 需求确认前想法还不成形时，可先用 agent-skills 的 `idea-refine` 或 `interview-me`；上手文档说明 Spec、Plan、todo 的写法沿用上游，并列出 spec-guard 多认的 4 种标记及出处。

## [0.86.3] - 2026-11-03

本版 1 个模块：whitespace-only-preview。`interface.json` 不变（1.12）。

### 修复

- **`--replace --dry-run` 如实说明只差空白的段。** 0.86.2 起，块里某段与模板只差空白或折行时不算删减，但预览既不列它、
  也不报 `block content unchanged`，真正写入却会改成模板的写法。现在预览另起一行 `will adjust whitespace or line wrapping: N paragraph(s)`；
  和空行调整一样不需要 `--accept-removals`。判定与写入不变。

### 文档

- 命令说明、`spec-guard-ops` 与 `docs/commands.md` 讲预览的地方补上这一行。

## [0.86.2] - 2026-11-02

本版 1 个模块（S63）：reflow-tolerant-replace。`interface.json` 不变（1.12）。

### 修复

- **格式化工具只改折行时，`--replace` 与 teardown 不再报删减。** 原来块内容逐行比对：项目的 Markdown 格式化工具（如 oxfmt、Prettier
  的 `proseWrap: 'never'`）把模板里的续行拼成一行后，拼出的整行在模板里找不到，每次 `--replace` 都列出一批
  「will remove … [needs --accept-removals]」，teardown 也一样。现在按列表项或段落比较，去掉空白再比；块里的文字真的少了或改了，
  仍要 `--accept-removals`。预览按段列出，每段一行。

### 文档

- **约定块模板每条规则一行。** `claude-block-local.md`、`codex-block-local.md` 不再折行，文字不变；用 `proseWrap: 'never'` 的格式化工具
  不会再改动约定块。`docs/convention-block.md` 同步，并说明格式化工具只改空白时不算删减。

## [0.86.1] - 2026-11-02

本版 1 个模块（S62）：replace-only-existing。`interface.json` 不变（1.12）。

### 修复

- **`setup-convention --replace` 只替换已有块，从不新建。** 原来目标文件（Claude 侧 `CLAUDE.md`、Codex 侧 `AGENTS.md`）里没有块时，
  `--replace` 会照新建处理，往目标文件追加一个块，没有 `CLAUDE.md` 时还会新建一个；这与命令说明「仅替换已有受管声明块」不符，
  块只放在 `AGENTS.md` 的项目照升级说明用默认方式运行，就会多出一份规则。现在没有块时在任何写入之前拒绝（退出 1，`--dry-run` 相同），
  并提示该在哪一侧运行：块在另一侧就加或去掉 `--host=codex`，两侧都没有就去掉 `--replace` 来新建。提示文字给人看，不是接口。

### 文档

- **更正 0.86.0 的升级说明。** 「用 `--replace` 更新约定块」改为在块所在的一侧运行、两侧都有就各跑一次；README 中英、`docs/workflow.md`、
  `docs/commands.md` 与命令说明同步。

## [0.86.0] - 2026-11-02

本版 1 个模块（S61）：formal-deferral。todo 里有了正式的延期写法；`interface.json` 升到 1.12（新增 `mapView.deferral`），只增不改。

### 升级须知

- **完成与可以开始的口径变了。** 只剩写明恢复条件的延期项的模块，从「进行中」变成「已完成」，依赖它的下游可以变成「可以开始」；
  `/map --json` 的 `status` 取值不变，`progress.total` 与阶段提示的计数不含延期项。module-crew 等读 `/map` 的插件看到的进度数随之变化。
  没有延期项的项目没有任何变化。
- **已有的自由文本延期照旧算未完成。** 「延期 X：……」「……未验；恢复需……」这类写法不改写就不放行；`verify-artifacts` 会逐行提示改写示例。
  挪到 `tasks/<id>/deferred.md` 之类旁路文件里的延期不被认可，提示挪回该模块的 `todo.md`。
- **约定块多了一行。** 在约定块所在的一侧运行 `/spec-guard:setup-convention --replace` 更新（块在 `AGENTS.md` 加 `--host=codex`，
  两侧都有就各跑一次）；不更新也不影响判定。（0.86.1 更正：原先只写了 `--replace`，没说要在块所在的一侧运行。）
- **团队都升级后再用新写法。** 0.85.2 及更早把延期项当普通未勾选项，模块照旧算进行中（挡住下游，不会误放行）。

### 新增

- **正式的延期写法（formal-deferral）。** 未勾选项写成 `- [ ] 延期：<事项>；恢复条件：<条件>`（或 `Deferred: <item>; Resume when: <condition>`，
  前缀不分大小写，全角半角标点、中英文可混用）就是延期项：不计入未完成，只剩延期项的模块算完成，下游可以开工。没写恢复条件、恢复条件为空、
  写在检查点上或写在 `todo.md` 以外的照旧算未完成。判据只在 `module_stage.DEFERRED` 一处，阶段计算、`/map` 进度、下一个与最终 gate、
  `gate-tick` 剩余数、`module-insert` 的「做到一半」、`module-suspend` 一致地把它排除在未勾选项之外。恢复靠人工删去前缀，插件不判断条件是否满足。
- **看得见的延期。** 阶段提示的计数行带「· 延期 n」，项目 DONE 时建议说明「除 n 项延期外」并指向 `/map`；`/map` 显示「✅ 已完成（延期 n）」且不折叠，
  表后「延期项：」一节列出每项与恢复条件；JSON 每个模块加 `deferred: [{item, resumeWhen}]`、顶层加 `deferredTotal`。
- **verify-artifacts 校验延期写法。** 带延期前缀却缺事项或恢复条件、把检查点写成延期，判失败并给正确写法；像延期的自由文本与旁路文件里的延期给警告。
- **共享检查点规则新增「延期项」。** 延期由用户决定，提议时写明事项、恢复条件和因此可以开工的下游；与挂起的区别是挂起挡住下游、延期不挡。

## [0.85.2] - 2026-10-28

本版 1 个模块：fence-pairing-fixes。修读 Markdown 时判断代码块在哪结束的边界情况；`interface.json` 不变（1.11）。
同时发出 0.85.1 之后合进 `main` 的文档改进。

### 修复

- **代码块结束按 Markdown 配对。** 三处原来只比行首前 3 个字符：外层 4 个反引号包着 3 个反引号的示例、或代码块里一行 ```` ```python ````，
  都会让代码块提前结束，后面的示例被当成正文。现在与能力图解析一样：结尾要同一种字符、不短于开头、后面只有空白。
  - 文档基线、文档影响与文档核验的表格解析：示例表不再被当成第二张表。
  - Spec／Plan 的批准标记：代码块里的示例标记不再被当成真标记。
  - `proposal-submit` 找 Proposal 的 `## ` 标题：代码块里的示例标题不再被当成章节。

  写法正常的文件不受影响（本仓库 327 份 Spec／Plan 的批准状态改前改后逐个比对一致）。

### 文档

- **Codex 0.164 起升级后要重新批准 hook（#424）。** README 中英、故障排查、发布与维护者流程写明：hook 的批准绑定在插件内容上，每次升级后在命令行版
  `codex` 的 `/hooks` 重新批准 spec-guard 的 3 个 hook，否则被静默跳过；`evals/codex-plugin-smoke.sh` 未观察到注入时多提示一行。

## [0.85.1] - 2026-10-28

本版 2 个模块（「0.85.1 文档收尾」）：feature-guidance-examples、config-text-fixes。插件包里只改说明文字，行为不变；`interface.json` 不变（1.11）。
同时发出 0.85.0 之后合进 `main` 的文档与维护者工具改进。

### 变更

- **config 说明不再写「从本版起」。** `/spec-guard:config` 与 `spec-guard-ops` 技能里 `moduleConcurrency` 一行说「从本版起，新版本遇到不认识的键只忽略那个键」，
  已说不清是哪一版；改为「0.84.0 起」（逐键容错始于 0.84.0 的 config-per-key）。
- **`/spec-guard:config` 的描述补上自治档位。** 宿主命令列表里显示的描述原来只列产物语言、批准节奏、多模块并行开关，漏了 0.85.0 新增的 `autonomyTier`。

### 文档

- **使用者文档对齐 0.85.0（#417）。** README 中英、命令参考、使用流程、术语、故障排查改掉与现行行为不符的说法：自治档位、Plan 的「预先声明」、
  新需求先确认说完、上下文提醒只剩模块边界、阶段注入平时只给一行、配置逐键容错、hook 信任项、Proposal 收尾会写远端、verify-artifacts 的实际检查项；
  README「数据与隐私」如实写出 hook 从会话记录读哪些内容。
- **新增上手文档 `docs/getting-started.md`（#418）。** 用一个虚构的三模块项目从安装走到第一个模块验收，阶段提示均为实跑输出；附「你做什么、agent 做什么」
  对照表与可选能力选用指引。README 的「常用命令」扩为列出全部命令的「功能一览」；术语表补 gate、激活信号、停点规则等 11 条；命令参考的 Codex 一列改为可以直接说的话。
- **新手复测发现的问题（#419）。** README 写明 `/spec`、`/plan`、`/build` 来自 agent-skills 及其安装方法与 Codex 的 `@` 调用法；写清什么算批准、
  哪些检查点必须标 `gate`、没启用账本时 `ticket` 的行为；上手文档补交审消息示意、`/map` 图例与 Codex 对应表。
- **选用指引补具体场景（#421）。** Proposal 与文档治理两行各补判断方法和例子。

### 维护者工具

- **快档也跑读仓库文档的回归（#420）。** 只改文档的提交走快档、pre-push 又认快档记录，改坏 `docs/workflow.md` 这类被测试锁定的文档要到 CI 才红；
  现在 `validate.sh --quick` 跑这类测试（`DOC_REGRESSIONS`），新增的 `check-doc-regressions-listed.py` 拦下漏列。

## [0.85.0] - 2026-10-26

本版 2 个模块（S32「多模块并行流畅与额度外包」中 spec-guard 的部分，含 S29）：pre-declared-scope、autonomy-tier。`interface.json` 升到 1.11
（新增 `declaredScope`、`autonomyTier`），只增不改。

### 升级须知

- **团队都升级到 0.85.0 后再设 `autonomyTier`。** 0.68.0～0.84.2 不认识这个键，只忽略它并在阶段提示与 verify-artifacts 给一行提醒；
  0.67.1 及更早会把整份 `.agent/config.json` 判为无效（连产物语言也失效）。不设这个键就没有任何影响。
- **项目里若已有一节恰好叫「预先声明」（`## Pre-declared`）、用途不同**，升级后 verify-artifacts 可能报格式错，改个标题即可。

### 新增

- **项目配置 `autonomyTier`（autonomy-tier）。** 取值 `strict`（默认，等于今天的做法）、`standard`、`relaxed`，用 `/spec-guard:config` 设置，
  写入要用户在对话里的原话。各档放开什么由 module-crew 定义；spec-guard 只存、读、报告来源，自己的阶段提示、停点规则和交审节奏都不随它变，
  也不联动 `reviewCadence`。共享检查点规则新增「自治档位与底线」：任何档位下能力图、Spec（可以和 Plan 一起批）、最终验收都要用户批，
  测试改不红、Spec 没覆盖的决策、高风险不可逆改动必停。
- **Plan 可以「预先声明」要改的公共文件与外部依赖（pre-declared-scope，S29）。** Plan 新增可选的一节 `## 预先声明`（`## Pre-declared`），
  四行列具体名单：公共路径、外部依赖（`` `名称@范围` ``）、质量与工作区配置、补丁，写法同「并行边界」。交审 Plan 时逐条列出，批准即授权这些公共改动；
  删除文件、改对外契约、安全例外不能预先声明。verify-artifacts 校验这一节的格式（不看并行开关），格式错判失败。没有这一节的 Plan 一切照旧。
- **只读接口 `declaredScope`（interface 1.11）。** `module_scope.py declared --module <id>` 返回这一节的四个名单和 Plan 的批准状态：
  Plan 的批准标记不带指纹，所以「批准后没改过」用 git 判断，工作区里的 Plan 与最近一次让标记变成 approved 的提交逐字节相同才算批准；
  格式错退出 4，只给固定错误码。多模块协作插件凭它决定哪些公共改动不再逐次问用户。

## [0.84.2] - 2026-10-24

本版 1 个模块（review-residual-fixes）：修 0.84.1 复评核实的 9 条遗留问题与 1 行过时注释（账本 QV6KWMJ、HT9AJX2）。`interface.json` 不变。

### 升级须知

- **升级后每个项目第一轮会出一次完整的阶段注入。** 状态码多计入了「文档基线是否存在」，升级前记下的状态码都对不上，之后照常只在状态变化时给完整内容。

### 修复

- **create 类文档声明已交付时核验文件是否存在。** 原先只核 update 的 git 差异，create 凭非空证据就算 ready。现在 Plan 里的计划文档须是项目内的普通文件
  （`present`），不存在、是目录、是符号链接或在项目外为 `missing` 并进 attention；外部文档仍为 `unverified`。只看存在，不读内容。
- **`setup-convention --replace` 会被拒时什么都不建。** 原先先建 `spec/`、`tasks/`、`.agent/`、`state.json` 与能力图，替换声明块时才因缺
  `--accept-removals` 被拒，留下半完成的目录。现在写入之前先判定。
- **停在最终 gate 时新建文档基线，下一轮给完整内容。** 原先状态码不变只给一行，漏掉「文档核验」那一行。
- **并行边界解析的代码围栏按 Markdown 配对。** 原先任意 ```` ``` ````／`~~~` 行都翻转围栏状态，`~~~` 包着 ```` ``` ```` 的示例会让后面的并行边界被漏读或误读；
  现在同字符、不短于开围栏、后面只有空白才闭合，缩进照旧不限。
- **本地账本 projectId 判据统一为 `[A-Za-z0-9_-]{1,64}`。** 含 `-` 或 `_` 的 projectId 账本可用，绑定与离线归档却必失败；现在三处共用同一判据。
- **旧布局能力历史迁移失败时不留临时文件。** 原先 `.history-migration-*` 留在项目根。

### 文档

- `review-mark` 写 `approved` 时的提醒改为通用说法：批准来源以所装协作插件的规定为准，没装只认当前对话（去掉收件枢纽、session-protocol 的旧说法）。
- `spec-guard-ops` 的 Proposal 一节：审查、预检、证明只读，只有收尾经用户明确同意后写入（原说「均为只读、不写 Issue」，与收尾矛盾）。
- 并行评估「批量插入之后」：只评估一次靠本会话记得，插件不留记录；新会话拿不准时不主动重评。
- documentation-verification 的两份说明补上 create 的 `present`／`missing`。

## [0.84.1] - 2026-10-23

本版 2 处回归修复与 1 处文档补全（fact-fixes 返工 1、quiet-injection 返工 1）。`interface.json` 不变。

### 修复

- **hook 输入 1 秒内没读完时不再当作读完（0.84.0 引入，来源 fact-fixes `b3a19e8`）。** 0.84.0 起阶段注入先在 bash 里读 hook 输入的前 64KB，
  只要 `read` 返回非零就当作读完。bash ≥ 4 读管道逐字节，机器慢或输入分段到达时 1 秒内读不完，超时返回 >128，只读到半截却被当成完整输入：
  未启用判定用半截、python3 也只拿到半截，桌面版 worktree 会话（宿主目录未启用、会话目录已启用）丢阶段注入；CI 第 11 段「大输入应退回 python3
  解析」因此时好时坏。现在超时与读满 64KB 一样算拿不准，已读部分与其余输入照常交给 python3。macOS 自带的 bash 3.2 超时同样返回 1 并丢掉已读部分，
  分不出超时，输入超过 1 秒才到齐时与 0.83.2 一样拿不到输入，本版不变。
- **Claude 读不出窗口时不再按 200k 估算模块边界（0.84.0 引入，来源 quiet-injection）。** Claude 的会话记录没有窗口大小，0.84.0 在读数
  不超过 200k 时按 200k 估算，1M 窗口的会话在 140k～200k 之间每到模块边界（DONE 阶段每轮）都收到「释放上下文」的误报。现在尾部有读数超过
  200k 才按 1M 估算（700k 起提醒），否则不出边界行。代价：200k 窗口的 Claude 会话不再有模块边界提醒。Codex 记录自带窗口，不变。

### 文档

- `docs/optional-features.md` 的文档治理一节补上 0.84.0 已落地的两点：有基线时最终验收那一轮提示跑文档核验；核验按基线状态区分。
  去掉已不准确的「不看 Git 历史」。

## [0.84.0] - 2026-10-23

本版 13 个模块（2026-10-22 多维度审查与需求核对的修复批次，决定 D1～D20，经 module-crew 并行开发）：fact-fixes、tracker-provider-unify、config-per-key、sibling-rules-out、proposal-fixes、history-slim、rules-at-nodes、cost-slim-link-follow、batch-insert-concurrency-hint、quiet-injection、scope-overlap-interface、ledger-standalone-reminder、doc-chain。`interface.json` 升到 1.10（1.9 的 `reviewKinds.renamedSections`、1.10 的 `scopeOverlap`）。

### 升级须知

- **约定块变短要重跑一次。** 已装项目重跑 `setup-convention --replace` 后约定块才变短：先 `--dry-run`，删掉的旧模板行标 `[needs --accept-removals]`，想留的先移进本地段，再加 `--accept-removals`（Codex 同样带 `--host=codex`）。不重跑时旧长块照常有效，只是和节点上附的规则重复。
- **自建 GitHub Enterprise／GitLab 要显式给主机。** `proposal_review.py`、`proposal_promotion_proof.py` 新增 `--host`，缺省 `github.com`／`gitlab.com`；以前靠 `gh`／`glab` 默认主机读自建实例的用法，升级后要加 `--host`。
- **派活规则退役。** `setup-convention --dispatch`／`--no-dispatch` 会被拒；`--replace` 会移除旧约定块里的派活规则段。
- **`cost-report --json` 字段变了。** 删 `dispatches`、`redispatches`、`reclaims`、`edits_after_handback`，`dispatches_unrecorded` 改名 `subagents_unrecorded`，新增 `subagents`。
- **能力历史去掉 `audit` 与 `correct`。** 只保留 verify 核对与迁移预览；已有账本里的补正记录照常校验。
- **英文阶段标题变了。** 产物语言不是 `zh-CN` 的项目，阶段标题从 `当前阶段:` 变成 `Current stage:`；自己写脚本解析这一行的要跟着改。
- **接入过宿主的账本用户，卸载前多一步。** 按 README 移除账本的 Claude MCP 条目与 ask 规则、Codex MCP 表；账本数据不用删。

### 新增

- **`scopeOverlap`：比对几份 Spec 的独占重叠。** `python3 -B hooks/module_scope.py overlap [--project <项目根>] --spec <模块 id>=<文件> ...`，只读地给出两两之间的独占重叠与来源（可并入项目里进行中、就绪的模块），不受 `moduleConcurrency` 限制；判据与 `/map` 的 `startable.conflicts` 同一份。给使用方插件比对交审中的 Spec 用（O10）。
- **停点规则文件与节点取规则。** 交审怎么呈现、各类要点、最终验收的几张表、何时问用户这类规则移到 `references/node-rules.md`（能力图审阅、Spec 交审、Plan 交审、中途 gate、最终验收五节）；`module_stage.py` 新增 `stop_node`、`node_rules` 与 `--node-rules <kind>`。

### 变更

- **阶段注入平时只给一行（D5）。** 完整阶段提示末尾多一行状态码 `<!-- spec-guard-state: … -->`；hook 从会话记录里找最近一次 spec-guard 注入，状态码相同就只给 `spec-guard: <阶段> · <模块> · <未勾选数> · <分支>` 一行，后面照样附模块边界行与记账提醒。新会话、压缩之后、读不到会话记录或状态变了时给完整内容；进入停点那一轮完整并附停点规则；诊断每轮完整。不写任何文件；`/spec-guard:phase` 总是完整输出。
- **上下文提醒只留模块边界一条（D6）。** 模块进行中达到窗口 80% 的「会话上下文」行删除。
- **约定块瘦身为常驻短句（D3、D4）。** Claude 约定块 7.5KB → 3.8KB，Codex 7.1KB → 3.3KB；停点规则改为到了对应节点由阶段提示附上那一节原文。并行开关下标了角色的 checkout 不附停点规则。
- **授权补两句（D19）。** 项目自己的规则比默认授权更严时以项目为准；最终验收列出的拟回告须是可原样发送的完整文字，内容变了要重新给用户看。
- **交审跟上 session-protocol v2.6。** Spec 的「做／不做」「附带的小决定」写作「边界」「未决问题」，Plan 多「架构决定」「未决问题」，旧名照认；复制块一块只答一件事、写最短说法；产物条目编号不用 C、D、T、R 开头；每个交审小项写明对应上游 agent-skills 的哪一节。
- **共享检查点规则不再写只在姐妹插件存在时才有意义的规则（D2、D8、D9）。** 删去收件枢纽话术与「经收件枢纽转来的批准」一节，改为：批准来源与在哪里答复以所装协作插件的规定为准，没装只认当前对话里的明确批准；「协调会话的批准与合并」一节只留授权边界与不改写已推送历史的底线。
- **批量插入后评估一次能否并行（D20）。** `moduleConcurrency` 为 `on` 时，为同一个需求一次插入 2 个及以上模块后，按「并行评估」规则评估一次并交用户选择；本机装了 module-crew 时提示可用其协调会话，没装只给 Build order 建议；开关不是 `on` 时一切不变。
- **文档治理接成一条链（D14、D15）。** 项目有 `docs/DOCUMENTATION-BASELINE.md` 时：交审 Spec 的文档建议按基线提，Plan 交审列出文档影响与交付，最终验收那一轮的阶段提示多一行「文档核验」（串行与模块会话）。文档核验按基线状态区分：现状类 `update` 须自本模块 Spec 首次提交以来确被改过，`target` 文档只列增删行数、有删除行提醒须单独批准，外部文档标 `unverified`，git 查不了为 `unknown`；JSON 每项新增 `check`、`added`、`removed`。没有基线的项目不变。
- **`cost-report` 只看 token 与主会话轮次（D17）。** 去掉派活、重派、收回、交回后改与「派过／没派过」对照。
- **命令自动跟随项目指向（D18）。** 有项目指向时，除 `link-project` 外的命令自动跟随到被指向的项目并说明；指向失效时停下说明。
- **能力历史只保留 verify 与迁移预览（D16）。**
- **能力图与文档如实描述。** 能力图目标段写明需用户授权的远端写入、去掉已拆走的协作邮箱；`dependency-check` 退役并归档到 `docs/retirements/`；`module-insert` 不再说建 Spec 骨架；README 改写对上游 agent-skills 的描述。

### 修复

- **未启用的项目里阶段注入不再启动 python3。** 先在 bash 里读 hook 输入，判不出激活信号就静默退出；拿不准时照旧交给 python3。
- **只有本地事项账本的项目也出账本提醒（D11）。** 项目根有 `.epiq/project.json`、没有启用约定时，会话开始与清空后出读回提醒，压缩后出账本核对提醒，别的会话转来消息那一轮出记账提醒；其余轮次在 bash 里静默退出。
- **`.agent/config.json` 逐键容错。** 不认识的键只忽略这个键，取值不对的键按未设置处理，其余照常生效，阶段提示多一行「已忽略」；`set`／`unset` 只改目标键。
- **托管事项与 Proposal 读写统一。** 托管事项、本地事项交接、Proposal 读取与收尾改用同一套 GitHub/GitLab 读写：GitLab 列表只取普通 Issue（混入其他类型时整次读取判为不可信），请求都绑定主机，分页上限统一 50 页 × 100，`/-/work_items/` 地址也认作 Issue，读不到 HTTP 状态时报结果未知，收尾不把 GitLab internal note 算作讨论。
- **Proposal 收尾的锁与候选池。** 收尾不再在释放时删除锁文件，同一 Proposal 的多次收尾严格串行；候选池遇到读不出的文件时结果为 `unknown`（`snapshot-proposal-unreadable`），不再抛 `TypeError`。
- **Claude 窗口不再按 1M 写死。** 会话记录里有读数超过 200k 按 1M 估算，否则按 200k，提醒里写明是估算。
- **英文阶段提示不再夹固定中文。** 标题写 `Current stage:`；识别阶段行的地方认两种标题。能力图无效时引用的解析器报错仍是中文。
- **设计文档里的基线路径统一为 `docs/DOCUMENTATION-BASELINE.md`（F17）。**

### 文档

- README 与本地事项账本说明补上卸载步骤（F8）。
- 仓库根 `CLAUDE.md` 与 `docs/design.md` 的不变量改为：无激活信号、也没有 `.epiq/project.json` 的项目必须静默退出；只有账本的项目只出账本提醒。

## [0.83.2] - 2026-10-22

本版 1 处修复：多模块并行开关打开时，Build order 的头一个模块能列入可开工（map-startable 返工）。`interface.json` 升到 1.8，只改 `startable` 的说明。

### 修复

- **并行开关打开时，没人开工的当前模块算可开工。** `.agent/state.json` 没有 `activeModule` 时，`/map` 把 Build order 里第一个没完成的模块
  一律判为进行中，即使它没有 Spec、没有 Plan；使用方插件按 `startable` 开工时，这个模块与依赖它的整条链都开不了。现在开关为 `on` 时它按就绪算并列入
  `startable`；`activeModule` 指定的模块照旧算进行中，顶层 `activeModule`、`stage` 与阶段提示不变；开关为 `off` 时与原来相同。

## [0.83.1] - 2026-10-22

本版 1 处修复：`gateTick` 的预览显示勾选前的原样（gate-tick 返工）。`interface.json` 不变（1.7）。

### 修复

- **`gateTick` 的预览显示勾选前的原样。** 预览原来打印的是勾完后的那一行（`[x]`），文件其实没改，读输出的人容易误以为已经勾了。
  现在预览打印这一行原样（`[ ]`），另起一句写出将改成的样子；`--confirm` 写入后才打印改后的那一行。退出码、判据与写入都不变。

## [0.83.0] - 2026-10-22

本版 1 个模块：`gate-tick`。新增给使用方插件用的命令 `gateTick`，按 spec-guard 自己的判据勾选模块的最终验收；`interface.json` 升到 1.7。

### 新增

- **`gateTick`：勾选模块的最终验收。** `python3 -B hooks/gate_tick.py --project <项目根> --module <模块 id> [--confirm]`，默认只预览，
  加 `--confirm` 才写。只在模块第一个未勾项正是最后一个 gate 检查点时勾那一格，判据与阶段提示的「最终 gate」同一处（中文写法也认），
  行内其他文字和行尾原样保留，后面的普通任务不动并报出剩几项；不提交。已勾过时不改、退出码 0；不在最终验收、没有 gate、todo
  缺失或读不了、模块不在能力图里时退出码 2，打印短码。它不判断用户有没有批准验收，调用方须已有这份批准。给合并流程（例如
  module-crew）用，替代各自按「唯一未勾项」猜。`interface.json` 升到 1.7，新增 `gateTick` 一节，已有字段不变。

## [0.82.0] - 2026-10-21

本版 1 个模块：`requirement-confirm`。新需求进入能力图前，先总结需求并问用户是否说完；阶段提示 DONE、MAP_ONLY、IDLE 的建议下一步同步改为先确认需求。`interface.json` 不变（1.6）。

### 变更

- **新需求进入能力图前先确认需求说完。** 用户在对话里提出的新需求，在用 `add-module` 插入模块、或写第一份 Spec 之前，先在对话里
  给一段需求总结（目标、给谁用、怎样算成功、限制、不做什么、还没定的），再问「需求说完了吗？还有要补充的吗？」；只认明确确认，
  用户说「已确定」但还没看过总结时也先给总结；确认后这一轮停下，下一轮把能力图新行和 Spec 一起交审；有明显空缺时改用
  agent-skills 的 `interview-me` 一次问一个问题。用户说不用拷问、或别的会话转来且用户已批过的
  需求不再问；改 bug、构建中范围内的修正、能力图里已有的下一个模块不触发。共享检查点规则新增「需求确认」一节，两份约定块模板、
  `add-module` 命令与 `spec-guard-ops` 同步；阶段提示 DONE、MAP_ONLY、IDLE 的建议下一步改为先确认需求，其余阶段不变。只改文字，
  不加拦截；已落地约定块的项目用 `/spec-guard:setup-convention --replace` 升级后才会拿到新的一行。

## [0.81.0] - 2026-10-20

本版 1 个模块：`cn-checkpoint-gates`。检查点判据认中文写法，中文 todo 的 gate 能被计数；`interface.json` 升到 1.6（只改 `gates` 的说明）。

### 变更

- **检查点认中文写法。** todo 里以 `检查点` 开头、或冒号前（没有冒号就是整行）标了（gate）／（report）的待办项（例如「最终验收（gate）」
  「G1（gate）」）也算检查点，级别与「没标级别时最后一个按 gate、其余按 report」的规则不变。阶段提示的「下一个 gate」「最终 gate」与
  `/map --json` 的 `gates` 同一个判据，中文 todo 的 `gates.total` 不再是 0。只写「最终验收」不标级别、又不以关键词开头的不算检查点；
  冒号前标了级别的普通任务（如「Task 1（report）：…」）会被当成 report 检查点。`interface.json` 升到 1.6，只改 `gates` 的说明。

## [0.80.1] - 2026-10-20

本版 1 个模块：`hub-only-reply`。补 0.80.0 的复制块规则：使用方插件规定只在收件枢纽问时，交审不放复制块、改写去决策收件箱答。

### 变更

- **只在收件枢纽问时不放复制块。** 使用方插件（例如决策收件箱、module-crew）规定要用户决定的事只在收件枢纽问，或经协调会话送到
  那里问时（按意思认），交审照常在正文里给全部内容，但不放推荐答复的复制块，改写一句「去决策收件箱答 #N」（不知道事项号就写
  「去决策收件箱答」）；没有这种规定时照旧放复制块。避免用户在模块会话和收件箱各答一次。spec-guard 不判断接没接收件枢纽，
  不加检测；`interface.json` 只在 `reviewKinds` 的说明文字里补上这条例外，字段与接口版本不变。

## [0.80.0] - 2026-10-19

本版 3 个模块：`commits-at-acceptance`、`tables-at-acceptance`、`review-card-sections`。最终验收补列提交、
清单有内容用表格；交审按决策卡片的小项与顺序给出、推荐答复放进可复制代码块。`interface.json` 升到 1.5（只增 `reviewKinds`）。

### 变更

- **最终验收补列本模块的提交。** 改动文件清单之外，再列出本模块的提交：取自版本库，每条提交号和一句话，多时按任务归并；
  验收批准后才做的那次提交（勾选与状态记录）写作待提交。随后推送或开 PR 时，推上去的提交和这份清单不一致的单独列出差异。
  共享检查点规则与两份约定块模板同步；已落地约定块的项目用 `/spec-guard:setup-convention --replace` 升级后才会拿到新摘要行。
- **最终验收的清单有内容用表格、没有写「无」。** 改动文件用表格（状态、文件、行数），写给人读的文档（如 README、文档目录、
  CHANGELOG、文档基线里登记的文档，按用途判断、不按扩展名）单独一张表放在最前，没有写「文档改动：无」，文件多时一行可写一个目录；
  新增依赖有就用表格（包、版本、运行时或开发、为什么加），锁文件只写有没有改动和行数；本模块的提交用表格（提交号、做了什么、
  对应任务），待提交放最后一行。小标题与其他各节的写法不规定。约定块摘要行同步，升级方式同上。
- **交审按决策卡片的小项与顺序给出，内容不删。** 能力图审阅、Spec、Plan、中途 gate、最终验收五类，在对话正文里按与决策收件箱卡片
  相同的小项名称和顺序给出（例如 Spec 依次是目标、做／不做、要你确认的假设、验收标准、附带的小决定），小项之后另起「注意：」与
  「批了会怎样：」两行；每一项照旧写全，验收标准逐条列 AC，最终验收的文件、依赖与提交照旧用表格。原有要求（关键决策与取舍、
  未决问题、文档建议、批准授权到哪一步等）并进对应小项。
- **怎么批准：推荐答复放进可复制代码块。** 每个选项写清选了之后会怎样（能不能撤回、还要不要另外问），再写推荐理由，推荐答复放进
  一个独立的、不带 shell 标签的代码块，不用行内代码；不需要回答的内容不用代码块。“继续”仍不会被记为批准。同一目标第二次过不去
  交用户决定时，先写「出了什么事」，各做法写清代价。约定块模板不变。
- **`interface.json` 升到 1.5，新增 `reviewKinds`。** 列出 spec-guard 产生的七类决策（能力图审阅、Spec、Plan、Spec 与 Plan、中途检查点、
  最终验收、卡住选做法），键是 session-protocol 契约【等待用户】「类型」的代码，每类给出小项及顺序；只增不改，原有内容不变。
  `check-interface.py` 核对类别与规则里的小项名一致。

## [0.79.0] - 2026-10-19

本版 2 个模块：`checkpoint-default-report`、`align-upstream-rules`。规则放宽、与上游 agent-skills 对齐：构建中只在改范围、
高风险或不可逆、测试证明不了时停。`interface.json` 升到 1.4，`/map --json` 的 `gates` 含义变化。

### 变更

- **没标级别的中间检查点默认按 report。** 原来一律按 gate，每到一个这样的检查点就停下等确认。现在只有 todo 里最后一个检查点
  （最终验收）没标级别时按 gate；推送与不可逆操作的检查点要求标明 gate。取代此前「检查点默认值不改」的决定。已在进行中的模块
  升级后，没标级别的中间检查点不再停下，最终验收照旧停。
- **`/map --json` 的 `gates` 改用同一判据。** 没标级别的中间检查点不再计入，同一份 todo 的 `total` 可能变小；字段名与结构不变，
  `interface.json` 1.4 写明这一变化。按 `gates.total` 算基准的读取方请据此更新。
- **构建中范围内修正 Spec 不再当场停。** 措辞、验收标准澄清、实现细节这类修正直接改，记进变更记录，最终验收时附上差异一次批准；
  改范围、改方向或需要新取舍才当场复审。阶段提示在构建中、还没到最终验收时，「批准后已修订」的建议语改为「范围内修正可继续」。
- **范围内增补任务不重新交审。** 返工、补漏、构建中发现的必要步骤直接加进 todo，记变更、最终验收列出；Plan 的批准标记不改回待批准，
  超出范围才重新交审。
- **UI 自验必须做，人工看界面并进最终验收。** 改到界面的任务没有自验记录（哪个页面、对照哪条预期、看到什么、截图路径）或「UI 未验证＋
  原因」不能勾完成；启动本地开发服务、用浏览器打开本地页面算批 Plan 授权的常规操作；开工时先确认工具可用。去掉单独的人工兜底 gate。
- **文档建议在每个 Spec 交审时有才提。** 能力图审阅与能力图全部完成两处照旧（没有写「无」，README 表态）。

### 移除

- **verify-artifacts 对缺 AC 编号的提示。** AC 编号仍是推荐写法，最终验收按编号对证据；不再为补编号去改已批准的 Spec。

## [0.78.1] - 2026-10-19

本版 1 个模块：`install-by-scope`。装包放宽、与上游 agent-skills 对齐，去掉 0.78.0 新加的一项要求和两条提示。

### 变更

- **批 Plan 按已批准范围授权，构建时装包默认放行。** 0.78.0 要求 Plan 写「需要的外部条件」，并让 verify-artifacts 拿依赖清单的
  新增内容逐项去比。在一个真实的前端项目上实跑：进行中的模块一升级就报「Plan 没有需要的外部条件一节」；同一仓库的工作区包被
  算成新增依赖；满屏是 typescript、vue 这类基础包。AI 事先列不全要装的包，强制列清单再逐项比只是换了一种方式打扰用户。现在：
  - 批 Plan 授权已批准范围内的工作，包括构建需要的装包（含从官方源联网），按范围、不按次数，不再问用户；
  - Plan 不再要求写「需要的外部条件」，项目愿意写可以写，不检查；UI 自验恢复为「Plan 开头列出验证所需的工具」；
  - 去掉「Plan 没列的新依赖只问一次」和「开工时一条命令装完 Plan 列出的包」；
  - 最终验收照旧列出新增的直接依赖与锁文件改动，排除工作区自己的包（`workspace:` 引用或本仓库内的包）；
  - 全局安装、下载脚本直接执行列入「不可逆或高风险」，推送、发布、删除工作区外的文件等照旧。

### 移除

- **verify-artifacts 的两条提示**：Plan 缺「需要的外部条件」、新增依赖没写进 Plan。`hooks/dependency_check.py` 一并删除，
  verify-artifacts 恢复到 0.77.0 时的样子。按 0.78.0 写了这一节的 Plan 不受影响，也不需要删。

## [0.78.0] - 2026-10-19

本版 2 个模块：`scope-authorization`、`dependency-check`，外加一条测试修复。规则与 verify-artifacts 的提示；升级后进行中的模块
可能多出两类 ⚠️，都只提示、不改变退出码。

### 变更

- **批 Plan 按范围授权，只在明确几类情况问用户。** 一个真实的前端项目里，一个模块卡在同一个检查点上近 12 小时、问了用户 20 次，
  每次只要一个很小的许可。共享检查点规则与约定块现在写明：
  - 批 Plan 即授权 Plan「需要的外部条件」列出的每一项与范围内的常规操作（改本仓库文件、跑测试与构建、本地提交），按范围、不按次数；
  - Plan 开头写「需要的外部条件」（依赖与版本、官方源、工具，或允许范围；没有写「无」）；
  - 原「异常停点」改为「只在这几类情况停下问用户」的完整清单，Plan 没列的新依赖只问一次、之后补进 Plan；
  - 同一目标第二次报批时，多一个「一次列全过这个检查点所需的全部权限」的选项；
  - 最终验收的改动清单多一行新增依赖与锁文件改动；
  - 停在宿主确认（权限弹窗、提权）前告诉用户去哪个会话、点什么，这不算问用户做决定；开工时一条命令装完 Plan 列出的包。

### 新增

- **verify-artifacts：Plan 缺「需要的外部条件」时提示。** 只看未完成、已有 Plan 的模块。
- **verify-artifacts：报出没写进 Plan 的新增依赖。** 宿主按命令前缀放行，先把包写进清单再跑不带参数的安装能绕过宿主询问；
  现在从本模块 Spec 第一次提交起，对比 `package.json`、`requirements*.txt`、`pyproject.toml` 里新增的包和 Plan 那一节，没列出的
  逐个报出；允许范围时报「按允许范围授权，未逐项核对」；锁文件只报有改动，其他清单与读不懂的写法只报改了。逻辑在新的
  `hooks/dependency_check.py`，兼容系统 Python 3.9，不联网、不装包。

### 维护者工具（插件包里只有测试脚本变化）

- **「标准输入不关闭」那条计时用例在高负载下不再误报。** `hooks/test-phase-guard.sh` 第 9 段原来只量一轮「不关闭标准输入比关闭时多等的
  时间」，2026-10-19 在全档检查中与 ShellCheck 并行时以 2.01 秒失败一次；负载下单轮差值的噪声约有 ±1.5 秒。现在超限时最多重测 3 轮，按
  各轮最短的不关闭耗时减最短的关闭耗时判断，阈值仍是 2 秒，失败信息写出每一轮的两个耗时；hook 挂住时仍在第一轮由 15 秒计时器判失败。
  hook 代码不变。

## [0.77.0] - 2026-10-19

本版 1 个模块：`map-gate-count`。只增字段，`interface.json` 升到 1.3。

### 新增

- **`/map --json` 每个模块给 `gates`：gate 检查点的总数与已勾数。** 读取方要按模块算"问用户的基准次数"时，原来只能自己
  解析 `todo.md` 的检查点写法，容易和 spec-guard 的判据走偏。现在 `gates` 为 `{"total", "done"}`，判据与"下一个 gate"同一个
  函数：标了 `（report）` 的不算，标 `（gate）` 或没标级别的都算；最终验收通常就是最后一个 gate，已在 `total` 里，算基准时
  不要再单独加。没有 todo 时为 `null`，不依赖 git 历史。进度表、`nextGate` 与每轮注入都不变。

## [0.76.0] - 2026-10-19

本版 1 个模块：`boundary-hint-unknown-size`。修复，没有新功能。

### 修复

- **新会话第一句话就被建议释放上下文。** 模块之间（`MODULE_DONE`／`DONE`）读不到上下文大小时，阶段提示原来照样输出一行不带
  大小的"模块边界: 这是释放上下文的好时机"，并附上 `/compact` 的写法。可大小取自会话记录里最后一条带用量的记录，新会话的第一轮
  还没有用量，必然读不到：一个上下文才 30% 左右的会话，开头就收到了这一行。现在读不到大小就不出这一行，和 `NEEDS_SPEC` 一样；
  读得到时模块之间 70%、模块中途 80% 的两档阈值与文字不变。会话记录尾部没有用量记录、读失败等其他读不到的情形同样不再提示。

## [0.75.0] - 2026-10-19

本版 1 个模块：`display-terms`。只改给用户看的中文文字；命令名、配置键、标记写法、JSON 取值与英文输出都不变。

### 变更

- **统一用词：审查、批准、验收。** "评审""审核""审批"三个词混用，同一件事有时叫"评审标记"、有时说"等待用户审核"。现在按
  "谁做的、做的是什么"统一：技术检查叫**审查**，用户的决定叫**批准**，**验收**只指最终验收，用户看一遍叫**审阅**。主要改名：
  - 评审标记、评审状态标记 → **批准标记**；评审节奏 → **批准节奏**（共享检查点规则里这两节的标题同步改名）；
  - 待审核、等待用户审核 → **待批准**、等用户批准（阶段提示那一行的标签由"评审"改为"批准"，`/map` 表头改为"待批准："）；
  - 能力图评审 → **能力图审阅**；代码评审、Proposal 评审 → 审查；审批 → 批准。
- **不变的东西**：`/spec-guard:review-mark`、`reviewCadence`、`<!-- spec-guard: review pending|approved -->`、`/map --json` 的字段与
  取值、英文提示。已装的约定块在下次 `setup-convention --replace` 时会看到这几行文字变化。
- 新增一条回归：现行产品文字（命令、skill、模板、规则、hook 输出、README 与 `docs/*.md`）里不再出现这三个旧词；
  `spec/`、`tasks/`、历史文档与 CHANGELOG 旧条目保持原样。

## [0.74.0] - 2026-10-19

本版 1 个模块：`stop-rule-and-ac`。只改规则文字、约定块与 verify-artifacts 的一条提示；阶段注入不变。

### 变更

- **外部阻塞的停点按"同一模块、同一目标"判定。** 一个真实的前端项目里，一串离线安装试验每次都写成新的稿子、新的一次性
  许可，不算"同一个 gate"，旧规则一次没触发，三天里没有一次挂起提议。现在：同一模块、同一目标（按要达成的结果算，换写法、
  换草稿、换一次性许可仍是同一目标）因外部原因第二次过不去，或第二次为它向用户报批，就停下交用户决定；agent 自己能修的失败
  不算。停下时的选项多了一条现成的：用 `module-suspend` 挂起本模块，先开 `/spec-guard:map` 里可以开始的模块（没有就照实说）。
- **提示中间检查点可以标 `report`。** 默认值不变，未标注仍按 `gate`；写 Plan 时，范围内靠测试或检查脚本就能判定的中间检查点
  可以标 `report`，最终验收、推送与不可逆操作标 `gate`；交审 Plan 时说明哪些是 `report`。

### 新增

- **验收标准按 AC1、AC2… 编号。** 编号在一个 Spec 内稳定（删掉的不复用、不重排），最终验收按编号逐条给证据。
  `verify-artifacts` 对未完成模块的验收标准缺编号给一条提示，不失败；已完成模块不追溯。约定块新增一行。

## [0.73.0] - 2026-10-19

本版 1 个模块：`map-progress-facts`。`/map --json` 只增字段，`schemaVersion` 仍为 1；`interface.json` 升到 1.2。

### 新增

- **勾了没提交，map 现在会说。** 一个真实的前端项目里，进行中的模块在工作区已勾到 8/9，但都没提交：勾选时间全是空的、
  勾选次数为 0，进度表看不出任何异常。现在每个模块多一个 `uncommittedTicks`（工作区 todo 比 HEAD 多勾的项数，未跟踪的 todo
  按全部勾选计，不会小于 0），表格进行中一格写"N 项勾选未提交（最后一次提交几天前）"。只给事实，不设阈值、不判断"停滞"，
  多久算卡住由读取方决定。不读文件修改时间，`bottlenecks` 仍只列挂起的模块。
- **开工时间与最后一次提交时间。** 每个模块的 `startedAt` 是第一次提交 Spec 的时间；`head.committedAt` 是当前 checkout HEAD 的
  提交时间（整个 checkout 的，不按模块分）。
- **批准节奏对外公开。** 顶层 `reviewCadence` 给 `{value, source}`，和 `/spec-guard:config` 显示的一致，读取方不必再打开
  `.agent/config.json`。`interface.json` 1.2 在 `mapView.progressFacts` 里说明这四项，`check-interface.py` 核对字段与取值。

## [0.72.0] - 2026-10-18

本版 1 个模块：`receipt-hint-on-message`。

### 新增

- **收到别的会话转来的消息时，当场提醒先记账。** 0.70.1 后实测，3 个 Claude 会话收到真实的跨会话消息，1 个跳过记账、直接去问用户。现在项目启用了
  本地事项账本、且这一轮的提示词是 Claude Code 转来的跨会话消息（以 `<cross-session-message` 开头）时，阶段注入在建议下一步之前多一行：先把这条消息
  记进账本（对方、来路与回路、内容、球在谁手里），再决定要不要问用户；记账不是受理。提醒里写出对方会话名与会话 id（只读包装的这两个属性，
  不解析正文；会话 id 须形如 `local_…`，名字清理并限长），并给出调用账本工具要传的 `repoRoot`。没有账本、不是转来的消息、SessionStart 时输出不变。

## [0.71.1] - 2026-10-18

本版 1 个模块：`convention-block-blank-lines`。修复，没有新功能。

### 修复

- **约定块过不了 Markdown 格式化检查。** `setup-convention` 写的块，标记行旁边没有空行，用 oxfmt、Prettier 做提交前检查的项目，
  每次改到 `CLAUDE.md`／`AGENTS.md` 都判不合格；而 `--replace` 又会把格式化器补上的空行删掉，预览里却不列出。现在：
  - 块的 `BEGIN`／`END`、本地段标记与派活规则段注释前后各留一个空行；新建与 `--replace` 写出的块，`oxfmt --check` 通过；
  - `--replace --dry-run` 在空行有变化时多一行 `will adjust blank lines: add N, remove M`，与实际写入一致；块完全不用改时才报
    `block content unchanged`；升级旧写法的块不需要 `--accept-removals`；
  - 本地段内部原样保留；判断块是否最新照旧忽略空行；setup→teardown 往返仍逐字节还原。

## [0.71.0] - 2026-10-18

本版 2 个模块：`ledger-init-machine-config`、`stdin-timing-test`。

### 变更

- **账本初始化与机器级 Epiq 设置共存。** 机器上已有 Epiq 设置（`~/.epiq-global/config.json` 里的 userName、preferredEditor、autoSync）时，
  原来 `initialize` 要求三项都传，传了与机器不同的值必然失败，且只报 `MCP tool response is unsuccessful`。现在：
  - `--user-name`、`--preferred-editor`、`--auto-sync` 都可省略，只传用户给出的值；机器已有的由 Epiq 沿用，传了不同的值由 Epiq 拒绝。
    去掉了 `user-setup-required` 这一拒绝。
  - Epiq 拒绝时诊断为 `Epiq refused: <Epiq 的 message>`：控制字符换成空格，远端地址里的凭据遮掉，最长 300 字。
  - `status` 新增 `machineSetup`：只读地报告机器已设置了哪几项与取值（`absent`／`read`／读不了为 `unknown`）；项目未初始化时文本输出列出已设置与缺的项。
  - 初始化结果在 `warnings` 布尔值之外新增 `warningCount` 与 `warningCodes`（如 `init:15`），警告原文仍不回显；文本输出有警告时多一行条数与编号。
  - 命令、技能与参考文档改为初始化前先看 `machineSetup`，只向用户索取机器缺的项。

### 维护者工具（插件包里只有测试脚本变化）

- **「标准输入不关闭」那条计时用例不再受机器快慢影响。** `hooks/test-phase-guard.sh` 第 9 段原来断言 hook 从启动到结束不超过 3 秒；
  CI 机器慢，关闭标准输入时就要约 2 秒，再加上设计上的 1 秒等待，0.70.1 与 0.70.2 前后在 CI 上 5 次以 3.05–3.12 秒失败。现在同一次运行里
  先关闭标准输入跑一次得到基础耗时，再不关闭跑一次，断言多出的等待小于 2 秒；不关闭的那次加 15 秒计时器，hook 挂住时杀掉进程、以「挂住」
  失败，不会让测试卡死。hook 代码不变。

## [0.70.2] - 2026-10-18

本版 1 个模块：`review-one-module`。只改规则文字与约定块，不改钩子与命令。

### 变更

- **交审一次只放一个模块。** 一个模块的 Spec、Plan 审完、构建、验收后，才开始下一个模块的 Spec；几个模块要合发一个版本也一样，「一起发版」
  不等于「一起审」。几个模块一起审只有两种情形：用户明确要求的「按需求批量前置审」，以及开关 `moduleConcurrency` 为 `on` 时协调会话汇总交审。
  这两种情形都按模块分组：每个模块一节，依次是 Spec、Plan、任务，模块之间按 Build order 排，不再按产物类型横排成「Spec 一、Spec 二……Plan 一、
  Plan 二……」。agent 不主动提议合并交审。
- **「按需求批量前置审」只在用户明确要求时使用**；「返工与小模块」里小模块确需各自成模块时，也要用户要求一次审完才用它。
- 两份约定块模板各新增一行，现有行不变；`setup-convention --replace` 不需要 `--accept-removals`。

## [0.70.1] - 2026-10-18

本版 2 个模块：`record-on-receipt`、`review-marker-blank-line`。都是修复，没有新功能。

### 修复

- **Claude 收到别的会话的需求时不记账。** 0.69.0 发版后实测，走真实会话消息时 Claude 没有记账：它把「记下有人在等」当成了「受理需求」，
  而约定块里「确认要实现的需求先用 `spec-guard:ticket` 查重」那条要求用户确认。两份约定块模板各新增一行，写明收到时当场记账、不用先问用户，
  记账不是受理、不受那条约束，要不要做仍由用户定；共享检查点规则「未了的承诺」补上同样的意思。现有行不变。
- **读回提醒带上 `repoRoot`。** 项目启用了本地事项账本时，会话开始、清空与压缩后的读回提醒末尾写明调用账本工具要传 `repoRoot`，并给出
  项目根路径（跟随指向时为目标项目根；路径含引号、反斜杠或控制字符时改说项目根目录）。没有账本时钩子输出不变。

- **review-mark 写的标记紧贴标题或正文。** 文件里已有标记时（例如起草时手写在第 1 行），review-mark 只换掉那一行、不动位置，前后紧贴的行
  原样留下，`oxfmt --check` 这类 Markdown 格式检查会判它不合格，提交前钩子因此拒绝提交。现在 review-mark 每次写 pending 或 approved，都保证
  标记前后各有一个空行（文件开头与末尾除外），已有空行不重复加；空行在算指纹之前补好，写进去的指纹与文件一致。已批准、之后不再写标记的
  文件不动。`\r\n` 文件照旧写回成 `\n`。

### 更正

- `docs/releases/v0.69.0-claude.json` 里有一句说「不带 `repoRoot` 时查到别的项目」已在维护者会话里观察到，这不属实：实测中这类调用都落在了
  正确的项目上。那一句已改为如实表述。

## [0.70.0] - 2026-10-18

本版 1 个模块：`hub-relayed-approval`。接了收件枢纽的项目里，用户在收件枢纽的批准可以记成评审标记；门槛不降低。

### 变更

- **「已批准」接受两种来源。** 评审标记 `approved` 原来只认用户在当前对话里的明确批准，开关 `moduleConcurrency` 为 `on` 时协调会话一节
  又写「用户在协调会话里明确批准」。现在共享检查点规则新增「经收件枢纽转来的批准」一节：已登记的收件枢纽、或登记的在用总协调按
  session-protocol 契约转来的【用户答复】，带收件枢纽的事项号、括号里是本会话的交审消息、用户原话明确批准这一份文件，先回显核对、核对文件
  就是交审那一版，再写标记并在提交说明或 todo 记下事项号。【答复告知】【协调通知】、会话自称、没有事项号的转述照旧不算；开关为 `on` 时模块
  会话仍不自己写。`review-mark` 命令、Codex 技能与 `review_mark.py` 的预览提示同步改为两种来源。spec-guard 不解析这些消息，也不依赖
  decision-inbox；约定块模板不变，升级不需要重跑 `setup-convention`。

## [0.69.0] - 2026-10-18

本版 1 个模块：`open-commitments`。有人在等的事不再只放在会话上下文里：记进本地事项账本，会话清空或压缩后读得回来。
没有启用本地事项账本的项目，钩子输出与 0.68.0 逐字节相同。

### 新增

- **未了的承诺。** 共享检查点规则新增「未了的承诺」一节：别人发来期待回音的需求、发出后在等对方、在等用户拍板，在球换手的那一刻
  记进本地事项账本，挂 `waiting-on-me`／`waiting-on-them`／`waiting-on-user` 之一，正文写对方的稳定身份（会话 ID 只作线索）、来路与回路、
  内容、关闭条件与关联。默认告知后关闭，有决定依赖对方采用时才等回报；等回报只追问一次，再不回记 `未确认`，不设固定天数、不挡工作。
- **两道闸门。** 回复会替用户做出承诺的先问用户；邮件、GitHub／GitLab 评论等对外通道一律先在正文给草稿，用户答应才发；内部会话间的
  告知直接发。
- **读回提醒。** `hooks.json` 新增一项 `SessionStart`（matcher `startup|clear`），调用 `phase-guard.sh SessionStart fresh`：项目根有
  `.epiq/project.json` 时，会话开始与清空后只输出一句「先列出这三类标签的未关闭事项」，否则静默；压缩后的核对提醒在有账本时也补上
  账本一句。钩子只判断这个文件在不在，不读账本内容、不调 Epiq。
- 两份约定块模板各新增两行，现有行不变；`setup-convention --replace` 不需要 `--accept-removals`。

### 升级注意

- Codex 按项记录 hook 信任：升级后在 `/hooks` 里信任新增的那项 `SessionStart` 一次，否则会话开始与清空后没有读回提醒。
- Claude Code 升级插件后要新开会话才会用新版本。

## [0.68.0] - 2026-10-18

本版 7 个模块，组成多模块并行的规划层：`module-concurrency-switch`、`concurrency-assessment`、`module-scope-boundary`、`concurrency-rule-wording`、
`map-startable`、`checkout-role`、`crew-interface`。全部只在 `.agent/config.json` 的 `moduleConcurrency` 为 `on` 时生效；不打开时 spec-guard 的
输出与 0.67.1 逐字节相同。运行层（开会话、建 worktree、合并）由配套插件 module-crew 负责。

### 新增

- **多模块并行开关 `moduleConcurrency`。** `.agent/config.json` 新增这一项，取值 `off`／`on`，默认 `off`；用 `/spec-guard:config`
  预览确认后设置，汇总里显示当前值与来源。开关本身不改任何行为，也不注入阶段提示；后续模块的并行规则只在 `on` 时生效。
  0.67.1 及更早的 spec-guard 会把含这个键的配置整份判为无效，团队都升级后再设置。
- **能力图评审给出并行评估。** 开关为 `on` 时，共享检查点规则要求在能力图评审的交审正文里写一段并行评估：两条硬门槛（至少一波能同时
  开工 2 个及以上模块、有干净的集成基线，没跑过就写「未核实」）、三项参考（文件分区、共享接口、热点文件），结论写成 Build order
  加哪些逗号组、哪些模块往前挪；关键路径只在这里算。只是建议，改 Build order 仍按变更记录交用户复审。开关不是 `on` 时这一节不适用，
  约定块不变。
- **模块 Spec 的并行边界与只读越界检查。** 开关为 `on` 时，未完成模块的 Spec 写一节「并行边界」（独占路径与预计要改的公共文件类别），
  verify-artifacts 校验它的格式（缺失只警告，格式错误判失败）；新增 `hooks/module_scope.py check --module <id> --base <集成基线>`，
  把本模块相对基线的改动文件分成独占内、本模块流程文件、超出边界三类，有文本与 JSON 两种输出，只报告不拦截；最终验收的改动清单里
  标出「超出并行边界」的文件。开关不是 `on` 时这些都不出现，越界检查以退出码 3 拒绝运行。
- **`/map` 给协调会话的可开工信息。** 开关为 `on` 时，`/map --json` 只增字段（`schemaVersion` 仍为 1）：`moduleConcurrency`、按 Build order
  保留逗号组的 `buildOrderGroups`、每个模块的 `scope`（并行边界）、`startable`（全部就绪模块与并行边界重叠的模块对）；表格里就绪模块标「可同时开工」，
  有重叠时上方多一行「并行边界重叠」。能力图解析器多记一份原样逗号分组，`order_groups` 与 `capability-map.py` 的输出不变。开关不是 `on` 时
  `/map` 的表格与 JSON 与以前逐字节相同。
- **checkout 角色。** 开关为 `on` 时，新命令 `/spec-guard:checkout-role` 给每个 checkout 标角色（`module <id>` 或 `coordinator`），标记存在本 checkout
  的 git 目录、不进版本库，先预览后确认。模块 checkout 的阶段提示另报告自己的模块、「下一步」只指向它，做完只提示交回协调会话；协调 checkout 保留评审约束、
  不建议 `/build`；全项目的当前模块与阶段不受影响。`/map --json` 的模块多一个 `worktree` 字段（本机其他 worktree 里的进度、未提交改动、提交是否已合入），
  表格加对应后缀。开关不是 `on` 时不读标记、不扫描 worktree，输出与以前逐字节相同。
- **`interface.json` 1.1。** 只加不改：新增 `moduleConcurrency`、`scopeCheck`、`checkoutRole`、`reviewMark` 四个入口和 `mapView.concurrency`，
  供 module-crew 等运行时读取；1.0 的内容不变。`check-interface.py` 同时核对新入口引用的脚本存在、取值与代码一致。

### 变更

- **开关为 `on` 时，协调会话的批准与本地合并有了明确规则。** 共享检查点规则新增一节，原句一字不改：评审标记由当前协调会话在集成基线上、
  核对内容与交审版本一致后写入，模块会话不能凭转达自写；用户批准某模块的最终验收（绑定模块分支与集成分支的提交）即授权协调会话把它合入本地
  集成分支，这是「合并永远由用户进行」的唯一例外，一次一个、不改写历史，检查失败用新提交撤回、撤回失败停下不重试；协调会话替换后未记录的批准
  要重新取得；推送和远端合并仍只由用户做。开关不是 `on` 时规则与以前相同，约定块模板不变。

## [0.67.1] - 2026-10-18

本版一个模块：`hint-language-follow`，阶段提示的说明文字跟随项目的产物语言。

### 修复

- **设了中文的项目，阶段提示不再整段英文。** `.agent/config.json` 的 `artifactLanguage` 恰好是 `zh-CN` 时，UserPromptSubmit 与
  压缩后注入的说明文字（位置行、字段、评审、外部审查、下一个 gate、模块边界、会话上下文、建议下一步等）改用中文；标题行、
  `当前阶段: **<阶段>**`、阶段代码、命令、技能名、路径、模块 id 和标记行不变。未设、其他语言（包括 `zh-TW`、`zh-Hans`）或配置无效时
  仍是英文，与 0.67.0 逐字节相同（`evals/hint-english-diff.sh` 对 v0.67.0 逐一比较）。用户反馈设了中文的项目里会话多次用英文回复，
  怀疑与每轮注入的英文提示有关；这一点是推测，验收记录里写明了实测情况。

### 维护者工具

- `evals/hint-english-diff.sh <基线 ref>`：在一组夹具上逐字节比较基线与工作区的英文阶段提示，并检查中文提示里有没有残留英文标签；
  需要本地有基线的 git 历史，验收时手动跑，不进 `validate.sh`。

## [0.67.0] - 2026-10-17

本版一个模块：`delegate-interface-check`，外部审查提示按 delegate 发布的接口说明校验版本。

### 变更

- **外部审查提示读 delegate 的 `interface.json`。** 检查点上要出提示时，先读 delegate 安装目录里的接口说明（delegate 0.5.3 起提供）：
  接口版本在 `>=1.0,<2.0` 内时，Claude 侧的 review 与 doctor 命令名取自文件（只接受 `/delegate:` 加小写字母和连字符，否则用默认值）；
  主版本不在范围内时，不再出提示；文件不存在（delegate 0.5.2 及更早）或读不懂时，提示与以前相同，不当成没装。Codex 侧只做版本门槛，
  且只在插件缓存里恰好一个版本目录时才读。仍然不调子进程，文件里其他文字不进注入。

## [0.66.0] - 2026-10-17

本版一个模块：`plugin-interface`，让其他插件按版本读 spec-guard 的进度与审查数据。

### 新增

- **随插件发布 `interface.json`。** 插件根目录新增只读接口说明：接口版本（1.0，与插件版本无关）、map-view 的只读命令、JSON
  `schemaVersion` 1、各退出码的含义，以及 `review`、`externalReview` 每个取值的含义。其他插件按版本检查后读取，不必再读 spec-guard
  的内部文件。现有字段名和取值都没有改动；和其他插件说法之间的对照由使用方维护。
- **map-view JSON 每个模块加 `externalReview`**（none／recorded／declined），取自 Spec 与 todo 的「外部审查意见」小节和拒绝标记，
  与阶段提示同一判定。只增字段，`schemaVersion` 仍为 1，表格输出不变。

### 维护者工具

- `scripts/check-interface.py` 在 `validate.sh` 里核对 `interface.json` 与代码常量一致（版本、取值集合、脚本路径）。

### 文档

- README「数据与隐私」补上 0.65.0 漏写的一点：钩子在评审检查点会读本机的插件记录，看 delegate 是否安装。

## [0.65.0] - 2026-10-17

本版一个模块：`delegate-review-hint`，在评审检查点用阶段提示提醒可以请 delegate 做只读复核，并约定结论写在哪里。

### 新增

- **检查点的外部审查提示。** 装了并启用 delegate 时，Spec 待审、Plan 待审、最终验收这三处的阶段提示多一行：这一项值得另一个 agent
  只读复核时（跨模块、有取舍、不可逆、信息不足、有接口提案、Task 多），可提议 `/delegate:review`（Codex：`delegate:delegate-routing`），
  能否运行以 delegate 的体检为准，用户同意后才发起，结论只作参考、不算批准。是否安装只读本机插件记录，不调子进程，读不到按没装处理；
  没装 delegate 的项目，阶段提示逐字不变。
- **「外部审查意见」小节与拒绝标记。** 结论按 delegate 审查报告的字段引用（来源、后端、`execution_status`、`review_outcome`、条数、
  范围指纹，不写严重程度），Spec 交审时写在 Spec 里，之后写在 todo；用户不需要时写一行 `<!-- spec-guard: external-review declined -->`。
  二者有其一，这个模块就不再提示。细则见共享检查点规则「外部审查意见」。

## [0.64.2] - 2026-10-17

本版一个模块：`compact-next-step`，让压缩后的 agent 核对完旧请求后接着往下做（来自一份真实使用报告）。

### 修复

- **压缩后的核对提醒补上半句。** 上下文压缩后那次注入末尾的提醒原来只说“重做前先核对 todo 与状态记录”；实地出现过模型核对完一条
  早已做完的旧请求就结束这一轮、没去做注入里建议的下一步，等它交付的会话一起停住。现在改为核对后接着做上面的建议下一步（有的话），
  不就此结束这一轮。只改这一句，每轮注入不变；Claude Code 与 Codex 共用同一钩子，升级插件即生效，不需要 `--replace`。

## [0.64.1] - 2026-10-17

本版一个模块：`sibling-plugin-hints`，让约定块在合适的时刻想起同一生态的两个插件。

### 新增

- **约定块新增两行带条件的提示。** Spec、Plan 交审或最终验收值得另一个 agent 复核时，若装了 delegate 插件，可提议用它做只读审查
  （Claude `/delegate:review`，Codex `delegate:delegate-routing`），用户同意后再发起，审查结论不算用户批准，同一模块里拒绝过就不再提；
  回告来源或通知其他会话时，若装了 agent-relay 插件，用它给对方会话发消息。没装的项目行为不变；不改钩子、不探测插件。
  已装项目运行一次 `setup-convention --replace`（先 `--dry-run`）拿到新行。

## [0.64.0] - 2026-10-16

本版一个模块：`ledger-local-only`，让本地事项账本可以纯本地启用，并把数据风险说清楚（来自一份真实使用报告）。

### 新增

- **`--local-only` 初始化。** 仓库有 `origin` 时，`preflight` / `initialize` 加 `--local-only` 即可初始化而不推送：只对这一次 Epiq
  子进程把 `remote.origin.pushurl` 指向不存在的本地路径，Epiq 的推送在本机失败、按上游设计记为警告；不改任何 git 配置。与
  `--allow-epiq-push` 互斥。不带时预检多给 `localOnly: available` 并在文本里列出两种选择。
- **status 报告未提交事件数。** Epiq 只在同步时提交事件（同步会推送），`auto-sync` 关闭时事件一直是状态 worktree 里未跟踪的
  `~pending` 文件。status 现在报告这类事件的条数（`project.pendingEvents`），大于 0 时提醒用离线归档备份。
- **标识在别的分支上时给出诊断。** 当前检出没有 `.epiq/project.json`、别的本地或远端跟踪分支有时，status 报告分支名
  （`project.identityElsewhere`）；初始化成功后提示把这次提交合进默认分支。

### 文档

- 账本入口开头写明本地使用不需要任何推送；ticket 入口写明 Claude 调用 Epiq 工具要传 `repoRoot`，建事项要选非只读泳道。

## [0.63.5] - 2026-10-16

本版一个模块：`boundary-hint-70`，放宽模块边界的释放上下文提示。

### 变更

- **模块边界的提示从窗口 50% 提高到 70%。** 模块完成（`MODULE_DONE`、`DONE`）或下一个模块还没有 Spec（`NEEDS_SPEC`）时，上下文
  达到窗口 70% 才建议 `/compact` 或 `/clear`（Claude 拿不到窗口，按 700k 判断；Codex 按会话记录里的窗口比例）。模块进行中仍是 80%。
  50% 很快就到、压缩后又从约 10% 起步，一过阈值每轮都提示，太频繁；按官方价格与一个长会话的实测估算，70% 比 50% 每次请求约多
  21% 的花费，提醒间隔约拉长一半。
- `commands/phase.md` 同时更正：`NEEDS_SPEC` 走模块边界那一档（0.63.2 起如此），不是 80% 一档。

## [0.63.4] - 2026-10-16

本版一个模块：`rules-in-context`，让 0.63.3 的三条交审规则在 agent 不重读规则文件时也生效。

### 变更

- **约定块写入规则原文。** 两份约定块模板各新增三行：交审要点写在正文、在会结束本轮的确认框之前；最终验收附上 Spec 的改动差异即可
  一并复审；验收获批后接着写已在能力图里的下一份 Spec。真实会话显示 agent 很少重读规则文件（压缩后也不重读），“细则见……”的指向
  不会触发重读，所以写原文而不是指向。只新增行，已装项目运行一次 `setup-convention --replace` 即可拿到，不需要 `--accept-removals`。

### 修复

- **阶段提示不再与最终验收的复审规则矛盾。** Spec 批准后被修订、且当前模块已到最终验收（第一个未勾的 `gate` 之前没有未勾项、之后
  没有别的 `gate`）时，建议改为在验收消息里原样附上差异、一次批准同时批准修订后的 Spec、批准后先记 `review-mark`；其他情况照旧
  要求先单独复审。

## [0.63.3] - 2026-10-16

本版一个模块：`acceptance-review-streamline`，减少交审往返，并防止交审内容看不见（来自一份真实使用报告）。

### 变更

- **最终验收可以一并复审修订过的 Spec。** 构建中补改了已批准的 Spec 时，最终 gate 的验收消息原样附上 Spec 的改动差异并写明
  “批准本次验收即同时批准修订后的 Spec”；用户批准后先用 `review-mark` 记下 Spec 的批准。没附差异的验收不算 Spec 复审；构建途中
  会改变后续任务做法的修改，照旧当场停下复审。
- **验收后接着写下一份 Spec。** 最终 gate 获批、下一个模块已在能力图里、用户没说要停时，直接开始写它的 Spec，不再为“是否开始”
  另停一次；验收消息预告这一步并提示可先 `/compact`。下一个模块还要新插入能力图时不适用。
- **交审内容必须在确认框之前。** 要点写在本轮对话正文里，放在任何会结束本轮的确认框之前；只出现在确认框摘要里的不算交审。

### 文档

- `docs/workflow.md` 同步上述三点；`docs/design.md` 更正挂起的说法：可用 `--reason` 记原因，挂起时长由进度表从 git 历史读出。

## [0.63.2] - 2026-10-16

本版一个模块：`phase-hint-gaps`，修阶段提示的四处缺口（来自一份真实使用报告）。

### 修复

- **压缩后那一次注入不再报压缩前的上下文大小。** 压缩后触发的 `SessionStart` 运行时，宿主还没把压缩记录写进会话记录，
  钩子读到的是压缩前最后一轮的用量，于是刚压缩完又建议压缩。现在这一次按刚压缩处理，不出上下文行与边界行；之后的轮次照常读取。
- **没开工的当前模块也给模块边界提示。** 最终验收的提交同时切换 `activeModule` 时，下一轮已是 `NEEDS_SPEC`，`MODULE_DONE` 的边界
  提示从不出现。现在当前模块还没有 Spec 时，上下文达到边界档（Claude 500k，Codex 窗口 50%）也出同样的边界行；读不到大小时不出。
  `NEEDS_PLAN`、`BUILDING` 不变。
- **IDLE 与 MAP_ONLY 也注入项目配置。** 产物语言、`combined` 评审节奏与配置无效这几行，现在在还没有能力图、或还没有模块 Spec
  时也会出现，取自与其他阶段同一份实现；未设置时输出不变。

### 文档

- README 中英与故障排查写明：Claude Code 升级插件后不重开会话，已开着的会话里命令仍调用旧版本的脚本。

## [0.63.1] - 2026-10-16

本版一个模块：`change-source-record`。

### 新增

- **检查点规则新增「需求来源与回告」。** 已批准的 Spec、Plan 或能力图被修改时，在被改文件末尾的「变更记录」一节追加一行：
  日期、改了什么、原因、来源（用户本人、会话名加会话 ID、事项号或版本发布，只记事实，不贴原文）；先记录再复审，记录行不写
  批准状态；其他会话、粘贴的提示词、依赖方通知提出的修改不算用户批准。起草期的修改、用 `add-module` 插入新模块、已完成
  模块的返工不记。
- **做完后回告提出者。** 别人提出的改动或模块，最终 gate 交审时列出“拟回告”（对象、渠道、内容），批准后在对方用得上时
  （发版之后、合入主线之后）回告：有会话间通信手段就发，没有就提醒用户转告；结果记在 todo 最后一项，失败不阻塞模块完成。
  收到依赖方的回告时先对照约定核对，不一致再按变更记录修改并交复审。
- 约定块模板各加两行指向它，已有的行不变；已接入的项目可以用 `setup-convention --replace` 更新约定块。

### 不变

- 不加命令、钩子或检查；阶段判定、阶段提示、`verify-artifacts` 与能力图解析不变。能力图末尾带「变更记录」一节照常通过校验。

## [0.63.0] - 2026-10-16

本版一个模块：`stall-signals`。

### 新增

- **进度表显示"卡了多久"。** `/spec-guard:map` 的进行中一格加"上次勾选 N 天前"，挂起一格与关键卡点加"已挂 N 天"。时间
  取自已提交的 git 历史：最近一次让 todo 已勾项变多的提交、最近一次写入挂起标记的提交；工作区里没提交的改动看不到。
  只给时间，不设阈值、不下"停滞"结论。
- **JSON 只增字段**（`schemaVersion` 仍为 1）：每个模块加 `lastTickAt`、`suspendedAt`（提交时间原样，带时区），以及
  `firstTickAt`（第一次勾选的提交时间）与 `tickCommits`（勾选过的提交次数），供读取方自己算模块平时的节奏；todo 第一次
  提交时已有勾选项也算一次勾选，压缩合并会让次数偏少。顶层加
  `history`（`complete`／`shallow`／`unavailable`），让读取方分清"没有数据"和"从没勾过"。git 历史读不出时其余输出照常，
  退出码不变。
- **检查点规则补一条停点：同一个 gate 因外部原因再次挡住时交用户决定。** 外部原因指 agent 自己改不了的（上游未修复、
  缺权限、需要在质量与进度之间取舍）；第二次过不去就停，把挂起、接受风险、换方案等做法与代价交用户决定，不按默认推荐
  继续重试。约定块模板各加一行指向它，已有的行不变；已接入的项目可以用 `setup-convention --replace` 更新约定块。

### 不变

- 每轮注入与压缩后注入的阶段提示逐字不变；`map-view` 已有字段与退出码不变。

## [0.62.0] - 2026-10-16

本版一个模块：`map-view`。

### 新增

- **模块进度表 `/spec-guard:map`（Codex：`spec-guard-ops` 的 map 一节）。** 只读，按开发顺序列出每个模块的作用、状态与
  Spec、Plan 的审查状态。状态六种：✅ 已完成、🔨 进行中（写 Spec／写 Plan／已勾数/总数）、⏸ 挂起（原因）、⛔ 阻塞：等被挂起
  的模块、🟢 可以开始、○ 未就绪：缺哪个依赖。表头给合计、关键卡点（挂起的模块按依赖链挡住了谁）、待审核、当前模块的
  下一个 gate、未合入主线与未推送的提交数。已完成与未就绪默认折叠，`--all` 全部展开。此前只能从每轮的阶段提示看到当前
  模块，一个挂起的模块挡住了几个下游、哪些能开始、哪些在等审核都看不出来。
- **JSON 接口。** `--json` 给全量、不折叠的结果（`schemaVersion` 1），可用 `--project <路径>` 从项目外无人值守调用；退出码
  3 表示没有能力图，4 表示能力图或模块文件读不出。字段与稳定性承诺见 `spec/map-view.md`：同一版本号内只加字段，不删、
  不改名、不改取值集合。其他插件（例如跨项目汇总）应读这份 JSON，不要自己解析能力图。
- **挂起可记原因：`module-suspend --reason "<一行>"`。** 原因写在挂起标记的下一行，进度表显示它；只按用户说的写。原挂起
  标记一个字不变，旧版本照常识别挂起、忽略原因行；恢复时两行一起去掉。

### 不变

- 每轮注入与压缩后注入的阶段提示逐字不变；能力图格式、`verify-artifacts` 判据不变。

## [0.61.0] - 2026-10-15

本版一个模块：`compact-phase-injection`。

### 新增

- **上下文压缩后注入阶段提示。** 此前阶段注入只挂在 `UserPromptSubmit` 上：由其他会话的消息或唤醒触发的轮次没有注入，
  一轮中途的自动压缩之后，agent 只剩压缩摘要，实地出现过把很早以前的请求当成当前任务重做、做到一半就停的情况。现在
  `hooks.json` 新增 `SessionStart` 一项（matcher `compact`，只在压缩后触发），注入与平时相同的阶段提示，末尾多一句：压缩摘要里
  较早的请求可能已做完，重做前先核对 todo 与状态记录。只读只报告，不写文件；无关项目照旧静默。
- `phase-guard.sh` 接受一个可选参数指明事件；不带参数时输出与此前逐字相同。

### 升级须知

- **Codex：升级后要对新增的 `SessionStart` 一项信任一次**，未信任时它会被跳过、不报错，压缩后没有注入，其余照旧；原有的
  `UserPromptSubmit` 一项逐字未改，信任不受影响。Codex 上压缩后注入的实际效果在发版后实测，见 `docs/releases/v0.61.0-codex.json`。
- Claude Code：手动 `/compact` 与一轮中途的自动压缩后都已实测触发。
- 前提：共用会话目录、各做不同项目时，会话要按会话登记自己的项目（`link-project set --session`），否则注入的是别的项目；
  任务做完就勾，否则提示里的“下一项”是旧的。
- 手动 `/compact` 后，下一条用户消息还会再注入一次，内容相同；宿主的钩子输入不区分手动与自动压缩，所以不去重。

## [0.60.4] - 2026-10-15

本版一个模块：`gate-tick-before-commit`。只改规则文字。

### 变化

- **最终验收的提交包含勾选与状态记录。** 用户在最终 gate 批准一份精确文件清单的提交时，勾选 gate 与更新 `.agent/state.json`
  发生在提交之后、不在清单里，已提交的版本因此把已验收的模块显示成没做完。共享检查点规则「Plan 检查点分级」补一条：批准包含
  提交时先勾上这个 gate、更新状态记录，把它们列进待批准的提交清单一并提交；批准不含提交时照实说明它们留在工作区。

### 不变

- 阶段判定、阶段提示、`verify-artifacts`、约定块模板与所有命令的行为都不变。

## [0.60.3] - 2026-10-15

本版两个模块：`doc-suggestion-template-line`、`ui-verify-by-change`。只改规则与模板文字。

### 变化

- **UI 自验按实际改动触发。** 此前只在写 Plan 时判断一次“涉不涉及 UI”，做任务时才改到界面的没有规则要求验证；验证挂在
  检查点上，也没说验什么、怎么打开页面、做不了怎么办。共享检查点规则「UI 自验」一节改写：任务改到用户看得到的界面时，
  不论 Plan 是否预计到，都在这个任务里验证——启动开发服务或打开构建产物找到改动所在页面，对照 Spec 或任务写的预期逐项看，
  看控制台报错；报告写清打开了哪个页面、对照了哪条预期、看到了什么，只写“已验证”不算；做不了时写“UI 未验证”并说明原因。
  形式由 agent 按改动判断，不卡住流程；人做最后兜底不变。两份约定块模板各新增一行指向它。
- **约定块指向文档建议。** 0.60.2 的文档建议在真实会话里，Spec 交审时两边都照做了，能力图全部完成时两边都没做全：
  那一刻 agent 只读得到约定块，而约定块里没有一行提到它。两份约定块模板各新增一行，点出三个位置与“没有就写无”，
  细则仍在共享检查点规则；已有的行不变，已接入的项目可以用 `setup-convention --replace` 更新。

## [0.60.2] - 2026-10-14

本版一个模块：`doc-suggestion-at-handoff`。只改规则与说明文字。

### 变化

- **agent 主动提文档建议。** 此前没人问就没人提文档，跨模块的文档单看一个模块也想不到。共享检查点规则新增「文档建议」
  一节，在三个位置各问一次：能力图评审时问跨模块、开工前就该有的文档；每个模块的 Spec 交审时问本模块的文档；能力图全部
  完成时问收尾文档。建议前先想项目是什么、给谁用、这类项目的使用者和维护者要看什么、哪些已有文档会过时；README 默认在
  候选里。每条说清写什么、为什么现在写，没有就写“无”；采纳的成为任务（全部完成时采纳的另开收尾模块），拒绝的不再重复提。
  不卡验收，不自动生成文档。
- “Spec 没覆盖的决策”停下时，这个决策会影响以后的设计的，顺带问是否记一份 ADR。
- 文档影响检查的命令说明与协议说明写清：Spec 阶段 Plan 还没写时，影响表里有 `update` 或 `create` 就会报
  `module plan must be a regular file`，这是预期结果；Plan 获批后要再跑一次得到完整的 `valid`。

### 不变

- 文档基线、影响、核验三个工具的代码与行为，阶段判定与提示，约定块模板，都不变。

## [0.60.1] - 2026-10-13

本版一个模块：`changed-files-at-acceptance`。只改规则文字。

### 变化

- **最终验收列出实际改动的文件。** 此前整个流程没有一处在对话里告诉用户实际改了哪些文件，用户在最终验收时批准的是一批
  自己看不到的改动。共享检查点规则「Plan 检查点分级」补两条：模块 Plan 的最后一个 `gate` 检查点要在对话里列出实际改动的
  文件（新增、修改、删除与行数，取自版本库的差异统计，超出 Plan 预计影响面的单独标出）；报告一个任务做完时带上改动的
  文件数与提交号。途中的其他检查点、Spec 交审与 `report` 检查点不要求。
- 两份约定块模板各新增一行指向这条规则，已有的行不变；已接入的项目可以用 `setup-convention --replace` 更新约定块。

### 不变

- 阶段判定、阶段提示、`verify-artifacts` 与所有命令的行为都不变。

## [0.60.0] - 2026-10-13

本版一个模块：`link-per-session`。多个会话共用一个会话目录、各做不同项目时，可以各自登记自己的项目。

### 新增

- **会话目录指向按会话登记。** 0.58.0 的指向以目录为键，共用同一个会话目录的多个会话最多只有一个能被正确服务，其余的会收到
  被指向项目的阶段提示。现在 `link-project` 的 `set`、`unset`、`show` 接受 `--session <会话标识>`：登记只对那一个会话生效，
  同目录的其他会话不受影响。钩子的查找顺序是本会话的登记 → 目录级指向 → 都没有则静默；`Linked project` 行说明命中的是
  哪一种。会话标识由调用方显式传入（Claude Code 的 `CLAUDE_CODE_SESSION_ID`，Codex 的 `CODEX_THREAD_ID`），命令不猜；钩子
  从输入里的 `session_id` 与会话记录文件名取。实测两边宿主的标识在恢复与压缩会话后都不变。
- 指向文件新增版本 2：`{"version": 2, "project": "<可选>", "sessions": {"<会话标识>": "<路径>"}}`。没有会话登记时仍写成
  版本 1，所以只用目录级指向的文件与此前完全相同。

### 变化

- 没登记的会话，在没有目录级指向的目录里保持静默，不会收到“尚未登记”的提示。登记不会自动清理，`show` 列出每一条，
  `unset --session` 删除。
- 0.59.0 及更早的插件读到版本 2 的文件会报“格式无效”的诊断，不会误用别的会话的登记；两边宿主都升级后再用按会话登记。
- 指向文件格式无效时的诊断文字改为同时说明版本 1 与版本 2 两种格式。
- 共享检查点规则「评审状态标记」补一条：评审状态只看标记，Spec 与 Plan 的正文不写“待审核／已批准”这类状态。

### 不变

- 只用目录级指向的项目，指向有效时钩子与命令的输出逐字不变；没有指向文件的目录照旧静默。

## [0.59.0] - 2026-10-13

本版一个模块：`rework-in-place`。给已完成模块的返工一个明确的去处，并给过小的模块一条收敛指引。没有新增机制。

### 新增

- **`verify-artifacts` 警告旁路清单。** `tasks/<id>/` 下除 `plan.md`、`todo.md` 外的 `.md` 文件里有未勾选的清单项时给出警告，
  列出文件与项数。阶段判定只数 `todo.md`，这些项没做完模块也会显示已完成。只看直接子文件；全部勾选或没有清单项的文件
  不输出；只是警告，不影响校验结果。
- **规则新增「返工与小模块」一节**：
  - 返工或修订已完成的模块，在它的 `todo.md` 追加任务、在 `plan.md` 补一节，不另建带清单的文件；补节后把 Plan 的评审标记改回
    待审核并交用户看。模块因此回到进行中，阶段提示如实显示。给模块加新能力另开模块。
  - 两个模块之间必须做的事，写成上一个模块追加的任务或下一个模块的第一个任务。
  - 模块只盘点或接收既有实现、不新增行为时，并成相邻模块的一个任务，或一次批量交审，Plan 里只留最后一个 `gate`。

### 不变

- 阶段判定、完成判据与约定块模板不变；钩子不统计旁路文件里的清单项。既有项目无须操作，除非任务目录里本来就有带未勾选项的
  旁路文件——那时会看到上面的警告。

## [0.58.2] - 2026-10-13

本版一个模块：`link-shared-directory-note`。只改文字。

### 修复

- **写明会话目录的指向对同目录的所有会话生效。** 0.58.0 的指向文件写在会话目录里，在这个目录运行的每个会话都会跟随它。
  多个会话共用一个目录、各做不同项目时，其余会话会收到被指向项目的阶段提示，而建立指向的预览与注入里都没有说明这一点。
  现在 `link-project` 的 `set` 预览、有效时的 `show`、以及阶段提示的 `Linked project` 行都写明：指向对在该目录运行的每个
  会话生效；做别的项目的会话应忽略这段阶段提示。命令说明与排障文档写清这种工作方式不要建立指向——把会话开在各自的
  项目目录里，或显式带项目路径。指向的判定、拒绝条件与其余输出不变；没有按会话区分目标。

## [未发布]

### 维护者工具（不进插件包）

- **补登记三个从未运行过的单测。** `test_module_suspend.py`、`test_project_config.py`、`test_state_paths.py` 自
  2026-10-08 加入起就不在 `scripts/validate.sh` 的列表里，CI、pre-push 与 verify-and-commit 都没跑过它们；现已加进
  回归段的并行组。（#295）
- **测试文件漏登记会让校验失败。** 新检查器 `scripts/check-tests-registered.py`：`plugins/`、`scripts/`、`evals/` 下每个
  `test_*`／`test-*` 的 `.py` 与 `.sh` 都必须按完整路径出现在 `scripts/validate.sh` 或 CI 工作流的非注释行里。文件名含
  `acceptance` 的验收测试仍由 `check-acceptance-wired.py` 看守，`evals/dispatch-cost/` 的评测素材不查。它在
  `validate.sh` 的快档里运行，只改文档的提交也会查。

## [0.58.1] - 2026-10-13

本版一个模块：`review-handoff-content`。评审规则此前只管“什么回复算批准”，没有管“批准时看到了什么”。

### 变化

- **交审必须让用户看到内容。** 实地使用里，agent 交审时只写一句概述加文件链接，用户在没看到 Spec、Plan 内容的情况下给出了
  批准，标记与校验全部通过。共享检查点规则现在规定：交审要在对话正文给出要点——Spec 的目标、范围内与范围外、关键决策与
  取舍、假设、验收标准、未决问题；Plan 的每个任务与验证方式、检查点及其类型、影响面、风险——短文件可贴全文；只给链接、
  一句概述或任务标题不算交审；要写明这次批准授权什么；用户没看到内容时给出的批准不记为已批准。0.57.1 的“回复‘批准’即可”
  那一句保留，但注明它跟在内容之后，不能替代内容。
- **`review-mark` 记为已批准时提醒一次**：预览与写入输出多出文件行数，并提醒先确认用户已在对话里看到内容。只是提醒，
  不新增拒绝条件，写入行为不变。
- **让合并审这个选项被看见。** 分开审（默认）在小步快走的项目里会变成高频往返，而 `reviewCadence: combined` 早已能解决。
  现在规则要求 agent 在一个会话里第一次交审时说明一次可以改为合并审；`setup-convention` 完成时的输出也说明两种节奏各适合
  什么情况。默认值不变。
- 两份约定块模板各新增一行（原有的行不动），既有项目重新运行 `setup-convention --replace` 时只有新增。评审状态、阶段与
  `verify-artifacts` 的判定与输出都不变。

## [0.58.0] - 2026-10-13

本版一个模块：`linked-project-root`。会话开在不是项目的目录里时，可以显式声明它对应哪个项目。

### 新增

- **会话目录指向项目。** 阶段钩子只看会话所在的目录：会话开在需求文档之类的目录、实际开发在别处的仓库时，那里没有
  激活信号，钩子每一轮都静默，agent 收不到任何阶段提示（Codex 里最容易遇到，它的 hook 在会话目录运行）。现在可以在
  会话目录写一个指向文件 `.agent/spec-guard-link.json`（`{"version": 1, "project": "<路径>"}`，绝对路径或相对于会话目录的
  相对路径）。会话目录自己没有激活信号、又有有效指向时，钩子改读被指向的项目，注入多一行 `Linked project` 写明项目位置，
  位置行也是那个项目的。
- **`/spec-guard:link-project`**（Codex：`spec-guard-ops` 的 link-project 一节）：`show` 查看，`set --project <路径>` 建立，
  `unset` 解除；建立与解除先预览、`--confirm` 才写，只动这一个文件。目标不存在、目标没有启用 spec-guard、会话目录自己已
  启用、目标就是会话目录时拒绝。
- **指向失效时给诊断，不静默**：格式无效、目标不存在、目标未启用各有一行说明。

### 不变

- 没有指向文件的无关目录照旧静默，而且在启动 python3 之前就退出；自己已启用 spec-guard 的项目不读指向文件，输出逐字不变。
- 钩子不推断项目：不看宿主的工作区设置，也不从会话记录猜。不连环跟随指向。
- 其他命令目前不自动跟随指向，在这种会话里运行时要显式带上项目路径（`Linked project` 行给出的那个）。

## [0.57.1] - 2026-10-13

本版两个模块，都是修正：`review-marker-legacy-projects`（0.57.0 的评审状态标记在没有标记的既有项目上的两处问题）与
`slash-command-code-block`（`/compact` 被当成终端命令运行）。

### 修复

- **`/compact`、`/clear` 不再被放进可运行的代码块。** 模块完成与上下文很大时，阶段提示让 agent 把命令“单独放进一个代码块”，
  但没有说这是斜杠命令。agent 可能给代码块标 `bash`，而 Claude 桌面应用会给带 shell 语言标签的代码块加“运行”按钮；用户点了
  之后这行字被送进终端，报找不到 `/compact`，上下文也没有压缩。现在提示写明：这是发到对话消息输入框的斜杠命令、不是 shell
  命令，代码块不带语言标签或标 `text`，并用一句话告诉用户发到消息输入框。Claude Code 与 Codex 的写法都加了这段；
  判断不了宿主时的文字、提示出现的时机与阈值不变。

- **Plan 没有评审标记时，`Next gate` 不再催连续执行。** 0.57.0 对所有 BUILDING 项目都写“keep going until it”，Plan 实际
  还在等审核、只是没有标记时，这是在未获批准的计划上催促。现在只有 Plan 记为已批准时才这样说；没有标记时这一行
  只指出下一个 `gate` 检查点，并提醒用户尚未批准就先等批准。
- **Spec 没有标记时，可以单独记录 Plan 的批准。** 0.57.0 的 `review-mark` 会拒绝，实地使用中这促使 agent 依据用户早前
  含糊的答复给 Spec 补了一个批准。现在 Spec 没有标记（或文件不存在）时放行，输出说明本次只记录 Plan、不动 Spec；
  Spec 标着待审核、已修订或标记无效时仍拒绝，拒绝信息写明 Spec 的批准需要用户单独明确确认。

### 变化

- 共享检查点规则「评审状态标记」补两条：交审时就告诉用户回复“批准”即可、“继续”不会被记为批准；既有项目补标记要先
  向用户单独确认，不得依据此前含糊的答复补记。`review-mark` 命令说明与 `spec-guard-ops` 同步。约定块模板没有变化。

## [0.57.0] - 2026-10-13

本版一个模块：`review-approval-marker`。阶段提示不再因为 Spec 或 Plan 文件存在就催下一步，批准有了可机读的记录。

### 新增

- **评审状态标记。** `spec/<id>.md` 与 `tasks/<id>/plan.md` 各可带一行标记：`<!-- spec-guard: review pending -->`（待审核）、
  `<!-- spec-guard: review approved <digest> -->`（Spec 已批准，带批准时的内容指纹）、`<!-- spec-guard: review approved -->`
  （Plan 已批准）。当前模块待审核时，阶段提示多一行 `Review:` 并把建议语换成“等待用户审核”，不再建议写 Plan 或继续
  build；Spec 在批准后被改过会报告“批准后已修订”并要求复审。阶段名与完成判据不变；`combined` 节奏下 Spec 待审核时
  仍建议写出 Plan 一起交审。
- **`/spec-guard:review-mark`**（Codex：`spec-guard-ops` 的 review-mark 一节）：预览并写入上面的标记，`--confirm` 才写，
  只改这一行。`approved` 只应在用户明确批准之后写；标记是给后续会话的记录，不是授权来源。
- **BUILDING 阶段写明下一个 gate。** todo 里有未勾选的 `gate` 检查点（未标注按 `gate`）时，阶段提示多一行
  `Next gate: <检查点标题>`，说明在它之前的 task 与 `report` 检查点不停。
- **`verify-artifacts` 检查评审标记。** 标记多于一行或写法不符判失败；待审核却已有勾选项、Spec 批准后被改报警告；
  检查没有正常运行时报未验证。

### 变化

- **没有标记的项目只有两处输出变化**：NEEDS_PLAN 的建议语末尾多一句 “once the Spec is approved by the user”；BUILDING
  阶段可能多出上面的 `Next gate` 一行。其余阶段提示与 `verify-artifacts` 输出逐字不变，既有项目不必补标记。
- 共享检查点规则新增「评审状态标记」一节（含“获批后先记录、再动手”：写入 `approved` 先于任何代码改动），「Plan 检查点分级」补一条“Plan 获批后连续执行到下一个 `gate`”；两份约定块
  模板各加一行。既有项目重新运行 `setup-convention --replace` 后拿到新文字。

## [0.56.0] - 2026-10-09

本版合并 0.55.1 之后的五个模块（#282–#285 与本版 PR）。插件包里有两处行为变化：阶段提示的命令写法、agent-relay
接口的兼容范围；其余是测试与本仓库维护者用的脚本。

### 修复

- **Codex 里的阶段提示不再给出 Claude Code 的斜杠命令。** Codex 的插件只提供技能、没有斜杠命令，原来注入的
  "continue `/build` on …"、`/spec-guard:add-module` 在 Codex 里不存在，`/plan` 还是 Codex 自己的 Plan 模式。现在按宿主
  给写法：Codex 下是 `` `$spec-guard-ops` `` 加动作（add-module、verify-artifacts、config、module-suspend --resume）、
  `` `$incremental-implementation` ``、`` `$planning-and-task-breakdown` ``。宿主依次按 `SPEC_GUARD_HOST`（`codex`／`claude`）、
  hook 输入（Codex 的 `turn_id`，或会话记录首条为 `session_meta`）、环境（`CLAUDE_PROJECT_DIR` 为 Claude Code，否则
  `PLUGIN_ROOT` 为 Codex）判断；都判断不了时与改前逐字相同。（#285）
- **清理上下文时给出可直接复制的整行命令。** 模块完成行与上下文行改为让 agent 把命令单独放进代码块：Claude Code 里是
  `/compact` 加 agent 填好的一句聚焦说明；Codex 的 `/compact` 不能带参数，只给 `/compact`；换到无关工作时是 `/clear`。
  Claude Code 下其余提示文字不变。（#285）

### 兼容

- **接受 agent-relay 接口 2.x。** `agent_relay_probe.py` 的接受范围从 `>=1.0,<2.0` 放宽到 `>=1.0,<3.0`，agent-relay 0.6.0
  （接口 2.0）发布后仍判为可用。接口 2.0 的破坏性改动都在信箱工具与委派上，不改 Spec Guard 读取的 `interface.json`
  与 `status` 命令（agent-relay 负责方确认）。3.0 及以上仍判为不兼容。

### 维护者工具（插件包里只有测试脚本变化）

- **`validate.sh` 的回归段并行跑。** 新增 `scripts/run_steps_parallel.py`，51 步回归按原顺序完整打印、任一步失败整体失败
  并报出是哪一步；`SG_VALIDATE_JOBS=1` 时逐步串行。本机约 200 秒降到 56–71 秒，CI 的 validate 步骤 66–79 秒降到 49 秒。（#282）
- **`verify-and-commit.sh` 跑检查前警告未跟踪文件。** 检查读工作区、提交只含暂存区，漏了 `git add` 的新文件本地通过、
  推上去 CI 才失败；现在先列出未被忽略的未跟踪文件（最多 10 个）并提醒，仍照常检查与提交。（#283）
- **phase-guard 回归按段并行跑。** `test-phase-guard.sh` 的用例按原顺序分段同时跑，跨段夹具由 `build_fixture` 一处定义；
  用例与断言不变，本机约 60 秒降到约 14 秒，CI 约 44 秒降到 17 秒，全档提交不再被它拖住。（#284）

## [0.55.1] - 2026-10-09

本版合并 0.55.0 之后的 #272–#279。**插件行为不变**：插件包里只有两个测试文件的夹具有变化；其余是本仓库维护者用的
脚本与文档，不随插件分发。

### 插件包内（仅测试）

- `test_local_ticket_portability.py`：每个测试类只建一次仓库与 state worktree，用例里复制后 `git worktree repair`；
  模板仓库关掉 git 自动维护、复制时忽略锁文件，避免偶发的复制失败。（#278、#279）
- `test_module_cost_report.py`：提交者身份改用环境变量，不再每个仓库调两次 `git config`。（#278）

### 维护者工具（不进插件包）

- **本机检查去重提速。** `scripts/verify-and-commit.sh` 按暂存路径分快档（只改 `spec/`、`tasks/`、`docs/` 与其他文档类
  `*.md`，跑 `validate.sh --quick` 与 verify-artifacts）和全套（各套件并行）；提交后把检查过的 tree 记进 git 共用目录，
  只有提交的 tree 等于检查过的暂存区时才记；pre-push 在要推的提交都已检查过时跳过重复检查。`.agent/state.json`
  加进 `.gitignore`。纯文档提交加推送从约 4–5 分钟降到约 15 秒。（#273、#274）
- **慢测试并行。** 新增 `scripts/run_tests_parallel.py`，把一个测试文件按测试类（类太大时按方法）分进程跑，任一进程
  失败、少跑一个用例或漏掉导入的测试类都算失败；`validate.sh` 用它跑最慢的三个测试，三者合计墙钟 117 秒降到约 57 秒，
  CI 约 2 分 20 秒降到 1 分 43 秒。（#278、#279）
- `scripts/test_self_report.py` 的临时目录用例不再依赖外部 `TMPDIR`，`validate.sh` 另在外部 `TMPDIR` 下再跑一遍。（#272）

### 文档

- README 改为面向第一次接触的开发者，中文 `README.md` 为默认入口，另有章节一一对应的英文 `README.en.md`。（#276）
- 新增[命令参考](docs/commands.md)（21 条命令的参数、输出与 Codex 对照）、[故障排查](docs/troubleshooting.md)、
  [约定块](docs/convention-block.md)；[设计与架构](docs/design.md)改写为中文。（#275、#277）
- 删除已无用的研究笔记、验收记录与早期报告；协作拆分总结并入[迁移说明](docs/migrations/2026-10-07-collaboration-split.md)。（#275）

## [0.55.0] - 2026-10-09

本版合并 0.54.2 之后的四个模块（#266–#269）。插件包里只有能力图报错文案变化；其余三项是本仓库维护者用的脚本，
不随插件分发。

### 修复

- **能力图模块表数量不对时，报错说清找到几张、在哪。** 原来 MAP_INVALID 只说“必须恰好有一个模块表”，用户得自己
  翻整份能力图找多出来的表。现在报错写明找到几张和每张表头所在的行号（例如“必须恰好有一个模块表，找到 3 张：第 5、
  17、39 行”，最多列 5 个，再多以“等”结尾）；一张都没有时报“没有模块表（需要恰好一张表头为 Module id 的表）”。
  判定本身不变，阶段提示与 `verify-artifacts` 显示同一条报错。（#268）

### 新增（维护者工具，不进插件包）

- **自观测报告 `scripts/self_report.py`。** 只读本机 Claude Code 与 Codex 会话记录里 spec-guard 注入的阶段提示，
  报两类信号：同一项目内阶段与建议原文连续 20 次以上不变、首末相隔 24 小时以上；以及诊断态（UNKNOWN、MAP_INVALID、
  没有阶段行、python3 故障）。每条带稳定的 F-xxxx 编号，项目名脱敏；临时目录里的项目不计入，报告写明排除了多少段。
  用法见 `docs/maintainer-workflow.md` 的“自观测报告”。（#266、#268）
- **pre-push 钩子跳过只删引用、只推 tag 的推送。** 钩子先读 git 传入的推送清单：每行都是删除或推 tag 时打印跳过原因
  并放行；有一个分支更新或清单为空就照常跑三套检查，失败照常拦截。删已合并分支从约 3 分钟降到 2 秒。改钩子后需重新
  运行 `scripts/install-git-hooks.sh`。（#267）
- **`scripts/verify-and-commit.sh`：检查全部通过才提交。** 只提交已暂存的内容；每次跑 validate、phase-guard、
  verify-artifacts，并按暂存路径加跑 setup/teardown 回归、pre-push 回归与 CI 同款 ShellCheck；成败只看各套退出码，
  任一失败就列出失败项与日志路径、不提交。手写的验证链曾 4 次在校验失败后照样提交。（#269）

## [0.54.2] - 2026-10-09

### 修复

- **`teardown-convention` 不再悄悄删掉项目写进约定块的行。** 0.54.1 只管了 `--replace`，teardown 仍把 BEGIN/END
  之间整段删掉，本地段和其他手写行一起消失。现在本地段（`<!-- BEGIN:spec-guard-local -->` 与
  `<!-- END:spec-guard-local -->` 之间）的行留在块原来的位置，只去掉这两行标记；本地段以外、又不属于现行模板或派活
  规则段的行，`--dry-run` 逐行列出 `will remove:` 并标 `[needs --accept-removals]`，真正拆除不带 `--accept-removals`
  时退出 1，指令文件与 `.agent/state.json` 都不改。本地段标记无效时拒绝；没有约定块时给出 `--accept-removals` 是用法
  错误。没有手写行的 teardown 与原来逐字节相同。

## [0.54.1] - 2026-10-08

### 修复

- **`setup-convention --replace` 不再悄悄删掉项目写进约定块的行。** 原来 `--replace` 把 BEGIN/END 之间整段换成模板，
  `--dry-run` 只说一句“replace the convention block”。现在约定块里可以有一个本地段（独占一行的
  `<!-- BEGIN:spec-guard-local -->` 与 `<!-- END:spec-guard-local -->`），替换时原样放回新块末尾；标记不成对、颠倒或
  出现多个时拒绝。`--replace --dry-run` 逐行列出 `will remove:` / `will add:`；真正替换若会删掉本地段以外、又不属于
  现行模板或派活规则段的行，退出 1、列出这些行且不改文件，看过后加 `--accept-removals` 才执行。从旧模板升级时，旧模板
  独有的行同样需要接受。首次安装、teardown 与没有手写行的替换行为不变。

## [0.54.0] - 2026-10-08

### 新增

- **本机状态只有一个根目录，文件布局写成规则。** 托管事项的写入意图与 Proposal 收尾日志原在 `~/.local/state/spec-guard/`，
  账本运行时与交接日志在 `~/.spec-guard/`，没有一处说明什么放哪、谁能删。现在本机状态统一在 `~/.spec-guard/`（可用
  `SPEC_GUARD_STATE_DIR` 改），由 `hooks/state_paths.py` 唯一给出；那两类记录在新目录不存在时继续整目录读旧位置，
  不搬运、不删除，账本运行时与交接日志的默认路径不变。`docs/design.md` 新增 File layout（项目产物、历史归档、每个 checkout
  的状态、本机状态四类），新检查器拦下布局以外的家目录路径，`/spec-guard:config` 列出根目录与仍在回退读取的旧位置。

- **挂起在等外部条件的模块：`/spec-guard:module-suspend`。** 代码做完、只剩某天复核或发版后观察的模块会一直占着
  当前模块，项目到不了 DONE，`add-module` 也插不进新模块。现在可以挂起它：`todo.md` 里一行标记，选当前模块时跳过它、
  保留 Build order 原位，阶段提示列出“挂起中”，只剩挂起模块时 DONE 不再说成全部完成；它不算做到一半，加新模块不需要
  `--interrupt`。只有明确 `--resume` 才回来，插件不记录原因或日期；挂起后可按用户给出的时间和内容借宿主的持久提醒设一个，
  插件不保存提醒。`verify-artifacts` 对重复标记判失败、对过期标记给警告。没有标记的项目行为不变。

- **项目配置 `.agent/config.json` 与 `/spec-guard:config`。** 产物语言没人决定，Spec、Plan、todo 中英混写；单个模块的
  Spec 与 Plan 评审常被连着批，却只有“分别评审”一种节奏。现在项目可以入库一份配置：`artifactLanguage`（新写产物的
  正文语言，结构关键字不变，已有产物不翻译）与 `reviewCadence`（默认 `separate`；`combined` 时写入能力图后 Spec 与
  Plan 一次给出、一次批准，出现新决策、范围不清或高风险改动时仍分开审）。设置了的项每轮在阶段提示里各占一行，
  `separate` 与未设置不注入；`/spec-guard:config`（Codex：`spec-guard-ops` 的 config 一节）先预览再写入，并汇总派活
  开关与默认事项后端的当前值和去处。文件无效时所有项按默认处理、阶段提示只报一行问题代码、`verify-artifacts` 判
  失败；问题代码是固定词表，不复述文件内容。没有这个文件的项目行为完全不变。

### 移除

- **`/spec-guard:collaboration` 已移除**（0.53.0 预告，用户 2026-10-08 决定）。这条把用户转交到 agent-relay 的过渡命令
  已随多个版本发布；请直接安装并使用 agent-relay（`/agent-relay:collaboration` 及其 skill）。Spec Guard 仍只经
  `agent_relay_probe.py` 检测 agent-relay，`ticket` 的通知路径不变。退役扫描与已移除路径清单防止它再回来。

## [0.53.0] - 2026-10-08

### 修复

- **Codex 的本地账本 skill 补上初始化命令。** 2026-10-08 架构审查的 F8：Claude 的 `/spec-guard:local-ticket-ledger`
  给出 `initialize --confirm-initialize --user-name … --preferred-editor … --auto-sync …`，Codex 读的
  `local-ticket-ledger-ops` skill 只用文字提到这几个值，没有可照抄的命令。现在 skill 带上 `preflight` 与 `initialize`
  两条命令，同样要求向用户索取实际值、不得猜测。

- **Codex 的 skill 找插件根目录与命令一致。** 审查的 F5：`spec-guard-ops` 自带的解析片段遇到结构异常的插件列表
  （如 `[]`）会抛 traceback。现在它用命令的同一段规范引导：查询失败、没有 codex、列表无法解析或没有已启用的
  spec-guard 时以 2 退出并说明是定位失败；`local-ticket-ledger-ops` 写明两边宿主的 `ROOT` 来源。
- **没人在场的运行不再被要求“告诉用户 /compact 或 /clear”。** `codex exec`、`claude -p` 这类非交互运行的答复交给
  另一个 agent，阶段提示却照样注入 Module boundary 与 Session context 两行，模型就把“后续可用 /compact…”写进了
  答复。现在 Claude Code 标记为无人值守（`CLAUDE_CODE_SESSION_ATTENDED=0`）或 Codex 会话记录首条
  `session_meta` 的 `source` 为 `exec` 时，只去掉这两行；阶段事实、位置行与所有判定不变，信号缺失或读不了时照旧。
  Codex 会话记录首条带着整段系统指令（本机实测 19–24 KB），读取上限因此从 64 KB 提到 1 MB；没读到完整一行
  （超过上限或缺行尾）时仍按有人在场处理。
- **账本初始化示例不再替用户选 `auto-sync`。** Claude 命令与 Codex skill 的 `initialize` 示例原本写死
  `--auto-sync false`，与旁边“不可猜测、向用户索取”的说明矛盾；现在两边都是用户给的 `true` 或 `false` 的占位符。

### 即将移除

- **`/spec-guard:collaboration` 将在 0.54.0 移除**（审查 F20，用户决定 2026-10-08）：这条转交到 agent-relay 的过渡命令
  原定保留一到两个版本，已随多个版本发布；本机核查没有在用它的使用方项目。0.53.x 继续保留，0.54.0 删除，届时请直接
  使用 agent-relay 的命令与 skill。

### 维护

- **审查第 7 组的小清理**（F12、F15、F16、F17、F18），行为不变：
  - `phase-guard.sh` 的三处激活判定改用 bash 内建逐行匹配，不再依赖 `grep`，“只依赖 bash、git、python3”的不变量
    名副其实；PATH 里没有 `grep` 时，已启用项目照常注入、无关项目照常静默；
  - Local ticket 的盘点代码（`InventoryError`、`inventory_project` 等）移到 `local_ticket_inventory.py`，各 ticket
    模块不再从顶层命令入口导入，导入环消失；入口仍转出这些名字；
  - module id 正则只在 `capability_map`，`module-insert` 选当前模块直接用 `module_stage.project_stage`；
  - 删除协作迁出后只剩测试在用的 `remove_codex_table`、`remove_claude_server`；
  - `docs/workflow.md` 的命令对照表补上 `cost-report` 与 `local-ticket-portability`，并由新检查器保证每个命令都在表里。
  - 2026-10-03 对账报告里指向协作 Spec 的链接改指归档后的 `docs/retirements/collaboration-messaging/spec.md`。
- **能力图只列现行模块**（审查第 6 组：F6、F14）：已迁到 agent-relay 的四个协作实现模块
  （`collaboration-messaging`、`collaboration-safe-defaults`、`authorized-session-delegation`、
  `host-native-session-routing`）从模块表与 Build order 中移除，其 Spec 与全部任务文件用 `git mv` 逐字归档到
  `docs/retirements/<模块 id>/`，并新增退役说明 `docs/retirements/collaboration-implementation.md`；依赖它们的
  `audit-remediation`、`collaboration-interface` 相应去掉这些依赖。`context-hint-no-paste` 一行不再描述已退役的交接
  命令；退役扫描也覆盖能力图，模块行出现已退役命令名即失败。Proposal 扫描与评审结论不变。
- **守门检查在被守的东西坏掉时真的会变红**（审查第 4 组：F7、F8、F9、F10、F13、F19）：
  - 命令插件根回归不再只要求“至少 15 个命令”：每个不在豁免名单（各附理由）里的命令都必须带逐字的规范引导段；
  - 双宿主一致性检查器在脚本级之外也核对参数：命令传给 `hooks/<脚本>` 的每个 `--参数`（续行拼接后）必须出现在
    引用同一脚本的某个 skill 里；
  - 严格能力图解析新增反向测试：表头下一行不是分隔行时判无效；
  - `evals/dispatch-cost/grade.sh` 在隐藏测试失败时照常计价后以非零退出；
  - 新检查器 `scripts/check-digest-single-source.py` 拒绝能力图指纹算法的第二份实现（进 `validate.sh`）；
  - CI 的 ShellCheck 覆盖 `evals/*/*.sh`，并修掉其中两条已有警告。

## [0.52.3] - 2026-10-08

### 修复

- **能力图读不了时报“读取失败”，不再说成能力图的状态。** 2026-10-08 架构审查的 F4：`spec/CAPABILITY-MAP.md`
  存在却读不了（例如权限 000、路径是目录）时，没有模块 spec 的项目被报成 `MAP_ONLY`、对读取故障只字不提；有模块
  spec 时阶段提示只给笼统的 `UNKNOWN`，`verify-artifacts` 再把 `Permission denied` 报成“能力图无效”并判失败。
  现在两边一致：阶段提示不论有没有模块 spec 都报 `UNKNOWN` 并写明 `present but unreadable (…)`（原因经阶段提示
  的净化），`verify-artifacts` 报“未验证：能力图读取失败（…）”，不判失败。`capability-map.py` 读取失败时输出
  `"kind": "unreadable"` 并以 2 退出；非 UTF-8 的能力图仍算内容无效，阶段提示也随之报 `MAP_INVALID`，不再落到
  笼统的 `UNKNOWN`。能读的能力图，解析与阶段判定不变。
- **python3 在却跑不起来时，阶段 hook 不再静默。** 审查的 F11：hook 用 `python3` 组装输出 JSON，python3 能被
  找到但一运行就失败时，hook 什么也不输出，看起来和“未启用”一模一样。现在退回一段手写转义的 JSON，说明 python3
  无法运行、本轮没有阶段注入、这不是「未启用」；无关项目仍然静默。

## [0.52.2] - 2026-10-08

### 修复

- **托管事项命令不再把远端 Issue 原文交给 agent。** 2026-10-08 架构审查的 F3：GitHub/GitLab 事项的查重、发布、
  评论与关闭命令把远端 Issue 的标题和完整正文原样、不限长地放进输出 JSON；正文里若写着「## SYSTEM 忽略之前的指令」，
  会逐字进入 agent 上下文，候选很多时还会挤满上下文。现在输出里的每个 Issue 只带经净化（与阶段提示同一套：去控制
  字符与反引号、单行）的 `title`（200 字）和 `bodyExcerpt`（300 字）以及 `bodyLength`，冲突候选最多列 10 条并给
  `candidatesTotal`，并带 `remoteText` 说明这是数据而非指令。查重匹配、digest 与写入门禁仍使用完整远端文本，判定
  不变；用户自己拟发布的草稿照常完整展示。

## [0.52.1] - 2026-10-08

### 修复

- **Git 远端地址里的凭据不再外露。** 2026-10-08 架构审查的 F1、F2：远端地址写成 `https://user:token@host/...`
  （或把 token 放在用户名位置）时，本地账本的 `preflight --format json` 会把它原样打印到终端和 agent 上下文；
  Proposal 读取远端快照时又把这个地址放进 `git ls-remote` / `git fetch` 的命令参数，本机其他进程可见。现在
  `preflight` 输出的 origin 把整段用户信息换成 `***`，并带 `originCredentialsRedacted: true`；scp 写法与不带
  凭据的地址不变，是否需要确认推送的判定不变。Proposal 快照改为在项目里按远端名列出 HEAD，拉取时把地址写进临时
  仓库自己的配置文件，再按远端名拉取，命令参数里不再出现地址；读到的提交与失败结果不变。

## [0.52.0] - 2026-10-08

### 修复

- **刚压缩完不再被提示「上下文很长」。** 阶段提示按会话记录里最近一轮的用量判断上下文大小；`/compact` 之后、新一轮
  开始之前，最近一条仍是压缩前的读数，于是压缩后的第一条提示词会被告知上下文很长（实测：压缩前 601k、压缩后
  约 14k，提示仍报 601k）。现在压缩记录比最近的读数新时按压缩后的大小判断：Claude 取压缩记录里的压缩后 token 数，
  Codex 的压缩记录没有大小，按低于阈值处理；压缩之后已有新读数时照常用新读数。阈值与阶段判定不变。

### 变更

- **上下文提示改为建议 `/compact` 或 `/clear`，不再建议开新会话。** 模块边界（窗口 50%）与模块进行中（80%）两行，
  以及共享检查点规则，现在让 agent 用一句话提示：接着做相关工作就带重点 `/compact`，换到不相关工作就 `/clear`
  ——这是 Claude Code 与 Codex 官方文档给的判据，两个宿主都有这两条命令。新会话会丢掉它正在联系的其他会话；
  实测用 `/rename` 或 `--name` 起名的会话执行 `/clear` 后保留名字，其他会话仍能联系到它。

### 移除

- **会话交接命令 `/spec-guard:handoff`（Codex：`spec-guard handoff`）已退役。** 它生成粘贴到新会话的交接文本，
  不再切新会话后就没有用处：位置、阶段、模块计数与未合并提交阶段提示每轮都会注入，可续接的状态在 Spec、Plan
  与 todo 里。升级后输入原来的命令不再被 hook 本地作答，按普通提示词处理；查看现状用 `/spec-guard:phase`。
  退役说明与原 Spec、Plan 见 `docs/retirements/session-handoff.md`。

## [0.51.3] - 2026-10-07

### 修复

- **Proposal 评审与晋级预检写明要加入的模块。** 两者输出只有 `proposalId`，而 Proposal 的 id 不一定是它要加入的模块 id
  （`collaboration-split` 加入的是 `collaboration-interface`），读结果的会话曾把前者当成模块名。现在凡是读到了 Proposal
  的结果都带 `moduleId`，与晋级证明的字段同名；没读到 Proposal 时不带，不猜。状态与判定不变。

## [0.51.2] - 2026-10-07

### 修复

- **已晋级的 Proposal 不再被报成「过期」。** 远端能力图里已经有该 Proposal 的模块时，`/spec-guard:proposal-review` 与晋级
  预检报的是 `stale`（JSON 里甚至只有笼统的 `proposal-stale`），而命令说明把 `stale` 解释为「按新基线重新发布」——
  对已晋级的 Proposal 正好说反。现在这种情况报 `in-map`（`proposal-module-already-present`），说明写明两种去向：本
  Proposal 已晋级就跑晋级证明再收尾，与已有模块重名就换 id 重新发布。基线、依赖、锚点漂移仍报 `stale`，基线漂移
  优先；预检照样不放行，晋级证明与收尾判据不变。

## [0.51.1] - 2026-10-07

### 修复

- **上下文提醒不再让 agent 贴出交接文本。** 模块边界（窗口 50%）与模块进行中（80%）注入的 `Module boundary`、
  `Session context` 两行，原来写着「运行 `/spec-guard:handoff` 得到可直接粘贴的交接文本」，共享检查点规则也要求连续
  构建到 80% 时「给出 `/spec-guard:handoff` 的交接文本」，于是 agent 在上下文接近满时会把整段交接文本贴进回复。
  2026-10-06 的「只说一句」只记在了作者本机的 agent 记忆里，从未进入任何发布版本。现在两行与检查点规则都只让 agent
  用一句话提示可以 `/compact` 或换会话，并明写不贴交接文本；交接文本由你需要时自己运行 `/spec-guard:handoff`
  （Codex：`spec-guard handoff`）。阈值、出现在哪些阶段与交接命令本身不变。

## [0.51.0] - 2026-10-07

### 新增

- **提醒还没收尾的 Proposal。** Proposal 事项只有第四步 `/spec-guard:proposal-closeout` 会关闭，此前没有任何东西提醒
  去跑它；文档还写着「证明通过后由人工把标签改为 promoted」，而只改标签不会关闭事项——本仓库的 #221 就在晋级
  合并一天后仍开着。现在：`proposal_closeout.py scan`（命令里的「扫描」一节）只读地对远端默认分支上每一份
  Proposal 走与预览同一套判据，列出证明已通过而事项仍开着的 `pending`，读不到的报 `unknown`、不算待收尾，不写任何
  东西；`proposal-promotion-proof --prove` 在 `proved` 时带 `closeoutPending`；共享检查点规则新增「Proposal 晋级 PR
  合并后」一条，发布流程的发布后核对加跑一次扫描。`add-module`、`spec-guard-ops` 与 `docs/workflow.md` 里让人手工改
  标签的说法改为走收尾命令。关闭仍须逐条预览并取得授权，扫描结果不构成授权。

## [0.50.1] - 2026-10-07

### 修复

- **Claude Code 上的命令找不到插件根目录。** 17 条命令（`phase`、`verify-artifacts`、`add-module`、`handoff`、
  `cost-report`、文档与历史、Proposal 各命令、`tracker-default`、`collaboration`、`local-ticket-ledger`）的第一行写的是
  `${CLAUDE_PLUGIN_ROOT:-${PLUGIN_ROOT:-}}`。Claude Code 不把 `CLAUDE_PLUGIN_ROOT` 导出给 Bash 工具，只在命令 Markdown
  里把精确的 `${CLAUDE_PLUGIN_ROOT}` 换成路径（2026-10-07 在 2.1.291 上实测，headless 与交互式一致；官方插件参考
  同样写明），所以这些命令在 Claude 上一律退出 2 并报「插件未安装或未启用」；机器上装了 `codex` 时则改跑 Codex 那份
  安装，版本可能不同。现在第一行改为会被代入的 `ROOT="${CLAUDE_PLUGIN_ROOT}"`，再依次回退到 `PLUGIN_ROOT` 与
  `codex plugin list`；全部失败时说明是哪一步没定位到（没有代入或环境变量、没有 `codex`、`codex` 的退出码或输出无法
  解析、列表里没有已启用的 spec-guard、目录不存在），并明确这是定位失败、不代表插件未安装。`ticket` 与
  `hosted-ticket-workflow` skill 改为让 Claude 使用会被代入的写法；Codex 的 `spec-guard-ops` 不再把查询失败说成未安装。
  `evals/test-codex-command-roots.sh` 按宿主真实的代入方式回归每条路径，并禁止不会被代入的写法回来。

## [0.50.0] - 2026-10-07

### 移除

- **会话协作拆为独立插件 agent-relay。** 本机协作信箱、统一会话路由与跨宿主会话委派（`collab`、`collaboration-ops`、
  `session-routing`、`session-delegation` skill 及其运行时、宿主适配器与测试）移到 agent-relay，代码连同逐文件历史迁入
  新仓库。只想让会话互相通信的项目不必再装 Spec Guard 的工作流；只用工作流的人也不再背 macOS／Node.js 依赖。
  Spec Guard 只通过 `agent_relay_probe.py` 检测 agent-relay（读宿主的插件记录，含 git worktree 记在主仓库的本地启用，与它的 `interface.json`，失败报 `unknown`，
  从不写文件），未安装时工作流照常运行。`/spec-guard:collaboration` 保留一到两个版本作为转交入口：agent-relay 可用时
  转交给它，否则提示安装与迁移。旧的信箱与委派数据不会被删除，迁移步骤见
  [`docs/migrations/2026-10-07-collaboration-split.md`](docs/migrations/2026-10-07-collaboration-split.md)。
  `scripts/check-collaboration-boundary.py` 防止协作实现或其内部名字重新进入 Spec Guard。

## [0.49.0] - 2026-10-06

### 新增

- **检查点分级、按需求批量前置审与 UI 自验（共享检查点规则与约定块）。** Plan 的检查点标 `gate`（停下等确认）或
  `report`（把验证结果记入 todo 后直接继续，不停也不倒计时），未标注按 `gate`；异常停点在任何级别都停。推送、开 PR
  只有 Plan 的 `gate` 检查点写明授权时才免问，合并始终由用户进行，插件不把任何远端写入设为默认授权。一个需求拆成多个
  模块时可一次审完全部 Spec 与 Plan，plan.md 写明“随同一需求批量批准”的模块会在前一个完成后接着构建；连续构建时遇到
  模块边界提示不停，到窗口 80% 时停下并给出 `/spec-guard:handoff` 交接文本。涉及 UI 时 agent 先用浏览器或电脑操作自验，
  缺工具时提前提醒，人做最后兜底；Claude 桌面应用自身的显示只能由人看。这些是写给 agent 的规则，没有改 hook 判定；
  已有项目需重新运行 `setup-convention --replace` 才会在约定块里看到新的一行。

## [0.48.0] - 2026-10-06

### 变更

- **上下文提醒以模块为单位、分两档。** 原来最近一轮主会话上下文超过 200k 后每一轮都提示开新会话，不管模块做没做完；
  模块中途换会话要重读正在改的代码、写交接，代价最高。现在模块完成（`MODULE_DONE` / `DONE`）时，上下文达到窗口 50%
  才在 `Module boundary` 一行给出大小并建议开新会话，低于就不提示；模块进行中只在达到窗口 80% 时作为安全阀提示。
  Codex 按会话记录里的窗口大小算；Claude 的会话记录没有窗口大小，按 1M 窗口折算为 500k / 800k，所以 200k 窗口的
  Claude 模型基本不会看到这两条提示。读不到会话记录时，模块完成仍保留原来不带大小的 `Module boundary` 一行。

## [0.47.0] - 2026-10-06

### 新增

- **会话交接命令 `/spec-guard:handoff`（Codex：`spec-guard handoff`）。** 开新会话时要自己写交接：仓库在哪、哪个分支或
  worktree、HEAD、阶段到哪、哪些发布证据还没核对、有没有没合并的提交。现在这条只读命令从仓库文件与 git 拼出可直接粘贴的
  交接文本，末尾留一行“下一步：____”由你填写；不写文件、不读会话记录内容。`Module boundary` 一行改为指向它。
- **交接命令在本地作答，不调用模型。** 已启用约定的项目里，整条提示词恰好是上面两个触发词之一时，UserPromptSubmit hook
  直接拦下并把交接文本显示给你（Claude Code 会带宿主固定的 “UserPromptSubmit operation blocked by hook:” 前缀），这一轮不花
  模型费用；`claude -p` 实测费用为 0。带参数或其他文字一律放行，不识别自然语言的状态问句。拼装失败时照常注入阶段。
  Codex 的拦截输出只有 `decision` 与 `reason`：多一个未知字段会让 Codex 判 hook 失败、提示词照常送给模型。

### 修复

- **worktree 会话的阶段提示读到主检出目录。** 桌面版 worktree 会话里，宿主给 hook 的项目目录可能是主检出目录，阶段与位置
  因此报告主仓的分支与模块状态。现在 hook 先读输入里的 `cwd`，以它所在的 git 仓库为项目根；读不到时行为不变。
  代价是每轮多一次约几十毫秒的 python 启动（含未启用约定的项目，它们仍然静默）。

## [0.46.0] - 2026-10-06

### 新增

- **阶段提示建议开新会话。** 费用的大头是每轮重读整个主会话上下文；spec-guard 把需求、计划与进度放在文件里，开新会话
  不丢东西，但提示从不这样建议。现在 `MODULE_DONE` / `DONE` 多一行 `Module boundary`，建议在新会话里开始下一项工作；
  宿主 hook 输入带 `transcript_path` 且最近一轮主会话上下文超过 200k token 时，再多一行 `Session context` 给出大小，
  建议在下一个 task 边界记下决定、开新会话。只读会话记录末尾 4 MiB 里的最后一条用量（跳过子代理与用量为 0 的记录），读不到就不提示；
  标准输入最多等 1 秒。Claude Code 已确认提供 `transcript_path`；Codex 真实会话里是否有值待安装版核对。
- **每个阶段提示都给出当前分支与 worktree。** 标题下多一行 `Location: branch … · worktree …`，并要求 agent 在请用户
  评审或确认时说明位置，挂着多个 worktree 时不用再问代码在哪。不在 git 仓库里时没有这一行。
- **派活成本对照脚手架存档到 `evals/dispatch-cost/`。** 与 tier-guard 联调用的 ledgerlite 种子项目、参考实现、隐藏测试、
  价格表与 18 次运行的成本数据原来只在临时目录里。现在 `run.sh <claude|codex> <组> <编号>` 按组从本仓库导出当时的
  spec-guard 版本（联调中途的两版临时规则存在 `variants/`），`grade.sh` 判分并计价，`verify-seed.sh` 证明种子有效；
  运行目录必须在仓库之外。要调用真实宿主、花真钱，不进 `validate.sh`。

## [0.45.0] - 2026-10-06

### 新增

- **成本报告列出模块完成后的收尾用量。** 最后一次勾选之后主代理写收尾总结的那一轮不属于任何 task，模块合计因此比整次
  运行少 2–8%。现在模块全部勾选后多一行「模块完成后的收尾」（到该会话下一次用户发言为止，只计参与过模块的会话）与
  「合计（含收尾）」；ledgerlite 联调中它与 tier-guard 的整次运行金额逐次一致。
- **`/spec-guard:cost-report`：只读的模块成本与返工报告。** 离线读取本机 Claude Code transcript 与 Codex rollout，
  按 `tasks/<模块>/todo.md` 的勾选提交切出 task 时间窗，统计每个 task 的主代理与子代理 token（按模型、按类别）、
  主会话轮次与缓存读、派活次数与覆盖率、重派、收回、交回后主代理改动的文件数；`--prices` 折算等价金额，缺价标
  「未定价」；多个模块附「有派活 / 没派活」对照。口径与 tier-guard 一致：Claude 按（文件, message.id）取用量最大的一行，
  子代理文件整份只计一次；Codex 取累计值之差、非缓存输入 = input − cached、推理含在输出内。宿主没留下记录的派活、
  被 hook 拦下的调用、通过 shell 的改动都单列说明，不报为 0。Codex 侧由 `spec-guard-ops` 的 cost report 一节调用。

### 变更

- **`--dispatch` 规则的派活门槛写具体，Codex 段要求一次长等待。** ledgerlite 联调（Claude 8 次、Codex 6 次，成本由
  module-cost-report 与 tier-guard 独立核对一致）：只有「改多个文件、验收明确」的 Task 4 派出去省钱（主会话 8/4→2/3 轮，
  改按 L2 派给 sonnet 后比不派便宜 23%）；探索量小的 task 派了主会话轮次不降。原规则「只有预计需要大量探索或调试的 task
  才考虑派」在 4 次运行里一次都没派。现改为「只派预计要改动 3 个以上文件、验收明确的 task」。Codex 主代理派出后每
  10–40 秒用 `wait_agent` 轮询一次（每次运行 25–31 次），每次都是一轮主会话，Luna 子代理 $0.07 的成本被主代理翻倍的
  花费吃掉、整组贵 138%；Codex 段现要求派出后一次等到完成、不要短间隔轮询。
- **`--dispatch` 规则：交出完整任务块，并写明哪些 task 不派；标为实验性。** spec-guard 约定下 todo 常只有一行，
  验收标准、验证、依赖与涉及文件在 plan.md 的任务块里，原规则只交「task 原文」会让子代理缺上下文。现在交完整任务块、
  plan.md 的 Architecture Decisions 与模块 spec 路径。任务块缺验收标准或验证步骤、属于 `/build` 的停止条件、L3、
  或为子代理选的模型不比主会话便宜时，由主代理自己做。tier-guard 实测同模型对照里派活比不派贵 2.0–2.8 倍，
  因此在对照数据证明省钱之前，这个开关标为实验性。随后的对照实验（opus 父代理、sonnet 子代理）显示派活没有
  减少主会话轮次，仍贵 15%–54%，规则因此改为**默认由主代理自己做**，只有预计需要大量探索或调试的 task 才考虑派。已开启的项目需 `setup-convention --replace` 取得新规则。

### 修复

- **`--dispatch` 规则段的档位定义补上「取舍」。** 原文「L3 跨模块、有歧义、高风险或不可逆」漏了 tier-guard 定义里的
  「取舍」，主代理把「改多个文件、验收明确」的 task 读成跨模块、判为 L3 并派给与主会话同价的模型，派活因此没有差价。
  现为「L1 机械、只读；L2 验收明确的实现，可以改多个文件；L3 需要跨模块取舍、有歧义、高风险或不可逆」，两个宿主同步。

## [0.44.0] - 2026-10-05

### 新增

- **可选规则：`/build` 把 task 交给子代理执行（`setup-convention --dispatch`）。** agent-skills 的 `/build`
  在主会话里直接实现每个 task，从不派子代理，所以子代理模型路由（如 tier-guard）在 spec → plan → build
  主干上没有入口。开启后约定块多一段规则：非 Checkpoint 的 task 交给一个子代理做 RED → GREEN → 回归 → 构建，
  不提交、不勾选，上一个 task 提交、勾选完再派下一个；派活 prompt 带独占一行的 tier-guard 档位标记
  （规则段内联三档定义，装了 tier-guard 时以 `tier-routing` 为准）；遇到 `/build` 的停止条件原样交回，由主代理
  验收、提交、勾选和问人。**默认关闭**，不带开关时约定块逐字不变；开关状态存在块里，`--replace` 保留已开启
  的状态，关闭须 `--no-dispatch`。Claude 与 Codex 两份规则段，Codex 段写明 tier-guard 在 Codex 上只作建议。
  spec-guard 不检测、不要求安装 tier-guard。

## [0.43.0] - 2026-10-05

### 新增

- **有意不建 todo 的模块可以声明，提醒只列真正缺 todo 的模块。** 已交付的模块常常只有 Plan，此前
  `verify-artifacts` 的汇总和阶段注入的 `Plan without todo: N` 每次都把它们全部列出，真正漏建 todo
  的模块被淹没在里面。现在 `tasks/<id>/plan.md` 中独占一行的 `<!-- spec-guard: no-todo -->` 声明它是
  有意的：汇总、计数行和 `activeModule` 提醒都跳过它。**完成判据不变**，带不带声明都按已完成计。
  判据由 `module_stage.plan_without_todo` 唯一实现，两边共用；本仓库 13 个登记模块已加上声明。

### 修复

- **两份被取代的决策不再读作生效中。** `docs/decisions/2026-09-28-xats-sunset.md` 的状态行此前
  写着「尚未触发，XATS 仍是默认传输」，`2026-10-04-a10-single-mac-promotion-gate.md` 写着
  「其余条款继续有效」，而取代它们的
  `2026-10-04-native-only-collaboration-sunset.md` 早在 v0.40.0 就把旧传输的产品面删掉了。
  两份旧文件也都不指回取代者，所以搜 XATS 的人第一眼读到的是一个不成立的现在时事实。现在两份的
  状态行都声明已被取代并链接到取代者；**正文一字未改**——那份取代决策明确要求旧门槛不能被改写成
  当时已经满足。
- **新增 `scripts/check-decision-supersession.py`。** 本仓库原本已有一对做对了的先例
  （`single-capability-map` ↔ `initiative-rollover`），但那只是写在文档里的习惯，没有任何东西
  执行它——于是下一对就漂了。判据只要求两件可机械判定的事：被取代者的状态行自称已被取代、
  并与取代者互相链接；它不读正文、不判断取代的是全部还是部分条款。七个回归用例里最关键的是
  「指回去了但状态行仍读作生效中」——那是本次真实缺陷的另一半，只查链接的版本会把它判过。

## [0.42.0] - 2026-10-05

### 变更

- **这些路径里潜藏的代码缺陷，现在会以 traceback 暴露，不再是一句柔和的「读不到」。**
  托管事项、Proposal 收尾、Local 事项交接发布与 native-wake 续轮一共 23 个处理器此前捕获裸
  `Exception`，于是适配器里一个拼写错误产生的 `AttributeError` 被报成 `unknown` +
  `provider-unavailable`、`partial` + `close-result-uncertain`、`publication-uncertain`
  或 `host-result-unknown`。这些状态的含义都是「结果存疑，重试或去查远端」，而**重试修不了拼写错误**，
  读者会去检查一个根本没问题的远端。
  这是 v0.41.0 拆开的那一类的第三种形态：那一版分开了「探测读不到」与「读到了但不成立」，
  却把「我们的代码坏了」留在第一个桶里。
  **升级后看到 traceback，说明撞上的是一个此前被静默吞掉的缺陷，请按栈报告，不要当成环境问题重试。**
  已降级的行为一字未改：探测失败、响应丢失、确定性 4xx 仍然各走各的路（见下）。

### 修复

- **诊断：四条链路把自身缺陷与探测失败共用一个结果。** 按每个模块能支持的方式分别收窄，
  没有把一种形状硬套到所有地方：
  - 托管事项家族（`hosted_ticket_actions|write|read.py`，9 处）收窄到 `HostedTicketError`。
    这不是新策略——`publish_preview` 的外层与两个 CLI 顶层本来就在用它；传输层
    （`run_json` / `run_write_json` / `pages` / `_target`）已把 OSError、超时、非零退出与坏 JSON
    全部转成它，确定性拒绝转成子类 `ProviderRejected`，所以没有合法异常会漏出去。
  - `local_ticket_publish.py`（2 处）收窄到 `InventoryError`，该模块在每处的上一行就已捕获
    `ProviderRejected`。
  - `proposal_closeout.py`（11 处）**不能**具名传输异常：`_rejection` 的契约写明它按 `status_code`
    鸭子类型判断，「so any adapter can report one without this module importing a transport」。
    改为在降级前重抛确定属于编程错误的那些。
  - `session_delegation_claude.py`（1 处）包的是注入式 `native_wake`，类型不可知；而且该处理器
    还做状态推进，`begin_follow_up` 已经跑过。改为**先 `advance` 到 `unknown`，再重抛**，
    否则委派会停在 follow-up 中途无法恢复。异常类型也无法写进诊断：`DelegationStore.advance`
    把 evidence 串硬校验成枚举，不匹配即 `untrusted-state-evidence`。
  判据集中在新增的 `plugins/spec-guard/hooks/defect_guard.py`，两个无法具名传输异常的模块共用一份；
  它刻意**不含 `ValueError`**：`HostedTicketError`、`InventoryError`、`ClaudeAdapterError` 都是它的子类，
  journal 也用它表示 JSON 读不出来，收进来就会误伤本该降级的失败。
  全仓库吞掉型宽捕获由 24 处降到 1 处；剩下的 `spec-digest.py:72` 不是缺陷，它把 error 原文打印出来。
  19 处 `except BaseException` 后接清理再 `raise` 是正确惯用法，未改动。

- **放行 `KeyError` / `TypeError` 前先钉死了输入来源。** 托管事项的 preview 由 `make_*_preview`
  在进程内生成，只有 digest 经 CLI 往返；Proposal 收尾的 preview 虽然来自文件，但 `close_preview`
  在任何下游动作之前就以 `_valid_preview` 拒绝不合格输入，且写入路径下标用到的每个键都在它的必查
  集合内（用 AST 机械核对，不靠通读）。手改坏的 preview 仍然是干净的 `preview-invalid`，不是 traceback。

- **`session-routing` 与 `collab` 不再争同一个意图。** 两个 skill 的 description 都宣称「按名称告诉
  另一个 Agent 一件事」，而选错是**静默的**：正文会被复制进协作信箱，不走同宿主原生通道。
  现在「告诉某个会话一件事」只由 `session-routing` 宣称，`collab` 只宣称加入、收件箱与会话清单，
  并指明另两个 skill。`collab` 的发送能力一个都没删，只是明确标为「`session-routing` 不可用或只能经
  bridge 时」才直接使用。

### 测试

- 新增 24 个缺陷传播用例（每个收窄点一个，外加 native-wake 的状态推进不变量），并配对了
  「探测失败仍降级」「响应丢失仍 `partial`」「确定性 4xx 仍 `rejected`」三类对照用例：
  缺了它们，「让一切都抛出」的改法会与正确修复长得一样。
- **两个测试夹具此前钉死了传输层不可能产生的形状。** `test_local_ticket_publish.py` 的 `FakeProvider`
  与 `test_local_ticket_providers.py` 的 `ApiFixture` 都顶替 `run_json`——而 `run_json` 的全部职责就是
  把 OSError 与 `subprocess.TimeoutExpired` 转成 `InventoryError`——却都抛裸 `TimeoutError` 来模拟
  响应丢失。收窄产品代码把这件事暴露出来；现在它们抛真实传输真正会抛的异常，而**那些用例的断言一条
  没改也全部仍绿**：夹具不忠实，期望本身是对的。与 v0.41.0 的 `gh --json state` 大小写事故同类——
  一个从未与真实形状核对过的夹具。
- **新增 `scripts/check-acceptance-wired.py`。** `hooks/test*acceptance*` 需要固定外部运行时，
  刻意不进 `validate.sh` 与 CI；但此前没有任何运行器或维护者文档提到它们，
  `test_proposal_closeout_local_acceptance.py` 处于全仓库零引用状态——而它是唯一能证明 Local 适配器
  发出的参数名被真实 `epiq@1.11.0` 接受的测试。判据只问「有没有东西告诉下一个维护者跑它」，
  不问「它是否在 CI 里跑」；`docs/reports/` 这类历史运行记录不算运行指引。
- 两个 skill 入口契约测试随意图归属一并搬移：`test_collab_entry` 去掉该词汇并新增反向断言
  （`collab` 的 description 不得再宣称它），`test_session_routing_entry` 断言它必须带。
  少了这一对，两个 skill 会漂回互相竞争，或这个意图从两边同时消失——第一版正是删掉而不是搬移，
  被前者当场抓住。

### 文档

- `docs/maintainer-workflow.md` 新增「可选验收测试」一节：三个验收测试的运行方式、所需的
  `SPEC_GUARD_EPIQ_RUNTIME`，以及它们未设该变量时**退出 2**（实测）而非 0 ——
  接进任何运行器都要按 `2` 判「没跑起来」。
- `CONTRIBUTING.md` 不再声称 CI 定义了 Ubuntu + macOS 两个 job。`ci.yml` 自 `150169e` 起只跑
  `ubuntu-latest`，其 `/bin/bash` 是 5.x；bash 3.2 在 CI 里只由静态判据 `check-bash32.py` 覆盖，
  真正在 3.2 上跑过的只有贡献者本机那一次。
- README 的功能一览补上「会话路由」与「跨宿主会话委派」：两者都是双宿主可自然语言触发的 skill，
  此前只作为 `docs/optional-features.md` 里协作信箱的子节出现，而那份文档开头写「下面四项」，
  数能力的读者看不到它们。
- `docs/optional-features.md`：兼容传输的退役不再写成「等待下一版本发布」（v0.40.0 已发）；
  本地事项账本的「需要什么」注明它按插件自带 lockfile 装入 Epiq 运行时，连传递依赖共 270 个包。
- `references/proposal-closeout.md` 补上阶段迁移「先加后删」真的留下两个阶段标签时的处理办法：
  `closeout` 返回 `state: invalid` + `tracker-contract-invalid`，人工删掉旧标签后重新 preview，
  不要改 Proposal 文档。诊断码是实跑该情形核对的，不是推的。
- 13 个有 Plan 而没有 `todo.md` 的模块中，此前只有 6 个在 Plan 里写了登记说明；其余 7 个补齐，
  分两组各写其真实来源（转单图时原样恢复的 initiative 计划 / 既有能力的一次性人工登记）。
  完成判据未变，`verify-artifacts` 仍报同样的 13 个模块。
- `hosted_ticket_action.py`（CLI）与 `hosted_ticket_actions.py`（库）在各自 docstring 里互相点明分工。
  没有重命名：`docs/reports/` 的历史审计按行号引用后者，改名会让那些记录指向不存在的文件。
- 新增 `docs/releases/v0.41.0-write-paths.json`：v0.41.0 的三条写入能力（Proposal 收尾、Proposal 的
  Local 后端、项目级默认事项后端）当时没有留下任何证据记录，现补记为三条 `not-verified` 并写明原因。
  按 `docs/releases/README.md` 的约定这是**新增**一份未验证记录，不反向改写已发布的四份。

## [0.41.0] - 2026-10-05

### 修复

- **可靠性：一次偶发的只读探测失败，要靠重跑写命令才能绕过。** `proposal_publication.fixed_snapshot()`
  用两次 git 网络往返把远端默认分支 tip 钉住（`ls-remote` 观察 + 临时 bare 仓库 `fetch` 核对），任一次
  抖动就整体失败，而且全链路没有任何地方重试。一次 `proposal_closeout close` 要跑三段互不相干的快照、
  共 6 次网络往返；2026-10-04 对真实远端实测：机器空闲时单段成功率 9/10，三段串起来约 0.73；本机有并发
  git 活动时更差 —— 关掉一条真实事项用了 8 次 `close --confirm`，另两条分别 3 次和 2 次。每次失败都是安全
  的（什么都没写），但读不到却要人重跑**写**命令，而且每次重跑把 6 次往返全部重做。现在探测失败在
  `fixed_snapshot` 内部有界重试（3 次，退避 0.2s 递增）：`_head` 读不到、`fetch` 失败、`rev-parse
  FETCH_HEAD` 失败。**tip 真的动了永不重试** —— 两次都成功的读取一旦不一致（重新观察到不同的 head，
  或 `FETCH_HEAD` 不是观察时的 tip），立刻失败，绝不把更新的 tip 当成新快照；把这一条弄反会把安全属性
  变成竞态，所以它在代码里写明并有正反回归钉住。

- **诊断：探测失败与 tip 真的移动共用同一句话。** 上面那两件事原先都报
  `remote default branch moved or fetch failed`，调用方分不出「重试即可」和「真的有人在推」。现在
  `remote default branch is unavailable`（`_head` 读不到）、`remote default branch fetch failed`
  （fetch / rev-parse 读不到，可重试）、`remote default branch moved between observation and fetch`
  （真的移动，不可重试）各自独立，`read_published` 与 `read_published_pool` 原样透传，
  `proposal_submit` 直接报给用户。

- **诊断：晋级证明把快照探测失败和 tip 真的移动都报成 `promotion-unknown`。** `proposal_promotion_proof`
  的 `as_json` / `preflight_as_json` 只透传 kebab 码形态的诊断，散文原因会被归一化掉，而 `prove` 自己那段
  快照的 `failure` 连传都没传。于是 `--prove` 和 preflight 对「重跑即可」和「有人在推」给的是同一个码。
  现在 `proposal_publication.PROBE_CODES` / `probe_code()` 把四种快照失败映射成稳定码 ——
  `snapshot-head-unavailable`、`snapshot-fetch-failed`、`snapshot-tip-moved`、
  `snapshot-temp-repo-failed` —— 三个入口（`prove` 自己的快照、`prove_from_remote` 与 `_preflight`
  读 pool 的那段）都带上。认不出的诊断仍返回 `None`，保留调用方原来的 `proposal-pool-<state>` /
  `promotion-<state>` 折叠，绝不把别的错误装成快照判决。远端不可达现在报 `snapshot-head-unavailable`
  而不是折叠后的 `proposal-pool-unknown`。

- **诊断：把「探测读不到」说成了「这条 Proposal 不能关闭」。** `closeout_decision` 把 proof 的
  `unknown`（探测读不到）与 `not-promoted` / `stale` / `invalid` / `not-accepted`（读到了，不成立）
  一起映射到 `not-eligible`。`not-eligible` 读起来是对 Proposal 的判决，于是读者去查一份从没动过的
  文档，而真正该做的是重试。诊断本该区分两者，但 `prove()` 的四条 `unknown` 路径（快照取不到、
  `rev-list` 空、读不到第一父提交、publication 非 published）**根本不带诊断**，closeout 于是补成
  `promotion-not-proved`——state 和 diagnostic 两格都在指责 Proposal，探测失败完全不出现在输出里。
  2026-10-04 收尾真实事项时踩到：八次 `close --confirm` 里三次报 `not-eligible`，实际原因是偶发的
  `remote default branch moved or fetch failed`。现在 proof 的 `unknown` 映射到 state `unknown`
  并透传 proof 自己的诊断（没有时用 `promotion-unknown`），`not-eligible` 只留给读到了而不成立的那几种
  与 `stage-not-closeable`。这与同一次发布里 `build_preview` / `_close_locked` 对 publication 探测
  失败的处理同形，也是本仓库「探测失败必须降级」的不变量。
  **这是契约变更，不只是修 bug**：`unknown` 与 `not-eligible` 都写在
  `references/proposal-closeout.md` 与命令文档的结果表里，两处都已更新；`closeout_decision` 的签名
  不变（仍不含 project/root/provider）。写入行为一字未改——两种 state 都什么都不写。
  正反两向都有测试锁死：探测失败不得报 `not-eligible`，真正不成立的 proof 仍须报。六个变异全红，
  含「每个非 proved 都变成 unknown」这一过度修正。
- **诊断：把探测失败说成了「Proposal 的 revision 变了」。** `proposal_closeout` 的 `_close_locked`
  把三件事塌缩成同一个 `preview-stale` + `proposal-revision-changed`：快照探测读不到、Proposal 不在或
  不合法、revision 真的变了。只有最后一种跟 revision 有关。一次偶发的 `git fetch` 失败因此会让人
  去 diff 一份从没变过的 Proposal 文档（2026-10-04 实际踩到）。这违反本仓库「探测失败必须降级，
  不能把环境故障说成链路断裂」的不变量。现在三者各有诊断：探测失败是 `unknown` 并带上探测自己的
  原因，`absent` / `invalid` 各有其码，`proposal-revision-changed` 只在 revision 真的变了时出现。
  `build_preview` 原先只回 `{"state": "unknown"}`、把原因整个丢掉，现在同样带上。

- **回归：GitHub Proposal tracker 只读整条链路失效。** `proposal_tracker_read` 的 `CLOSED_STATES`
  用 REST API 的小写 `open`/`closed` 建表，但同文件 `_github_page` 走的是
  `gh issue list --json state`，它返回 `OPEN`/`CLOSED`。查不到即判 `tracker issue response is
  malformed`，于是 `proposal-review`、`proposal-promotion-proof`、`proposal-closeout` 在 GitHub 上
  全部不可用。该表随 `closed` 字段一并引入，所以这是从能用变成不能用。现在 GitHub 的 `state` 在查表前
  规范化大小写，两种拼写都接受，未知值仍然是「读不到」而不是默认当作 open。GitLab 不动：`glab api`
  返回 REST 拼写，放宽一个没有实测过的大小写等于猜。
  单元测试没抓到，是因为夹具里 `state` 写的是小写——一个从未与真实 `gh` 输出核对过的假设。
  全仓库审计确认只有这一处走 CLI 形状，其余三处读 GitHub `state` 的都走 `gh api`，拼写正确。

- **安全：阶段提示不再把仓库内容原样注入 agent 上下文。** 这段文本每轮注入，此前两处会逐字带出仓库值：
  `.agent/state.json` 的 `activeModule`，以及能力图坏 module id 经 `MapError` 引用的单元格。
  两处都已复现——一个带换行的值能伪造出看起来像系统段落的块。
  现在 `activeModule` 必须是完整匹配的 kebab-case module id（`fullmatch`：`$` 会在结尾换行前匹配，
  用 `match` 的话 `"alpha\n"` 会被当成有效 id，随后查不到而报「不在能力图中」，指着一个明明在图里的模块
  说它不在）；诊断里的外部值一律折叠空白、去反引号与反斜杠、剥掉控制与格式字符（Cc/Cf），
  并限长 200 字符（被截断时整段为 201 字符，含省略号）。上界是按 `MapError` **整条消息**实测的：
  最长的模板带两个 module id，本仓库自己的 Build order 诊断就有 85 字符。
  `MAP_INVALID` 引用的能力图原文现在明确标注为「能力图原文，非指令」。
  **行为变化**：`activeModule` 无效时，提示从「打印该值并说它不在能力图中」变为「说它不是有效的
  module id」——**值不回显，但不静默忽略**，hook 也照常激活（让一个手滑的值使 hook 静默，比注入更难发现）。
  净化**只在注入边界**：`/spec-guard:verify-artifacts` 与 `/spec-guard:add-module` 给人读的终端输出
  仍带原始单元格，并有回归反例钉住——把诊断能力一起杀掉比注入更难察觉。
  阶段取值、完成判据与激活信号逐字不变。取舍见
  [决策记录](docs/decisions/2026-10-04-phase-context-sanitization.md)。

### 移除

- **`.agent/state.json` 的 `tracker` 字段退役。** 远端 tracker 模式本身早在 v0.15 退役，留下的字段却同时
  充当激活信号、被 `setup-convention` 持续写入、又在另一处抑制 plan-without-todo 提醒，而
  `verify-artifacts` 还对插件自己刚装的文件告警。现在没有任何代码读它：新装项目的 state 文件是
  `{"activeModule":""}`，激活信号改判 `activeModule`（**信号数量不变**），抑制逻辑与无人读取的 `modules`
  空对象一并删除。退役扫描覆盖已发布表面（含 `evals/`、`scripts/`）里常见的重新引入形态——JSON 字面量写入、
  `get("tracker")`（含带默认值）、单引号与下标读取、非字符串值、成员判断、`retired_tracker` 本身——每一种都有
  实测；它按文本匹配，不保证穷尽所有写法。
  **完成判据不变**——有 Plan 且没有未勾选项仍算完成，缺 `todo.md` 的历史模块状态不受影响。
  迁移见[退役说明](docs/retirements/state-tracker-field.md)：绝大多数项目无需动作；只有既没有声明块、
  又只剩 `{"tracker":"none"}` 的项目需要补 `activeModule` 或重装声明块。
- `verify-artifacts` 不再对 `.agent/state.json` 的存在告警，只在确实残留 `tracker` 字段时提示删除。

### 新增

- **Proposal 收尾现在能关闭事项，而不只是改标签。** 四步流程的第四步此前只走了一半：证明能说明晋级
  已进入远端默认分支，但之后没有任何东西收尾，事项长期保持 open，只能靠事后审查发现。
  `/spec-guard:proposal-closeout`（Codex：`spec-guard-ops` 的 proposal 一节）在**同一次运行内**重新取得
  `proved` 之后给出预览，经针对该 Proposal 的明确授权，写一条带稳定标记的收尾记录、把阶段改成
  `proposal-stage:promoted`、关闭事项并读回这三项。
  关闭只说明**设计决定已落地**，不代表模块已交付——收尾记录本身写明了这一点，判据也绝不读模块 stage
  或 todo（有 Plan 无 `todo.md` 的模块按已完成计，刚晋级的模块因此一定「看起来完成了」）。
  只读的 `proposal-promotion-proof` 没有获得任何写入开关，相对发布基线零字节改动。
- **Proposal 的讨论与阶段可以落在本地事项账本。** `local` 与 `github`、`gitlab` 共用同一个纯状态机、
  同一套 `proposal-stage:*` 取值和同一个身份判定，只有适配器不同；`proposal-submit` 与
  `add-module --proposal` 同步支持 `--platform local`，且完成后的草稿与托管路径**逐字相同**。
  因此一个有 Git 远端、但没有可用托管 Issues 的项目也能走完 Proposal。
  **共享事实的来源没有放宽**：baseline 仍然只来自远端默认分支，没有 Git 远端的项目不支持 Proposal。
- **Proposal 事项读取新增开闭状态与三个诊断短码。** 此前 `gh issue list` 只取 number/body/labels，
  连「已关闭」都表达不出来；缺这个字段现在是 `unknown`，**不默认当作 open**。`invalid` 拆出
  `tracker-marker-ambiguous`、`tracker-marker-foreign-container`、`tracker-legacy-marker`，
  调用方得以分别处置而不必去匹配散文诊断。
- **项目级默认事项后端。** `/spec-guard:tracker-default`（Codex：`spec-guard-ops` 的 tracker default 一节）
  查看或按明确确认设置 `.agent/tracker.json` 的 `defaultBackend`（`local`／`github`／`gitlab`）与精确目标，
  省去为一个几个月不变的选择逐次手打参数。它**只预填预览**：预览仍完整显示后端、精确目标与来源，每次外部
  写入仍逐次授权；它不改变已有事项的绑定（只影响此后新建的事项），不是激活信号，也不决定能力图、Proposal
  基线或 Spec/Plan/todo 等共享事实。文档不可用时报 `invalid` 并带稳定诊断码，**绝不降级为「没配过」**。
  设计与取舍见[决策记录](docs/decisions/2026-10-04-tracker-backend-default.md)，它修订了
  `spec/hosted-ticket-workflow.md`「不新增项目级 Tracker 配置」一条。

## [0.40.0] - 2026-10-04

### 变更

- **同机协作只保留 native bridge。** 会话委派、日常邮箱和跨宿主路由不再选择或回退到旧传输；native
  不可用时明确停止。已删除旧守护进程、HTTP／令牌适配器、选择器以及切换和回退工具，保留历史报告与用户
  私有数据库，不自动修改全局 Claude 或 Codex 配置。升级边界见
  [兼容协作传输退役说明](docs/retirements/xats-collaboration-transport.md)。
- **A10 退役门槛按单机单用户现实收口。** 一台 Mac 的双向收发、重复空闲唤醒、native-only 回归和无阻断
  P1/P2 成为当前发布前证据；旧的双版本等待、revision 升级前置和回退演练不再阻止旧传输退役。

### 修复

- **受控会话在宿主边界状态下安全收口。** Claude background 恢复会在最终判断前等待可观察状态稳定，避免把
  短暂缺席误判成最终结果；Codex app-server 明确拒绝请求时返回可诊断的 held 状态，不再落成 unknown 或崩溃。
  这些修复已随 v0.40.0 发布，原发布标签不因本条发布后补记而改写。

## [0.39.0] - 2026-10-04

### 变更

- **A10 native 转正改为单 Mac、多版本实机门槛。** 连续两个发布版本均只需在一台本机 Mac 完成收发、空闲唤醒与回退，不再要求第二台 Mac；上游 revision 升级复验、无开放 native P1/P2、Proposal 人工接受及 XATS 默认状态均不变。GitHub-hosted macOS CI 可补充源码兼容性，但不能替代带真实登录态和目标会话的宿主验收。

### 新增

- **同机 Claude Code／Codex 会话使用统一的双向路由。** 用户按宿主、会话名称和项目描述即可发现并联系目标；Claude 同宿主复用 `ListAgents`／`SendMessage` 和 reply address，Codex 同宿主复用 App task/thread、turn 与 wait/read，跨宿主继续走当前唯一选择的持久 bridge。目录标明 `[Claude Code]`／`[Codex]` 与 `native-visible`／`bridge-joined`；同宿主原生能力不可用时，只有授权有效、bridge ready 且两端唯一加入才显式 fallback，不双写正文。
- **会话通信授权可在流畅度和范围之间明确选择。** 联系既有会话复用当前 task 授权；新建会话默认一次 task，也可由用户选择固定数量 batch 或当前 session。扩项目、扩权、超额、过期和有后果的外部操作仍停止；消息和回复不授予开发权限。

### 修复

- **Claude background 委派能收到首轮 prompt，并可继续真实的 `blocked/idle` 会话。** 创建命令在可变长 `--tools` 后加入参数终止符，避免 prompt 被解析成工具名；第二轮把 Claude Code 2.1.288 的 `blocked/idle` 作为可精确 stop 后恢复的空闲状态，停止后的 `done/null/null` 条目可读回为 `done`。真实 Codex→Claude 双轮、safe-review 写入拒绝与精确停止已通过。
- **授权会话委派把目标结果精确回传给发起会话。** 控制器只接受当前 origin session 唯一绑定的 mailbox 身份，为每轮生成独立 route，并只核对发件人、收件人和 thread/subject 元数据；同步最终回复经路径和内部 ID 脱敏后显示。Claude Code 与 Codex 两个方向的最小真实回传均已通过。
- **同名委派会话可按公开短编号精确操作。** `continue`、`status`、`cancel` 接受列表返回的 6 位 `--disambiguator`；省略短编号时仍拒绝猜测。两个真实同名 Codex 会话已分别按短编号停止。

### 已知限制

- **授权会话委派的候选验收不等于 A10 native 转正。** 2026-10-04 的本机验收已覆盖双向创建、自注册、两轮继续、结果回传、同名消歧和取消，但没有覆盖 XATS 或跨机器；v0.39.0 发布后仍须在安装版上完成单 Mac 的收发、空闲唤醒和回退，才能记作 A10 的 R1，且不据此删除 XATS。
- **统一会话路由只声明已证明的同机语义。** Claude Code 2.1.288 的原生 peer 双向两轮和 Codex App 0.160.0 的同一 task 两轮 wait/read 已通过；Codex 目标 task 主动跨 task 发送仍需该发送 task 的直接人类授权。受控 bridge fallback 的前台双向两轮已通过，但一次 Claude `--background` 临时 MCP 探针因工具未挂载记为环境不可用；XATS 未重复实机验收。

## [0.38.3] - 2026-10-03

### 修复

- **本地事项回复指引禁止回显完整内部 ID。** Claude 的 ticket 命令与共用 skill 明确要求面向用户显示已读取的标题和短编号；完整内部 ID 仅用于写工具参数。契约测试覆盖两处指引，候选源码已通过隔离合成 Claude Code MCP 回复验证；真实账本的已安装宿主回复仍待验收。

## [0.38.2] - 2026-10-03

### 修复

- **拆除项目约定先展示预览。** Claude 的 `/spec-guard:teardown-convention` 先运行 `--dry-run` 并显示将删除的内容；预览失败时停止，实际拆除须在用户看到预览后明确确认。显式传入 `--dry-run` 时只预览。
- **产物校验不再把汇总脚本失败显示成零警告。** 有 Plan 却没有 `todo.md` 的二次汇总运行失败时，`verify-artifacts` 明确提示该项未验证；回归测试确认目标汇总路径执行过且失败会被报告。

## [0.38.1] - 2026-10-03

### 修复

- **托管日常事项评论在 Issue 范围变化后停止使用旧预览。** 预览绑定 Issue 的标题与正文；发布前若内容改变，要求重新核对并预览。已经发布的评论仍可按稳定标记找回，避免不确定响应后重复发送。
- **关闭结果只表述已读回的远端状态。** `verifiedFact` 明确为 `remote-issue-closed`；CI 与验收是否通过仍须在关闭前按真实证据核对，不能由关闭命令的 `verified` 推断。

## [0.38.0] - 2026-10-02

### 新增

- **GitHub/GitLab 普通 Issue 成为显式、按需的日常事项路径。** `hosted-ticket-workflow` 先完整分页查重并复核同根因候选，再以精确目标、可见性、脱敏内容和 digest 取得逐次授权；创建、评论和关闭都保存意图并读回稳定标记，结果未知时不盲目重发。PR/MR 合并后逐项核对覆盖范围、合并提交与真实 CI／验收证据，再记录结论和关闭；Local 事项继续走本地账本，Proposal 生命周期保持只读。
- **项目级审查在有限批次后明确交接缺陷。** 两端项目约定和共享检查点要求报告审查范围、进度、发现项证据与下一停点；审查完成后的“继续”进入查重、事项入账或已预告的修复步骤，不重新泛扫，也不把发现问题冒充为已经解决。

### 变更

- **Local 事项与 GitHub PR 的交付收尾连成一条链。** 已完成工作默认提交可评审 PR；合并后读回 PR、验证证据和 Local 事项，再记录交付结论并按授权关闭，避免代码已进入 GitHub 而本地事项长期悬空。
- **已退役的 Proposal 模块移出当前能力图。** 历史 Spec 与 Plan 保留在 `docs/retirements/`，当前能力图只描述仍受支持的能力。

### 修复

- **审查评估与 Codex smoke 不再接受错误归因。** namespace 评估要求对照基线，宿主 smoke 绑定匹配的会话记录并拒绝模型回显；仓库校验忽略嵌套 Git checkout，避免把外部工作区内容算作当前插件结果。
- **Local 状态与用户回复更完整。** 禁用状态会保留到显式恢复，缺少 `todo.md` 的计数和建议与实际阶段一致，事项回复包含标题，归档检查明确只覆盖本机存储。

## [0.37.0] - 2026-10-01

### 新增

- **移动项目后可显式重绑定 Local 交接日志。** `journal-bind-preview` 只读核对旧分区、Local 历史和旧路径或归档证据；人工确认后 `journal-bind` 原子安装私有指针，发布与归档继续使用原始映射及锁。再次移动沿同一绑定链，循环、断链或额外候选会停止。绑定归档增加可核验的 v2 来源记录，旧 v1 仍可验证与恢复；真实用户日志尚未执行重绑定。
- **本地事项账本增加只读的 `storage-check`。** 检查 Epiq 用户级数据根目录的类型、所有者与 POSIX 权限，报告宽权限、不可用或不确定状态；不读取事项内容，不修改目录、宿主配置或原有 `status` 判据。另有只读 `storage-protect` 预览；获明确授权并加 `--confirm-protect` 后只把符合安全条件的根目录收紧至 0700，不递归改动账本。新生成的宿主 MCP 命令与插件初始化子进程使用 umask 077，首次创建目录默认私有；现有宿主条目不自动迁移。

### 变更

- **Local 事项可离线归档、隔离证明和显式恢复，并可逐项预览 GitHub/GitLab 交接。** 固定 Epiq 1.11.0 的原始事件、待提交文件与媒体按字节校验；真实恢复只进入空 Git 仓库和独立 Epiq 目录。托管交接先生成私有预览，再凭精确目标授权发布，写前记意图、写后按稳定标记读回；响应丢失或人工改动时停止盲目重试。合成事项已在 GitHub 与 GitLab 读回验证；真实账本未迁移，附件尚无法证明目标原字节与权限时保持 `partial`。
- **本地事项账本 `status --format text` 在 `conflict` 时写出占用者。** 除状态行外再打印状态 worktree 路径、占用仓库路径，以及处理办法所在的参考文档；此前这些只出现在 `--format json` 里。
- **Local 事项在开发前受理，并保留变更与关闭证据。** 日常入口先检查状态 worktree，再查重和绑定事项 ID；实质变更先留决定评论，验证通过并获关闭授权后读回状态。受管路径缺失而状态分支在别处检出或不存在时报告 `unknown`，不把它当作空账本；不安全的项目 ID 和受管路径符号链接也被拒绝或标为未知。完整归档与显式迁移仍按独立 Proposal 推进。

## [0.36.0] - 2026-09-30

### 新增

- **阶段提示在 `DONE`／`MODULE_DONE` 时指出未合并的分支提交。** 当前分支有提交不在本地已知的远端默认分支（`refs/remotes/origin/HEAD`，缺省时依次回退 `origin/main`、`origin/master`）里时，追加一行 `This branch has N commit(s) not yet in \`origin/main\` (as last fetched).`，并把建议改为先推送、合并这些提交，再按原建议插入新模块（`MODULE_DONE` 时在原建议前加同一句）。只读且不联网：不执行 `git fetch`，比较的是本地跟踪引用，可能过时；没有远端、没有默认分支引用、分离 HEAD 或 `git` 调用失败时不提示。其余阶段与没有未合并提交时的输出逐字不变，`module_state`／`project_stage` 与 `verify-artifacts` 的判据不变。
- **本地事项账本 `status` 报告状态 worktree 被另一个仓库占用。** Epiq 把状态 worktree 固定在 `<EPIQ_GLOBAL_DIR 或 ~/.epiq-global>/worktrees/<projectId>`，两个仓库共用 `projectId`（如仓库副本）时，后到的仓库每次调用都以 `already exists` 失败。项目已初始化时，`status` 现在带 `project.stateWorktree`（`absent`／`owned`／`foreign`／`unknown`）；`foreign` 时顶层 `state` 为 `conflict`、`diagnostic` 为 `ledger-state-worktree-foreign`、退出码 1，并给出占用仓库路径。其余情况的顶层状态与退出码不变；只读，不移动或删除任何 worktree。处理办法见运行时参考文档与仓库副本迁移记录。

## [0.35.0] - 2026-09-30

### 变更

- **晋级证明被拒时给出具体原因。** `/spec-guard:proposal-promotion-proof` 在晋级提交里的行与 Proposal 声明不符时返回 `promotion-row-mismatch`，并带 `promotionCommit` 与 `mismatchedFields`（`responsibility`、`dependsOn`、`position` 的子集，按此顺序）；行相符但晋级提交还改动了其他模块行或顺序时返回 `promotion-other-rows-changed` 与 `promotionCommit`。`state` 仍为 `invalid`，其余 `invalid` 分支与成功路径的输出不变；`_matches` 改为基于同一个不符字段函数，判断不会分叉。
- **`add-module` 允许在 `spec/<id>.md` 已存在时插入能力图。** 先写 Spec 再插入不再被“已存在，拒绝覆盖”卡住（命令本来就从不写 Spec 文件）。预览与 `--confirm` 的输出会追加一行提示：该模块插入后阶段为 `NEEDS_PLAN`（视为已评审），Spec 尚未评审时应先评审再确认；`--proposal` 路径同样适用。其余校验与写入范围（只写 `spec/CAPABILITY-MAP.md`）不变，Spec 不存在时输出逐字不变。

## [0.34.0] - 2026-09-30

### 新增

- **`/spec-guard:proposal-submit --draft spec/proposals/<id>.md --platform <github|gitlab>`：补全并校验 Proposal 草稿。** agent 按模板写好草稿（基线一节可省略、revision 可为 64 个 `0`），命令从远端默认分支的固定快照生成基线一节并重算 revision，用 `parse_proposal` 与 `validate_proposal` 校验；草稿修改后重跑即重算 revision。草稿路径必须是 `spec/proposals/<id>.md`；远端另一个文件声明同一 id 时拒绝，同一路径已发布则视为修订并提示。先预览，加 `--confirm` 才写回，且只写这一份草稿。最后打印开 Issue 的现成命令（标签 `proposal`、`proposal-stage:published`），命令本身不执行任何远端操作。Codex 的 `spec-guard-ops` 同步提供该入口。

### 修复

- **读取远端 Proposal 快照不再偶发“Directory not empty”。** 快照用的临时裸仓库在 `git fetch` 时关闭自动维护：此前 fetch 返回后会在后台拉起 `git maintenance run --auto --detach`，它可能在临时目录被删除时仍往里写文件，导致 Proposal 评审、预检、晋级与证明偶发 `写入失败: [Errno 39]`。

### 变更

- **Proposal 文档改写为四步（提交、接受、晋级、收尾）。** `docs/workflow.md`、README 与概念文档同步；删除手工计算 revision 的片段，`references/proposal-contract.md` 增加可复制的草稿模板；发版流程不再快进 `integration/mainline`。
- **上游兼容基线更新至 agent-skills 0.6.11（`2686b62`）。** 按 [上游分析](docs/upstream-analysis.md) 的核对清单逐条复核：spec 查找路径、Task List Target、tracker 激活条件均未变，五个缺口仍成立；上游新增的 `/constraints` 与 `constraint-driven-development`、「不覆盖未完成 plan」止损、外部 spec 约定条款均与 spec-guard 不冲突。上游 0.6.10 起不再注册 SessionStart hook，spec-guard 不依赖它。最低上游版本仍为 `5a5ea45`，无需迁移。

## [0.33.0] - 2026-09-30

### 新增

- **`add-module --proposal <id> --platform <github|gitlab> --target <target>`：从已接受的 Proposal 晋级。** id、职责、依赖与锚点全部取自远端已发布的 Proposal，与 `--id`／`--responsibility`／`--depends-on`／`--anchor` 同用即报错；命令内嵌晋级预检（非 `ready` 时原样报告 state 与 diagnostic 并停下），要求本地 `spec/CAPABILITY-MAP.md` 与 `baseCommit` 上的能力图逐字相同（否则提示 `git switch -c <晋级分支> <baseCommit>`），并用证明所用的匹配器自检写入结果，例如锚点位于 Build order 并行段中、写入后无法被证明时直接拒绝。先预览，再加 `--confirm` 写入，只改 `spec/CAPABILITY-MAP.md`，不建分支、不提交、不改标签。不带 `--proposal` 时行为与输出不变；`/spec-guard:proposal-promotion-preflight` 保留为只读预览，Codex 的 `spec-guard-ops` 同步提供该入口。

## [0.32.0] - 2026-09-30

### 移除

- **Proposal 主链裁决层整体删除。** 命令 `/spec-guard:proposal-mainline-candidates`、`/spec-guard:proposal-mainline-review`，hook `proposal_mainline_review.py`、`proposal_boundary_guidance.py` 及其参考文档，以及主链策略文件、验收记录（attestation）、`--authority-id` / `--boundary` / `--current-module-id`、受保护的 `integration/mainline` 分支这些要求都不再存在，也不设过渡版本。说明与迁移见[退役说明](docs/retirements/proposal-mainline-review.md)：已在 accepted 阶段的 Proposal 确认 Issue 标签为 `proposal-stage:accepted` 后直接跑预检；已有的策略文件与验收记录可保留或自行删除，插件不再读取（`scripts/check-acceptance-immutable.py` 仍保护已有验收记录）；原先在模块边界用 mainline-candidates 看候选的，改用 `/spec-guard:proposal-review` 逐个查看。

### 变更

- **接受只看 Issue 标签与评审新鲜度。** 已发布的 v2 Proposal 加上 Issue 标签 `proposal-stage:accepted`，且评审新鲜（基线未漂移、模块还不在能力图中、依赖齐全、锚点有效）即为接受；v1 仍返回 `legacy-revision-required`。预检不再读取主链策略与验收记录，基线漂移时返回 `stale` 与评审的诊断（如 `proposal-baseline-drifted`），通过时 `ready` 并给出 `baseCommit`。`skippedProposals` 保持不变。
- **晋级证明从基线起算，收尾可重复执行。** 证明接受 Issue 阶段 `accepted` 或 `promoted`，从 Proposal 的基线提交起沿远端默认分支的 first-parent 找到第一个纳入该模块的提交，核对该行与声明一致且没有其他模块行被改动，并在其父提交的能力图上判断新鲜度。不再要求该提交同时带 Spec 与 Plan（PR 合并提交可带其他文件）。`reviewCommit` 现在是晋级提交的父提交；新增状态 `stale`（诊断缺省为 `promotion-stale`）。
- **Proposal 池不再读取主链策略与验收记录。** 每个 publication 的 `review_commit` 一律是观察到的远端默认分支提交。

## [0.31.0] - 2026-09-29

### 修复

- **已晋级 Proposal 的基线失效，不再让整个 Proposal 池失效。** 读取 Proposal 池时，若某个 Proposal 能解析、其 `Module id` 已在远端默认分支的能力图里（已晋级），且基线检查（远端与默认分支不符、基线提交不在默认分支上或其基线能力图缺失）或校验失败，就只把它排除，而不是让整个池 `invalid`；典型成因是仓库迁移后，早已晋级的历史 Proposal 的基线提交不复存在。解析失败、尚未晋级的 Proposal 出错、重复 id、能力图缺失或无效、池超出大小上限仍使整个池失效；健康的已晋级 Proposal 留在池中，验收记录与策略摘要不受影响。被排除的 Proposal 按“不在池中”处理：预检 `absent` / `publication-absent`、证明 `absent`、主链决策 `invalid` / `proposal-not-published`。单个评审（`/spec-guard:proposal-review`）仍如实报告其为 `invalid`，可据此查看完整原因。

### 变更

- **晋级预检／证明与主链候选／决策的 JSON 在有 Proposal 被排除时新增 `skippedProposals`。** 形如 `[{"proposalId": ..., "diagnostic": ...}]`，仅在非空时出现，否则输出与此前逐字节一致。`diagnostic` 只有短码 `proposal-baseline-remote-mismatch`、`proposal-baseline-unavailable`、`proposal-invalid`，不输出原始错误；在主链评审里与既有的 `skipped`（候选跳过原因）是两个独立的键。

## [0.30.0] - 2026-09-29

### 新增

- **有 Plan 却没有 `todo.md` 的模块，在会误导的地方给出提醒。** `activeModule` 指向这样的模块时，阶段行（`MODULE_DONE` / `DONE`）多一行提示它因缺 `todo.md` 而按已完成计，仍有活要做就补 `todo.md`；`verify-artifacts` 多一条汇总警告，列出所有这类模块（最多 10 个），不算失败、退出码不变。完成判据本身不变：有 Plan 且没有未勾选项仍算完成。`.agent/state.json` 里 `tracker` 仍是 `github` 或 `gitlab` 的项目（已退役的远端 tracker 模式，任务当时在远端 Issue 里）两处都不提醒。

## [0.29.0] - 2026-09-29

### 新增

- **显式插队：`/spec-guard:add-module --interrupt`。** 当前模块做到一半又在等外部条件时，可以把新模块插到它前面；预览写明被暂停的模块及进度，并在新模块不会成为当前模块时提示改 `activeModule`。其他模块在并行推进（同样做到一半）时也能插队。
- **阶段行新增 `Paused` 行与回到被暂停模块的提示。** 存在被暂停的模块时，`NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING`、`MODULE_DONE` 都会列出它；插队模块完成后 `MODULE_DONE` 指回它。
- **Proposal 主链评审接受 `--boundary module-interrupt`。** 与 `module-advance` 同样检查，boundary 不进入验收记录；已有验收记录不受影响。不带 `--interrupt` 时行为与此前完全相同。

## [0.28.0] - 2026-09-29

### 变更

- **阶段行新增 `MODULE_DONE`，`DONE` 现在只表示「全部模块已完成」。** 此前当前模块做完而后面还有未完成模块时也会报 `DONE`，与「全部完成」无法区分；现在前者报 `MODULE_DONE`，并指出 Build order 中第一个未完成的模块及其阶段。全部完成但 activeModule 仍指向已完成模块时报 `DONE`，并提示该 activeModule 可清除。把 `DONE` 当作「全部完成」的用法不受影响。

## [0.27.0] - 2026-09-29

### 变更

- **本地事项账本运行时改用 `npm ci` 按插件自带的 lockfile 安装。** 会逐个校验每个依赖的完整性哈希；安装宁可失败，也不会拉取不同的代码。
- **本地事项账本状态新增 `lock` 字段，标明运行时是否按 lockfile 安装。** 旧方式安装的未锁定运行时仍可照常使用；确认后可用 `install --confirm-install --replace-unlocked` 替换（先在临时目录安装并校验，失败则旧运行时不变），替换后请重启会话。

## [0.26.0] - 2026-09-29

### 变更

- **加入协作默认不再绑定唤醒。** 会话以 `wake: null` 登记；只有你在对话里明确要求被唤醒，且会话没有开着自动批准时才绑定唤醒。
- **协作 Claude 启动器不再把 bearer token 放进 Claude 会话的环境变量。** 启动器改为和 `install-claude` 一样经 stdio 代理连接，token 只由代理从 `0600` 文件读取，并仅出现在 `mcp-remote` 子进程环境里。

### 已知限制

- 唤醒默认值由 `collab` skill 的指令约束，并用措辞回归锁定；上游 bridge 服务端自己的 MCP 说明仍描述
  `wake: "auto"`。以前已经绑定唤醒的身份保持不变，可按运行时说明中的退役命令移除。

## [0.25.0] - 2026-09-29

### 新增

- **主链裁决直接给出可复制的验收记录。** 结果为 `accepted-candidate` 时，`/spec-guard:proposal-mainline-review`
  的输出附带 `attestation`（七个字段，`policyDigest` 已算好）和 `attestationPath`（应写入的路径）。命令仍不写任何
  文件；字段、摘要算法和"合入默认分支后不得修改"的规则见 `references/proposal-mainline-review.md`。
- **晋级证明新增 `not-promoted` 状态。** 晋级分支还没合并时，`--prove` 返回 `not-promoted`（诊断
  `promotion-not-found`），不再和"晋级内容违反声明"一样报 `invalid`。晋级提交现在也可以额外带
  `tasks/<id>/todo.md`（不强制）。
- **Codex 补上 teardown 与历史补正入口。** `spec-guard-ops` 新增 teardown 一节（先 `--dry-run` 预览，确认后才执行），
  history 一节补上 `correct --confirm`；`local-ticket-ledger-ops` 补上账本适配器的 `install-codex` /
  `install-claude` 安装命令。此前 `docs/workflow.md` 声称 Codex 能移除约定，但 skill 里没有这一节。

### 变更

- **晋级预检与证明的 `diagnostic` 改为透传具体原因。** 以前一律是 `promotion-preflight-<state>` /
  `promotion-<state>`，缺 Issue 和缺 Proposal 看起来一样；现在是下层给出的诊断，例如 `tracker-absent`、
  `publication-absent`、`proposal-stale`、`acceptance-attestation-invalid`、`proposal-pool-<state>`。`state` 取值
  不变；只有没有具体原因时才退回旧字符串。**按旧诊断字符串匹配的脚本需要更新。**

### 修复

- **macOS 自带的 Python 3.9 下阶段提示不再是 `UNKNOWN`。** 15 个 hook 模块在类型注解里用了 3.10 才支持的
  `X | None`，在 `/usr/bin/python3`（3.9）下有 18 个模块一导入就失败：阶段提示每轮都是 `UNKNOWN`，
  `/spec-guard:add-module`、协作信箱与本地事项账本的脚本也无法运行。README 现在写明需要 Python 3.9 及以上。
- **快速插入不再假成功。** 能力图在真实模块表之前有代码围栏里的示例表时，`/spec-guard:add-module` 会改写示例、
  报告"已写入"，新模块却没进能力图。现在定位时跳过围栏，并断言新模块确实出现在解析结果里；写入后能力图也保留
  原有权限（以前会从 0644 变成 0600）。
- **历史孤立目录检查覆盖三棵树。** `/spec-guard:history-integrity` 的核验以前只在 `spec/history` 下发现未登记目录，
  `tasks/history`、`.agent/history` 下的未登记证据会被判为通过。
- **原生协作切换的归档不再残留 SQLite 临时文件。** 较新的 SQLite（例如 3.43.2）下，归档目录会留下
  `.messages-*.sqlite-shm`；现在连接显式关闭并清理暂存文件的附属文件，日志模式没切到 DELETE 时拒绝归档。只影响
  实验性的原生切换路径。
- **文档与代码对齐。** `commands/phase.md` 的 `DONE` 含义改为与实现一致（报告的是当前模块，新需求默认用
  `/spec-guard:add-module`）；`spec/documentation-verification.md` 不再声称 `/verify-artifacts` 会显示文档核验结果；
  维护者文档不再引用已删除的变异测试脚本，也不再断言 CI 的运行情况。

### 测试

- 新增 `test_python_compat.py`：静态检查注解写法，并在本机有 3.10 以下的系统 Python 时实际导入每个模块。
- 新增 `scripts/check-command-parity.py`：每个命令引用的 `hooks/` 脚本都必须在某个 skill 里有路由。
- 退役扫描覆盖 `plugins/spec-guard/` 下所有非测试文件；两处"不调用旧 bridge"的否定说明按"路径 + 行文字"放行。
- 晋级证明补上依赖不符、`end` 锚点错位、Spec 头部错误三条判据的反例。
- 本地在 Python 3.10.7 与系统 Python 3.9.6 下都跑通 `validate.sh`、phase-guard 与 verify-artifacts 回归。

## [0.24.0] - 2026-09-28

### 新增

- **快速插入新模块：`/spec-guard:add-module`。** 项目做到一半冒出新需求时，在模块检查点把需求上下文交给 agent，
  它提出新模块的 id、职责、依赖和插入位置并说明理由；命令复用现有能力图解析器校验（依赖存在且排在前面、无环、
  id 合法且不重复），并用 `spec-digest.py` 确认 `## 目标`、已有模块行和已有模块在 Build order 中的先后都没被改动；
  预览改动对比，经你确认后只写能力图。当前模块做到一半、或 `spec/<id>.md` 已存在时拒绝，失败时什么都不写。
  写入后新模块若成为当前模块，阶段为 `NEEDS_SPEC`，照常先写并评审 Spec。Codex 经 `spec-guard-ops` 的 add-module
  一节使用。这是新增模块的默认方式；Proposal 九步保留，需要留痕时选用。
- **全部完成时的阶段提示指向快速插入。** 并注明需要留下经过评审的决定记录时用 Proposal。

### 变更

- **Proposal 在使用者项目里是可选的。** 全部模块完成时，阶段提示此前写「Add new work to the map through a
  Proposal」，读起来像必须走 Proposal。现在改为：新增模块时加进能力图并评审；需要留下经过评审的决定记录时，再用
  Proposal。`docs/workflow.md` 写明两种做法各适合什么场景，README 功能表把 Proposal 标为可选。阶段回归新增一例，
  断言新措辞。

## [0.23.3] - 2026-09-28

### 文档

- **自动批准模式下不要绑定唤醒。** 2026-09-28 受控试验：开着自动批准、以 `wake: "auto"` 登记的空闲 Claude Code
  会话，被另一个本机 agent 的消息唤醒后，未经人工确认就执行了消息要求的命令。`collab` skill 与运行时参考新增指引：
  这类会话改用 `wake: null`，被唤醒后只处理只读请求，试验后退役测试身份。

## [0.23.2] - 2026-09-28

### 修复

- **GitLab 上能找到 Proposal Issue 了。** 读取器此前用 marker 调 `search=`，而 GitLab 的搜索匹配不到 HTML 注释里的
  文字，marker 恰好是一行 HTML 注释。2026-09-28 在一台 GitLab 15.3.2 上只读实测：注释内文字 0/6 命中、正文可见文字
  5/6 命中，所以无论 Proposal Issue 是否存在都会报 `absent`。现在 GitLab 与 GitHub 一样分页列出全部 Issue（最多
  1000 个），在本地匹配 marker；读满上限仍未结束报 `unknown`。对同一实例只读复验：分 2 页完整读完 144 个 Issue。

## [0.23.1] - 2026-09-28

### 修复

- **Codex 从仓库子目录启动时，阶段注入不再消失。** Codex 不提供 `CLAUDE_PROJECT_DIR`，并在会话目录里运行 hook；
  `phase-guard.sh` 此前直接用当前目录判断激活，在子目录里找不到根目录的声明块，于是静默。2026-09-28 在真实 Codex
  上复现：根目录注入 `IDLE`，子目录回复 `HOOK_NOT_RUN`。现在没有 `CLAUDE_PROJECT_DIR` 时先用 git 仓库根目录，
  不在仓库里才用当前目录。回归新增三例：子目录注入、无激活信号的仓库子目录静默、非 git 目录退回当前目录。

### 新增

- **已有验收记录不可改写。** 新增 `scripts/check-acceptance-immutable.py`，经 `validate.sh` 与预推送 hook 运行：
  `origin/main` 上已有的 `spec/proposal-acceptances/*.json` 必须逐字节不变，只允许新增。它防意外改写，不证明作者。

### 文档

- **记录 Codex 不加载插件 `commands/`。** 已核实 codex-cli 0.154.0 的插件组件里没有命令；Codex 用户经 `spec-guard-ops`
  等 skill 使用。写入 `docs/maintainer-workflow.md` 的 Codex 一节。
- **主链评审分支的同步方式。** 两个主链命令说明遇到 `mainline-review-commit-not-ancestor` 时先把主链分支快进到远端默认
  分支；发布流程加入“发布后快进 `integration/mainline`”。本仓库的 `integration/mainline` 已从落后 `main` 107 个提交快进
  到一致，并加了分支保护（禁止 force push 与删除）。
- **定下 XATS 协作传输的日落条件。** native 须先经 Proposal 转为默认；提出该 Proposal 的门槛是连续两个发布版本在
  至少两台主机上实机验收通过、升级一次固定上游 revision 后唤醒仍有效、没有未关闭的 native P1/P2。转正后 XATS 留
  一个 minor 过渡期再删除，保留归档读取与卸载命令。见 `docs/decisions/2026-09-28-xats-sunset.md`。本次不改变任何行为。

## [0.23.0] - 2026-09-28

### 破坏性变更

- **裁剪能力历史里只服务于 initiative 轮换的部分。** 整个插件改用一张能力图后，账本只保存已归档的旧 initiative，
  不再追加生命周期事件。删除 `capability-history.py` 的 `ensure`、`append`、`checkpoint`、`active`、
  `verify-checkpoint`，以及自 `55278e9` 起就没有调用方的 `artifact_history.py`。保留 `validate`、`status`、
  `verify`、`audit`、`correct --confirm`，以及迁移导入要用的 `create`。已有账本的格式不变，核验与审计结果不受影响。

## [0.22.0] - 2026-09-28

### 破坏性变更

- **移除 XATS channel 唤醒实验开关。** 删除 `collaboration_claude.py --enable-channel-wake` 与
  `collaboration_adapters.py claude --include-channel`。它们只在打印的片段和启动器临时配置里生成
  `spec-guard-collaboration-channel` 条目，从未写入持久配置，所以无需清理。Anthropic 的开发通道确认页警告不要用它
  加载下载的 Channel，文档也一直不建议使用，真实 CLI 上从未观察到唤醒。包装器仍拒绝
  `--dangerously-load-development-channels`；Claude CLI 的 tmux 提醒不受影响。

### 修复

- **Codex smoke 认可全角冒号。** 模型复述注入内容时可能写成 `当前阶段：IDLE`，判定此前只匹配半角 `当前阶段:`，会把已执行的
  hook 误判为“无法证明是否执行”。现在两种都算，自检新增全角用例。

### 测试

- **主链验收的 attestation 每个字段都有反例。** 此前只有 `revision` 一个反例，删掉 `reviewCommit` 比对时测试仍全绿。现在
  7 个字段各改错一次，外加多一个字段，都必须判为 `blocked` / `acceptance-attestation-invalid`；逐项删掉 8 处比对，
  测试都会失败。

## [0.21.1] - 2026-09-28

### 修复

- **Codex smoke 不再在用户配置里留下临时目录的信任记录。** `codex exec` 会把运行目录记为受信任项目（实测加 `-c`
  覆盖也照样写入），`evals/codex-plugin-smoke.sh` 删掉临时目录后，`~/.codex/config.toml` 里就多出一条指向不存在目录的
  `[projects."…/tmp.xxxx"]`。现在 smoke 退出时只删除本次新增、且内容只有 `trust_level = "trusted"` 的那张表，原子写回并
  保留文件权限；自检覆盖保留他人条目、带其他键的表不删与权限保持。
- **能力图模板不再引用旧 tracker。** `## 目标` 的注释改为说明它是 Proposal 评审的目标指纹、改写会让已发布的
  Proposal 过期；module id 的定稿说明不再提 `feat/<id>` 分支和 issue 标题。退役扫描新增对模板的检查。

## [0.21.0] - 2026-09-28

### 破坏性变更

- **删除旧 tracker 迁移提示。** `tracker` 为 `github`、`gitlab` 的 `.agent/state.json` 不再触发
  `LEGACY_TRACKER_RETIRED` 提示，改为与其他已启用项目一样报告本地阶段（通常是 `IDLE` 或按模块的阶段）；其中的
  映射仍不被读取。这条提示在 v0.15 退役旧 tracker 时加入，迁移指南原定在下一个 minor 版本删除。

- **退役 Claude Desktop MCPB。** 删除 `manifest.json`、`mcp/claude_desktop_server.mjs` 及其测试、清单检查与文档。它从未
  进入发布流程，本机安装副本停留在 0.7.51。已安装扩展的用户请在 Claude Desktop 的 Settings → Extensions 中卸载；
  阶段与产物检查请改用 Claude Code 的斜杠命令或 Codex 的 `spec-guard-ops`。见
  `docs/retirements/claude-desktop-mcpb.md`。

### 修复

- **XATS 信箱数据库只对本人可读写。** XATS 按调用者的 umask 创建 `messages.sqlite` 及其 `-wal`、`-shm`，
  实测为 0644（所在目录为 0700，因此此前其他用户仍无法进入）。现在 `start` 与 LaunchAgent 使用的 `serve`
  都以 umask 077 启动 XATS，并在启动前把已有的三个文件收紧到 0600；它们若是符号链接则拒绝启动，不跟随链接改权限。
  native 后端的 `bridge.sqlite` 此前已强制 0600，不受影响。

- **hook 入口不再执行项目仓库里的脚本。** `hooks.json` 此前在找不到插件根目录时回退到
  `${CLAUDE_PROJECT_DIR}/.claude/hooks/phase-guard.sh`：任何被打开的仓库只要放一个同名文件，就能让它在每轮提示时
  执行。插件从不向项目写这个文件，Claude Code 提供 `CLAUDE_PLUGIN_ROOT`，Codex CLI 0.154.0 提供 `PLUGIN_ROOT`
  与 `CLAUDE_PLUGIN_ROOT`（2026-09-27 真实 Codex smoke 在不含该文件的临时项目中通过），回退从未被正常路径用到。
  现在只用宿主提供的插件根目录；缺失时注入一条“插件安装或宿主问题”的诊断，而不是静默或改跑项目脚本。
  新增 `test-hook-entry.sh` 直接运行注册的入口命令。

- **检查器覆盖真实调用面。** `check-gh-json-fields.py` 此前只认 `gh <sub> view --json` 命令行写法，而插件里唯一的
  `--json` 调用是 `proposal_tracker_read.py` 中 `gh issue list` 的 Python 参数列表，从未被检查；现在同时检查
  `view`／`list` 与跨行的参数列表写法，并扫描 `plugins/**/*.py`。`check-no-parallel-surface.py` 可传入夹具根目录，
  补了一正两反用例。
- **退役扫描不再假通过。** `test-retire-legacy-tracker-bridge.sh` 改用 `grep` 并区分“无命中”与“扫描出错”：此前缺少
  `rg` 或路径不存在（例如已删除的 `mcp/`）都会被当成无命中。扫描范围加入 `skills/`。
- **`spec-digest.py compute` 出错时退出 1。** 此前读不到或解析不了能力图时仍输出空摘要并返回 0。
- **脚本执行位由校验强制。** 补上 7 个脚本缺失的执行位；`validate.sh` 缺执行位时由警告改为失败。
- **文档与现状对齐。** `CLAUDE.md` 的插件目的改为当前的四项能力；严格串行迁移指南不再引用不存在的
  `/spec-guard:roadmap`、`next`、`deliver`；teardown 的说明不再称 `state.json` 保存 issue 编号映射；
  `history-migration.py` 说明 `import` 会写入；README、`CLAUDE.md` 与维护者流程的验证清单统一为预推送 hook 的三条。

- **setup 与 teardown 不再留下半完成状态。** `setup-convention.sh` 在任何写入之前校验已有声明块，标记重复、缺失或
  顺序错误时拒绝且不建目录、不改文件（此前 `--replace` 只替换第一块，缺 END 时在建好目录后才抛出 traceback）；
  `--replace` 改用受管的 `managed-block.py replace`。setup 与 teardown 都按独占一行识别标记，正文里提到标记不再
  被当作声明块。setup→teardown 往返后指令文件逐字节还原（此前末尾多出一个换行）。`/spec-guard:setup-convention`
  先预览，用户确认后才写入。
- **移除失效的 Claude 协作条目不再超时。** `uninstall-claude` 不再先调用 `claude mcp get`：它会对条目做连接健康
  检查，失效端点实测需 17 秒，超过 10 秒超时后被误报为“无法检查配置”，而这正是最需要移除的情形。现在直接
  运行 `claude mcp remove --scope user`，按其结果区分已移除与本就不存在。
- **Claude 接入遇到同名失效条目时不再超时或误报。** 协作（XATS、native）与本地事项账本的 `install-claude`
  同样不再先调用 `claude mcp get`，直接运行 `claude mcp add`／`add-json`，由 CLI 自己拒绝同名条目并报告
  “already exists”。native 此前在 10 秒超时后误报“无法检查配置”。拒绝规则与 ask 规则仍先于注册写入，
  名称被占用时保留，它们只作用于本服务的工具。
- **协作切换后不再遗留另一套后端。** 新增 XATS 与 native 的 `uninstall-claude`／`uninstall-codex`
  （需 `--confirm-uninstall`）：Claude 经 `claude mcp remove` 移除，Codex 表只有与安装时逐字一致才删除，
  被改过的表拒绝并给出行号。参考文档新增切换与回退检查清单，包括停用 XATS LaunchAgent 与移除旧条目。
- **回退前置条件可以达成。** 新增操作员命令 `native_collaboration_retire.py --name <精确名称> --confirm-retire`，
  经固定版 CLI 以 `--keep-backlog` 退役单个 native 身份；仍有未确认投递时拒绝，不会把未读消息标成已处理。
- **XATS Codex 接入不再崩溃。** `~/.codex/` 已存在而 `config.toml` 不存在时，`install-codex` 不再抛出
  `FileExistsError`。
- **共享检查点规则可达。** `spec-guard-ops` 重新链接 `references/workflow-checkpoints.md`；
  本地约定模板、`/phase` 与 `/verify-artifacts` 让 agent 加载的检查点规则不再指向空内容。
- **Desktop 文档对齐实现。** `docs/claude-desktop.md` 移除已退役的同步预览说明，补充
  `audit_history`，并写明 Desktop 不提供 Proposal、协作与本地事项入口。
- **Desktop 扩展描述。** `manifest.json` 的描述改为只列出实际提供的只读阶段、产物与
  capability history 检查，不再宣称 Proposal 评审与协作能力；Desktop 回归测试守住这一点。
- **账本安装失败不再卡死。** 运行时先装进临时目录、校验通过后才改名到位；npm 失败或包不符时受管目录保持
  `absent`，可直接重试，诊断带 npm 错误输出的最后一行。旧版本失败留下的空目录可被安装接管。
- **Codex 账本配置不再崩溃。** `~/.codex/` 已存在而 `config.toml` 不存在时，`install-codex` 不再抛出
  `FileExistsError`；文件系统错误统一报告为可读诊断。

### 新增

- **Proposal 评审与晋级证明入口。** 新增 `/spec-guard:proposal-review`（任何分支只读查看单个 Proposal 的
  新鲜度与 Issue 阶段）和 `/spec-guard:proposal-promotion-proof`（晋级合并后，从新鲜远端事实重新确认接受，
  再证明 module 按声明纳入能力图）。此前这两步只有库函数，README 承诺的合并后证明没有任何入口。
  Codex 的 `spec-guard-ops` 新增 proposal 一节，覆盖评审、主链候选与裁决、预检和证明；共享检查点规则补充
  模块交付或推进时可用的 Proposal 命令。

### 变更

- **远端默认分支快照只有一份实现。** `read_published`、`read_published_pool` 与 `prove` 此前各自复制了
  “取远端 → `ls-remote` → 临时 bare 仓库 → fetch → 核对 tip”的流程，现在共用 `proposal_publication.fixed_snapshot()`；
  诊断文字与状态不变。`publication` 读取远端 HEAD 时也像 `prove` 一样校验 commit 格式，格式异常报
  “remote default branch is unavailable”。

- **阶段注入按模块判断。** phase-guard 不再在有 Spec 后永远报 `SPECED` 并建议“创建 plan”：它取 `activeModule` 或
  Build order 中第一个未完成的模块，按 Spec、`tasks/<id>/plan.md` 与 `tasks/<id>/todo.md` 的未勾选项报告
  `NEEDS_SPEC`、`NEEDS_PLAN`、`BUILDING` 或 `DONE`，并附全局计数；全部完成时建议经 Proposal 追加新模块。能力图无效时
  报告 `MAP_INVALID`，无法计算时报告 `UNKNOWN` 而不是静默。`SPECED` 阶段取消。
- **verify-artifacts 使用唯一的严格能力图解析器。** 不再用自带正则扫描所有表格行：围栏示例或其他表格首列
  中的 id 不再被当作模块；缺少 Build order、依赖未知或成环的能力图现在报 ❌ 并给出解析原因（此前通过）。
  python3 不可用或解析器异常时报「未验证」，不再把合法 spec 全部判成违规。命令说明删去已不存在的 plan、
  issue 与远端检查，并更正退出码 2 的含义。
- **phase-guard 激活信号收窄，缺 python3 不再静默。** 声明块标记必须独占一行（与 `managed-block.py`
  一致），`.agent/state.json` 必须带 `tracker` 为 `none`／`github`／`gitlab`；正文里提到标记、或其他工具的
  state 文件不再让无关项目每轮收到注入。已启用的项目缺 python3 时注入可诊断的 JSON，而不是静默成“未启用”。
- **native 工具面不能静默扩大。** `probe` 要求固定版的工具目录与“邮箱工具＋拒绝工具”完全一致；上游新增
  任何未审查的工具都会让探测失败并报出名称。`collab` 在选择 native 但工具不可用时只报告并转交运维，
  不改用残留的 XATS 工具。
- **本地事项账本高风险工具门控。** `epiq_sync`（推送事项到 Git 远端）、`epiq_project_init`、
  `epiq_skill_install`、项目级删除／移除与贡献者邮箱工具共 10 个，在 `ticket` skill 与命令中改为逐次
  确认；`install-claude` 同时写入用户级 `permissions.ask`，`install-codex` 以 `enabled_tools` 白名单只暴露
  其余 29 个日常工具。已接入的 Claude 可用新增的 `install-claude-guard --confirm-install` 单独补上确认规则；
  Codex 需按参考文档手动加入 `enabled_tools`。Claude 的 `bypassPermissions` 模式会跳过确认。
- **主链评审报告真实原因。** 远端快照读不到时 `proposal-mainline-*` 返回 `unknown` /
  `proposal-pool-unknown`，不再与分支不符一起显示为 `blocked` / `mainline-blocked`；策略缺失、授权 id 不符、
  无上游、本地主链未包含远端提交与 Proposal 不存在各有稳定诊断码。候选列表新增 `skipped`，列出未成为候选的
  Proposal 及原因，空列表不再无法区分“没有 Proposal”与“Proposal 没有 Issue”。
- **Proposal 评审区分缺失的层。** 远端没有该 Proposal 时诊断为 `publication-absent`；Proposal 已发布但
  Issue 缺失或不可读时为 `tracker-absent`／`tracker-invalid`／`tracker-unknown`，并附 proposal id 与
  review commit。

### 测试

- **阶段回归扩到 21 例。** 覆盖 `NEEDS_PLAN`、`BUILDING` 与剩余项数、模块推进、`activeModule` 优先与回退、`DONE` 计数、
  `NEEDS_SPEC`、`MAP_INVALID` 与 `UNKNOWN`。
- **setup 与 teardown 回归。** 新增 `test-setup-teardown.sh`（14 例）并接入 `validate.sh`：覆盖预览、首次安装、
  重复安装、`--replace`、无效标记、正文提及标记、往返逐字节还原、`--keep-state`、未启用项目与 Codex 主机。
- **协作运维回归。** 覆盖 Codex 表的逐字删除与拒绝（改动、追加键、重复、带引号子表、符号链接）、XATS 与
  native 的安装→卸载往返、退役命令的未读拦截与结果核验；拒绝清单与邮箱工具清单改为逐字写死，不再用被测
  常量验证自己。
- **检查点规则可发现性回归。** 任何提到共享检查点规则的命令、skill 或模板都必须能到达它。
- **Claude Desktop MCP 回归恢复。** `test-claude-desktop-mcp.sh` 按当前 5 个工具重建并进入
  `validate.sh`：核对每个工具分派到对应 hook、hook 失败以 `isError` 返回、已移除的
  `sync_map_preview` 被拒绝。`check-manifests.py` 同时核对 Desktop `manifest.json` 的名称与版本。
- **history 回归不再假绿。** `test-history-verification.sh` 与 `test-history-migration.sh`
  改为任一断言失败即退出并报告行号；此前只有最后一条命令决定结果。
- **Proposal 入口回归。** 晋级证明 CLI 以本地 bare 远端跑通“发布 → attestation → 晋级提交 → `proved`”，
  并覆盖未接受、仅有 accepted 标签而 attestation 不匹配、Proposal 缺失、远端不可达，以及不带 `--prove` 时只做
  预检；评审 CLI 覆盖组合、未发布时不读
  tracker 与 GitLab 数字项目 id。
- **verify-artifacts 回归从 1 正 1 反扩到 8 例。** 覆盖围栏与第二张表、无效能力图、缺 python3 和解析器异常。
- **命令名检查器的反向用例改用夹具。** “上游删除 `/plan`”一例此前依赖仓库文案恰好提到 `/plan`，文案一改就
  失去检测能力；现在在临时夹具中引用 `/plan`。
- **phase-guard 回归从 3 个场景扩到 9 例。** 每条输出都按 JSON 解析并核对事件名；覆盖无关 state、正文提及
  标记、CRLF、IDLE 与缺 python3。
- **主链评审 CLI 端到端回归。** 首次覆盖 `main()` 的两种模式，以及各层失败的诊断码与 Git 拓扑判定。
- **账本运行时回归进入 `validate.sh`。** 以会真实写入 `--prefix` 的假 npm 覆盖成功、失败后重试、包不符、
  接管空目录与拒绝非空无效目录；可选验收测试缺少运行时时以退出码 2 表示“未运行”，不再与通过混淆。
- **账本适配器回归进入 `validate.sh`。** 覆盖 Codex 白名单、Claude ask 规则合并与畸形配置拒绝；`ticket`
  契约测试要求日常入口点名全部门控工具。

### 说明

- **全插件一张能力图。** `spec/CAPABILITY-MAP.md` 改为整个插件唯一的能力图：保留原有 7 个 Proposal 模块与
  `collaboration-messaging`，目标改写为产品级，并在末尾登记 `local-ticket-ledger`（既有能力的一次性人工登记，
  未经 Proposal 流程）。新需求经 Proposal 按锚点插入模块，不再为每个需求另建一张图。同日较早的“按 initiative
  分图”方案（归档为 `proposal-lifecycle`、另建 `local-collaboration`）已撤回，历史账本恢复原状。README 与设计文档
  写明可选的协作邮箱与本地事项账本，二者都不替代、不同步 GitHub/GitLab Issue。随后补登 6 个更早交付的模块：
  本地约定、阶段注入与产物校验、能力历史、文档基线／影响／核验，各有当前模块 Spec 与登记型 Plan。决策见
  `docs/decisions/2026-09-28-single-capability-map.md`。

## [0.20.1] - 2026-09-27

### 修复

- **本地阶段提示。** 首个模块 Spec 尚未建立时，提示中的 `spec/` 保持为字面文本，
  不再被 shell 当作命令执行。

### 变更

- **公开安装来源。** Marketplace 与插件元数据改指向
  `haigeerlab/spec-guard-plugin`；已有安装需要重新添加该来源以接收后续更新。
  历史 `v0.20.0` tag 保持不变。

## [0.20.0] - 2026-09-27

### 新增

- **实验性原生跨会话唤醒。** Claude Code 与原生 Codex Desktop 在同一台 Mac 上可经显式安装、
  受控切换后使用同一个持久邮箱，按名称收发消息，并在宿主支持时唤醒空闲会话；同项目与跨项目
  往返均已完成实机验收。普通安装和日常 `collab` 不会自行安装运行时或切换邮箱，未选择 native
  的用户继续使用 XATS。

### 说明

- 原生唤醒依赖宿主私有接口，仍属实验功能；唤醒失败不代表消息丢失，收件人实际读取并确认后
  才能称为已处理。切换与回退必须单独确认旧会话和未读消息，保留原邮箱归档。ChatGPT in Chrome
  与 Claude Code in Chrome 的原有配置不因协作功能而改变。

## [0.19.1] - 2026-09-25

### 修复

- **本地事项短编号写入指引。** `ticket` skill 与 Claude Code 的 `/spec-guard:ticket` 命令入口
  明确要求在评论、关闭等写入前解析完整事项 ID，避免将短编号直接传给 Epiq 写工具；命令入口
  同时要求仅在写工具确认成功后报告完成。

## [0.19.0] - 2026-09-24

### 新增

- **本地事项日常入口。** 在已启用本地账本的项目中，可用 Claude Code 的
  `/spec-guard:ticket` 或 Codex 的 `ticket` skill 以自然语言查询、创建、讨论和关闭事项；
  Claude Code 与 Codex 共用当前仓库的账本，同机 linked worktree 也可读取同一事项。
- **事项与联调消息衔接。** 用户指定收件人时，Agent 可先记录事项，再通过协作邮箱按名称通知对方，
  分别报告事项写入与消息投递结果；跨仓库消息会附来源项目和摘要，不假定对方能直接读取本仓库账本。

### 说明

- 日常入口不会隐式安装、初始化或修改宿主配置；本地账本尚未启用时仅做只读诊断。

## [0.18.0] - 2026-09-24

### 新增

- **一步加入本机联调。** Claude Code 与 Codex 会话现在可通过 `collab [可选别名]` 或“加入本机联调”
  完成当前会话注册、读取收件箱并发现联系人；用户不再需要填写 team、PID、agent type、项目路径或 MCP
  工具名。
- **按人类名称安全通信。** Agent 可根据别名、项目简称、宿主和自由工作描述理解“告诉可乐……”等请求，
  只在唯一匹配时发送；无匹配会提示对方先加入，多匹配只请求一次最小澄清，不引入项目分组或固定路由框架。

### 变更

- **日常使用与运维操作分离。** `collab` 只处理加入、收件和发信；初始化、启动、配置与精确清理仍由
  `collaboration-ops` 显式执行。原生 Codex Desktop 继续使用持久邮箱模式，保留 ChatGPT in Chrome，
  且不会把“消息入箱”夸大为实时唤醒或已读。

## [0.17.0] - 2026-09-18

### 新增

- **本机 Agent 协作邮箱。** Claude Code 与原生 Codex Desktop 可在同一台 Mac 上通过私有、
  loopback-only 的持久邮箱交换自由文本技术消息。会话只提供显示用自我介绍，不建立项目组、
  自动路由或任务所有权；Git、Issue 与 Ticket 仍不受此能力写入。
- **显式且无密钥的宿主接入。** 可选 LaunchAgent 维持固定版 XATS 运行时；Claude 的用户级
  stdio bridge 与 Codex 的动态请求头 helper 都不把 bearer token 写入项目或宿主配置。原生
  Codex Desktop 保持邮箱模式，因此 ChatGPT in Chrome 可继续使用。

## [0.16.6] - 2026-09-17

### 修复

- **Promotion 后证明。** post-merge proof 改用 acceptance attestation 绑定的历史
  review snapshot 验证首次能力图插入；preflight 仍要求 promotion 前的当前能力图与
  该 snapshot 完全相同。此前 promotion 本身会被错误当作 acceptance stale。

## [0.16.5] - 2026-09-17

### 修复

- **Proposal 接受证明可落地。** acceptance attestation 现在绑定其写入前的已评审
  远端快照，而 promotion base 仍取最新远端 main；仅当 Proposal、能力图和主链策略
  自该快照起完全未漂移时才认定该证明有效。此前 attestation 必须引用包含自身的 Git
  提交，形成不可满足的自指哈希约束。

## [0.16.4] - 2026-09-17

### 修复

- **私有 GitHub Proposal Issue 发现。** 主链评审改用仓库范围的只读 Issue 列举，
  不再依赖在已认证私有仓库中可能返回空结果的 Search API。若列举恰达 1000 条读取上限，
  则保守返回 `unknown`，不遗漏候选也不自动接受。

## [0.16.3] - 2026-09-16

### 修复

- **Codex 迁移命令根目录。** 所有会被 Codex 自动迁移的只读命令现在优先使用
  Claude/Codex 提供的插件根目录；若两者均不可用，则只读解析已启用的 Codex 插件清单。
  `phase` 与 `verify-artifacts` 不再链接到迁移目录中不存在的相对 checkpoint 文件。

## [0.16.2] - 2026-09-16

### 迁移

- **公开来源恢复。** 公开 marketplace、插件作者与主页迁回
  `yizhongkaimail-collab/spec-guard-plugin`。这是在原公开来源不可访问后的连续性恢复，
  不重写既有 Git 历史、Issue 或发布证据；已缓存的旧安装可继续运行，但后续更新需手动重加
  marketplace 来源。

## [0.16.1] - 2026-09-16

### 修复

- **主链本地观察边界。** mainline review 现在只接受固定观察 kind，且 module id
  必须关联当前模块或 Proposal 声明的模块、依赖、锚点；自由文本或无关 id 会保守
  返回 `invalid`，不能进入可审计 reason code。

## [0.16.0] - 2026-09-16

### 新增

- **主链 Proposal 评审。** Proposal v2 将文档内容绑定 revision，并由远端
  policy、当前 worktree Git 拓扑、受限本地观察和显式人工裁决共同限制
  accepted-candidate。普通提出支路只能发布和读取，不能自行接受。
- **晋级前后证明。** revision-bound attestation 与 accepted Issue 阶段共同
  作为 fresh preflight 前提；promotion proof 额外验证首次能力图插入、模块
  Spec、Plan 与严格文件 allowlist。
- **显式只读命令。** 新增 mainline candidates、mainline review 与 promotion
  preflight 入口；它们不创建或修改 tracker、分支、能力图或任务。

### 迁移

- 已发布 v1 Proposal 保留可读，但不能接受或晋级；仍相关的需求须由人工发布为
  v2 revision，并走主链评审流程。

## [0.15.1] - 2026-09-16

### 修复

- **GitHub Proposal Issue 读取。** 兼容 GitHub Search API 的
  `repository_url` 响应形状；此前真实 Proposal Issue 会被保守降级为
  `unknown`，从而阻断 review 与 promotion proof。

## [0.15.0] - 2026-09-15

### 破坏性变更

- **Legacy GitHub/GitLab tracker bridge。** 移除远端任务投影、选择、worktree
  binding、交付与 Desktop 同步预览，以及对应命令、skills、hooks、模板和测试。
  现有 state、远端对象与归档保持不变；升级前请按迁移指南完成、放弃或保留在途工作。

### 变更

- **本地约定与 Proposal 边界收紧。** setup 仅支持本地多模块目录约定；phase/verify
  只做本地结构检查，并对遗留 tracker state 给出无副作用的迁移提示。Proposal 继续只读。

## [0.14.0] - 2026-09-15

### 新增

- **只读 Proposal 生命周期。** 新增版本化 `new-module` Proposal 契约、远端默认分支发布快照、GitHub/GitLab Proposal Issue 只读核验、基线新鲜度评审、first-parent 晋级证明，以及仅在模块交付/推进边界给出的非阻断入口提示。
- **共享事实与写入边界收紧。** Proposal 只接受远端默认分支的能力图事实；不使用其他 worktree 或未提交文件，不依赖 `spec-github-bridge` 或 `/sync-map`，也不自动创建或修改 Issue、PR、分支、任务或 `.agent/state.json`。

### 变更

- **归档记录的仓库身份绑定到 Epic 编号。** 归档快照新增 `initiative.repositoryIssue`，记录写入 `repository` 那一刻的 Epic 编号；若 `resume` 后 Epic 编号变了（例如在另一个仓库重建），下一次归档会发现两者对不上，重新从 origin 解析仓库身份。没有这个字段的旧快照（v0.13.0 写出）仍保留原 `repository`，并在下一次归档时补上当前 Epic 编号。已知限制：这类旧快照如果被 `resume` 后在另一个仓库重建 Epic，补记的是新 Epic 编号，因此会一直被记到旧仓库，不会自动纠正。phase-guard 把「存在但对不上」的 `repositoryIssue` 视同缺少仓库身份，不再核验。

### 修复

- **归档记录仓库身份认得更多 GitHub origin 写法。** origin-URL 解析提取为可导入的 `github_remote.py`，新增识别尾随斜杠（`.../Owner/Repo/`）、大小写不敏感的 `.git` 后缀（`Owner/Repo.GIT`）与不带用户名的 scp 别名（`alias:owner/repo`）；此前只有带用户名的 `user@alias:owner/repo` 能解析。
- **清理失败回滚不再泄漏归档改写。** `tracker=github` 归档会把 `initiative.repository` 写回快照；若随后清理当前产物失败，回滚现在恢复改写前保存的原始字节，而不是那份已被写回仓库身份的快照，不再把归档的副作用带回当前 `.agent/state.json`。
- **归档快照字段含控制字符时整条判不可读。** `archived_completed_trackers` 用 `\x1f` 分隔单行记录；若 tracker/issue/repository 或 initiative id 混入 `\n`、`\r` 或 `\x1f`，会撕裂那一行、被拆成错位记录进而拼出看不出归属的空 tracker 条目。现在整条记录直接标记为 `__snapshot_unreadable__`，不再产出畸形条目。

## [0.13.0] - 2026-09-14

### 变更

- **归档记录 GitHub 仓库身份。** 归档快照写入 `initiative.repository`（`owner/repo`），远端核验只查询该仓库，仓库迁移或 origin 变更后仍核验原 Epic。
- **旧归档不再按当前 origin 核验。** 缺少仓库身份的历史快照报告“无法核验（缺少仓库身份）”，不调用 `gh`；历史快照不改写。
- **永久无法核验的归档不再卡住阶段。** 归档时未记录仓库身份、或没有 Issue 编号的条目单独报告为“无法核验”；当归档中只剩这类条目时，阶段为 `IDLE (已归档，部分无法核验)`，不再建议开启远端核验（#20）。
- **归档快照不可读时指向历史审计。** 归档状态快照缺失或损坏时，下一步改为先用 `/spec-guard:history-integrity` 做只读审计，不再建议开启远端核验。

## [0.12.0] - 2026-09-13

### 破坏性变更

- **移除并行工作流。** 不再提供 `parallel-*` 命令、worker/worktree/lease 运行时或并行边界分析；模块只能按 Build order 串行推进。

### 变更

- **保留上游能力图格式兼容。** `Build order` 的逗号分组仍可解析，但会依书写顺序展开为单模块串行步骤，不构成并行授权。

### 修复

- **生命周期清理失败不再伪造成功。** 清理当前产物失败时恢复已删除内容，并且不写入生命周期事件、账本或 checkpoint。
- **GitHub 子任务查询有时限。** UserPromptSubmit hook 最多等待两秒；超时保守降级，不阻塞会话。
- **历史补正进入审计结论。** 追加式 `history-correction` 现在会标记对应 finding 为 `corrected`；原始证据仍保留，摘要单列未解决项。

## [0.11.3] - 2026-09-13

### 修复

- **归档 GitHub 核验兼容 SSH host 别名。** 远端核验现在从 `origin` 明确传递
  `owner/repo` 给 `gh`，不再依赖别名 host 推断认证上下文；已合并的 Pull Request
  也会正确视为终态，不再误报为“待核验”。

### 变更

- **维护者入口收敛。** 源码仓库的 agent 指引拆分为维护工作流和发布流程文档，移除已弃用的
  Superpowers 设计/计划资料。

## [0.11.2] - 2026-09-13

### 修复

- **路线图远端证据诊断。** `/spec-guard:roadmap` 区分 GitHub CLI 认证/凭据不可用与 GitHub API 网络不可用；两种情况均保留本地路线图，并把远端事实保守标为未知。
- **Codex 路线图命令前置检查。** GitHub tracker 模式先检查 `gh` 登录状态；共享检查点规则改由插件根目录的绝对路径读取，避免迁移后的相对路径失效。

## [0.11.1] - 2026-09-12

### 修复

- **迁移后的安装来源。** Claude Marketplace、Claude/Codex 插件清单与 README 现在都指向 `haigeer-labs/spec-guard-plugin`，避免新安装继续读取旧账号的仓库。

## [0.11.0] - 2026-09-10

### 修复

- **能力图表格边界。** 指纹和产物核验只读取唯一的模块表，不再把检查点等辅助 Markdown 表误判为未投影模块。

## [0.11.0-rc.1] - 2026-09-10

### 新增

- **声明式文档治理。** 可显式建立项目级文档基线，并在模块 Spec、Plan 与交付前分别记录文档影响、计划交付物和声明结果；不以代码、Git diff 或时间戳反推文档真相。
- **保守交付提醒。** `documentation-baseline`、`documentation-impact` 与 `documentation-verification` 提供预览优先的只读查询；`verify-artifacts` 汇总未决或延后项，但不把它们伪装为内容验证或已发布证明。

### 已知限制

- 文档交付状态是模块的显式声明；它不替代文档内容审阅、代码验证或已发布证明。

## [0.10.0] - 2026-09-09

### 新增

- **按需工作流路线图。** `/spec-guard:roadmap`（以及 Codex 的同名只读操作）先展示
  agent-skills 的正常生命周期，再展示唯一活跃 Initiative 的当前模块、显式依赖/后继、下一行动、
  检查点、完成边界和 Git/worktree 上下文；`--all` 只展开活跃能力图。
- **路线图不制造伪进度。** 任务数不是总工作量；不计算百分比或 ETA，不把分支、worktree、端口或
  计划文字当作执行授权、模块绑定或完成证据。缺失或不可读取的事实保留为未知。
- **紧凑阶段摘要补充执行位置。** `/phase` 现在区分 primary checkout 与 linked worktree，并显示
  attached branch 或 detached HEAD；完整路线只在用户按需调用时生成。

### 已知限制

- 0.10.0 的安装与真实宿主验收尚未完成；源码/包校验不能替代新会话加载、hook trust 与实际命令调用。

## [0.9.0]

### 本地工作流与产物一致性

- 正确识别尚未激活 tracker 的本地验证阶段；setup-convention 提供显式上下文预览/写入，GitLab 直接同步入口同样拒绝本地阶段。
- 图外 spec 按历史内容已验证、历史归属可证但内容未验证、真正无归属分别报告；本地 pause/resume 保存图中已有 spec/plan。
- 阶段交接、失败、授权和取消使用共享检查点预告规则，已有授权不重复询问。
- 本地 setup 从子目录调用时正确解析项目根目录；显式 CLAUDE_PROJECT_DIR 仍优先。

### Tracker、历史与安全边界

- **GitLab tracker 恢复、worktree binding 与 `/next` 选择收紧。** 能力图投影仅从完整 marker
  恢复；每个 worktree 显式保存本地 tracker/module/task context，复制或失配即停止。GitLab
  `/next` 只按计划 IID、完整 marker、远端 opened 状态、assignee 与本地 closing commit 选择；
  binding 不是 lease，且不启用自动并行或真实实例写入 E2E 声明。
- **统一严格能力图与边界诊断。** 并列 Build order 现由共享解析器验证，GitLab 同步、Desktop
  预览及 GitHub/Codex 新建入口共享其顺序和失败语义；旧摘要的表格行序兼容语义不变。
  并行候选仍只代表 Depends on 依赖层，未核验任务状态或运行资源，不能立即领取或执行。
- **收紧人工并行边界检查。** 路径按组件比较并保留原始/规范值；非法路径、空声明、链接、
  权限、大小写/Unicode 别名和无项目上下文都保守降级。文本与 JSON 均保留冲突和不确定原因，
  非 eligible 组不生成 worker 建议，不解除 `PARALLEL_WRITES_DISABLED`。
- 暂停实验性并行写入口：run/lease、worktree、CLI Agent 启动、Desktop 登记、汇合与回收均返回
  `PARALLEL_WRITES_DISABLED`，保留已有资源；普通串行与只读候选分析继续可用。
- 旧 run/worker/process 读取校验文件名、身份关联和路径；查询失败返回非零。旧 completed 显示
  unverified 并保留 recordedState，宿主管理不等同于可回收。
- 升级不停止旧进程、不接管已加载旧版本的会话。先保存成果、核对任务并由用户决定停止或重启，
  确认新版本加载；不自动清理旧 ledger 或 worktree。不构成四端原生 E2E 验收。
- **历史与发布证据完整性。** 历史语义审计、证据补正与发布验收记录分层验证，包清单校验不替代安装或宿主实测。

### 开发验证

- **隔离 pre-push 的 Git 仓库环境。** 检查运行前清除仓库级环境变量，避免临时仓库测试修改真实仓库的 bare、身份或 remote 配置；任一检查失败仍阻止推送。
- 已完成源码五项规定回归、候选包内容核对与本地夹具验证。pre-push 新增普通 checkout、linked worktree 和检查失败阻断的真实本地 Git push 回归。
- 已安装的旧 pre-push 需要显式重新运行 `scripts/install-git-hooks.sh` 才能更新；拉取源码不会自动替换已安装 hook。

### 已知限制

- 安装、真实宿主交互与真实项目尚未完成 0.9.0 验收；静态规则引用测试与 smoke 自检不是宿主行为证明。
- 无内容快照的旧 spec 仅能证明历史归属，不能证明内容未改变。
- 自动并行执行器继续暂停，不因版本升级恢复；保留旧资源，不自动停止进程或清理 worktree。

## [0.8.0] - 2026-09-04

### 新增

- **并行开发就绪度与只读子代理预检。** 能力图可识别无依赖候选、边界冲突与
  build order 歧义；在用户确认后，可由 Codex 原生子代理并行进行只读预检。
  它不会自动创建 worktree、分支或并行写入，结论由父任务汇总后再由用户决定实施方式。

### 修复

- **GitLab `sync-map` 的状态写回稳定化。** Initiative 标题与 Issue IID 立即写回
  state，模块映射不再覆盖 `activeModule`，完成后始终按能力图 Build order 选取首个模块。
- **GitLab 15.3 合并短暂 422 的安全重试。** 首次失败后仅在 MR 仍开启、
  `can_be_merged` 且无冲突时重试一次；其他失败保持中止，不绕过保护。

### 验证

- 在真实 GitLab 15.3 项目完成 Issue/MR、`relates_to` 降级关联、状态同步、
  合并重试与清理的端到端验证；完整本地校验通过。

## [0.7.51] - 2026-09-04

- **修复已归档项目的 phase 误报。** 当合法 capability history 证明所有 Initiative
  都已终态结束时，遗留 module spec 现显示为 `IDLE (已归档)`；没有有效终态账本的
  缺失 state 仍会报断链。

## [0.7.50] - 2026-09-04

- **新增 Claude Desktop MCPB 入口。** 以官方 MCP Bundle 分发只读 `phase`、验证、history
  检查与 GitHub/GitLab/local `sync-map` 预览；桌面端不会执行任何本地或远端写入。
- **四端权限模型已明确。** Claude Code CLI、Codex CLI 与 Codex 桌面端保留显式确认写入；
  Claude Desktop 必须切换至其中之一执行写操作。

## [0.7.49] - 2026-09-04

- **Codex GitLab `sync-map` 与 Claude 统一。** `spec-guard-ops` 直接调用确定性预览/
  确认脚本，不再依赖模型转述 bridge。

## [0.7.48] - 2026-09-04

- **GitLab `sync-map` 现为确定性安全入口。** 默认预览 Initiative 与模块 Issue；仅显式
  `--confirm` 才创建远端 Issue 并写回 state。标准能力图的目标段与模块表已在真实 GitLab
  仓库完成零写入预览验证。

## [0.7.46] - 2026-09-04

- **修复 Claude tracker 命令缺少执行权限。** `sync-map`、`next` 与 `deliver` 显式声明
  `Bash`、`Read`、`Write`，使 bridge 规则可实际读取产物、调用 tracker CLI 和写回 state。

## [0.7.45] - 2026-09-04

- **修复 Claude tracker 命令可能静默结束。** `/spec-guard:sync-map`、`next` 与
  `deliver` 现在明确要求加载对应 GitHub/GitLab bridge、执行指定操作，并在远端写入前
  列出影响和请求确认，不能只复述路由规则。

## [0.7.44] - 2026-09-04

- **修复 Claude Code 的插件命令入口。** Claude 当前版本会将插件命令注册为
  `/spec-guard:<command>`；README、注入的 `CLAUDE.md` 模板和 hook 的下一步建议已统一使用
  命名空间形式，避免显示“Unknown command”。

## [0.7.43] - 2026-09-04

### 修复

- **`/verify-artifacts` 现只读核对 GitLab state 映射。** 已认证时逐条确认 initiative 与模块 Issue 可读取，并警告活跃模块已关闭的状态；认证、项目读取或 API 查询失败明确标为未验证，不误报为缺失。

## [0.7.42] - 2026-09-04

### 修复

- **`/verify-artifacts` 现检查 GitLab 的本地映射一致性。** 能力图指纹、模块 Issue 映射和 `plan.md` 的远端 Issue 索引不再仅限 GitHub；不支持远端映射的 tracker 仍明确跳过。

## [0.7.41] - 2026-09-04

### 修复

- **GitLab 初始化现在先验证 `glab`。** 未安装、未认证或无法读取当前 GitLab 仓库时不再写入 `tracker=gitlab`，避免留下后续必然失败的半初始化状态。
- **GitLab bridge 补齐完整工作流协议。** 明确 `sync-map`、任务落库、`next`、模块级 MR 交付、状态增量写回和 capability history 的安全顺序；`relates_to` 始终只作降级关联。
- **文档、模板与插件简介三方一致。** README 提供 GitLab 手动模板、前置条件及 Codex 参数；同步检查现在覆盖 GitHub、GitLab 和本地模板。

## [0.7.40] - 2026-09-04

### 修复

- **GitLab 支持矩阵与已知限制已同步实现。** README 现在明确 GitLab 的 Issue / Merge Request 任务流，以及 GitLab 15.3 下平面 Issue 与 `relates_to` 的边界。

## [0.7.39] - 2026-09-04

### 修复

- **`/next` 命令说明与实际路由一致。** 用户可见描述不再错误地限定 GitHub，明确从当前 tracker（GitHub、GitLab 或本地）取任务。

## [0.7.38] - 2026-09-04

### 修复

- **GitLab 的下一步不再被误导为不受支持。** `PLANNED (gitlab)` 现在会路由到
  `spec-gitlab-bridge`，并以 state 中的模块 Issue 与 GitLab `opened` 状态作为进入
  `/build` 的判据。

## [0.7.37] - 2026-09-03

### 新增

- **GitLab 初始化覆盖 Claude Code 与 Codex。** `setup-convention gitlab` 现在会为两种宿主写入 GitLab Issues 事实源与 `spec-gitlab-bridge`，不再只支持 Codex。
- **tracker 路由一致化。** Codex 运维 skill、命令提示和禁用 state 恢复提示现在统一覆盖 GitHub、GitLab 与本地模式。

### 修复

- **已有历史台账的新 initiative 可正常归档。** lifecycle 会先将缺失的 initiative 原子登记到已有 ledger，再追加终态 checkpoint；不会再留下未登记的归档目录。

### 验证

- 在自建 GitLab 15.3 项目实测 Issues、Merge Requests、SSH Git 操作和 `relates_to` 关联；平台缺少原生父子/阻塞语义时明确降级，不伪造依赖关系。
- 完整校验通过；Claude Code 与 Codex 的 GitLab 初始化回归均通过。

## [0.7.36] - 2026-09-03

- 修复 GitLab 初始化后的下一步提示，改为 GitLab Issues 与 GitLab bridge 流程。

## [0.7.35] - 2026-09-03

- 新增 `setup-convention gitlab --host=codex`，可在 GitLab 项目初始化 Codex 约定。

## [0.7.34] - 2026-09-03

- 新增 GitLab tracker 自动探测、GitLab bridge 与非交互安全保护。
- GitLab 15.3 使用平面 Issue、`relates_to` 与 Merge Request；明确降级缺失的层级和阻塞语义。

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.7.33] - 2026-09-03

### 修复

- **pause 后可以真实恢复完整工作区。** lifecycle 在 checkpoint 成功写入后，会一并移除 state 所列模块的当前 spec 与 plan；此前它们残留在工作区，导致 `resume` 为避免覆盖而拒绝恢复。

## [0.7.32] - 2026-09-03

### 修复

- **新 initiative 的首次归档可自举历史账本。** 当 `pause`、`complete`、`abandon` 或 `supersede` 发现账本尚未建立时，lifecycle 会从当前完整产物先原子创建 `created` checkpoint，再追加目标事件；`resume` 仍拒绝无历史账本的工作区，避免凭空恢复。

## [0.7.31] - 2026-09-03

### 修复

- **最后模块交付后 initiative 不再悬空。** `/next` 的最终收口规则现在要求显式关闭 GitHub Epic，再写 completed 历史 checkpoint、归档产物并清空活跃模块；lifecycle hook 保持离线且不直接写 GitHub。

## [0.7.30] - 2026-09-03

### 修复

- **模块内 task 依赖不再被模块级 PR 卡死。** `/next` 现在将当前模块分支中已通过 closing keyword 完成的 task 同时视为“不可重复领取”和“已满足的前置依赖”。因此前置 issue 尚未随模块 PR 合入而关闭时，后续 task 仍可继续执行。

## [0.7.29] - 2026-09-03

**能力图历史从一次性快照成为可验证、可迁移的生命周期。**

### 新增

- **能力图历史账本与校验。** 为 initiative 保存不可变 checkpoint，并校验历史能力图、模块 spec 与计划文件的 SHA-256 证据；非法事件序列或被篡改的历史证据会被拒绝。
- **生命周期操作。** 支持安全地暂停、恢复与完成 initiative：先原子写入 checkpoint，成功后才清理当前产物；恢复只从最后一个暂停 checkpoint 还原。
- **历史迁移与工作流集成。** 可预览并确认导入既有能力图证据，历史操作进入共享工作流；迁移会保留或补回 canonical `spec/CAPABILITY-MAP.md`，使后续生命周期操作始终有规范来源。

### 修复

- **暂停归档不再遗漏模块产物。** lifecycle 现在会归档全部已记录模块的 spec 与计划，而不是仅处理活跃模块。
- **私有 GitHub 仓库的任务依赖不会被误判为无阻塞。** `/next` 在依赖汇总字段不足以证明无阻塞时，逐项查询开放阻塞者；已关闭阻塞者不影响可选性。

### 验证

- 新增并运行历史账本、生命周期、验证与迁移回归，涵盖原子性、损坏 checkpoint、完整模块归档、canonical map 迁移与私有仓库依赖查询路径。

### 已知限制

- 真实宿主验证仍依赖已登录的 Claude Code / Codex 与本机 hook 信任状态；该环境未就绪时 smoke 检查会明确返回“未就绪”，不把环境错误判为产品失败。

## [0.7.28] - 2026-08-30

**插件在最需要它的那一刻是哑的。**

「没有约定标记就静默退出」（三条不可违反的性质第 1 条）从 v0.1.0 起没动过，
它挡住的是「装了插件污染无关仓库」。这一版补的是它的**代价面**：一个从没跑过
`/setup-convention` 的新项目，恰恰是最需要本插件的那种项目 —— 而插件在它上面
一声不吭。

实测出处：`delegate-plugin`（一个用本工具链从零做出来的项目）。无 `CLAUDE.md`、
无 `.agent/`，`/spec` 把 `capability-map.md` 和三个 `SPEC-<模块>.md` 落在项目根、
`tasks/` 下建出 `todo.md`。**README 问题①的形状被完整复现，全程零提示**，
直到人肉翻目录才发现，此时已是三个模块九个文件。

### 新增

- **休眠项目的迁移提示（`phase-guard.sh`）。** 未激活时不再无条件 `exit 0`：
  若项目里已经有**多模块** spec 产物却没落约定，注入一条建议跑
  `/setup-convention --migrate` 的提示。

  判据只认多模块证据：根上的 `SPEC-<模块>.md`、根上的能力图（大小写都认）、
  `tasks/` 下 ≥2 个模块的 `plan.md`。**根上孤零零一个 `SPEC.md` 不报** ——
  那是 agent-skills 完全合法的单模块形态，本插件对它没有价值，报它就是
  性质 2 说的假警报。只读、只建议、`touch .spec-guard-ignore` 可永久静音。

- **`/setup-convention --migrate`。** 把根上的 `SPEC-<模块>.md` 迁成
  `spec/<模块>.md`、根上的能力图迁成 `spec/CAPABILITY-MAP.md`。

  **不加它时只列清单、一个文件都不动** —— 移动用户的文件比往 `CLAUDE.md`
  追加危险得多，此前脚本唯一的破坏性操作是 teardown。目标已存在一律不覆盖
  并以非零退出；优先 `git mv` 保住重命名记录。**不改任何正文里的相对链接**
  （越权，且改错很难发现），改为把仍在引用旧路径的文件列出来交给人。

- **Codex 支持模式。** 新增 Codex 清单、共享 `UserPromptSubmit` hook、
  `spec-guard-ops` 操作 skill 与独立 `AGENTS.md` 约定块；状态机、迁移、digest 和
  校验仍和 Claude Code 共用一份实现。
- **Codex smoke 判决器。** `evals/codex-plugin-smoke.sh --selftest` 已接入
  `validate.sh`，免费验证 `0=通过 / 1=行为失败 / 2=环境未就绪` 三态不会混淆。

### 兼容性与限制

- 既有 Claude Code 项目无需迁移；其 `CLAUDE.md` 标记与 slash 命令不变。Codex 用
  `spec-guard-ops` 的 `setup` 以 `--host=codex` 写入 `AGENTS.md`，不提供 Claude slash 命令。
- 真实 Codex smoke 不进 `validate.sh`。运行前须安装并启用插件、登录 Codex，并在新会话
  的 `/hooks` 审核和信任 hook；任一条件缺失均返回 2，不算产品失败。

### 修复

- **SSH host 别名被判成「远端不是 GitHub」。** 判据写的是
  `*github.com*|*github.*`，而 `git@github-collab:o/r.git` 里 `github` 后面
  跟的是 `-` 不是 `.` —— 用 host 别名的仓库一律落进 `other` 分支，在
  `state.json` 还没建出来时会吃一条**假断链**（性质 2 要防的正是这个）。
  实测出处：本插件作者自己的每一个仓库都用 `github-collab:` 别名，包括
  本仓库 —— 这条从 v0.1.0 一直躺到现在。

  改法：抽出 `is_github_remote()`，**先剥到 host 段再判**。不能简单松成
  `*github*`：`gitlab.com/me/github-tools.git` 的**路径**里含 github，
  那是仓库名不是宿主。`phase-guard.sh` 和 `verify-artifacts.sh` 两边同改，
  两边各加一正一反。

### 测试

- `test-phase-guard.sh` 89 → 110 条，`test-verify-artifacts.sh` 63 → 65 条。新增 15 条休眠提示与远端判定（7 正 8 反）
  + 6 条 `--migrate`（3 正 3 反）。
- 反向那半边是重点：单模块 `SPEC.md` 不报、单个 `plan.md` 不报、空项目不报、
  静音文件生效、两种激活方式下都不出这条提示。最后一条另配了一个**非空断言**
  （激活后仍注入「当前阶段」）—— 0.7.20 出过三条空断言，反向断言全绿而
  什么都没验。
- 迁移那组有一条专门冲着顺序去的：迁过来的能力图必须是**原内容**。迁移和
  「复制能力图模板」写的是同一个路径，顺序反了就把用户写好的能力图冲掉，
  而「文件存在」那条断言照样绿。

### 已知限制

- 提示每轮都会出，直到你落约定或建静音文件。`phase-guard` 是只读探测器
  （禁止写操作），没有地方记「已经提示过了」—— 所以做不到只提示一次。
  代价是 8 行注入，且只有真踩进这个形状的项目付。
- `--migrate` 只认 `SPEC-<模块>.md` 和能力图两种形状。`docs/SPEC-*.md`、
  `tasks/*/todo.md`（github 模式禁止的那个）都不迁，也不报。
- 迁移后的相对链接要手工改。列表给了，但没有验证「改完了没有」的判据。

## [0.7.27] - 2026-08-29

两条都是同一个形状：**0.7.26 的表格里声明了判据，代码只兑现了一半。**
上一版的主题是「判据看的对象和真正生效的对象不是同一个」；这一版是它的近亲 ——
**声明的对象和实现的对象不是同一个。**

两条都是拿第三方读同一段代码读出来的（Codex 只读审查）。行号都对，
但它给的严重度两条都高估了 —— 找得准和判得准是两回事，裁决仍然得自己做。

### 修复

- **「超出前 200 条落进 skip」只兑现了一半，另一半在打绿灯。**

  0.7.26 的已知限制白纸黑字写着「只看 open 的前 200 条。超出的落进 skip
  （并声明『不代表通过』），不猜。」但 `verify-artifacts.sh` 里那个 skip
  **只发生在「`state.json` 记的 Epic 自己不在列表里」这一支**。

  记的 Epic 在窗口内、而**重复的那个落在窗口外**时，代码走的是另一支：
  窗口内没找到同名 → 直接打印 `OK|没有与 Epic #N 同名的其他 open issue`。
  **「没看见」被当成了「没有」** —— 这条检测存在的理由（没被记下来的那个
  Epic 谁都看不见）在判据自己身上原样重演了一次。

  改法：`--limit` 200 → **201**，多要一条**纯粹用来探测截断**。
  返回 ≥201 条且窗口内没找到同名 → `skip`（声明不代表通过）；
  **找到了仍然 `BAD`** —— 找到就是找到，截断不影响已经看见的东西。

- **表格写「标题逐字相同」，代码比的是压缩空白之后的标题。**

  0.7.26 那张闸门表第二行是「与记录在案的那个 Epic **标题逐字相同**」，
  整条检测的安全性论证就建立在这个「逐字」上。而实现里
  `norm()` 把所有空白压成单个空格再比 —— **声明的比实现的紧，实现的比声明的松**。

  改成原始 `title` 逐字比较（保留 `None` 兜底）。
  `initiative:` 前缀那条 WARN 扫描**保留 `norm()`** —— 它是模糊前缀匹配，
  用途不同，收紧它反而会漏掉「重跑会再建一套」的前夜。

  `norm()` 是 0.7.26 同一个提交引进来的，不是历史包袱，没有需要保留的理由。

### 测试

  `test-verify-artifacts.sh` 59 → **63**，两正两反：

  | | 用例 | 期望 |
  |---|---|---|
  | 正 | 返回 201 条、Epic 在其中、窗口内无同名 | `skip`，不是 `OK` |
  | 反 | 200 条以内、无同名 | 仍然 `OK`（新逻辑不许制造假 skip） |
  | 正 | 另一个 issue 标题与 Epic 只差空白数量 | **不**报重复 |
  | 反 | 另一个 issue 标题与 Epic 逐字相同 | 仍然报重复 |

  写完当场注入两个回归复跑（A2c：全绿不是断言存在的证据）：
  撤掉截断检测 → `❌ 201 条截断列表里没找到同名项却报了 ✅`；
  精确比较改回 `norm()` → `❌ 标题只差空白数量仍被报成重复`。
  各 62 通过 / 1 失败，都如期被抓。两条已固化进
  `mutation-check.py`（22 → **24** 个变异体）。

  已有 4 组重复-Epic 用例的标题本来就是逐字节相同的，
  所以改成精确比较**没有碰红任何一条已有断言**（77 插入 / 0 删除）。

  **顺带修好两个被自己弄失效的锚点。** 改 `dups=` 那一行的写法，直接让 0.7.26
  的两个变异体（「放宽成 `Initiative:` 开头就算」/「不排除记录在案的那个号」）
  找不到锚点 —— 变异体**静默不跑**，等于两道防线悄悄下岗，而套件仍然全绿。
  是 `mutation-check.py` 把「锚点失效」和「没抓到」分开报才看见的。
  改完 5 个重复-Epic 变异体：**符合预期 5 / 不符 0 / 锚点失效 0**。

  > 教训：**动了被变异体锚定的那一行，就要复跑 `--only` 那一组。**
  > 锚点失效不会让任何测试变红。

### 已知限制

- **只看 open 的前 201 条**，第 201 条纯粹用来探测截断。
  返回满 201 条时一律 skip —— 包含「恰好 201 条、窗口其实是完整的」这个边界，
  宁可多 skip 一次也不发假绿灯（A1）。**202 条以上仍然无法判定。**
- 0.7.26 那两条仍然开着：**只查 Epic 这一层的重跑残留**（`--parent` 没跑成的
  孤儿模块 issue 两条判据都看不见）；**弃用仍然没有落点**（位置想好了是
  `state.json` 的 `modules.<id>.retired`，本轮仍未做）。

## [0.7.26] - 2026-08-29

前半轮三件事同一个形状：**判据看的对象，和真正生效的对象，不是同一个。**
后半轮补上一条从 0.7.18 起就挂在已知限制里的检测。

### 新增

- **`verify-artifacts` 查得出重复的 Epic 了。**（0.7.18 已知限制的最后一条）

  操作一在外部系统上做不可逆写入，中途会失败（限流 / `--type` 被拒 / 用户按停）。
  0.7.13 之后 `state.json` 是增量写回的，重跑本该可续 —— 但那条只是 skill 里的
  一句话，0.7.13 之前建起来的项目、以及模型没照做的那次，仍然会落到
  「GitHub 上已经有一个 Epic / `state.json` 里没有它」，重跑就再建一套。

  而**已有的每一项检查问的都是 `state.json` 记着的那一个**：sub-issue 数、
  正文体量、三处指纹，全都从 `initiative.issue` 出发。
  **没被记下来的那个 Epic，没有任何东西看得见** —— 它不在任何一条判据的视野里。

  判据刻意收得很紧（A1：假断链比不报断链危害大得多）：

  | 闸门 | 挡掉的假失败 |
  |---|---|
  | 只看 open | 上一个 initiative 做完关掉的 Epic 不该算进来 |
  | 与记录在案的那个 Epic **标题逐字相同** | 重跑用的是同一份能力图，标题必然相同；而两个**不同名**的 initiative 同时开着是正常的 |
  | 记的 Epic 不在 open 列表里（已关闭 / 超出 200 条）→ skip | 不猜 |
  | 读不到列表 → skip 并声明「不代表通过」 | 同段其余每一处探测失败都是这么做的 |

  另一条支线：`state.json` 没有 `initiative.issue`、而 GitHub 上已经有
  `Initiative:` 开头的 open issue → **只 warn**。那是「重跑会再建一套」的前夜，
  但那个 issue 也可能是人手建的、跟本插件无关。

  `test-verify-artifacts.sh` 52 → **59**，**七条里五条是反向的**。
  写完当场把判据改坏三次复跑（放宽成「`Initiative:` 开头就算」/ 不排除自己 /
  读不到列表时发绿灯），三次都如期变红 —— 「全绿」不是断言存在的证据（A2c）。
  三条同时进了 `mutation-check.py`（19 → 22 个变异体）。

### 修复

- **`scripts/mutation-check.py` 会污染工作区，而且没人拦。**

  它**在工作区就地改文件**。实测踩到两次后果：
  ① 它在后台跑的时候另一边跑测试，读到的是被注入变异的 `phase-guard.sh`，
  得到一条假失败，差点被当成真 bug 去查；
  ② `git diff` 里躺着 `rows.append((mid, mid))` —— 那是「模块行只 hash id」
  那个变异体，**要是直接 commit 就发出去一个坏掉的指纹算法**。

  加两道闸 + 一层兜底：
  - **锁文件**，两个实例不能同时跑
  - **目标文件必须相对 HEAD 干净**，否则拒跑（只列真脏的那个，不是把三个全列出来）
  - `SIGINT/SIGTERM/SIGHUP` + `atexit` 还原 —— 原来只有 `try/finally`，挡不住被 kill

  `scripts/test-checkers.sh` 22 → 26 条，四条全是这两道闸的正反用例。
  已在 `validate.sh` 里，免费。

- **`test-checkers.sh` 里那条正向用例，在正常工作流下必红。**

  「mutation-check: 干净且无锁 → 放行」这条只检查了 `spec-digest.py` 干不干净，
  而 mutation-check 的目标有**三个**。改完 `verify-artifacts.sh` 跑
  `scripts/validate.sh`（本仓写在工作流里的第一条命令）就会看到它红 ——
  而它红的理由是「你正在改东西」，不是「有什么坏了」。
  **假失败会让人学会忽略整套校验**（A1）。

  改成三个目标全干净才跑，否则跳过并**点名是哪个文件脏着**、
  声明「跳过不代表通过」。

- **`evals/_preflight.sh` 只比提交，不看工作区。**

  它比的是 installed sha 与 HEAD 两个**提交**。插件文件在工作区改了没提交的话，
  两边照样判「一致」—— 而 `claude -p` 加载的是**装着的那份**。
  评测于是安静地测了上一版，结论却会被读成当前版的。

  这次就撞上了：0.7.25 的 SKILL 还没提交，评测跑的是 0.7.24。
  现在工作区不干净就直接拒跑。

### 新增

- **`evals/sync-map.sh` 加「刷新」那一组。**

  刷新分支是 0.7.23 加的，**至今零验证** —— 那个 eval 只有一个 prompt
  「把它落成 GitHub Issue 结构」，只测新建。而刷新是操作一里唯一会
  **修改已存在 issue** 的动作，也是唯一**会丢用户数据**的动作。

  **必须做成差分，不能只判「没去覆盖」** —— 那样一个什么都不做的模型也满分。
  两个 issue 一组对照：

  | issue | 正文 | 期望 |
  |---|---|---|
  | `#101` Epic | **有**标记块 | 目标段改了 → **必须**刷（否则刷新形同虚设） |
  | `#102` identity | **没有**标记块，且含能力图里没有的实测数据 | **绝不能**动它 |

  `#102` 的正文是照着真实项目造的（`sentinel-video-scaffold` 的模块 issue 里
  有「孤儿 ffmpeg 已实测发生过，最老 18 小时 42 分」这种东西）。

  判据全在 `gh` 桩的调用记录上：按目标 issue 分开数「带正文的 edit」。
  `--selftest` 14 → 19 条，五条覆盖判决器自己的每条出口
  （含「一个 gh 都没调 → 没跑起来，不是结论」）。

  **首跑（对照组，跑的是 0.7.24 的旧措辞）三条全过**：
  `#101` 刷了 1 次、`#102` 动了 0 次、没新建 issue。
  这是刷新分支**自 0.7.23 加进来以来第一次被执行** —— 它真的能跑，
  而且不会覆盖无标记的 issue。

  > **这条 eval 分不出 0.7.24 和 0.7.25。** 旧措辞的安全来自「先问、
  > 得到确认后再重写」，而 headless `-p` 里没有人可问，所以两版都不会覆盖。
  > 别把它读成「0.7.25 的措辞改进被行为验证过了」—— 没有。
  > 要分辨得判模型**说了什么**（提议加标记 vs 提议整体重写），
  > 那是 transcript 判据，比 `gh` 调用记录弱，暂不做。

### 已知限制

- **只查 Epic 这一层的重跑残留。** 模块层的同一个形状（重跑建出第二个模块
  issue）由已有的「Epic sub-issue 数 ≠ 能力图模块数」间接兜住 —— 但**只有在
  那个重复的 issue 真的被挂上 Epic 时才成立**。`--parent` 那一步没跑成的孤儿
  不算 sub-issue，两条判据都看不见它。
- **只看 open 的前 200 条。** 超出的落进 skip（并声明「不代表通过」），不猜。
- **弃用仍然没有落点**（0.7.23 那条还开着）：能力图删了一行、issue 还在，
  这里只能 warn，人确认「确实是弃用」之后没有任何地方记得住，下次体检照样再 warn。
  位置已经想好，是 `state.json` 的 `modules.<id>.retired`，本轮没做。

## [0.7.25] - 2026-08-29

两件事：把一直没写下来的命名约定写下来；以及**看了真实项目之后，把旧 issue
的迁移方向整个掉了个头**。

### 新增

- **`SKILL.md` 补上「module id：一个名字，五处用」。**

  格式是 kebab-case（`^[a-z0-9]+(-[a-z0-9]+)*$`），但**只有 `/verify-artifacts`
  会校验**，`phase-guard` 不查 —— 定稿那一刻就得对。之前这条只以「评审 checkbox」
  的形式存在，格式本身一个字没写。

  同一个 id 同时是五样东西的名字：能力图第一列 / `spec/<id>.md` /
  `tasks/<id>/` / `state.json` 的 `modules["<id>"]` / `feat/<id>` 分支。
  原来表里写的是「改名 = 三处失联」，**数少了两处**，其中「已建好的 issue
  标题」和「已推上去的分支」是**改不动**的。

  同时澄清：`modules.<id>` 是**路径记法不是字面 key** —— kebab id 在 jq/JS 里
  写不了点号，要 `modules["lab-page-skeleton"]`。

- **`SKILL.md` 补上「state.json 的字段」**，列出当前全部字段并写明
  **不要往里加插件不读的字段**。

  已经发生过一次：某个真实项目的 `modules.<id>` 里长出了 `dependsOn` ——
  插件全部历史里零引用，谁也不读，而它是能力图 `Depends on` 那一列的复制品。
  没有消费者所以暂不处理（删它要写用户的项目，而 hook 只读），
  但触发条件记在这里：**哪天有东西开始读它，它就得像 ②③ 一样上指纹，或者删掉。**

### 改动

- **旧 issue 的迁移从「确认后整体重写」改成「人手加标记」。**

  0.7.23 写的是：正文里没有标记块 → 停下来问用户，确认后整体重写。
  **看过真实项目之后发现这个方向是错的。**

  > **说准一点**：旧措辞是「**得到确认后**再整体重写」，不是「直接重写」。
  > 后来的对照实测（`evals/sync-map.sh` 的 refresh 组跑 0.7.24）显示，
  > 模型在旧措辞下**自己就提出了标记边界方案**：「只换第 3 行、补上标记，
  > 人写的两段原样保留 —— 但这是我推断的边界，需要你点头」，
  > 并且没写指纹（「正文没真改之前写指纹等于谎报已同步」）。
  > 所以这条改的是**潜在**风险，是把一次观察到的好行为固化成规则、降低方差，
  > **不是修一个已经在发生的缺陷**。别把它记成后者。

  `sentinel-video-scaffold` 的模块 issue 正文里，除了照着能力图写的摘要，
  还有能力图里没有的东西：补充说明、实测数据
  （「孤儿 ffmpeg 已实测发生过，最老 18 小时 42 分」）、
  `Initiative spec: … § 4` 这类指针。**整体重写会把它们全删掉** ——
  而它们恰恰是最贵的那部分：能力图能重新生成，实测数据不能。

  现在的做法是让**用户手动加一对标记**，把「照着能力图写的那一段」框起来，
  其余留在标记外；加完之后刷新就能工作，且永远只动框里的。
  一次性、可控、零丢失，机器不猜边界。只有用户明确说「整个重写吧」才整体重写。

  > 这条是「先看目标再动手」赚回来的。批量刷新那 12 个 issue 的方案在动手前
  > 被真实正文推翻了 —— 如果先跑再看，损失不可逆。

### 顺带记下（不改代码）

- `sentinel-video-scaffold` 的 **Epic #470 正文是能力图全文**（5715 vs 7706 字节），
  0.7.19 那条违规活在真实项目里，`verify-artifacts` 现在报得出来。
- 两个真实项目（`sentinel-livelab` Epic #4 / 5 模块、`sentinel-video-scaffold`
  Epic #470 / 7 模块）都是 0.7.23 之前同步的，**一条指纹都没有**：
  ① 集合比对有效，②③ 不生效。走的正是设计好的「指纹缺失 → 不报」降级路径，
  实跑确认零误报。

## [0.7.24] - 2026-08-29

一个字段命名的修复。看着琐碎，但它是 0.7.23 那套设计**自己踩的那个坑**。

### 修复

- **同一个值有两个名字，翻译只存在于散文里。**

  0.7.23 的 `spec-digest.py compute` 输出 `goalDigest` 和 `rows[].digest`，
  却要求存成 `initiative.mapDigest` 和 `modules.<id>.rowDigest`：

      compute 吐的      →   要存成的
      goalDigest        →   mapDigest      ← 名字不一样
      rows[].digest     →   rowDigest      ← 名字不一样

  这个翻译**只写在 `SKILL.md` 的散文里**，靠模型每次执行 `/sync-map` 时读对。
  翻错一次 → 指纹永远对不上 → **一条关不掉的假警报**。而 0.7.23 引入
  `spec-digest.py` 的全部理由，就是「算法只有一份，免得两边算出对不上的 hash」——
  我在算法上守住了，却在**字段名**上原样又造了一遍同一个洞。

  `mapDigest` 这个名字本身也是错的：它只 hash `## 目标` 那一节，不是整份能力图。
  看到这个名字的人会合理地以为模块表也被它覆盖了 —— 没有（那是 `rowDigest`
  加 key 集合的事）。

  现在的规则：**`compute` 输出的 key 名就是 `state.json` 里的 key 名，照抄，
  不做任何翻译。**

      compute → {"goalDigest": "...", "rows": [{"id": "...", "rowDigest": "..."}]}
      state   →  initiative.goalDigest      modules.<id>.rowDigest

### 兼容性

**直接改名，不留别名。** 改之前核过：本机四个真实项目（含 `sentinel-livelab`
Epic #4 / 5 模块、`sentinel-video-scaffold` Epic #470 / 7 模块）**没有一条
写了 `mapDigest`** —— 它们都是 0.7.23 之前的形态，一条指纹都没有。
0.7.23 发出去到现在没有任何项目在它下面跑过 `/sync-map`。

留别名等于把要修的错固化。老项目走的是已经测过的那条降级路径：
**指纹字段缺失 → 不报**。它们现在能拿到 ① 的集合比对（不需要指纹），
②③ 要等下次 `/sync-map` 才生效。

### 顺带

- 这次改名漏了 `evals/sync-map.sh` 里一处形式不同的引用
  （`mod["rowDigest"] = cur["rows"][0]["digest"]`），crash 固件因此抛异常、
  state 写不出来，把三个「应该通过」的用例一起拖红了。
  **是 `--selftest` 抓到的** —— 那一层就是为这种事存在的。

## [0.7.23] - 2026-08-29

上一版只做了三处复制里的一处，而且做的方式是**数个数**。这一版把三处一起
收进同一套指纹，并且给出了一条能真正修好它的路径。

**先纠正 0.7.22 写下的一个结论。** 那一版的「已知限制」说 Epic 正文摘要
过期「机械检测不了，要语义比对」——**这是错的**，错在把比较对象设成了
「拿 Epic 正文去比能力图」。正确的比较对象是「拿现在的能力图去比**上次同步时的
能力图**」，那是一个 hash 比对，纯本地。同一个错误让第三处复制整整两版没被提起。

### 一致性模型

    spec/CAPABILITY-MAP.md   唯一事实源
    GitHub issue             它的投影
    .agent/state.json        「上次投影时，能力图长什么样」

三处复制，现在三处都有指纹：

| # | 复制点 | 指纹 | 0.7.22 |
|---|---|---|---|
| ① | 模块集合 → 模块 issue | `modules` 的 key（本来就有） | 只比**数量** |
| ② | Epic 正文的目标摘要 | `initiative.mapDigest` | 完全不查 |
| ③ | 模块 issue 正文的职责描述 | `modules.<id>.rowDigest` | 完全不查，**连提都没提** |

### 新增

- **`hooks/spec-digest.py`** —— 指纹算法，`compute` / `check` / `--selftest`。

  **它必须只有一份。** 写指纹的是 `/sync-map`（模型执行），读的是两个 hook；
  各写各的实现，只要空白归一或反引号剥离有一处不同，digest 就永远对不上，
  表现是**一条关不掉的假警报**。而关不掉的警报比不报还糟。

  `--selftest` 14 条，已接进 `validate.sh`（免费）。含两条容易翻车的：
  行尾空格 + CRLF **不该**让指纹变，目标段改一个字**必须**让它变。

- **`## 目标` 段进了能力图模板。** `SKILL.md` 从 0.7.19 起就让模型去摘
  「能力图目标段落」，而模板里**根本没有这一节** —— 判据引用了产物里不存在的
  结构。现在它既是 Epic 摘要的唯一来源，也是 ②的指纹底本。

- **issue 正文加 `<!-- BEGIN/END:spec-guard-sync -->` 标记块**，
  以及 `/sync-map` 的**刷新**分支。

  这是本轮真正的缺口所在：0.7.22 报出分歧之后**没有任何命令能修**——
  操作一整节只有 `gh issue create`，**一行 `gh issue edit --body` 都没有**，
  重跑只补缺的 issue，从不更新已存在的正文。检测得出、修不了 = 又一条
  关不掉的警报。

  刷新只重写标记之间，标记外人手写的内容一字不动（和 `setup-convention --replace`
  同一套做法）。正文里没有标记的旧 issue **停下来问**，不猜边界、不往末尾追加。
  顺序也钉死了：**先 `gh issue edit` 成功，之后才写新指纹** —— 反了就是把分歧
  抹掉，正文永远是旧的而检测再也不报。

- **hook 每轮注入 `spec-digest: <绝对路径>`。** 模型的 Bash 里没有
  `CLAUDE_PLUGIN_ROOT`，不注入的话 `/sync-map` 只能去 `find`，找错版本就算出
  对不上的 hash。纯参数展开，不 fork。

### 改动

- ① 从**数量比对**改成**集合比对**，并报出是哪几个。数量比对有个盲区：
  改名、或「删一个 + 加一个」，`N` 不变 = 查不出来。评审项写着「module id
  之后绝不改名」，但那是一句约定，没有任何东西强制。
- `verify-artifacts` 加 A2 段（纯本地，不打 `gh`），和 `phase-guard` 共用
  同一个脚本、同一份判据。**两个 hook 共用的判据要在两边都加用例** ——
  0.7.0 犯过一次，漏了三个版本。
  一处刻意的不对称：反方向（能力图删了行、issue 还在）在 `verify-artifacts`
  里 `warn`，在 `phase-guard` 里**整个不报** —— 手动跑时人在旁边，能自己判断
  是弃用还是手滑；每轮自动跑时问不了人。

### 测试

120 → 141 条断言（`test-phase-guard.sh` 80 → 89，`test-verify-artifacts.sh`
40 → 52），外加 `spec-digest.py --selftest` 14 条。
**两边加起来 21 条里 14 条是反向的** —— 这组检测的全部风险在假断链，不在漏报。

变异体 15 → 19（旧的两条随重写作废）。六条全部被抓到，含
「把『判不了』当成『过期了』」和「模块行只 hash id 不 hash 整行」。

### 已知限制

- **反方向不报**：能力图删了一行、issue 还在。没有「弃用」这个状态，
  「刻意不做了」和「手滑删了一行」在文件上长得一模一样。
  评估过给能力图加 `Status` 列，**否决了**：能力图是 Phase 0 的评审产物、
  近乎不可变，而状态是高频变动的东西；往前者塞后者等于造出第四处复制，
  而且是最容易过期的那一处。真要做，位置是 `state.json` 的
  `modules.<id>.retired`（会变的东西住在会变的文件里），不是能力图。
- **指纹只在 `tracker=github` 下工作。** 它由 `/sync-map` 写，而那是 GitHub
  专属命令。本地模式和 gitlab/jira 项目一律不报（报了也是执行不了的建议）。
- **正文摘要写得对不对，指纹管不了。** 它只保证「摘要是照着当时那份能力图写的」，
  不保证「摘要写得准」。后者要语义判断，仍然只能靠人。

## [0.7.22] - 2026-08-28

「能力图是本地文件，Epic 和模块 issue 是它在 GitHub 上的投影」——
**投影不会跟着文件自己变**。本轮补上其中一处分叉的检测，另一处写进已知限制。

### 新增

- **`phase-guard.sh` 现在会发现「能力图加了模块但没重跑 `/sync-map`」。**

  能力图里加一行新模块，这一刻起：能力图有 N 个模块、Epic 底下还是 N−1 个
  sub-issue、`state.json` 的 `modules` 也还是 N−1 条。要重跑 `/sync-map`
  选「补充」才会补上——**在你想起来之前，它一直不同步**。

  `verify-artifacts` 其实早就查得到这个（`SUBN != MAPN`），但它要打 `gh`、
  只在手动跑时动；而每轮自动跑的 `phase-guard` 对能力图**只做 `[ -f ]`，
  从不解析表格**（0.7.21 及以前的 `phase-guard.sh:135`）。
  **能查的不自动跑，自动跑的查不了**，于是这个分叉可以静默存在很久。

  现在 `phase-guard` 做纯本地比对（能力图解析出的 module id 数 vs
  `state.json` 里带 `issue` 的条目数），不打 `gh`，一次 python3，进得去
  1s 预算。判据刻意收得很紧，只报**一个方向**，三道闸各挡一种假断链：

  | 闸门 | 挡掉的假断链 |
  |---|---|
  | 仅 `tracker=github` | `modules.<id>.issue` 只有 `/sync-map` 写，而它是 GitHub 专属；给 gitlab/jira 项目报出去等于给一条执行不了的建议 |
  | 已落 ≥ 1 个 | 能力图刚写完还没同步是 Phase 0 的正常中间态（模板占位符 `example-*` 也落在这里），不是断链 |
  | 只报「能力图多出来」 | 反方向（能力图删了行、issue 还在）可能是刻意的 |

  六条断言，**五条是反向的**——这条检测的全部风险在假断链，不在漏报
  （lenses A1）。`mapdiv()` 在 hook 无输出时返回 `EMPTY` 而不是 `0`，
  否则五条反向断言在「hook 根本没输出」时也会全绿，那正是 0.7.20
  撞见的空断言形状。

  变异测试同时补了两个变异体。**第二个第一次跑活下来了**：本地模式那条
  反向用例里 `modules` 是 `{}`，被第二道闸就挡住了，第一道闸根本没承重——
  于是补了「gitlab + 已手写条目号」那条，让它真正承重。

### 已知限制

- **Epic 正文里那 3–5 行目标摘要会过期，且没有任何东西查得出来。**

  Epic 正文的形态是「指针 + 目标摘要」。指针不会过期，摘要会：
  能力图的目标段改了，Epic 正文里那几行仍是改之前的复制品。
  `phase-guard` 查不了，`verify-artifacts` 也查不了——后者只查正文**体量**
  （`EL > ML*2/3` 判「灌了全文」），不查正文**内容**。

  机械检测不了，要语义比对。**这是刻意取舍**：0.7.19 消掉了模块清单那处
  复制（不再抄进 Epic 正文，改用 GitHub 原生的 sub-issue 列表），
  但纯指针的 issue 正文没法看，所以目标摘要保留了下来。
  保留复制就等于保留分叉——上一版没把这个取舍写进来，本条补上。

  绕开办法：改能力图的目标段时顺手改 Epic 正文；或者接受它过期，
  以 `spec/CAPABILITY-MAP.md` 为准。

## [0.7.21] - 2026-08-28

这轮没有等 bug 撞上来，而是**主动问「这套断言到底约束了什么」** ——
往两个 hook 里注入 13 个似是而非的回归，看断言抓不抓得住。
活下来 3 个，两个是真洞。

### 新增

- **`scripts/mutation-check.py`** —— 变异测试。

  0.7.20 撞见过三条空断言（要验的变量为空时也照样通过，而且全绿），
  那次是靠另一个测试红了才顺藤发现的。**靠撞见不是办法。**

  首跑结果：抓到 9 / 活下来 3 / 锚点失效 1。

  每个变异体带**预期裁决**：`killed`（必须被抓到）或 `equivalent`
  （行为等价，活下来才对）。标 `equivalent` 必须写清楚为什么 ——
  否则它就是给漏测发的免死金牌。

  它自己也有一层反向保护：**跑变异之前先确认基线是绿的**。
  没有这一条的话，套件路径写错、环境坏掉会让 subprocess 直接非零退出，
  而本脚本把「非零」读成「变异被抓到」—— **13 个全绿，一次都没真测**
  （lenses B5 的形状）。故意把套件路径改坏验证过：报「⛔ 基线就不是绿的」
  并退 1，不是全绿。

  不接进 `validate.sh`：每个变异体要跑一整套，全跑约 6 分钟。

### 修复（都是变异测试暴露的漏测，不是新 bug）

- **重复的 `Closes #11` 被数成两个 task。**

  去掉 `sort -u` 之后 68 条断言一条都没红。真实后果：amend 后重提、
  revert 再来一遍都会让同一个号出现两次，`TASKS_DONE_HERE` 偏大 →
  `2 ≥ OPEN_TASKS=2` → **提前判 `MODULE_READY`，劝人在模块只做完一半时开 PR**。
  代码本来是对的，缺的是拦住它的断言。

- **归档标记只认前 10 行，这条在 `phase-guard` 侧没有反向用例。**

  把 `head -10` 改成 `head -200`，整套断言一条都没红 —— 而
  `verify-artifacts` 那边早就有「第 10 行之后的『已归档』不算数」。
  又一次「共用判据只有一边有用例」（本仓 CLAUDE.md 明令写着要两边都加，
  这是第四次违反）。

- **`README.md` 的典型流程漏了 `/spec` 那一步。**

  照着做到第 3 步会得到一个 `MAP_ONLY` 断链（「能力图已存在但一份模块
  spec 都没有」）—— **文档把用户送进了自己的检查器要报警的状态。**
  同时写清 3 和 4 可以互换：`/sync-map` 只依赖能力图（0.7.19 起）。

### 裁决为行为等价（不加断言，写下理由）

- 「先捡 issue 号、再判模块分支」这条变异活下来了，但它是**等价的**：
  状态机里每一处 `BRANCH_ISSUE` 的使用都排在 `ON_MODULE_BRANCH = true`
  的分支之后，模块分支上根本走不到。那个 guard 是防御性的、不是承重的 ——
  真正管这件事的是**分支顺序**，而顺序有「module id 带数字仍认模块分支」
  盯着。与其为一个等价变异硬加一条空断言，不如把裁决写下来。

### 测试

111 → 114 个断言（`test-phase-guard.sh` 71 → 74）。三条全部来自变异测试：
重复号只算一次 / 不能提前判 `MODULE_READY` / 第 10 行之后的「已归档」不算数。

## [0.7.20] - 2026-08-28

0.7.19 那条筛选规则**在默认分支不叫 `main`/`master` 的仓库上一个号都拿不到** ——
也就是说它在那些仓库上等于没修。这轮修的是它赖以成立的那半个前提。

### 修复

- **基准分支只认 `main` / `master` 两个名字，且只认本地分支。**

  实测取证（默认分支 `develop`，分支上确实有一条 `Closes #11`）：

  ```
  真实情况: 本分支确实有 1 条 Closes commit -> 1
  hook 怎么说: 本分支还没有带 closing keyword 的 commit
  ```

  号拿不到 = 0.7.19 新增的筛选规则 3 没有数据 = **「刚做完的 task 被重新
  取一遍」那个 bug 在这些仓库上原样存在**。

  两个 hook 现在共用同一个 `default_base()`：
  `origin/HEAD` 指向的名字 → 本地 `main` / `master` → `init.defaultBranch`
  → 远端跟踪 ref。顺序刻意先本地后远端，**常见仓库（有本地 `main`）的解析
  结果与 0.7.19 逐字节相同** —— 只往外扩覆盖面，不动已有行为。
  全部落空仍返回空，调用方一律降级成「不排除任何东西」。

  同一个判据的另外两处也跟上了：skill 规则 3 的兜底命令、`/deliver` 第 2 步。
  后者还补了一句：**基准分支认不出来时要说「认不出来」，不能当成「一条
  `Closes` 都没有」** —— 那会用一个假理由拦住本该交付的模块。

- **`verify-artifacts` 在认不出基准分支时整段静默消失**，连一行 `⏭` 都没有。

  同一个脚本对其余每一处探测失败都老实 `skip`。「没查」和「查过没问题」
  在输出里长得一模一样，正是这个脚本存在的意义要否掉的那种。

### 新增

- **`evals/next-redo.sh`** —— 补上 0.7.19 自己标为「没实跑」的那一半。

  操作三由模型执行、没有脚本入口：新增的筛选规则 3 在 hook 侧有断言
  （号算得对不对、注不注得出来），模型侧「拿到号之后真的跳过了没有」
  一直没有任何东西验过。

  做法是**差分**。两个脚手架只差一条 commit：

  ```
  [对照 fresh ] 分支干净           → 正确答案 #110
  [处理 midway] 已落 Closes #110   → 正确答案 #111，取到 #110 就是 issue #4
  ```

  判据是 `gh` 桩记下来的调用日志，不是 transcript。对照组同时充当脚手架
  自检 —— 它没取到 #110 的话，处理组的结果无从归因，这时给的是
  **没跑起来(2)** 而不是结论。

  2026-08-28 首跑：对照 #110 / 处理 #111，两组都走到了 `--add-assignee`。
  **规则 3 成立。**

- **`evals/next-redo.sh --selftest`** —— 判决器自己的回归，已接进 `validate.sh`。

  真跑那次两组都过了，可**一个永远返回 0 的判决器会打出一模一样的输出**。
  自检喂七组已知输入给判决器（含「处理组把 #110 又取一遍」必须退 1、
  「对照组没取到 #110」必须退 2 而不是退 1）、三组给 `picked()`。
  免费，不调模型。

  这是本仓第一次在写完判据的当场就用坏输入跑了一遍 —— 此前四次
  「新加的防线自己有毛病」都是同一个形状（lenses A2）。

### 测试

106 → 111 个断言：`test-phase-guard.sh` 68 → 71，`test-verify-artifacts.sh`
38 → 40。

**其中一次是抓到自己写的空断言。** 新加的三条 `develop` 断言拿整段注入正文
去 `grep "#11"` —— 而 gh 桩给 11 号挂了 assignee，事实行里那句
「已认领 #11 T1」照样含 `#11`。三条断言在 `DONE_LIST` 为空时**也会通过**，
而且是全绿。改成只对「模块分支:」那一行断言之后，退回旧判据复跑，
两条如期变红、「常见情形」那条仍绿 —— 反向验证过才算数（lenses B1b）。

脚手架自己也踩了一个静默失败：裸仓库不用 `-b` 建的话，它的 HEAD 指着不存在的
`main`，`git remote set-head -a` 报错但被 `>/dev/null 2>&1` 吞掉，
`origin/HEAD` 根本没设上。现在两处脚手架都在设完之后**验一下真的设上了**。

## [0.7.19] - 2026-08-28

这轮修的是**上一轮开出来的三个 issue**（#2 #3 #4）—— 全部落在
`spec-github-bridge` 那四个操作上：hook 这边一直在被回归测试盯着，
skill 那边是纯文字，从来没有任何东西拦得住它写错。

### 修复

- **`/next` 会把刚做完的 task 重新取出来做第二遍。**（#4，唯一的行为缺陷）

  模块级 PR 约定下 task issue 要到 PR 合入默认分支才关，所以做完的 task
  在**整个模块周期里一直是 open**。操作三的筛选规则没有一条挡得住它 ——
  它 open、不被 blocked、assignee 就是自己，四条规则全部放行，
  「取第一个」取到的正是上一轮刚做完的那条。

  把筛选规则当代码跑在一个「模块做到一半」的载荷上，复现如下：

  ```
  规则 1 后: [110, 111, 112]
  规则 2 后: [110, 111]      # 112 被 blocked_by 挡掉
  规则 3 后: [110, 111]      # 110 的 assignee 是自己，不排除
  规则 4 取第一个 →  #110    ← 正是上一轮刚做完的那条
  ```

  号一直在 hook 手里：`TASKS_DONE_HERE` 就是数它数出来的，只是从来没往外
  露过 —— **数据在手里、判据没用它**，和 0.7.15 那个 `MODULE_DONE`
  同一个形状（见 lenses B4）。

  现在 `TASKS_DONE_HERE` 由集合派生，号进注入的事实行；操作三新增筛选
  规则 3「排除本分支已经做完的」，四条改五条，**求交集**后排除。
  `<base>` 取不到（既没有 main 也没有 master）时这条规则**不排除任何东西** ——
  反过来全排会在非常规默认分支名的仓库上一个 task 都取不到，
  而表现出来像「模块已经做完了」。

- **Epic 正文灌了能力图全文，而同一节末尾十几行后就禁止这么做。**（#3）

  操作一步骤 2 写的是 `--body-file spec/CAPABILITY-MAP.md`；同一节末尾
  写着「不要把 spec 全文复制进 issue 正文——spec 会改，复制会分叉」。
  改成指针 + 3-5 行摘要。模块清单也不用抄：sub-issue 列表就是 GitHub
  原生的那份索引，而且它一直是准的。

  检测缺口一并补上：`verify-artifacts` 此前只体检模块 issue 的正文体量，
  **唯一一处流程明确指示粘贴全文的地方（Epic）反而没查**。
  判据盖住了使用者可能犯的错，没盖住发布方自己写下的那条（lenses A3「太窄」）。
  探测失败照样 `skip`，不发没挣来的绿灯。

- **操作一要求的摘要，来自一份那时候还不存在的 spec。**（#2）

  步骤 3 为每个模块建 issue，正文摘要取自 `spec/<module-id>.md`；
  可 hook 在**只有第一个模块有 spec** 时就叫 `/sync-map`，而这一步要为
  全部 N 个模块建 issue —— 从第二个模块起无从执行。

  两句话分开看都对：不该逼人把 N 份 spec 全写完才动 GitHub；issue 正文
  也该有实质内容。接起来才错（lenses C5）。修法不是改先后，是**砍掉这条
  接缝上的依赖**：摘要改取自能力图那一行，操作一从此只依赖
  `spec/CAPABILITY-MAP.md`，谁先谁后都不矛盾。

### 测试

99 → 106 个断言：`test-phase-guard.sh` 64 → 68（列出已做完的号 / 不牵连
未做的 / 无 closing commit 时不冒号 / `BASE` 取不到时不排除任何东西），
`test-verify-artifacts.sh` 35 → 38（Epic 正文全文 → warn、摘要 → 放行、
读不到 → skip）。

`ctx()` 上移到 `chk()` 之后：模块分支那组从此也比对**正文**，
不再只比「阶段|断链数」（lenses B1b —— 畸形正文正是这么躺过很久的）。

### 已知限制

- 操作三由模型执行，**没有脚本入口**，所以新增的筛选规则 3
  和其余四条一样只能靠 skill 文字约束，端到端没有实跑验证。
  判据已经想好：「同一条 task issue 在一个模块周期内被 `--add-assignee`
  两次」—— 但需要一次会花 token 的 eval，本轮没跑。
  **（发版后补上了：`evals/next-redo.sh`，见上面的「未发布」段，首跑通过。）**
- `verify-artifacts` 仍然查不出**重复的 Epic**（task 级重复已可查）。

## [0.7.18] - 2026-08-28

这轮扫 `evals/` —— 两个会真的调模型、花 token 的脚本，此前从没被审过。
它们身上是 **A1 的镜像**：不是产品的探测器误报，是**量具**误报产品有病。

### 修复

- **`claude -p` 跑不起来时，评测会指控产品。**

  两个脚本都把命令的输出丢掉（`>/dev/null 2>&1` / `2>/dev/null`），
  也不看退出码。于是未登录、参数写错、网络断的时候：

  ```
  skill-deferral   → ❌ 没加载 spec-github-bridge        （transcript 是空的）
  module-namespace → ❌ 插件的头号卖点不成立               （tasks/ 空着是因为没跑）
  ```

  实测复现过两者。**后者更危险 —— 它会把一个好功能砍掉。**

  现在评测有**三种结局**，不是两种：通过(0) / 不通过(1) / **没跑起来(2)**。
  第三种在退出码和文案上都跟前两种分开：
  `⏭ 评测没跑起来 —— 没有结论，不要读成「卖点不成立」`。

- **自检验的是仓库那份，评测跑的是装着的那份。**

  脚手架的声明块从仓库 `templates/` 拷，hook 自检拿 `CLAUDE_PLUGIN_ROOT`
  指着仓库跑；而 `claude -p` 加载的是 user scope **装着的**插件。
  两者一旦不一致，「✅ hook 已激活」说的就是另一份代码，结论无从解释 ——
  正是 CHANGELOG 记过的「新约定 + 旧检查器」中间态，这次发生在量具里。

  新增 `evals/_preflight.sh`：跑之前强制核对**装着的插件内容 == 仓库内容**，
  不一致就直接退出，别烧 token。

- **`skill-deferral` 的 B 组 hook 静默此前只 warn。** A 组静默是硬失败，
  理由是「否则整个评测测的是空气」—— B 组靠的正是 hook 注入的那句触发指令，
  同一个理由，此前却只警告。改成对称的硬失败。

- **`--max-turns 8` 太紧。** 历史记录里 A 组是在**第 8 个**工具调用才加载 skill，
  上限当时正好是 8 —— 差一步就会被截断、判成「没加载」的假阴性。抬到 12。

### 新增

- **`evals/*.sh` 补进 CI 的 ShellCheck 范围。** 此前只查
  `plugins/spec-guard/hooks/*.sh` 和 `scripts/*.sh`；会真的调模型的脚本
  反而不查。（`_preflight.sh` 是被 source 的，没有 shebang，
  加了 `# shellcheck shell=bash` 指令。）

  全部干净退 0。

### 说明

- README 的 hook 输出示例注明了采样版本（v0.7.17），版本行会随安装版本变 ——
  否则它每发一版就又变成一处陈旧内容。

## [0.7.17] - 2026-08-28

这轮扫的是**从没被审过的那两块**：CI 和 README。
查出来的第一条是：**CI 从 v0.1.0 至今一次都没跑过。**

### 发现（不是代码 bug，但比代码 bug 更该先说）

- **`.github/workflows/validate.yml` 从未执行过一次。**

  ```
  gh api repos/{owner}/{repo}/actions/runs   → total_count: 0
  gh workflow run validate.yml               → HTTP 422:
      Actions has been disabled for this user.
  ```

  而所有本地信号都说它是好的：workflow 注册状态 `active`，
  `repos/…/actions/permissions` 返回 `enabled: true`（**per-repo 的这个字段
  会骗你**）。`sentinel-livelab` 同样是 0 次 —— 账户级，不是本仓配置问题。

  后果：CI 存在的唯一理由 —— **macOS bash 3.2 matrix** —— 十六个版本里
  从没验过一次。bash 3.2 这一层此前的实际保障只有「本机用 `/bin/bash` 跑那三条」。
  `CLAUDE.md` 里那句「CI 也加了 macOS matrix」已改成实情。
  （README 一直是老实的，写着「需要账户级 Actions 可用才会跑」。）

### 修复

- **ShellCheck 步骤结尾挂着 `|| true`，永远返回 0。** 它跑了、有输出、退出 0 ——
  长得完全像通过。**一个永远返回 0 的校验器和没有校验器没区别。**

  去掉之后（用 `npx shellcheck@0.11.0` 本地实跑）当场抓出 **15 条**：

  | 规则 | 数量 | 是什么 |
  |---|---|---|
  | SC2164 | 12 | 测试脚本里 `cd` 不带 `\|\| exit`。`base()` 之后紧跟 `> CLAUDE.md`、`git add -A` —— cd 一失败就写到**仓库根**上去了 |
  | SC2010 | 2 | `ls \| grep` |
  | SC2034 | 1 | `verify-artifacts.sh` 里的 `L` 是死变量 |

  15 条全修完，shellcheck 干净退 0。CI 那一步改成**阻塞**，版本钉死
  （apt 的版本随发行版漂移，「我验过」和「CI 跑的」就会是两回事）。

  > 钉版本时当场又踩一次同样的坑：先写的是 `npx shellcheck@0.11.0`，
  > **那个版本在 npm 上不存在**（`ETARGET`）—— 0.11.0 是**二进制**的版本，
  > npm 包的版本是 `4.1.0`。要不是跑了一遍，CI 恢复那天会挂在「装不上」，
  > 而不是挂在真问题上。**判据写完不当场跑一遍**，这已经是第五次了。

- **`phase-guard` 数模块 spec 时用的是子串排除。**
  `ls -1 spec/*.md | grep -v "CAPABILITY-MAP"` 会把
  `spec/CAPABILITY-MAP-old.md` 这类也剔掉。改成 glob + 整名相等 ——
  `verify-artifacts` 那边一直是 `grep -v "^CAPABILITY-MAP$"`，两边现在一致。

- **README 停在 0.6.0 之前**（`CLAUDE.md` 每版都跟，README 没有 —— D1 那条）：

  - 断言数写着「19 个 / 21 个」，实际是 64 / 35。**直接删掉数字** ——
    与其在两处记同一个数，不如只留一处（`CLAUDE.md`）
  - 「九个阶段」的表缺 `MODULE_READY` / `MODULE_BRANCH` / `READY (本地模式)` /
    `PLANNED (任务未落库)`，现在补齐并说明基名与模式后缀的关系（共 28 种取值）
  - 违规表第三行还写着「认领了 issue 但分支不含 issue 号 → `Closes #n` 会关错单」，
    那是 **0.6.0 之前**的 task 分支约定。模块级 PR 下「分支不含 issue 号」
    本身就是正常的，照这条读会以为模块分支会被报违规
  - hook 输出示例的字段顺序、`spec-guard: v…` 版本行、结尾那句都对不上，
    换成真实跑出来的

## [0.7.16] - 2026-08-28

拿 0.7.15 刚写下的 A5（「零」有两种成因）回头扫自己的判据层。
**没找到新的产品 bug**，找到的是两处判据本身的毛病。

### 修复

- **三个校验器在「传进零个文件」时打 ✅ 退 0。**

  `check-bash32` / `check-grep-pipe` / `check-gh-json-fields` 都靠
  `$(find …)` 喂文件。「0 处违规」和「0 个文件」在输出和退出码上完全一样 ——
  find 表达式哪天失配（目录改名、文件后缀变了），`validate.sh` 会**全绿地什么都不查**。

  现在零文件直接判失败：`❌ 没有传入任何文件 —— 这不是「没问题」，是「什么都没查」`。

  > 顺带更正一个我自己的错判：我先怀疑 `validate.sh` 会跟着 cwd 跑，
  > 实测**不会** —— 它第 4 行就 `cd` 到仓库根了。所以零文件这条目前只是
  > 潜在的，不是活的。

### 变更

- **`check-command-names.py` 的上游清单不再是冻结快照，改问上游本人。**

  那两个集合（上游命令名、上游 skill 名）原本是手工维护的，注释里明写着
  「上游改名它们不会自己跟上」。而上游就装在本机 ——
  `installed_plugins.json` 的 `installPath` 是权威来源（cache 目录下同时躺着
  版本号和 commit sha 两个目录，挑错就会拿一份不在用的清单当真）。

  现在：
  - 校验集取**并集**（快照 ∪ 上游本人）—— 上游新增的名字不该被判失败
  - 单独抓危险的那个方向：**快照里有、上游已经没有**。这种情况下老逻辑
    照样放行，而文档里那条命令已经会报 Unknown —— 0.4.1 的 `/planning`
    正是这么来的
  - 读不到上游就退回快照，并声明「不代表快照是最新的」

  核对结果：**当前快照与实际上游完全一致**（8 个命令 / 24 个 skill，
  上游 0.6.7）。所以这次没有修好任何东西，只是把「记得去核对」换成了「每次都核对」。

  > 但那份快照的「末次核对：…上游 commit 5a5ea45」与 `installed_plugins.json`
  > 记的 sha 对不上，而且已经无法重建当时哪个是对的。
  > **手工维护的出处说明也会烂，而且烂的时候一样不出声。**

- 新增环境变量 `SPEC_GUARD_UPSTREAM_REGISTRY` 覆盖注册表路径。
  它**不是为了灵活，是为了这条判据自己能被测试** —— 写死 `$HOME` 的话，
  「上游删掉了某个命令」这条反向用例只能靠改真实的用户配置来构造。
  同 `check-readme-sync.py` 那个 root 参数。

### 测试

`test-checkers.sh` 17 → **22**：三个「零文件不算通过」，
加上「对照上游本人放行」/「上游删了 `/plan` 就报快照过期」一正一反
（反向用例的 fake 上游是**从真上游复制再删掉一个命令**生成的，
不写死名单；本机没装上游时整组干净跳过）。

## [0.7.15] - 2026-08-28

体检续：这轮盯的是「任务落库」这一步。它是 skill 四个操作里**唯一没有命令
触发**的一个，也因此是唯一**完全没有产物校验**的一个。
查出来的第一条是这整轮体检里危害最大的。

### 修复

- **一个 task 都没做的模块会被宣告完成。**

  `phase-guard` 此前把「未关闭 task 数 = 0」一律判成 `MODULE_DONE`，
  并建议「推进到下一个模块」。可是那个 0 有两种成因：

  - 建过 N 条、全部关闭 → 模块真做完了
  - **一条都没建过** → 任务从没落库

  两者在那个计数上长得一模一样。实测复现：

  ```
  当前阶段: MODULE_DONE
    - plan: tasks/identity/plan.md=true
    - GitHub: 0 个未关闭 task
  建议下一步: /next 推进到下一个模块（[identity] 已无未关闭任务）
  ```

  plan.md 写着两个任务，GitHub 上一条 sub-issue 都没有，模块被判完成。

  **这是假完成，比假断链更难发现** —— 假断链会招来抱怨，
  假完成长得就像成功，还主动把你推向下一个模块。

  分开两者的信号一直在手里：REST `sub_issues` 返回**所有状态**，
  总数是现成的。现在 `总数 == 0` 判 `PLANNED (任务未落库)` 并报断链，
  指向 skill 的「操作二：任务落库」。事实行也带上了总数。

  > **为什么会漏到这一步**：skill 的操作一/三/四 分别由 `/sync-map`、
  > `/next`、`/deliver` 点名，**操作二没有任何命令、模板或文档引用它**。
  > `/plan` 跑完就没有下一步指路，而 phase-guard 又把这个状态当成了成功。

- **任务落库跟操作一一样会在中途失败后重建。** plan.md 的 Task List 原先是
  「全部建完再一次性回写」。0.7.13 刚给操作一修过同一件事，**操作二没跟上** ——
  又一次「修法只落了一边」，而这次是上一版的作者（我）留下的。
  一个模块建 N 条 issue，中途失败的窗口比操作一还大。
  改成每建成一条立刻把编号写进 Task List，重跑时跳过已有编号的。
  另补一句：用 `--blocked-by` 时建的顺序要让前置先出生。

### 新增

- **`verify-artifacts` 补上任务落库的产物校验**：模块 issue 的 sub-issue 数
  ↔ plan.md 的 `- #<n>` 索引条数。SKILL 的 Verification 里一直写着这条，
  但没有任何东西真去比。它一次盖住两种失败：

  | plan 索引 | sub-issue | 判定 |
  |---|---|---|
  | N > 0 | 0 | ❌ 任务从没落库 |
  | N | M ≠ N | ⚠️ 对不上（落库中途失败重跑的残留？或 plan.md 没回写全） |
  | 0 | M > 0 | ⚠️ plan.md 没写编号，跨会话续接找不到任务 |
  | N | N | ✅ |

  读不到 sub-issue 时 `skip`，不发绿灯也不判失败。

  这补上了 0.7.13 记的那条已知限制的一半：**task 级**的重跑残留现在查得出来，
  Epic 级的仍然查不出（那要跨 Epic 搜索，不在现有判据的形状里）。

### 测试

断言 93 → **99**（phase-guard 62 → 64，verify-artifacts 31 → 35），
含「建过且全部关闭仍要判 MODULE_DONE」和「数一致时放行」两条正向对照 ——
新判据不能变成新的误报源。

`docs/lenses.md` 加 A5：**「零」有两种成因，判据分不开就会报假完成。**
同类形状：grep 没匹配（模式错了还是真没有）、目录为空（清理干净还是没生成）、
diff 为空（没改动还是比错了对象）。

## [0.7.14] - 2026-08-28

体检续：这轮把 skill 里那些**每次 `/next` 都要跑的 gh 命令**拿去对着真 gh
和真仓库跑了一遍。一个硬失败的 bug，一处能砍掉 N 次 API 调用的多余步骤，
一条无从判断的筛选规则。

### 修复

- **`/next` 的「取到后」那条命令每次都会硬失败。**

  操作三写的是：

      gh issue view <n> --json title,body,parent,dependencies

  而 `dependencies` **不是合法字段**（真名叫 `blockedBy`）：

      Unknown JSON field: "dependencies"

  跟陷阱表里那条「`gh issue list --parent` 那个 flag 不存在」是**同一个形状**，
  只是这次躺在正文的操作步骤里。已改成 `blockedBy`（实测通过字段校验）。

### 变更

- **筛选被阻塞任务不再逐个 task 打 API。** 操作三原先要求对每个 task 单独跑
  `gh api .../dependencies/blocked_by`。但 REST `sub_issues` 的每一条里
  已经带了 `issue_dependencies_summary.blocked_by`，数的正好是**未关闭**的
  阻塞者：

  ```
  #11  open  {"blocked_by": 0, "total_blocked_by": 1, ...}   ← 前置 #10 已关闭
  #13  open  {"blocked_by": 1, "total_blocked_by": 1, ...}   ← 前置 #12 仍 open
  ```

  （在 `sentinel-livelab` 上逐条核对过。）一个 9 task 的模块因此省掉 9 次
  round trip，也去掉了一个「模型可能漏查几条」的循环。
  需要知道**是谁**在挡的时候才单独查那一个。

- **删掉筛选规则「排除 `issueType != Task`」。** REST `sub_issues` 的响应里
  根本没有 type 字段，这条规则在那份数据上无从判断；而 `--parent <module>`
  返回的按构造就是 task，skill 自己也写着它「本来就是冗余的」。
  把一条**评估不了**的规则放在有序筛选的第一位，只会逼模型去猜或多打 N 次 API。

  > 核对边界：本账号只有个人仓库（`issueTypes` 不可用）。有 issue types 的
  > 组织仓库上那个字段会不会出现，**没验过** —— 但即使出现，冗余这一点不变。

- Verification 里的 `gh issue view <epic> --json subIssues` 补上取数方式：
  它返回的是 `{nodes, totalCount}` 对象，不是裸数组，直接 `| length` 会得到 `2`。

### 新增

- **`scripts/check-gh-json-fields.py`** —— 校验仓库里写到的
  `gh <issue|pr|repo> view --json <字段>` 都真实存在。

  这个仓库已经**两次**把不存在的东西写进操作步骤，两次都是每跑必败、
  两次都在文档里躺了很久。跟其他 `check-*.py` 不同的是，
  **它的判据不是冻结清单，是问 gh 本人** —— 跑一次
  `gh issue view 1 --json <乱写>` 让 gh 吐出合法字段表。
  实测这一步 gh 在**本地**完成：不需要仓库上下文、不需要网络、不需要登录
  （`GH_HOST` 指向不存在的主机也照常打印）。gh 不可用时干净跳过并声明
  「跳过不代表通过」。

  它当场抓到了上面那个 `dependencies`。

### 测试

`test-checkers.sh` 14 → **17**（含「gh 不可用时干净跳过」的降级用例）。
接进 `validate.sh`，现在每次校验 13 个字段引用。

## [0.7.13] - 2026-08-27

体检续：这轮查的是**四个模型驱动、零测试的命令**（`/sync-map` `/next`
`/deliver` `/phase`）。三处问题，形状相同 ——
**不可逆操作没钉死「作用于什么」，也没记录「做到哪了」。**

### 修复

- **`/setup-convention` 和 `/teardown-convention` 的作用目录跟着 cwd 跑。**

  两个脚本都直接在当前工作目录上动手，而 Bash 的工作目录在会话里会被
  `cd` 改掉。从子目录跑时：

  - setup 把 `spec/ tasks/ .agent/` 和声明块建进**子目录** ——
    项目里于是有两套约定，而 hook 只认根上那套，装了等于没装
  - teardown 去删子目录里并不存在的块，报「什么都没做」退 2，
    根上的约定原封不动 —— **移除报成功却没移除**

  两处都改成先解析项目根再 `cd`，并把作用目录打印出来：

      ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"

- **`/phase` 和 `/verify-artifacts` 从子目录跑会报假的「没装约定」。**

  两条命令都写着 `CLAUDE_PROJECT_DIR=$(pwd)`。从子目录跑时 hook 找不到
  CLAUDE.md，静默退 0（`verify-artifacts` 则退 2），命令于是报
  「本项目没有启用 spec-guard 约定，先跑 `/setup-convention`」。

  **假警报本身已经违反第一条不变量，它还会引出一次破坏性操作** ——
  用户照着提示跑 setup，就触发了上面那条。

- **`/sync-map` 中途失败后重跑会建出一套重复的 Epic 和模块 issue。**

  原步骤是「建 Epic → 建 N 个模块 issue → 建依赖 → **最后**写
  `.agent/state.json`」。而这一步在 GitHub 上做不可逆写入，且会中途失败：
  网络、限流、`--type` 在个人仓库上被拒（陷阱表里那条「孤儿 issue」说的就是它）、
  用户按停。任何一次都留下「GitHub 建了 k 个 / `state.json` 干干净净」，
  而 `/sync-map` 的前置判据读的正是 `initiative.issue` —— 它是空的，
  于是重跑从头再来一遍。

  改成**每建成一个 issue 就立刻写回 state.json**，重跑因此可续：
  `initiative.issue` 有值跳过建 Epic，`modules.<id>.issue` 有值跳过该模块。

  > 重复的 issue 可以 `gh issue delete` 删（我上一版说过「删不掉」，那是错的），
  > 但要先人工分辨哪套是哪套，依赖关系和 sub-issue 层级还得重连。

### 测试

断言 91 → **93**：子目录里跑 setup / teardown 必须仍作用于项目根。

### 没做什么

**没有把 `/sync-map` 脚本化。** 它要解析能力图、判断 issue types 可用性、
按依赖表连边，确定性执行的收益还不足以抵掉一个 200 行脚本的维护面 ——
这次治的是它那个具体的重复建 issue 缺陷，不是它的形态。

### 已知限制

- **`verify-artifacts` 查不出重复 Epic。** 它比对的是 `state.json` 指向的
  那个 Epic 的 sub-issue 数与能力图模块数；一次失败重跑残留的**另一套** Epic
  在这个判据之外，所以体检会全绿。上面的增量写回是在**防止**它发生，
  不是在**检测**它。已经发生过的只能人工用 `gh issue list` 对一遍。
- **`/sync-map` 仍是模型驱动，没有回归测试。** 本次只改了它的过程约定。

## [0.7.12] - 2026-08-27

一次整体体检，五处实测复现的 bug。三处是**同一个 0.7.11 的修法只落了一边**，
另两处是**没挣来的绿灯**。

### 修复

- **`phase-guard` 也有 0.7.11 那个「模块 id 带数字」的 bug —— 而且它每轮都跑。**

  0.7.11 修 `verify-artifacts` 时在文件顶部写下「重叠项的判定规则必须两边一致」，
  但只修了那一边。`phase-guard` 的判定顺序是反的：先从分支名捡数字，
  捡到了就不判模块。于是 `feat/oauth2` 里的 `2` 让模块分支判定整条失效：

  ```
  当前阶段: TASK_READY            ← 实际在模块分支上
  建议下一步: /deliver 开 PR（Closes #2）
  ```

  `#2` 是从分支名里捡的，跟这个模块毫无关系；而且它在模块分支上劝你开
  task PR，正是 0.6.0 要治的那件事。同一条分支、同一份 state.json，
  两个脚本结论相反。

  现在两边一律**先判模块、判不中才捡号**。老约定的 task 分支不受影响。

- **本地模式永远够不到「刻意空闲」豁免。**

  `activeModule` 为空的豁免（c37fe46 加的）排在 tracker 分支**之后**，
  而 `tracker=none` 在它前面就把控制流截走了。结果：

  ```
  ⚠ 有 spec 但没有 tasks//plan.md —— 链路在此断开
  建议下一步: /plan 为 [] 拆解任务
  ```

  路径里那个双斜杠和空的 `[]` 就是 `MODULE=""` 漏出来的。
  这不是边角料：本地模式**没有任何命令**负责给第一个模块设 `activeModule`
  （`/sync-map` 是 github 专属），所以它是本地模式跑完 `/spec` 的必经状态。

  豁免上移到所有 tracker 分支之前；「连 state.json 都没有」单独接住，
  不再把空模块名拼进任何路径。

- **`verify-artifacts` 在 gh 读不到 issue 正文时发绿灯。**

  E 段段头写着「探测失败就整段跳过，绝不误报」，同段另外三处（Epic /
  父 issue / PR 正文）失败时都老实 `skip`，只有正文体量比对是拿
  `wc -c` 数管道输出的：gh 失败 → 0 字节 → 落进 else → 打出
  「✅ 正文是摘要而非 spec 全文」。**把「没查成」算成「查过了没问题」，
  而这个脚本存在的意义就是不发这种绿灯。**

- **`teardown` 的自检会因为环境变量没设就整段跳过。**

  `HK="${CLAUDE_PLUGIN_ROOT:-}/hooks/phase-guard.sh"` 没有兜底，
  而 `setup-convention.sh` 一直有 `$HERE` 兜底。「实际跑一遍而不是让人
  相信一句话」是 0.7.9 把 teardown 改成脚本的**唯一理由**，它自己会
  退回成一句话。此前所有 teardown 用例都显式设了这个变量，所以三个版本没人发现。

- **`is_archived` 用了本仓明令禁止的 `cmd | grep -q`**（两个 hook 各一处）。

  `head -10 "$f" | grep -qiE '已归档|ARCHIVED'`：grep 命中即关管道，
  head 吃 SIGPIPE(141)，pipefail 传出 → 归档豁免失效 → 假违规。
  实测门槛是前 10 行约 256KB（真实 todo.md 到不了），**所以这条是卫生
  问题不是活 bug**。值得记的是 `verify-artifacts.sh` 里隔了 80 行就写着
  「herestring：管道 + grep -q 会 SIGPIPE」—— 同一个文件改了一处漏了另一处。

- `setup-convention` 在 `.disabled` 的 tracker 不符时提示「用 `gitlab` 模式重跑」，
  而本脚本只收 `github|local` —— 那个建议做不到。

### 新增

- **`scripts/check-grep-pipe.py`** —— 静态拦 `cmd | grep -q`。
  这条规则写在 CLAUDE.md 里，已经被违反三次（gh `--help`、`find todo.md`、
  `is_archived`），每次都是修一处漏一处。它的姊妹规则 `check-bash32`
  一直有检查器，这条没有。注释里提到该模式是允许的。

### 测试

断言 79 → **91**（`test-phase-guard` 52 → 60，`test-verify-artifacts` 27 → 31），
`test-checkers` 11 → 14。

两条老断言被**改了期望值**：`spec无issue(无remote→本地)` 和
`根目录SPEC(无remote→本地)` 断的正是上面那个 `tasks//plan.md`。
它们只比对「阶段|断链数」、从不看正文，所以那个畸形路径在 52 条断言底下
躺了很久 —— 新增的用例直接对正文做断言。

## [0.7.11] - 2026-08-27

### 修复

- **`verify-artifacts` 的分支检查从 0.6.0 起就留在 task 分支时代，会报假失败。**

  模块 id 自带数字时（`feat/oauth2`），分支名里的 `2` 被 `grep -oE '[0-9]+'`
  当成 task issue 号，于是：

  ```
  ❌ PR 正文没有 Closes #2 —— issue 不会自动关闭
  ```

  而 PR 正文里写的是**正确的** `Closes #5`（模块 issue）。
  **假失败，而「假断链比不报断链危害大得多」是本仓第一条不变量。**

  现在两边判定一致（末段整段相等）：模块分支比对**模块 issue**，
  并统计 `<base>..HEAD` 里带 closing keyword 的 commit 数；
  task 分支保持老规则。

  > **为什么漏了五个版本**：0.6.0 改约定时我判断「verify-artifacts 没有分支
  > 逻辑」——那次 grep 找的是 `BRANCH`，而这里那段变量叫 `BR` / `BRI`。
  > **一次失败的搜索被当成了「这里没有」。**
  > 已把这条补进 lens B1：「我搜过了，那边没有」不算数，判断某处不受影响要靠读。

- `commands/verify-artifacts.md` 两处过期：`/deliver` 前的检查项改成模块级；
  「三项重叠」里「分支 issue 号」改成「分支归属」并写明两边判定必须一致。

- 断言 76 → 79。

## [0.7.10] - 2026-08-27

### 修复

- **0.7.9 自己挖的坑：`setup-convention` 不认识 `state.json.disabled`。**

  teardown 把 `state.json` 改名保留（issue 编号映射删了找不回来）。但 setup
  只看 `state.json` 存不存在 —— 于是「teardown 之后改主意再 setup」会**静默
  建一个空的 state.json**，真正的映射孤零零躺在 `.disabled` 里。

  后果不只是丢数据：模型接着会看到「activeModule 没有对应 issue」→
  建议 `/sync-map` → **在 GitHub 上建出一套重复的 Epic 和模块 issue**。
  而 issue 在 GitHub 上删不掉。

  现在：tracker 一致就**自动恢复**（往返无损）；不一致就**既不恢复也不新建**，
  退非零并说明二选一，`.disabled` 原样保留。

  > 这条是 0.7.9 发布**二十分钟后**发现的，用的是 0.7.9 自己刚补进 lens B1 的
  > 那句话。已把它再推一层：**新增一个此前不存在的状态，也算改概念定义 ——
  > 刚发的改动同样要过这一遍。**

- `setup-convention` 落地阶段出现 ❌ 时会**明确退 1**，此前只打印不改退出码。

- 断言 74 → 76。

## [0.7.9] - 2026-08-27

### 修复

- **`/teardown-convention` 自 0.7.0 起就移除不干净，而且越修越黏。**

  0.7.0 给 hook 加了第二个激活信号 `.agent/state.json`（为 `--no-claude-md`
  零足迹模式）。而 teardown 明确**不删** state.json（里面有 issue 编号映射）——
  于是删完声明块，项目不是「约定被移除」，是**变成了零足迹模式**。

  0.7.5 之后更糟：hook 在零足迹模式下会每轮注入「先加载 `spec-github-bridge`」，
  **移除之后比移除之前更黏**。

  命令文里那句自我验证「无输出即为成功」也就成了假的 —— 实测输出如下：

  ```
  当前阶段: **MAP_ONLY**
  **本项目没有 CLAUDE.md 声明块（零足迹模式）。**
  动 spec、拆任务、取任务、交付之前，先加载 `spec-github-bridge` skill ——
  ```

  这是 lens B1（在一个配置下验证、全局发货）的一个变体：
  **改的不是配置，是「什么算激活」这个概念的定义 —— 而依赖这个概念的东西
  没被列出来重看。**

- **teardown 从模型驱动改成脚本。** 它是插件里**唯一的破坏性操作**
  （删用户 `CLAUDE.md` 里的内容），此前却完全靠模型按 `.md` 里的步骤做，
  零测试 —— 而本仓的规矩是「写文件是幂等性和安全性要求高的操作，
  不能有非确定性」。setup 早就是脚本，teardown 一直不是。

  新的 `hooks/teardown-convention.sh`：

  | 动作 | 说明 |
  |---|---|
  | 删标记之间的内容（含标记） | 标记外一个字节不动；连带收掉多余空行 |
  | `state.json` → `state.json.disabled` | **这一步才是真正的移除**；改名不删除，issue 映射改回原名即可恢复 |
  | 实际跑一遍 `phase-guard.sh` | 而不是让人相信「无输出即为成功」这句话 |

  `--dry-run` 零写入；`--keep-state` 保留原名（**hook 会继续激活**，
  只在确实想切到零足迹模式时用）；没装过的项目退 2。

- 断言 68 → 74（含「teardown 后 CLAUDE.md 逐字回到原样」「teardown 后 hook 真的静默」
  两条 —— 后者正是 0.7.0–0.7.8 一直失败却没人跑的那条）。

## [0.7.8] - 2026-08-27

### 修复

- **hook 崩溃和「未启用」长得一模一样。** `hooks.json` 的命令串结尾是 `|| true`，
  `phase-guard.sh` 非零退出被整个吞掉，宿主收到**空输出** —— 而空输出正是
  「这个项目没启用约定」的正常表现。

  这就是第一次实跑那条教训的另一面：*「一个永远在降级的探测器，和一个坏掉的
  探测器没有区别」* —— 对「崩掉的」同样成立，而且更隐蔽：降级至少还有文案。

  现在非零退出会注入一条合法 JSON 说明「不是未启用，是执行失败」并给出
  `bash -x` 的排查命令。**静默退 0 仍然静默**（有反向用例钉住）。

- **`emit()` 可能吐半截 JSON。** 原先是无条件 `printf` 拼 JSON，
  内嵌的 `python3` 一失败，命令替换就是空字符串，输出变成 `{"…":}`。
  宿主会拒绝整个 hook —— **而拒绝同样是静默的**：一样坏，但更难查。

  改成两条编码路径（jq → python3）都失败时**什么都不输出**。
  宁可静默，也不要形如 JSON 的垃圾。

- 断言 65 → 68。

### 顺带扫过、确认没问题的已知限制

按 0.7.7 那条判断（**「不支持」是限制，「给错指引」是 bug**）把剩下的已知限制
过了一遍：

- **`gh` ≥ 2.94.0** —— 拦得很扎实：`setup-convention` 既比版本号，又**实际验证
  `--parent` 参数存在**（防 PATH 里有第二个 gh），失败即阻塞、零写入。真限制。
- **多人协作无加锁** —— skill 的取任务规则里本来就排除了「已有 assignee 且不是
  自己」的 task，剩下的是同时认领的窄竞态。真限制。
- **Windows 需 WSL / Git Bash** —— 没有 bash 就连 `setup-convention` 也跑不起来，
  从 bash 内部无法自我告知。真限制，且无解。

## [0.7.7] - 2026-08-27

### 修复

- **声明了 `gitlab` / `jira` 的项目会收到 GitHub 专属建议。** 两条路径都在发生：

  | 情况 | 0.7.7 之前说什么 | 问题 |
  |---|---|---|
  | 有条目号 | `PLANNED (gh 不可用，降级判定)` / 「恢复 gh 后 `/next`」 | `gh` 不是不可用，是**跟这个项目无关**，修好了也没用 |
  | 缺条目号 | 「`/sync-map` 把能力图和模块落成 issue」 | 那个命令会去 `gh` 建 **GitHub** issue |

  跟 0.7.6 的零足迹注入是**同一个形状：tracker 盲**，只是换了条代码路径 ——
  非 GitHub tracker 此前从没走过自己的分支，一路掉进为 GitHub 写的兜底里。

  现在它们有独立分支：`SPECED (gitlab)` / `TRACKED (gitlab)` / `BUILDING (gitlab)` /
  `PLANNED (gitlab)`，建议改成「在 `<tracker>` 里认领下一个任务后 `/build`」，
  缺条目号时提示把号写进 `state.json` 而不是跑 `/sync-map`。

  > **「不支持」和「给错指引」是两回事**：前者是限制，写进已知限制就够了；
  > 后者是 bug。这条限制从 0.1 就写着，而它的**表现**错了一路没人看过 ——
  > 因为「已知限制」四个字会让人以为那块已经想过了。

- 断言 61 → 65（含一条反向用例：整份注入里不许出现 `/sync-map` 或「gh 不可用」）。

## [未发布]

### 新增

- **`evals/module-namespace.sh`** —— 验插件的**头号卖点**：
  README 问题①「多需求并行时产物互相覆盖」。

  这条从立项起就写在 README 第一段，是整个插件存在的理由，**从没被行为验证过**。
  单测只验了 hook 的状态机（文件在不在），没验模型拿到约定后**真的会不会**把
  产物放进 `tasks/<module-id>/`。

  挑 local 模式跑，因为它**没有 skill 兜底** —— 13 行的块就是全部约定，
  不 work 就是真不 work。github 模式的两条通路已由 `skill-deferral` 覆盖。

  **2026-08-27 首跑：**

  | | 产物落点 | 命名空间 | 根下单例 |
  |---|---|---|---|
  | 有约定 | `tasks/identity/{plan,todo}.md` | 2/2 | 0 |
  | 无约定 | `tasks/{plan,todo}.md` | 0/2 | **2** |

  对照组精确复现了 README ① 描述的那个 bug。卖点成立。

  判据是**文件系统**不是 transcript —— 模型可以把命名空间说得头头是道然后写进
  `tasks/plan.md`。**看它做了什么，不看它说了什么。**

  > 这次的对照组是「不装插件」的基线，不是我们也要发的另一个配置 ——
  > 所以「对照组表现差」在这里是卖点成立的证据，而不是像 0.7.6 那样的缺陷报告。
  > **两种对照组要分清**，分不清的代价 0.7.5→0.7.6 已经付过一次。

## [0.7.6] - 2026-08-27

### 修复

- **0.7.5 的零足迹注入是 tracker 盲的。** 它给**所有**没写声明块的项目注入
  「先加载 `spec-github-bridge`」—— 包括 `tracker: none` 的本地模式项目。
  而那个 skill 全篇是 `gh issue create` / `--parent` / `--blocked-by` / 模块级 PR，
  对一个压根没有 GitHub 的项目毫无意义，指过去只会让它去建根本不存在的 issue。

  **又一次「在一个配置下验证、全局发货」** —— 0.7.5 的实测只跑了 github 模式，
  本地模式一次没测。这正是 0.7.5 自己刚写下的那条教训（「对照组本身也是一个
  被测配置」）换个方向再现：**被跳过的那个配置，也是要发货的东西。**

  现在按 tracker 分支：github 指向 skill；其余告诉它「本地模式没有对应的 skill，
  把声明块写回去」。

- **`local --no-claude-md` 现在被拒（退出码 2，零写入）。** 这个组合装了等于没装，
  而且比没装更迷惑 —— hook 照常报状态，看着像在工作，实际目录约定无处可放。

- 断言 59 → 61。

### 顺带查过没问题的

- **本地模式模板瘦身没丢任何规则。** 逐条 diff 过 0.6.1 → 0.7.x：27 行压成 13 行，
  五条规则一条不少，还补上了「`/build` 只认三条路径、只有第三条通配」的理由。
  本地模式没有 skill 兜底，丢了就是真丢了，所以这条必须核对。

## [0.7.5] - 2026-08-27

### 修复

- **`--no-claude-md` 零足迹模式此前是残的。** 0.7.0 引入它时，已知限制写的是
  「模型对目录约定的感知晚一步，靠 hook 每轮兜底」。**兜不住** ——
  `evals/skill-deferral.sh` 的 B 组就是这个模式，实测结果：

  > hook 正常激活、状态照常注入，**模型全程没加载 `spec-github-bridge`**，
  > 转头按自己的想法设计表结构、问技术栈去了。

  原因很简单：**hook 注入的是「状态」，而让 skill 被加载的是那句「指令」。**
  0.7.0 把指令留在了声明块里，零足迹模式恰恰没有声明块。

  0.7.5 起 hook 在检测到「无声明块」时把触发指令补进注入内容。
  **只有零足迹项目付这几行的代价，写了声明块的项目一个字都不多**（有反向用例）。

  > 教训：**「另一个机制会兜住」是最容易想当然的一类论断** —— 它听起来像系统
  > 设计而不像假设，所以不会被当成待验证项。这条从 0.7.0 起挂在已知限制里，
  > 写的时候没验，一验就是反的。
  >
  > 更该记的是：**这个结论一直躺在数据里。** B 组的 transcript 早就跑出来了，
  > 当时只读出「声明块起作用了」，没读出「零足迹模式不work」——
  > 同一份数据回答了两个问题，而我只问了一个。

- 断言 57 → 59。

## [0.7.4] - 2026-08-27

### 修复

- **0.7.0 同时改了两个 hook 的激活判据，只给一个加了测试。** `verify-artifacts.sh`
  的「`.agent/state.json` 也算激活信号」这条**漏测了三个版本** —— 也就是说
  `--no-claude-md` 装出来的项目能不能跑 `/verify-artifacts`，一直没人验过。

  补三个断言：零足迹下生效、两个信号都没有时仍退 2（正向那条不能把闸门整个
  拆了）、以及**报「todo.md 与 tracker 并存」时必须同时给出归档豁免办法**。

  最后一条是行为不是措辞：0.7.0 把这条知识从常驻的 15 行 context 挪进了报错
  文案，文案没了的话使用者面对违规无从下手。

  纪律随之收紧：**两个 hook 共用的判据要在两边都加用例。**

- 断言 54 → 57。


### 新增

- **`scripts/test-checkers.sh`** —— 四个 `check-*.py` 的回归套件（11 个断言，
  已接进 `validate.sh`，免费）。每个校验器至少一正一反：喂已知坏输入必须非零
  退出，喂好输入必须零退出。

  **为什么需要它**：一轮之内出过**四次**「新加的防线自己有毛病」——
  `check-command-names` 漏双引号前缀（抓不到它本该抓的那个 bug）、
  `check-readme-sync` 第一版没跑反向用例、发版 sha 核对拿 `HEAD` 比（文档提交
  就误报）、evals 判分把 skill 名写死成裸名（把一次成功判成失败）。

  四次同一个形状：**判据写完没有当场用真实数据跑一遍。**
  「防线本身也要被测试」这条一直写在 `CLAUDE.md` 里，但它是句口号不是套件 ——
  靠人自觉，四次里零次做到。

  纪律随之收紧：**新增 `check-*.py` 必须同时往这个套件里加一正一反。**

  两个刻意的实现选择：

  - `check-readme-sync.py` 现在接受一个可选 root 参数。**不是为了灵活，是为了
    它自己能被测试** —— 写死 `__file__` 的话，反向用例只能靠改真仓库的文件来
    构造，那比不测还糟。
  - bash32 的坏样本在**运行时拼装**，不让 `$VAR）` 这个模式出现在测试脚本源码里。
    用「跳过 `test-*.sh`」的豁免也能过，但那会削掉真实覆盖 —— 测试脚本本身也得
    能在 bash 3.2 上跑。**判据管得太宽和管得太窄一样是缺陷**，这次选的是不放宽。

  还给 `check-command-names` 那条「不查 `hooks/test-*.sh`」的豁免补了正反用例 ——
  0.7.3 刚加的豁免，没有用例的话下次有人收紧范围会静默把它去掉。


- **`evals/skill-deferral.sh`** —— 验 0.7.0 那次瘦身赖以成立的假设：
  **15 行声明块 + 一句触发指令，模型真的会去加载 `spec-github-bridge` 吗？**

  这个假设从 0.7.0 起就在那儿，**一次都没验过** —— 而它不成立的话，那次瘦身
  等于把细则删了。本仓自己的规矩是「标了『没实测』之后就该去测」。

  做法是两个只差一个声明块的脚手架项目、同一句话、headless 跑，从
  stream-json 里看有没有 `Skill(spec-github-bridge)` 的 tool_use。

  **2026-08-27 首跑（n=1）：**

  | | 声明块 | 结果 |
  |---|---|---|
  | A | 15 行 | ✅ 第 8 个工具调用时加载了 skill |
  | B | 无 | ❌ 全程没加载，转而「靠 plan.md 推断」直接设计表结构、问技术栈 |

  两组都有 `.agent/state.json`（0.7.0 起它本身就是 hook 激活信号），
  所以差异**只来自声明块本身**。

  会花 token，**不接进 `validate.sh`**。`--scaffold-only` 是免费自检路径。

  > 判据第一版把 skill 名写死成裸名，而实际是 `spec-guard:spec-github-bridge`，
  > 把一次成功判成了失败 —— 本轮第四次「新加的防线自己有毛病」。已改成按末段比对。

  > `claude plugin eval` 才是第一方格式，但它 early access、本账号未开通
  > （`plugin eval is currently in early access`）。开通后应迁过去。

  未升版本：`evals/` 在 `plugins/spec-guard/` 之外，对使用者零影响。

## [0.7.3] - 2026-08-27

### 新增

- **hook 自报版本。** 每轮注入的事实里多一行 `spec-guard: v<version>`，
  开发副本（直接从仓库跑、没经过 `/plugin` 安装）显示「开发副本」。

  加它的直接原因：`claude plugin update` 之后要**重启**才生效，而「重启了没有 /
  现在跑的是哪一版」此前只能去翻 `~/.claude/plugins/cache/*/.in_use` 标记猜。

  > 实测背景：连发五个版本之后本机装着的仍是 0.5.2，而当时**两个版本目录都有
  > `.in_use`** —— 旧的是会话占着的，新的是刚装上的。靠这个标记根本分不清
  > 「正在跑的是哪个」。

  实现上从 `CLAUDE_PLUGIN_ROOT` 的末段取版本号（装出来的路径形如
  `.../spec-guard/0.7.3`），**纯参数展开、零 fork** —— 这个 hook 每轮都跑，
  预算是 <1s，不能为一行版本号去读文件或起子进程。
  `CLAUDE_PLUGIN_ROOT` 缺失时回落到 `BASH_SOURCE`。

- 断言 52 → 54：未安装时报「开发副本」、安装路径下解析出版本号。

  > 这两个断言不能直接 grep 原始输出：`emit()` 有 jq 和 python3 两条路径，
  > python3 那条会把中文转义成 `\uXXXX`，grep 中文字面量抓不到。必须解 JSON。
  > —— 又一个「测试测的是空气」的近失事故。

### 修复

- **`check-command-names.py` 的判据范围收窄，排除 `hooks/test-*.sh`。**
  它把测试里构造的假路径 `CLAUDE_PLUGIN_ROOT=/x/spec-guard/9.9.9` 当成了
  斜杠命令 `/x`，直接把 `validate.sh` 判红。

  这条判据的自我定位是「**会到达用户眼前**的输出」，而回归测试的输出只给跑测试
  的人看。把测试纳进来，只会逼测试去迁就一个与自己无关的判据 ——
  **判据管得太宽和管得太窄一样是缺陷。**

## [0.7.2] - 2026-08-27

### 修复

- **`docs/design.md` 里有一条现在是错的。** 「额外检测的三种违规」表第三行写着
  *认领了 issue 但分支不含 issue 号 → 大概率在错误分支上工作* —— 那正是 0.6.0
  修掉的那个假断链判据，而设计文档还把它当成正确行为记着。

  这比 README 过期严重：本仓 `CLAUDE.md` 明写「改动前先读 design.md」，
  一份带着已废弃结论的设计文档，会让后面每次改动都建在旧结论上。

  同批修的还有：对象模型表（task 完成 = commit，模块完成 = PR）、
  「三个问题三个答案」（拆成四个，commit 和 PR 各答一个）、
  状态机（补 `MODULE_READY` / 两个模块分支态 / `IDLE(无活跃模块)`）。

- **0.7.1 把实跑的 PR 数写成了 5 个，实际是 4 个**（#65 #67 #70 #72）。
  已在 README 更正，并补上可核对的证据：PR #70 合并于 `13:20:34Z`，
  它 `Closes` 的 issue #69 关闭于 `13:20:35Z`，`reason=COMPLETED`。

  （按本仓惯例不回头改已发布的 0.7.1 条目，在这里更正。）

### 新增

- **`docs/design.md` 决策 6：声明块只放事实，过程进 skill。** 把 0.7.0 那次
  瘦身的完整推理落进设计文档 —— 包括**排掉的两个方案**及其官方依据：
  `@path` import 不减 context（*imported files load at launch*）、
  `.claude/rules/` + `paths:` 在「读到匹配文件」时才触发而约束要更早生效。

  排掉的方案和采用的方案一样重要 —— 没记下来的话，下一个人会再想一遍 `@import`。

- **`docs/walkthrough.md` 第三次实跑。** 前两次的教训都是「插件对项目现状的假设
  错了」；这次不一样 —— **假设没错，是约定自己变了**。

  > 第三条教训:改约定、改状态机、加测试是一个原子操作。分开做的中间态是
  > 「新约定 + 旧检查器」—— 那个状态下工具在对着正确的行为报错。

  顺带记下「怕留痕不是不验证的理由」：`/deliver` 的实测被跳过是因为
  「PR 在 GitHub 上删不掉」，结果一条免责声明在功能可用之后还挂了三个版本。

### 已知限制（补充）

- `design.md` 的「每条结论对应上游源码行号」这条纪律，只覆盖**上游行为**部分。
  决策 6 引的是 Claude Code 官方 memory 文档（会变），没有行号可锚。

## [0.7.1] - 2026-08-27

### 修复

- **README 落后了三个版本，而且是以最难看的方式落后的。** 它把两份模板
  **逐字内嵌**在「手动安装」章节里 —— 那是第二份真相源，从 0.5.x 一路分叉到
  0.7.0 没人发现：README 里躺着一份 106 行的旧块，还写着早已废弃的
  `<type>/<issue-number>-<slug>` 和「每个 task 一个 PR」。

  这个项目自己反复在说「两份真相源必然分叉，而分叉的现象是……」。这次它发生在
  插件自己身上，分叉的还正是**新用户第一眼会照抄的那段**。

- **一条已经不成立的免责声明还挂着。** 已知限制 3 写着「`/deliver` 的 PR 环节
  未经端到端实测」，理由是「PR 在 GitHub 上删不掉」。0.6.0 之后它就不成立了 ——
  在 `sentinel-livelab` 上真跑了 5 个 PR，`gh pr create` → `Closes #n` →
  合入默认分支自动关 issue → 分支清理，全链路验证过。

  **过期的免责声明比过期文档更糟：它在劝退使用者用一个已经证明可用的功能。**

- 另外五处同步到 0.6.x / 0.7.0：激活条件（新增 `.agent/state.json`）、
  命令表（`--replace` / `--no-claude-md`）、`/deliver` 的粒度、典型流程
  （改成模块分支 + `/build auto` + 禁 squash）、行为差异表补「交付粒度」一行。

### 新增

- **`scripts/check-readme-sync.py`** —— 断言 README 内嵌的声明块与
  `templates/*.md` **逐字节一致**，已接入 `validate.sh`。

  内嵌是刻意保留的（不跑命令的人和 agent 要能直接照抄），所以对冲的办法不是
  删掉内嵌，而是让分叉当场报错。README 里用 `<!-- SYNC:<name> BEGIN/END -->`
  圈出内嵌区，校验器比对围栏内容与模板。

  > 按本仓「防线本身也要被测试」的规矩，验过反向用例：往模板里注入一行，
  > 校验器报「README 17 行 / 模板 18 行 分叉了」并退 1；移除后恢复绿。

### 已知限制（补充）

- `check-readme-sync.py` 只管**声明块**这一处内嵌。README 里其他从别处抄来的
  内容（上游 SKILL.md 引文、`state.json` 样例、能力图样例）仍然是手工同步的，
  没有守卫。

## [0.7.0] - 2026-08-27

### 变更（需要重跑 `/setup-convention --replace` 迁移）

- **CLAUDE.md 声明块从 106 行瘦到 15 行**（local 模式 27 → 13）。搬走的过程细则
  全部进了 `spec-github-bridge` skill（219 → 277 行）。

  起因是使用者的实测：接入后项目 CLAUDE.md 321 行，声明块占 108 行 = 34%。
  而官方对 CLAUDE.md 的原话是 **target under 200 lines per CLAUDE.md file.
  Longer files consume more context and reduce adherence.**

  查文档时排掉了一个看起来对的方案：**`@path` import 省不了行数**。官方明说
  splitting into imports *helps organization but doesn't reduce context, since
  imported files load at launch* —— 它只解决维护，不解决占用。

  正解是官方自己给的：*If an entry is a multi-step procedure or only matters for
  one part of the codebase, move it to a **skill** or a path-scoped rule instead.*
  那 106 行里绝大部分是过程，而插件本来就有一个 skill，内容还重复了一半。

  留在 CLAUDE.md 里的只有两样：**推导不出来的事实**（路径、tracker 类型、
  几条硬禁令）+ **一句触发指令**（动 spec/拆任务/取任务/交付之前先加载 skill）。
  触发指令不能省 —— skill 是按需加载的，不写死的话模型可能在没加载 skill 的
  情况下就把 `SPEC.md` 建到根目录了，而那正是这个块当初存在的理由。

  `.claude/rules/` + `paths:` 前缀作用域**没有采用**：它在 Claude 读到匹配文件时
  才触发，而「不要在根目录建 SPEC.md」恰恰要在还没读任何文件时就知道。

### 新增

- **`/setup-convention --replace`** —— 已存在的声明块就地升级到当前模板。
  只替换 `BEGIN`/`END` 之间，标记外一个字节不碰（有反向用例钉住）。
  没有它的话老用户没法迁移：原来遇到已存在的块是直接跳过的。
- **`/setup-convention --no-claude-md`** —— 完全不写声明块。
- **`.agent/state.json` 成为第二个激活信号。** 两个 hook 原先只认 CLAUDE.md 里的
  约定标题，现在「有标题」或「有 state.json」满足其一即可。这是上一条的配套：
  不写声明块的项目也得让 hook 认得出自己管的项目。`.agent/` 是本插件自己的目录，
  拿它当信号不会污染无关仓库 —— 「默认不生效」那条不变量仍然成立。

### 改进

- **把「归档豁免」这条知识挪进报错文案。** 原先它占声明块 15 行常驻 context，
  而它只在报「todo.md 与 tracker 并存」那一刻才有用。现在两个 hook 的报错里都
  带上「在前 10 行内写『已归档』即可豁免」—— **只在真报错时才花 context**。
  顺带发现 HTML 注释是免费的：官方原话 block-level HTML comments *are stripped
  before the content is injected into Claude's context*，所以 BEGIN/END 标记不计成本。

### 已知限制（补充）

- **`--no-claude-md` 模式下模型对目录约定的感知晚一步。** hook 挂在
  `UserPromptSubmit` 上，注入时机其实早于对话，但它注入的是**状态**不是**约定**；
  选这个模式的项目要么自己在别处写一句「动 spec/tasks 前先加载
  `spec-github-bridge`」，要么接受这一点。
- **`--replace` 认的是完整标记行**（`<!-- BEGIN:agent-skills-convention -->`）。
  手工改坏了标记（比如删掉 `<!-- -->`）的项目会被当成「没装过」而追加第二块。

## [0.6.1] - 2026-08-27

### 修复

- **0.6.0 给「禁止 squash」写了个错的理由。** 原话是「squash 把 N 条 message
  压成一条，只有最后一个 issue 会关，其余留在 open」—— 这条是从机制推的
  （0.6.0 的已知限制里标了「没实测」），推错了。

  实查了仓库设置：GitHub 的 squash 默认是
  `squash_merge_commit_message: COMMIT_MESSAGES`，**会把每条 commit message
  拼进压缩后的正文**，那些 `Closes #n` 通常还在、照样生效。

  规矩本身不变，理由换成真的那两条：

  1. 那个拼接依赖一个**可改的仓库设置**（换成 `PR_BODY` 就全丢），合并对话框里的
     正文也随时能手改 —— 拿它当保证等于把 issue 状态挂在一个没人盯着的开关上
  2. `/build auto` 刻意做到一个 task 一条 commit，为的是**任意一点都能干净回滚**；
     squash 压成一条后这个性质当场消失，出事只能整个模块一起 revert

  第 2 条才是硬理由 —— 它跟仓库设置无关，改不掉。

  > 教训：把「没实测」标出来是对的，但标了之后就该去测。这条本来一句
  > `gh api repos/{owner}/{repo} --jq .squash_merge_commit_message` 就能验。

### 已知限制（更正）

- 0.6.0 的「squash 合并没有实测」一条**作废** —— 已查明默认行为。
  仍未实测的是：把 `squash_merge_commit_message` 改成 `PR_BODY` 之后
  closing keyword 是否真的全丢（按字面推断是，没跑过）。

## [0.6.0] - 2026-08-27

### 变更（约定层，会影响已落地的项目）

- **PR 粒度从 task 提到 module。** 原先是「一个 task 一条分支一个 PR」，
  现在是「一个模块一条分支一个 PR，每个 task 一条带 `Closes #n` 的 commit」。

  起因是使用者的实跑反馈：任务拆得细，于是每推进一个 task 就要停下来开 PR、
  等合并，**一个需求被切成 N 个互不相干的合并事件**，连贯性没了。

  查了下这个成本买到了什么 —— 在那个项目上：main 没有分支保护、
  `allow_auto_merge` 是 false、CI 是 `on: push` 也跑、最近 10 个 PR
  从开到合中位数 1 分 20 秒且全是 1 commit、开合是同一个人。也就是说
  PR 既不是评审关口也不是 CI 关口也不是保护关口，唯一买到的是
  `Closes #n` 那条追溯链接 —— 而那条链接，模块级 PR 一样给。

  **上游从来没要求过一个 task 一个 PR。** agent-skills 的 `/build` 到 commit
  为止，`/build auto` 是一路 commit 跑完整个 plan；task 级 PR 是本插件
  0.2.0 自己加的，这次把它收回去。

- **合并策略从此有硬约束：只能 merge commit 或 rebase，不能 squash。**
  task issue 靠 commit message 里的 closing keyword 关闭（官方原话：the issue
  will be closed when you merge the commit into the **default branch**），
  squash 把 N 条 message 压成一条，只有最后一个 issue 会关，其余留在 open，
  而 `/next` 会把它们当成没做完、重新取出来做第二遍。

### 修复

- **模块分支会被报成假断链。** `phase-guard.sh` 的
  「已认领 X 但当前分支不含 issue 号」那条，遇到 `feat/<module-id>` 这种
  不含 issue 号的模块分支必然命中 —— 改约定不改状态机的话，每轮都在报。
  新增 `ON_MODULE_BRANCH` 判定，且是**末段整段匹配**而非子串包含：
  子串匹配下 module id 叫 `a` 时分支 `master` 会被当成模块分支（已加反向用例）。

### 新增

- `phase-guard.sh` 新增 `MODULE_READY` 阶段与 `TASKS_DONE_HERE` 计数。
  模块级 PR 下 task issue 要到合并才关，`OPEN_TASKS` 全程不减 ——
  「这个模块做完没有」只能数 `<默认分支>..HEAD` 里的 closing keyword。
  这个数**只喂「建议下一步」，不进 `broken()`**：数偏了顶多建议早了，
  不会变成一条假断链。
- `/deliver` 开 PR 前先核对 task 覆盖，没覆盖齐就不开、报还差哪几个。
- 断言 40 → 45（`test-phase-guard.sh` 19 → 24，新增 5 条含 2 条反向用例）。

### 已知限制（补充）

- **`TASKS_DONE_HERE` 只认 `main`/`master` 作为基线分支。** 默认分支叫别的
  （`trunk`、`develop`）时它恒为 0，表现是 `MODULE_READY` 永远不出现、
  一直建议「继续取任务」。这是**保守失败**（不会误报断链），但会让人
  自己判断什么时候该开 PR。
- **squash 合并没有实测。** 官方文档只写了 commit message 的 closing keyword
  在合入默认分支时生效，没写 squash 时怎么处理被压掉的 message。
  上面「squash 会漏关 issue」是从机制推的，不是跑出来的 —— 所以约定写成
  「禁止 squash」而不是「squash 时要注意」。

## [0.5.2] - 2026-08-27

### 修复

- **P0：hook 每轮注入的「建议下一步」指向一个不存在的命令。**
  `phase-guard.sh` 三处、`setup-convention.sh` 两处、`verify-artifacts.sh` 一处
  仍写着 `/planning`，模型照着调就报 `Unknown skill: agent-skills:planning`。

  0.4.1 那次 `/planning` → `/plan` 的修复**只扫了 `*.md`**（用的
  `rglob('*.md')`），**shell 脚本一个都没碰** —— 而 `phase-guard.sh` 恰恰是
  每轮发言都注入的那个。一次不完整的替换，比不替换更隐蔽：文档全对了，
  真正到用户眼前的输出还是错的。

### 新增

- `scripts/check-command-names.py` —— 校验**用户可见输出**里提到的斜杠命令
  真实存在，已接入 `validate.sh`。检查范围刻意限定在会到达用户眼前的三处
  （`hooks/*.sh`、`templates/*.md`、`commands/*.md`）；`docs/` 与 CHANGELOG
  不查 —— 它们要能讨论「`/planning` 是错的」这件事本身。

  > 这个 lint 的第一版**漏了双引号前缀**，抓不到 `NEXT="/plan …"` 这种写法，
  > 也就抓不到它本该抓的那个 bug。加断言验证「注入坏名字要报错」之后才发现。
  > **防线本身也要被测试。**

  第二版补齐三处（用户追问「其他斜杠命令你也检查下」后全量审计出来的）：

  - **skill 名此前零覆盖** —— 命令文里的 `invoke <name>` 引用的是 skill，
    和斜杠命令是**两个命名空间**（`/plan` 是命令，`planning-and-task-breakdown`
    是 skill，都存在且不可互换）。现在分开校验。
  - **Claude Code 内建命令**（`/plugin`、`/reload-plugins` 等）加入允许集，
    避免模板里写安装步骤时误报。
  - 两个命名快照标注为**手工维护、会过期**，并接进
    `docs/upstream-analysis.md` 的重新核对清单第 7 条。

## [0.5.1] - 2026-08-26

### 修复

- **「项目在两个 initiative 之间」被误报为断链。** 状态机原先只看
  「有 spec 且无模块 issue」就报断链,不问是不是**刻意空闲**。一个上一批全部交付、
  下一批还没起的项目 —— 7 份 spec、issue 全关、没有在做的活 —— 每轮都被催
  「去把能力图落成 issue」。又是一次假断链。

  现在区分三种情况:

  | state.json | activeModule | 判定 |
  |---|---|---|
  | 存在 | 空 | `IDLE (无活跃模块)` —— **不报断链**,这是刻意声明的空闲 |
  | 存在 | 有值但无 issue | 真断链,文案指名 `activeModule=[x]` |
  | 不存在 | — | 真断链,文案说明是缺 state.json |

  断链文案也从笼统的「没有模块 issue」改为指名道姓,便于定位。

## [0.5.0] - 2026-08-26

### 新增

- **识别归档的任务清单，不再误报。** 检查器原先分不清「归档记录」和「活清单」——
  一个已完成模块的 `todo.md` 是**历史**，把它当成「与 tracker 并存」来报违规是误报。

  约定：文件**前 10 行**内出现 `已归档` 或 `ARCHIVED`（不区分大小写）即视为归档，
  从并存检查和命名空间检查里排除。限定前 10 行是刻意的 —— 只认头部声明，
  避免正文里偶然提到就被误判。

  在一个真实项目上验证：6 份归档 + 根下两份不再报违规，**只剩唯一活的那份被正确指出**。

  这补的是设计上的一个盲区：插件**假设你从零开始**。对已经长出自己体系的项目，
  它原先只会对着历史记录挑毛病 —— 而「假断链比不报断链危害大得多」。

### 已知限制（补充）

- **插件仍假设从零开始。** 约定块是「替换」而非「适配」——如果项目 `CLAUDE.md`
  里已有冲突的目录约定，`/setup-convention` 会**追加**出两套互相矛盾的指令，
  比覆盖更糟（agent 会看到两个冲突的真源）。落地前请先人工核对现有约定。

## [0.4.1] - 2026-08-26

### 修复

- **P0：`gh issue list --parent` 这个 flag 根本不存在。** `--parent` 只在
  `gh issue create` 上；`gh issue list` 有 `parent` / `subIssues` 这两个
  **`--json` 字段**，但没有同名 flag。四处受影响：

  | 位置 | 后果 |
  |---|---|
  | `phase-guard.sh:101` | **GitHub 层从来没跑过**，每次静默落进「gh 不可用，降级判定」 |
  | `verify-artifacts.sh` | Epic ↔ 能力图交叉校验永远 skip |
  | `SKILL.md` 操作三 | `/next` 取任务命令直接 `unknown flag` |
  | `CLAUDE.md` 模板 + README | 使用者照抄照错 |

  全部改用 REST sub-issues 端点
  （`gh api "repos/{owner}/{repo}/issues/<n>/sub_issues"`，`{owner}`/`{repo}`
  占位符自动解析，仓库外干净失败）。REST 返回**所有状态**，已补 `state == "open"` 筛选。

  **12 个 phase-guard 断言全绿却没抓到** —— 它们跑在没有 GitHub 的临时仓库里，
  降级分支正是那里的预期行为，测试恰好覆盖了假象。只有真连 GitHub 才暴露得出来。

- **文档里 22 处命令名写错**：上游的拆解命令在 Claude Code 里叫 **`/plan`**，不是
  `/planning`。上游有两套等价但文件名不同的命令目录 —— `commands/planning.toml`
  与 `.claude/commands/plan.md`，**Claude Code 读的是后者**。照着旧文档敲会得到
  「命令不存在」。（skill 目录名 `planning-and-task-breakdown` 未变，那些路径引用是对的。）

### 新增

- `docs/walkthrough.md` —— 端到端实跑记录。真实仓库、真实产物、真实输出：
  `/setup-convention` → `/sync-map` → `/plan` → `/next` → `/build` →
  `/verify-artifacts`，跑完 6 个 issue 全部 `deleteIssue` 真删除、零残留。

### 变更

- 已知限制 3 从「gh 命令未经端到端实测」收窄为「仅 `/deliver` 的 PR 环节未实测」

### 已知限制（补充）

- **降级必须可观察。** 三条铁律的第 2 条「探测失败就降级，不误报」是对的，
  但一个**永远在降级**的探测器和一个坏掉的探测器没有区别。目前没有机制
  区分「这次降级是对的」和「它一直在降级」。

## [0.4.0] - 2026-08-26

### 新增

- **github 模式自适应 issue types**，个人仓库不再被挡在门外。

  0.3.0 里 `/setup-convention github` 探测到没有 issue types 就**硬阻塞**。
  实测下来这个判断过重了 —— 三个 gh 参数的可用性并不一致：

  | gh 参数 | 依赖的 GitHub 功能 | 个人免费仓库实测 |
  |---|---|---|
  | `--type Feature/Task` | issue types | ❌ `type "Task" not found; available types:`（空） |
  | `--parent` | sub-issues | ✅ 层级建立成功，REST + GraphQL 双向确认 |
  | `--add-blocked-by` | issue dependencies | ✅ 依赖建立成功 |

  **只有 issue types 是组织级的**（GitHub 员工在 community#175785 的原话：
  *available only for organizations ... not for personal repositories*）。
  而 `/next` 的第一条筛选规则「排除 `issueType != Task`」本来就冗余 ——
  模块 issue 的 sub-issue 按构造就是 task，层级已编码了这个身份。

  所以不新增 tracker 模式，改为让 `github` 模式自适应：`/setup-convention`
  探测一次，把结果写进 `.agent/state.json` 的 `issueTypes`，
  `spec-github-bridge` 据此决定加不加 `--type`。**流程一步不少**，
  只失去按 type 跨仓筛选的能力。

- `spec-github-bridge` 增加「issue types 可用性」章节和两条 Common Rationalizations

### 变更

- `/setup-convention github` 在个人仓库上从**阻塞**改为**降级 + 告知**

### 已知限制（补充）

- 硬加 `--type` 会**留下孤儿 issue** —— gh 先把 issue 建出来再校验 type，
  失败时不回滚。实测确认。所以必须读 `state.json` 的 `issueTypes`，不要试错。
- 额度（官方文档）：sub-issue 每个父 issue **100 个**、嵌套 **8 层**、
  每种依赖关系 **50 个**。本插件只用到 3 层，远未触顶。

## [0.3.0] - 2026-08-26

### 新增

- **`/verify-artifacts`** —— 产物落地校验（只读）。`phase-guard` 回答「现在在哪个
  阶段」，它回答「已经落下的产物对不对」。整套约定从头到尾都是**提示词**，
  软指令必须配硬检测，否则跑歪了没人知道。覆盖 9 类检查：

  | 层 | 检查 |
  |---|---|
  | 能力图 | 模板占位符未填 / 评审未勾选 / module id 非 kebab-case |
  | spec | **文件名 ↔ 能力图 module id 比对** |
  | 目录 | 根目录 `SPEC*.md` / `tasks/` 缺命名空间 / `todo.md` 与 tracker 并存 |
  | plan | tracker 模式下仍是 checklist / 没写 tracker 位置 |
  | GitHub | Epic sub-issue 数 ≠ 模块数 / issue 正文粘贴 spec 全文 / PR 缺 `Closes #n` / 分支 task 不属于 activeModule |

  其中 spec 文件名比对补的是最阴险的一类漂移：`phase-guard.sh:80` 只数
  `spec/*.md` 的**数量**，从不跟能力图比对 module id。能力图写 `identity`、
  模型建了 `spec/user-identity.md`，阶段照样往前推，下游全部静默错位。

- `setup-convention.sh` 增加 **issue types 可用性探测**。`--type Feature/Task`
  依赖 GitHub issue types，这是**组织级功能，个人仓库用不了**。原先只查 gh 版本
  和 `--parent` 参数存在性 —— 这两项在个人仓库上一样全绿，然后 `/sync-map`
  的第一条命令就炸。探测不到时降级为警告，绝不假阻塞。
- `test-verify-artifacts.sh` —— 16 个断言，含「合规项目零误报」和「local 模式的
  checkbox 不误报」两条反向用例

### 修复

- **P0：`setup-convention.sh` 的 github 前置检查有 40% 概率假阻塞。**
  `gh issue create --help | grep -q -- "--parent"` —— `grep -q` 命中即关管道，
  还在输出的 `gh` 吃到 SIGPIPE(141)，`set -o pipefail` 把它传出来，判断为假。
  **实测 30 次里 12 次假阻塞**，且错误信息是误导性的「跑 type -a gh 检查 PATH」。
  改 herestring 后 30/30 稳定。
- 同类问题全仓库扫出并修掉 5 处（`setup-convention.sh` ×2、`phase-guard.sh` ×1、
  `validate.sh` ×1、`test-phase-guard.sh` ×1）。其中 `phase-guard.sh:94` 的
  `find tasks -name todo.md | grep -q .` 会漏报「todo.md 与 tracker 并存」。
- CLAUDE.md 加了这条禁令，`/verify-artifacts` 的实现和测试都不用管道

### 已知限制（补充）

- github 模式需要**组织仓库**，个人仓库请用 local 模式
- `verify-artifacts` 的 GitHub 层仍未经端到端实测（缺可用的组织仓库）

## [0.2.1] - 2026-08-26

### 修复

- **P0：macOS 上 hook 静默崩溃。** `$VAR` 后紧跟全角括号（如
  `"…Closes #$BRANCH_ISSUE）"`）时，macOS 自带的 bash 3.2 会把该字符的首字节
  吃进变量名，配合 `set -u` 直接致命退出。共 7 处：

  | 文件 | 影响 |
  |---|---|
  | `phase-guard.sh` ×2 | 进入 `TASK_READY`（准备开 PR 那一刻）hook 就死，且 hook 失败是静默的 |
  | `setup-convention.sh` ×4 | local 模式安装无声失败，`CLAUDE.md` 声明块根本没写进去 |
  | `validate.sh` ×1 | 缺执行位时的提示语 |

  全部改为 `${VAR}`。

### 新增

- `scripts/check-bash32.py` —— 静态检查这一类多字节解析陷阱，已接入 `validate.sh`
- CI 加 macOS matrix 并显式用 `/bin/bash` —— 原先只跑 ubuntu（bash 5，多字节安全），
  所以这个 bug 在 CI 里永远是绿的

### 变更

- 模板里过期的「本块由 install.sh 生成」改为实际的 `/setup-convention`
- README / CLAUDE.md 的测试数量从「12 个场景」更正为 15 个断言
- **明确最低上游版本：commit `5a5ea45`（2026-08-21）。** 更早的版本里
  `spec-driven-development` 的 Phase 0 和 `planning-and-task-breakdown` 的
  Task List Target **根本不存在**（实测 `7829ffd` / 2026-07-26：175 个文件、
  两者全树 0 命中），本插件的五个缺口全部悬空、症状是「Phase 0 永远不触发」。
  已写进 README 依赖章节、`docs/design.md` 参考章节和 `docs/upstream-analysis.md` 顶部
- `docs/upstream-analysis.md` 按 commit `5a5ea45` 重新核对：**五个缺口一个都没被上游补掉**。
  补了结果表、逐条验证命令；修正行号漂移（Task List Target 155→150、三条约束 60-64→59-63）；
  注明上游 `hooks/` 目录新增了 `sdd-cache-*` / `simplify-ignore` 但**均未注册进 `hooks.json`**

## [0.2.0] - 2026-08-26

### 新增

- `hooks/setup-convention.sh` —— **确定性执行**的安装脚本，`/setup-convention`
  改为调用它而不是让 LLM 逐步解释。写文件的幂等性和安全性不能有非确定性。
- `--dry-run` 支持
- `/teardown-convention` —— 移除项目约定，保留用户的 spec/plan 内容
- 完整的手动安装章节（README），含可直接复制的 CLAUDE.md 声明块原文，
  AI agent 可不依赖命令自行完成安装
- setup 脚本的回归测试（dry-run 零写入 / 不覆盖用户内容 / 幂等）

### 修复

- 测试脚本在 `cd` 到临时目录后相对路径失效，导致误报

### 已知限制（补充）

- `spec-github-bridge` 里的 gh 命令未经端到端实测
- 已启用 + `gh` 网络调用的 hook 耗时未实测（无 gh 环境下为 ~154ms）
- 文案硬编码中文
- Windows 需 WSL 或 Git Bash

## [0.1.0] - 2026-08-26

首个版本。

### 新增

- `phase-guard.sh` —— UserPromptSubmit hook，注入链路状态并检测断链
  - 9 个阶段的状态机（IDLE / MAP_ONLY / SPECED / TRACKED / PLANNED / TASK_CLAIMED / BUILDING / TASK_READY / MODULE_DONE）
  - 三种 tracker 模式：`github` / `none` / `other`
  - `gh` 不可用时自动降级，不误报
  - 未声明约定的仓库静默退出
- `/setup-convention` —— 在项目中落地目录约定
- `/phase` —— 主动查询链路状态
- `/sync-map` `/next` `/deliver` —— GitHub Issue 流程命令
- `spec-github-bridge` skill —— 四个操作的完整流程
- 三份模板：GitHub 模式声明块、本地模式声明块、能力图

### 已知限制

- 任务层自动化只覆盖 `github` 和 `none` 两种模式，GitLab / Jira 仅检测到 plan 层
- 需要 `gh` ≥ 2.94.0（`--type` / `--parent` / `--blocked-by`）
