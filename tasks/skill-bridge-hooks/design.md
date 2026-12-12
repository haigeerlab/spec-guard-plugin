# 技术方案: skill-bridge-hooks

需求文档：`spec/skill-bridge-hooks.md`；总体技术方案：`spec/overall/agent-skills-bridge.md`。

## 现状调研

- 审阅 `plugins/spec-guard/hooks/phase-guard.sh`、`agy-phase-guard.sh`、`session_context.py` 与 `module_stage.py` 原硬编码 `SKILL_TABLE`。
- 未改变下游 `autopilot-hub`、`module-crew`、`decision-inbox` 读取的 `skillLog` 与 1.0–1.28 字段格式。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/agy-phase-guard.sh` | 仅在 `PreInvocation` 且 `invocationNum == 0`/缺失/`null` 时放行，支持无 Python 分支 |
| `plugins/spec-guard/hooks/session_context.py` | 支持 AGY `transcript.jsonl` 与 4 轮 `<!-- sg-spot: ... -->` 冷却提取 |
| `plugins/spec-guard/hooks/skill_router.py` | 增加 `--hook-input`/`--hook-output` 与同轮 Pipeline 去重 |
| `plugins/spec-guard/hooks/phase-guard.sh` | 统一 `workflow` 激活判定、Spot 快路径与双轨合流 |
| `plugins/spec-guard/hooks/module_stage.py`、`plugins/spec-guard/interface.json`、`scripts/check-interface.py`、`docs/design.md` | 接入 `route_pipeline()`、接口升 `1.29` 并更新文档与校验器 |

## 实现方案

在 `agy-phase-guard.sh` 入口拦截同轮重入；在 `session_context.py` 只读扫描最近压缩边界后的 4 轮交互窗；在 `phase-guard.sh` 按形态 B 激活与否分流（非激活仅高置信长文本进 `skill_router.py`；激活态先出 `module_stage.py` 的动态 `- Skill：` 行，再同轮去重注入额外单点）。

## 接口和数据改动

| 接口/契约 | 改动 | 旧调用方 |
|---|---|---|
| `plugins/spec-guard/interface.json` | 升至 `1.29`，新增 `skillBridge` | 1.0–1.28 字段全部向后兼容 |
| `session_context.py --spot-cooldown` | 新增可选 CLI 参数 | 默认 3 行输出保持不变 |

## 风险与回滚

- **风险**：Hook 多次启动拉高冷启动延迟或写 `__pycache__`。全程强制 `-B` / `PYTHONDONTWRITEBYTECODE=1` 并在无命中或短输入保持 0 Python 启动。
- **回滚**：回退 Hook 适配改动并保留 `interface.json` 既有字段即可恢复。

## 方案取舍

- **选项 A（采用）**：在 Hook 入口做内存快路径与只读 transcript 4 轮冷却，零状态文件写入。
- **选项 B**：在项目目录写入冷却状态 JSON，容易污染 git 工作区，不采用。

## 技术选型

沿用 Bash 3.2 + Python 3.9（`-B`）纯标准库实现。

## 架构图

```mermaid
flowchart TD
  H[Claude/Codex/AGY Hook] --> A{AGY PreInvocation?}
  A -- invocationNum!=0 --> NOP[输出 empty JSON 退出 0]
  A -- 放行 --> B{形态 B 已激活?}
  B -- 否 --> SP[短输入/禁用 0 启动 / 否则 skill_router spot]
  B -- 是 --> MP[module_stage route_pipeline + 同轮 Spot 去重]
```

## 目录结构

- `plugins/spec-guard/hooks/{agy-phase-guard.sh,phase-guard.sh,session_context.py,module_stage.py,skill_router.py}`
- `plugins/spec-guard/interface.json`
- `scripts/check-interface.py`、`docs/design.md`

## 数据模型

注入注释标记 `<!-- sg-spot: id1,id2 -->` 由三宿主 transcript 文本承载，`session_context.py` 仅从宿主受信任通道（排除正文代码块与伪造段）解析并在 `CHECKPOINT`/压缩事件处截断窗口。

## 模块接口

M2 消费 M1 `skill_router.py`，为 M3（`project-setup-v2`）提供统一的 `workflow`（`off|strict|lite`）与 `skillBridge` 激活读取契约。
