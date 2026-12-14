# 总体技术方案：`spec-guard` 外设手眼鼻与自进化能力体系

> 对应 PRD：`spec/overall/agent-capability-evolution-prd.md`  
> 适用仓库：`spec-guard-plugin`（承载插件 `plugins/spec-guard`）  
> 覆盖宿主：Antigravity（AGY） / OpenAI Codex / Claude Code  
> 约束基线：Python 探针与路由（`sibling_plugins.py` / `skill_router.py`）纯只读、零 `subprocess`、零联网、零第三方依赖（Python 3.9+ 标准库）；Shell Hook 壳兼容 macOS Bash 3.2，无 `agent-skills` 且未命中感官预筛时保持 0 次 `python3` 启动；公开仓零私有路径。

## 现状调研

- 现有 `plugins/spec-guard/hooks/sibling_plugins.py` 已支持跨 Claude Code（`.mcp.json` / `.claude.json`）、Codex（`config.toml`）、AGY（`antigravity/mcp_config.json` / `mcp_config.json` / 插件 `mcp_config.json`）的零子进程只读 MCP 探测与伴侣插件探测。
- 现有 `plugins/spec-guard/hooks/skill_router.py`（接口 `1.29`）仅路由依赖 `agent-skills` 的 26 项 Skill；`phase-guard.sh` 在 `host_has_agent_skills_candidate` 为假时直接短路，导致未装 `agent-skills` 时或面向用户级 Chrome / 桌面 GUI 的外设无法按需路由。
- 现有 `plugins/spec-guard/hooks/state_paths.py` 已统一本机状态根目录 `~/.spec-guard/`（可用 `SPEC_GUARD_STATE_DIR` 覆盖），受 `scripts/check-state-paths.py` 守护。

## 影响面

- **V1（`sensory-tooling-bridge`）**：`plugins/spec-guard/registry/capabilities-catalog.json`（新增）、`plugins/spec-guard/registry/host-profiles.json`、`plugins/spec-guard/hooks/{sibling_plugins.py,skill_router.py,phase-guard.sh}`、`plugins/spec-guard/interface.json`（`1.29` → `1.30`）、`docs/design.md`、`README.md`、`README.en.md`、`tests/{test_skill_bridge.py,test_map_view.py,test_sg_skill_map.py}`。
- **V2（`tool-sensing-learning`，后续模块）**：轻量领域感知引导、本机学习档案（`~/.spec-guard/learned-tools/`）与只读/确认式管理 CLI。
- **V3（`workflow-distillation`，后续模块）**：轨迹账本（`~/.spec-guard/pattern-journal/`）、4+1 级沉淀引导（联动 `kb:save`）与新陈代谢清理。

## 技术选型

- 纯 Python 3.9+ 标准库（`json`、`re`、`pathlib`、`os`）与 macOS Bash 3.2 内建语法，零第三方运行时依赖。
- 声明式 JSON 注册表驱动路由与宿主薄壳差异，遵循 Model-Forward 哲学：确定性代码只负责客观事实探测、安全红线与轻提醒，领域判断与长尾工具搜索交由模型自主完成。

## 架构

```mermaid
flowchart LR
  P["用户输入 / 会话上下文"] --> G["phase-guard.sh / agy-phase-guard.sh\n纯 Bash 快速门控"]
  G --> E["sibling_plugins.py\n三宿主只读 MCP/插件探针"]
  C1["registry/capabilities-catalog.json\n基础手·眼·鼻 5 项外设"] --> R["skill_router.py\n双轨路由 + doctor 体检"]
  C2["registry/skills-catalog.json\n26 项方法论 Skill"] --> R
  H["registry/host-profiles.json\nAGY / Codex / Claude 薄壳"] --> R
  E --> R
  L["(V2/V3 预留) ~/.spec-guard/\nlearned-tools & pattern-journal"] -.-> R
  R --> OUT["单轮 <= 2 条去重注入 / doctor JSON"]
```

## 目录结构

- `plugins/spec-guard/registry/capabilities-catalog.json`：V1 新增基础外设声明目录（与 `skills-catalog.json` 正交隔离）。
- `plugins/spec-guard/registry/host-profiles.json`：各宿主新增 `capabilityProfiles` 薄壳映射。
- `plugins/spec-guard/hooks/{sibling_plugins.py,skill_router.py,phase-guard.sh}`：探测别名归一化、能力路由与门控合流。
- `docs/design.md` 与 `~/.spec-guard/`（V2/V3 启用时登记至 `docs/design.md` 状态文件布局，V1 不写盘）。

