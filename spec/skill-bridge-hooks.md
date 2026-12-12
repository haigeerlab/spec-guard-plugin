# Spec: skill-bridge-hooks

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

为 `spec-guard` 构建跨 Claude Code / OpenAI Codex / Antigravity（AGY）三宿主的 Hook 适配与双轨合流层（M2），打通运行期按需调度、AGY 单轮去重门控、`<!-- sg-spot: ... -->` 4 轮冷却与 `module_stage.py` 动态 Pipeline 接入。

## 给谁用

- Antigravity / Claude Code / Codex 三宿主实时 Hook 运行时与接入用户。
- `spec-guard` 内部下游模块与状态接口消费方（读取 `interface.json 1.29` 与 `map_view.py --json`）。

## 使用场景

- AGY 同轮连续工具调用时，仅首次 `invocationNum=0`（或缺失/`null`）触发 Hook 注入，后续调用立即零开销静默跳过。
- 三宿主在多轮对话中按最近压缩边界计算 4 轮 `<!-- sg-spot: ... -->` 冷却，避免同话题重复刷屏，压缩后自动复位。
- 形态 A（非激活仓库）与形态 B（激活仓库）在同一 `phase-guard.sh` 入口下合流：形态 A 仅高置信命中时单进程调用 `skill_router.py spot`；形态 B 同轮自动剔除 `- Skill：` 已列出的技能。

## 业务规则和异常情形

1. **AGY `invocationNum == 0` 门控与零写入**：`hooks/agy-phase-guard.sh` 在 `PreInvocation` 仅放行 `invocationNum == 0`（或缺失/`null`），非零或非法值输出 `{}` 并退出 `0`（含无 Python 正则降级分支）；`SessionStart` 不受限；所有 `python3` 调用均带 `-B` / `PYTHONDONTWRITEBYTECODE=1`。
2. **三宿主只读 Transcript 冷却**：`hooks/session_context.py` 解析 Claude `hook_additional_context`、Codex `developer` 与 AGY `transcript.jsonl` `SYSTEM_MESSAGE`（`SYSTEM_SDK`/`SYSTEM`）及 `CHECKPOINT` 压缩边界，提取 4 轮窗口内 `spot_cooldown_ids`（压缩即复位，忽略正文伪造标记）并提供 `--spot-cooldown` CLI，默认 3 行输出保持不变。
3. **`phase-guard.sh` 双轨合流与 Spot 快路径**：统一基于 `.agent/config.json` 的 `workflow`（`off|strict|lite`）与历史块/`state.json` 的形态 B 激活判定（`workflow="off"` 覆盖旧信号，linked-project 一致）；形态 A 仅在 `UserPromptSubmit` + `skillBridge=auto` 且非短输入/非禁用时单进程调用 `skill_router.py spot`；形态 B 同轮剔除 `- Skill：` 重叠项。
4. **`module_stage.py` 动态化与 `interface.json 1.29`**：移除硬编码 `SKILL_TABLE` 改用 `skill_router.route_pipeline()`，100% 保持 `skillLog` 与 `map_view.py` 契约不变；`interface.json` 升至 `1.29` 并增量登记 `skillBridge`，同步更新 `scripts/check-interface.py`、`scripts/test-checkers.sh` 与 `docs/design.md`。

## 不做什么

- **严禁写入磁盘状态或触碰 M3/M4 文件**：Hook 全程只读、不写任何文件与 `__pycache__`；本模块不修改 `project_config.py`、`setup-convention.sh`、`teardown-convention.sh`、`project_link.py`，不搬迁测试文件出发布包。
- **严禁执行网络或 `git push`**：不调用任何 LLM API 或外部网络命令。
- **向后兼容下游契约**：`autopilot-hub`、`module-crew`、`decision-inbox`、本地 Epiq 账本提醒、`interface.json` 1.0–1.28 所有既有字段及 `map_view.py` 语义保持 100% 不变。

## 成功标准

- **S1（AGY 门控与无 Python 降级）**：`agy-phase-guard.sh` 在 `PreInvocation` 对 `invocationNum=0`/缺失/`null` 放行，对非零/非法值输出 `{}` 退出 `0`（含无 Python 分支），`SessionStart` 不受限且冷启动 0 `__pycache__`。
- **S2（跨三宿主只读 4 轮冷却）**：`session_context.py` 跨三宿主精确提取 `<!-- sg-spot: ... -->`、4 轮越窗/压缩后复位、忽略正文伪造且默认 3 行 CLI 输出不变。
- **S3（`phase-guard.sh` 快路径、统一激活与双轨去重）**：形态 A 高置信命中注入合规 JSON 并按宿主/MCP 降级，未命中/短输入/禁用 0 额外启动；`workflow=strict|lite|off` 与同轮 Pipeline/Spot 去重全绿。
- **S4（动态 Pipeline 接入、`interface.json 1.29` 与终检全绿）**：`module_stage.skill_line()` 动态化、`interface.json` 升 `1.29` 通过 `check-interface.py` 与 `docs/design.md` 同步，全量 `scripts/validate.sh`、`test-phase-guard.sh` 与 `Codex delivery` 终检通过。

## 待定问题

- 无；纯配置项目接入与迁移由 M3 承接。
