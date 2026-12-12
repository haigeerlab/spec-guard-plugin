# Spec: skill-bridge-core

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

为 `spec-guard` 构建跨 Claude Code / OpenAI Codex / Antigravity（AGY）三宿主的 `agent-skills` 按需融合核心层（M1），实现声明式注册中心（26 项 Skill 与三宿主画像）、零子进程三宿主只读探针及纯函数双轨路由引擎与自检入口，让已安装 `agent-skills` 在各宿主按需单点补位，未安装时静默优雅降级。

## 给谁用

- 跨 Claude Code / Codex / AGY 使用的普通仓与 `spec-guard` 工程仓维护者及 AI 会话（形态 A 与形态 B）。
- 插件上游 Hook（M2 `phase-guard.sh`、`module_stage.py`）：调用 `skill_router.py` 完成 Spot 与 Pipeline 路由。
- 插件排障者：运行 `/spec-guard:skill-bridge`（或 `skill_router.py doctor --json`）查看本机宿主探测、MCP 状态与可用能力矩阵。

## 使用场景

- 形态 A 普通项目出现高置信工程单点诉求（如浏览器排查、TDD、调试、安全审计）时，按当前宿主画像与实装子集输出单点补位建议。
- 缺失 `chrome-devtools` MCP 时，在 AGY / Codex / Claude 输出差异化降级提示而非报错阻塞。
- 形态 B 工程仓在不同阶段由 `route_pipeline` 按实装插件与 MCP 状态动态生成 `- Skill：` 提示行，同时剔除重叠技能并过滤冷却窗口内的推荐。

## 业务规则和异常情形

1. **声明式注册中心**：`registry/skills-catalog.json` 覆盖 `agent-skills` 26 项 Skill（1 项 `skip`、5 项 `pipeline`、20 项 `spot`/`both`），`registry/host-profiles.json` 定义 `claude`、`codex`、`agy` 三宿主能力画像、策略覆写、搭档协同与差异化降级语；所有正则可编译且零本机路径。
2. **三宿主零子进程只读探针**：`sibling_plugins.py` 新增 `detect_agent_skills(project, host)`、`detect_mcp_servers(project, host)` 与 `detect_companions(project, host)`，仅读本地可信文件（零 `subprocess`、零网络、有 `64 KB` 字节与项数上限、拒绝越界符号链接、净化控制字符路径）；Claude 设置读取使用 `main_checkout_local_settings_from_files`。
3. **纯函数双轨路由与冷却过滤**：`skill_router.py` 提供 `route_spot`、`route_pipeline`、`doctor`；未安装 `agent-skills` 静默降级，`browser-testing-with-devtools` 区分 `configured`/`disabled`/`unknown` 三态，Spot 单轮上限 `<= 2` 个 Skill，执行 `cooldown_ids` / `exclude_ids` 过滤并附 `<!-- sg-spot: ... -->`。
4. **自检入口**：提供 `skills/skill-bridge/SKILL.md`、`commands/skill-bridge.md` 并同步登记 `docs/commands.md`。

## 不做什么

- **不改运行期 Hook 入口与旧状态机**：本模块（M1）不修改 `phase-guard.sh`、`agy-phase-guard.sh`、`session_context.py`、`module_stage.py`、`project_config.py`、`setup-convention.sh`、`teardown-convention.sh`、`interface.json`（由 M2/M3 接入）。
- **不复制上游 Skill 正文**：仅声明路由元数据与加载模板，不内置 `agent-skills` 26 份 `SKILL.md`。
- **不启动子进程与 LLM**：探针与路由严禁调用 `git` 等子进程或任何 LLM API。
- **不写入任何磁盘状态**：Hook 辅助脚本运行加 `-B`，路由与体检严格只读。

## 成功标准

- **S1（注册表完备性）**：`registry/skills-catalog.json` 覆盖全部 26 项 `agent-skills`，`registry/host-profiles.json` 完整定义 `claude`、`codex`、`agy` 三宿主画像，所有正则合法且无本机路径泄漏。
- **S2（Spot 精准度与零误触发）**：≥ 32 条中英混合正/负黄金样本通过——≥ 20 条正样本命中率 ≥ 95%（单轮上限 ≤ 2）；≥ 12 条负样本误触发率 = 0%；路由延迟 `< 30ms`。
- **S3（零子进程探测、安全边界与 MCP 三态）**：三宿主探针零 `subprocess` 调用，正确处理越界软链、`64 KB` 超限、未安装静默降级及 MCP `configured`/`disabled`/`unknown` 三态条件提示。
- **S4（Pipeline 映射、冷却与自检全绿）**：`route_pipeline` 与 `route_spot` 冷却逻辑通过单测，`skill-bridge doctor --json` 返回 `schemaVersion: 1`，仓库 `scripts/validate.sh` 全部通过。

## 待定问题

- 无未决产品需求问题；运行期 Hook 挂接由 M2 承接。