## 数据模型

- **`capabilities-catalog.json`（`schemaVersion: 1`）**：每项包含 `id`（kebab-case，兼容 `<!-- sg-spot: ... -->` 4 轮冷却）、`organ`（`hand` / `eye` / `hand-eye` / `nose`）、`spot`（`enabled`、`priority`、`actionPatterns`、`domainPatterns`、`strongPatterns`、`excludePatterns`）、`mcp`（`preferred`、`aliases`）、`supersedesSkills`（同轮与 Skill 去重列表）与可选 `platformNote`。
- **`host-profiles.json`（`capabilityProfiles`）**：按宿主声明每项外设的 `configuredZh/En`、`disabledZh/En`、`missingZh/En`（含安全红线与平台说明）及可选 `nativeZh/En`。
- **V2/V3 预留本机状态（V1 不创建）**：`~/.spec-guard/learned-tools/` 与 `~/.spec-guard/pattern-journal/` 统一由 `state_paths.py` 派生路径，仅显式命令写入，Hook 严格只读。

## 实现方案

1. **V1（`sensory-tooling-bridge`）**：独立于 `agent-skills` 提供 5 项基础外设（`user-browser`、`browser-devtools`、`desktop-control`、`browser-preview`、`docs-lookup`）的三宿主只读探测、单轮合并去重（Skill + 外设总计 `<= 2` 项）与 `doctor` 体检扩展；`phase-guard.sh` 在无 `agent-skills` 且命中纯 Bash 感官预筛词时放行至 `skill_router.py`，其余非感官对话保持 0 次 `python3` 启动。
2. **V2（`tool-sensing-learning`）**：在 Hook 只读读取本机学习档案与冷却记录，并注入“原生/已有 CLI → 已装停用/未鉴权 → 社区市场新装”反膨胀引导。
3. **V3（`workflow-distillation`）**：记录试错/纠偏轨迹并在达阈值时提供 4+1 级沉淀预览与 `doctor` 过期清理。

## 接口和数据改动

- `plugins/spec-guard/interface.json` 从 `1.29` 升为 `1.30`（向后兼容增量扩展）：`skillBridge` 保持 `schemaVersion: 1` 及全部旧字段不变，`doctor --json` 增量增加 `capabilities` 与 `capabilitySummary` 字段。
- `load_registry()` 返回签名保持 `(catalog, profiles)` 不变，新增 `load_capabilities()` 避免破坏下游测试与调用方。

## 风险与回滚

- **误触发日常开发对话**：通过双信号非重叠正则 + 排除词 + Bash 快速门控（确保普通排错/单测句 0 次启动）+ 负样本测试锁定，且受 `skillBridge=off|pipeline-only` 总开关一键关闭。
- **跨宿主误导（如非 macOS 或隔离浏览器）**：通过 `host-profiles.json` 三宿主薄壳按平台和宿主特性精确措辞，严禁擅自拉起第三方桌面 Harness。
- **关闭与完整回滚**：日常仅需在项目或环境将 `skillBridge` 设为 `off` / `pipeline-only` 即可零改动关闭外设路由；若需完整回退至 `1.29`，需一并恢复 `capabilities-catalog.json` 删除、`host-profiles.json` / `sibling_plugins.py` / `skill_router.py` / `phase-guard.sh`、`interface.json`（`1.30 -> 1.29`）、`docs/design.md`、中英 `README` 与 `tests/{test_skill_bridge.py,test_map_view.py,test_sg_skill_map.py}` 的接口版本及单测断言，并保证不动 T4 版本清单与 `scripts/validate.sh`。

## 方案取舍

- **选项 A（采用）**：新增正交的 `capabilities-catalog.json` 与 `host-profiles.json` `capabilityProfiles`，与 `skills-catalog.json` 26 项契约彻底隔离，通过 `supersedesSkills` 在路由汇总阶段去重。
- **选项 B（放弃）**：把外设直接塞进 `skills-catalog.json`。会破坏既有 `agent-skills` 26 项总数契约、混合方法论与外设语义，并在未装 `agent-skills` 时被前置门控跳过，故不采用。
