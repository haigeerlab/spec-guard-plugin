# 技术方案: skill-bridge-core

需求文档：`spec/skill-bridge-core.md`；总体技术方案：`spec/overall/agent-skills-bridge.md`。

## 现状调研

- 既有 `plugins/spec-guard/hooks/sibling_plugins.py` 已实现轻量目录探测与 `main_checkout_local_settings_from_files`，缺少 `agent-skills` 26 项注册表、三宿主 MCP 探针与纯函数路由引擎。
- 未检查与外部插件内部实现细节的强耦合路径（仅读取其安装标记与可信配置清单）。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/registry/skills-catalog.json` | 新增 26 项 Skill 注册清单与双语正则规则 |
| `plugins/spec-guard/registry/host-profiles.json` | 新增 `claude`/`codex`/`agy` 宿主画像与降级语 |
| `plugins/spec-guard/hooks/sibling_plugins.py` | 扩展三宿主零子进程只读探针 |
| `plugins/spec-guard/hooks/skill_router.py` | 新增 `route_spot`/`route_pipeline`/`doctor` 引擎 |
| `plugins/spec-guard/commands/skill-bridge.md`、`plugins/spec-guard/skills/skill-bridge/SKILL.md`、`docs/commands.md` | 新增自检命令、Skill 入口与命令登记 |

## 实现方案

基于 `skills-catalog.json` 与 `host-profiles.json` 构建声明式驱动架构：探针在 `sibling_plugins.py` 内通过纯文件读取（限制 64 KB、拒绝越界符号链接、禁止 `subprocess`）感知 `agent-skills`、`delegate` 及 MCP 状态；`skill_router.py` 提供 `< 30ms` 内存双信号 Spot 路由、Pipeline 阶段路由与 `doctor --json` 自检。

## 接口和数据改动

| 接口/产物 | 说明 | 旧调用方 |
|---|---|---|
| `skill_router.py doctor --json` | 输出 `schemaVersion: 1` 自检 JSON | 新增入口，无破坏 |
| `detect_agent_skills` / `detect_mcp_servers` / `detect_companions` | 返回标准化探测字典 | 向后兼容扩展 |

## 风险与回滚

- **风险**：正则误触发日常对话。通过双信号门控 + ≥ 12 条负样本 0% 误触发测试约束；可整体关闭 `skillBridge`。
- **回滚**：回退 M1 注册表与 `skill_router.py` 即可恢复无路由状态。

## 方案取舍

- **选项 A（采用）**：JSON 声明式注册表 + 纯函数正则双信号引擎，跨三宿主一致、易审计且 `< 30ms`。
- **选项 B**：硬编码 Python 分支或启动外部 LLM 分类，耦合重且冷启动慢，不采用。

## 技术选型

使用 Python 标准库（`json`、`re`、`pathlib`、`os`），严格兼容 Python 3.9，零第三方运行时依赖。

## 架构图

```mermaid
flowchart LR
  U[User Prompt / Stage] --> P[sibling_plugins.py 只读探针]
  R1[skills-catalog.json] --> SR[skill_router.py]
  R2[host-profiles.json] --> SR
  P --> SR
  SR --> O1[route_spot 单点建议]
  SR --> O2[route_pipeline 阶段行]
  SR --> O3[doctor --json]
```

## 目录结构

- `plugins/spec-guard/registry/{skills-catalog.json,host-profiles.json}`
- `plugins/spec-guard/hooks/{sibling_plugins.py,skill_router.py}`
- `plugins/spec-guard/{commands/skill-bridge.md,skills/skill-bridge/SKILL.md}`
- `tests/test_skill_bridge.py`

## 数据模型

`skills-catalog.json` 每项记录 `id`、`mode`（`skip|pipeline|spot|both`）、`stage`、`patterns`（双信号规则）与 `requiresMcp`；`host-profiles.json` 定义每宿主命令模板、搭档约束与缺失 MCP 降级提示。

## 模块接口

M1 向 M2（`skill-bridge-hooks`）导出纯函数与 CLI 入口 `route_spot`、`route_pipeline` 及只读探针函数，供 `phase-guard.sh`、`agy-phase-guard.sh` 与 `module_stage.py` 集成。
