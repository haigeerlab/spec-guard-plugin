# 技术方案: sensory-tooling-bridge

需求文档：`spec/sensory-tooling-bridge.md`；总体技术方案：`spec/overall/agent-capability-evolution-design.md`。

## 现状调研

- `plugins/spec-guard/hooks/sibling_plugins.py` 已实现三宿主 MCP 只读探测，但缺少按别名列表解析三态的聚合函数。
- `plugins/spec-guard/hooks/skill_router.py` 仅加载 `skills-catalog.json`（26 项 Skill）并在 `agent-skills` 未安装时直接返回空结果。
- `plugins/spec-guard/hooks/phase-guard.sh` 的 `run_spot_only` 在 `host_has_agent_skills_candidate` 返回假时直接退出，导致未装 `agent-skills` 时无法触发感官外设路由。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/registry/capabilities-catalog.json` | 新增 5 项基础外设目录与中英双信号正则 |
| `plugins/spec-guard/registry/host-profiles.json` | 为 `agy` / `codex` / `claude` 新增 `capabilityProfiles` |
| `plugins/spec-guard/hooks/sibling_plugins.py` | 新增 `resolve_mcp_alias_state` 别名状态解析 |
| `plugins/spec-guard/hooks/skill_router.py` | 新增 `load_capabilities`、`match_capability_candidates`、`route_capabilities`，扩展 `spot` 合流与 `doctor` 体检 |
| `plugins/spec-guard/hooks/phase-guard.sh` | 新增 `raw_may_match_capability` 放行未装 `agent-skills` 时的感官意图 |
| `plugins/spec-guard/interface.json`、`docs/design.md`、`README.md`、`README.en.md` | 接口升 `1.30`，同步外设路由与体检文档 |
| `tests/test_skill_bridge.py`、`tests/test_map_view.py`、`tests/test_sg_skill_map.py` | 新增 V1 全矩阵单测并同步接口版本号断言 |

## 实现方案

1. 保持 `skills-catalog.json` 与 `load_registry()` 完全不动，新增 `load_capabilities()` 读取 `capabilities-catalog.json`。
2. **三宿主入口与状态映射**：AGY 由 `agy-phase-guard.sh`（`invocationNum==0` 放行）转入 `phase-guard.sh`，Claude/Codex 直接进入 `phase-guard.sh`；`sibling_plugins.resolve_mcp_alias_state(mcps, aliases)` 按 `_norm_mcp_name` 查找别名，按 `configured > disabled > unknown > absent` 返回 `(state, matched_name)`。`unknown`（配置不完整或来源受限）在 `mcpServers` 中如实保留，在路由与 `doctor` 就绪分类中保守按 `missing` 处理（`browser-preview` 复用别名探针，识别 `configured` / `disabled` / `missing` 三态）；`browser-preview` 在 AGY 走 `native`、在 Codex 看 `codex-browser` 伴侣或回退已配/已禁用浏览器 MCP、在 Claude 复用已配/已禁用浏览器 MCP 或报 `missing`。
3. **信任边界与安全渲染**：探针仅向外传递归一化状态与内建目录预声明的别名标识（`matched_name` 仅取自 `capabilities-catalog.json` 声明的归一化别名白名单），配置中的 `command`、路径、参数、凭据及外部网页/屏幕文本绝不进入渲染文案；所有四态（`configured`/`disabled`/`missing`/`native`）文案均固含安全免疫约束。
4. **合流、去重与门控**：`skill_router.py spot` 先过滤 `exclude`/`cooldown` 再路由 Skill（`<= 2`），剩余预算最多补 1 项未被 `supersedesSkills` 覆盖的 Capability（合计 `<= 2`），统一写入 `<!-- sg-spot: ... -->`（仅含实际输出项）；`phase-guard.sh` 的纯 Bash 3.2 `raw_may_match_capability` 覆盖 `capabilities-catalog.json` 核心域词并在 `skillBridge=off|pipeline-only` 时提前退出。

## 接口和数据改动

| 接口/产物 | 说明 | 旧调用方 |
|---|---|---|
| `interface.json` (`1.29` → `1.30`) | `skillBridge` 说明补充 `capabilities` 与 `capabilitySummary` | 向后兼容，1.x 不破坏 |
| `skill_router.py doctor --json` | 增量新增 `capabilities` 与 `capabilitySummary` | 保留全部旧字段与 `catalogTotal=26` |
| `skill_router.py spot --json` | 增量新增 `capabilities` 列表 | 保留 `matched`/`degraded`/`lines`/`marker`/`text` |

## 风险与回滚

- **误触发日常开发对话**：通过非重叠双信号正则、排除词、Bash 快速门控与负样本单测控制；通过 `skillBridge=off` 可随时关闭。
- **回滚**：见 `spec/overall/agent-capability-evolution-design.md` 的完整回滚清单，需一并还原 `capabilities-catalog.json`、`host-profiles.json`、三处 Hook 代码、`interface.json`（`1.30 -> 1.29`）、相关文档及 `tests/{test_skill_bridge.py,test_map_view.py,test_sg_skill_map.py}`。

## 方案取舍

- **选项 A（采用）**：独立 `capabilities-catalog.json` + 路由层合流去重。与既有 26 项 Skill 契约完全解耦。
- **选项 B（放弃）**：合并进 `skills-catalog.json`。会破坏已有单测与概念边界，不采用。

## 技术选型

Python 3.9+ 标准库（`json`、`re`、`pathlib`、`os`；Python 模块内零 `subprocess`）与 macOS Bash 3.2 内建语法（预筛无子进程，仅命中门控时单次启动 `python3`），零第三方依赖、零网络。

## 架构图

```mermaid
flowchart LR
  IN["User Prompt"] --> BASH["phase-guard.sh\nraw_may_match_capability (Bash 3.2)"]
  BASH --> SR["skill_router.py spot"]
  C1["capabilities-catalog.json"] --> SR
  C2["skills-catalog.json"] --> SR
  HP["host-profiles.json\n(capabilityProfiles)"] --> SR
  SP["sibling_plugins.py\nresolve_mcp_alias_state"] --> SR
  SR --> OUT["去重输出 (<=2) + sg-spot 冷却"]
```

## 目录结构

- `plugins/spec-guard/registry/capabilities-catalog.json`
- `plugins/spec-guard/registry/host-profiles.json`
- `plugins/spec-guard/hooks/{sibling_plugins.py,skill_router.py,phase-guard.sh}`
- `plugins/spec-guard/interface.json`
- `tests/test_skill_bridge.py`

## 数据模型

`capabilities-catalog.json` 每项含 `id`、`organ`、`spot`（`enabled`、`priority`、`actionPatterns`、`domainPatterns`、`strongPatterns`、`excludePatterns`）、`mcp`（`preferred`、`aliases`）、`supersedesSkills`；`host-profiles.json` 在 `hosts.<host>.capabilityProfiles.<id>` 存放 `configuredZh/En`、`disabledZh/En`、`missingZh/En`、`nativeZh/En`。
