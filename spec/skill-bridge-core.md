# Spec: skill-bridge-core

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

为 `spec-guard` 构建跨 Claude Code / OpenAI Codex / Antigravity（AGY）三宿主的 `agent-skills` 按需融合核心层（M1），实现：
1. **声明式注册中心**：`registry/skills-catalog.json`（覆盖 `agent-skills` 26 项 Skill 的阶段、作用域、双语双信号 Spot 匹配与外部 MCP 依赖）与 `registry/host-profiles.json`（三宿主原生能力画像、策略覆写、搭档协同与差异化降级语）。
2. **三宿主零子进程只读探针**：扩展 `sibling_plugins.py`，新增 `detect_agent_skills(project, host)`、`detect_mcp_servers(project, host)` 与 `detect_companions(project, host)`，仅读本地可信文件（零 `subprocess`、零网络、有字节与项数上限、拒绝越界符号链接）。
3. **纯函数双轨路由引擎 + 自检入口**：新增 `hooks/skill_router.py`（提供 `spot`、`pipeline`、`doctor` 能力）及三宿主自检入口 `skills/skill-bridge/SKILL.md` + `commands/skill-bridge.md`，同步登记 `docs/commands.md`。

## 边界与不做

- **不改运行期 Hook 入口与旧状态机**：本模块（M1）不修改 `phase-guard.sh`、`agy-phase-guard.sh`、`session_context.py`、`module_stage.py`、`project_config.py`、`setup-convention.sh`、`teardown-convention.sh`、`interface.json`（由 M2/M3 接入）。
- **不复制上游 Skill 正文**：仅声明路由元数据与加载模板，不内置 `agent-skills` 26 份 `SKILL.md`。
- **不启动子进程与 LLM**：探针与路由严禁调用 `git` 等子进程或任何 LLM API；Claude 插件设置读取强制使用 `main_checkout_local_settings_from_files`。
- **不写入任何磁盘状态**：Hook 辅助脚本运行加 `-B`，路由与体检严格只读。

## 验收标准

- **AC1（注册表完备性）**：`registry/skills-catalog.json` 覆盖全部 26 项 `agent-skills`（1 项 `skip`、5 项 `pipeline`、20 项 `spot`/`both`），`registry/host-profiles.json` 完整定义 `claude`、`codex`、`agy` 三宿主画像，所有正则可编译且无本机路径。
- **AC2（Spot 精准度与零误触发）**：≥ 32 条中英混合正/负样本测试集通过——≥ 20 条正样本覆盖 12 高频域与 8 显式域（命中率 ≥ 95%，单轮上限 ≤ 2 个 Skill）；≥ 12 条负样本覆盖寒暄/确认/纯概念解释/极简改名改文案及 Pipeline 专属隔离（误触发率 = 0%）；路由延迟 `< 30ms`。
- **AC3（三宿主零子进程探测与安全边界）**：`detect_agent_skills`、`detect_mcp_servers`、`detect_companions` 在 patch `subprocess.run` 断言下零子进程调用；正确处理插件安装 + 通用 skills 目录、部分安装子集、未安装静默降级、越界软链拒绝、`64 KB` 超大配置文件安全降级与控制字符路径净化。
- **AC4（MCP 三态与条件提示）**：`detect_mcp_servers` 正确区分 `configured`、`disabled`、`unknown` 与多作用域覆盖优先级；`browser-testing-with-devtools` 缺失 `chrome-devtools` MCP 时在 AGY / Codex / Claude 各自输出对应降级指引，已配置时输出条件式提示。
- **AC5（Pipeline 映射与冷却过滤）**：`route_pipeline` 按 `review-first`/`confirm`/`overall`/`design`/`build`/`final` 及实装情况返回可用提示；`route_spot` 正确执行 `cooldown_ids` 与 `exclude_ids` 过滤并附 `<!-- sg-spot: ... -->`。
- **AC6（自检入口与仓库校验全绿）**：`skill-bridge doctor --json` 返回 `schemaVersion: 1` 完整报告；`commands/skill-bridge.md`、`skills/skill-bridge/SKILL.md`、`docs/commands.md` 通过 `check-command-parity`、`check-command-table`、`check-command-names`；全量 `scripts/validate.sh`（含 Python 3.9 兼容与 `python3 -B` 冷启动无写入检查）通过。
