# Spec: skill-bridge-hooks

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

为 `spec-guard` 构建跨 Claude Code / OpenAI Codex / Antigravity（AGY）三宿主的 Hook 适配与双轨合流层（M2），打通运行期按需调度与去重冷却：
1. **AGY `invocationNum == 0` 门控与零写入**：升级 `hooks/agy-phase-guard.sh`，在 `PreInvocation` 事件中仅放行 `invocationNum == 0`（或缺失/`null`），非零值或非法值直接输出 `{}` 并退出 `0`（含无 Python 降级正则分支）；`SessionStart` 不受该门控限制；所有 `python3` 调用均带 `-B` / `PYTHONDONTWRITEBYTECODE=1`。
2. **三宿主只读 Transcript 冷却**：扩展 `hooks/session_context.py`，支持 AGY `transcript.jsonl` 的 `SYSTEM_MESSAGE`（`source` 为 `SYSTEM_SDK`/`SYSTEM`）、`CHECKPOINT` 压缩边界与 `USER_INPUT` 轮次；新增 `<!-- sg-spot: id1,id2 -->` 只读 4 轮冷却提取 `spot_cooldown_ids`（压缩即复位，忽略正文伪造标记）与 `--spot-cooldown` 选项，保持默认 3 行输出不变。
3. **`phase-guard.sh` 双轨合流与 Spot 快路径**：统一基于 `workflow`（`.agent/config.json` `off|strict|lite`）与历史块/`state.json` 的形态 B 激活判定（`workflow="off"` 覆盖旧信号，linked-project 一致生效）；未激活形态 B 的项目在 `UserPromptSubmit` + `skillBridge=auto` 时经内存快路径按需单进程调用 `skill_router.py spot` 注入 1–2 行，短输入/未装 `agent-skills`/禁用/`SessionStart` 保持 0 次 `python3` 启动与静默退出，长输入进入单进程 `skill_router.py spot` 纯内存预检且未命中立即静默退出；已激活形态 B 项目在同轮按 `- Skill：` 行自动剔除 Pipeline 已覆盖技能，仅保留额外单点诉求。
4. **`module_stage.py` 动态化与 `interface.json 1.29`**：移除 `module_stage.py` 硬编码 `SKILL_TABLE`，改为调用 `skill_router.route_pipeline()` 动态生成 `- Skill：` 行，同时 100% 保持 `skillLog` 与 `map_view.py` 契约不变；`interface.json` 升次版本 `1.28 -> 1.29` 并增量登记 `skillBridge`；同步更新 `scripts/check-interface.py`、`scripts/test-checkers.sh` 与 `docs/design.md`。

## 边界与不做

- **严禁写入磁盘状态或触碰 M3/M4 文件**：Hook 全程只读、不写任何文件与 `__pycache__`；本模块不修改 `project_config.py`、`setup-convention.sh`、`teardown-convention.sh`、`project_link.py`，不搬迁测试文件出发布包。
- **严禁执行网络或 `git push`**：不调用任何 LLM API 或外部网络命令。
- **向后兼容下游契约**：`autopilot-hub`、`module-crew`、`decision-inbox`、本地 Epiq 账本提醒、`interface.json` 1.0–1.28 所有既有字段及 `map_view.py` 语义保持 100% 不变。

## 验收标准

- **AC1（AGY 门控与无 Python 降级）**：`agy-phase-guard.sh` 在 `PreInvocation` 下对 `invocationNum=0` 或缺失/`null` 放行，对 `1`、`2`、`"1"`、`true` 输出 `{}` 并退出 `0`（含无 Python 分支）；`SessionStart` 带非零 `invocationNum` 仍正常处理；冷启动不产生 `__pycache__`。
- **AC2（跨三宿主只读 4 轮冷却）**：`session_context.py` 正确识别 Claude `hook_additional_context`、Codex `developer` 与 AGY `SYSTEM_MESSAGE` 注入的 `<!-- sg-spot: ... -->`；在最近压缩边界后 4 轮用户交互窗内生效，超 4 轮或压缩后复位，忽略用户/助手正文伪造标记；默认 3 行 CLI 输出不变。
- **AC3（`phase-guard.sh` 快路径、统一激活与双轨去重）**：无形态 B 激活信号的项目在高置信 Spot 命中时输出合法 JSON 并按三宿主及 MCP 差异化降级，在 `SessionStart`/未装 `agent-skills`/`SPEC_GUARD_SKILL_BRIDGE=off|pipeline-only`/短输入下保持静默与 0 额外启动；`.agent/config.json` `workflow=strict|lite` 激活形态 B、`workflow=off` 强制停用（含 linked-project 一致）；形态 B 同轮不重复注入已在 `- Skill：` 列出的技能。
- **AC4（`module_stage.py` 动态 Pipeline 接入）**：`module_stage.skill_line()` 通过 `skill_router.route_pipeline()` 动态生成，已安装 `agent-skills`（及 `delegate`）时输出对应提示、缺失 `chrome-devtools` 时按宿主降级、未安装时优雅降级；`skill_log` 与 `skillLog` 契约完全不变。
- **AC5（`interface.json 1.29` 与 `docs/design.md` 契约同步）**：`interface.json` 升为 `1.29` 并完整声明 `skillBridge`；`scripts/check-interface.py` 与 `scripts/test-checkers.sh` 校验通过；`docs/design.md` 准确说明形态 A 按需注入后的静默不变量演进与 `1.29` 接口。
- **AC6（回归与跨 Agent 终检全绿）**：`test_session_context.py`、`test-agy-hook-entry.sh`、`test-phase-guard.sh`、`test_sg_skill_map.py`、`test_map_view.py`、`test_skill_bridge.py`、`scripts/test-checkers.sh` 与全量 `scripts/validate.sh` 退出 `0`，通过 `Codex delivery` 只读终检且无本机路径泄漏。
