# Spec: sensory-tooling-bridge

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-capability-evolution-design.md -->

## 目标

为 `spec-guard` 补齐第一层「基础手 · 眼 · 鼻」外设感知与三宿主薄壳路由能力（V1）：当用户在 Antigravity（AGY）、Codex 或 Claude Code 中触发用户级浏览器操作、前端深度调试、macOS 桌面操控、隔离网页预览或官方文档检索时，准确识别当前宿主已装/禁用/未装的对应 MCP 或原生能力，按最优优先级输出 1 行可操作引导与安全底线提示，并在 `skill-bridge doctor` 中暴露外设装备就绪状态。

## 给谁用

- 使用 AGY、Codex 或 Claude Code 的全领域开发者（无论是否安装 `agent-skills`）。
- 运行 `/spec-guard:skill-bridge` 或 `skill_router.py doctor --json` 检查本机外设就绪度的排障者与下游工具。

## 使用场景

1. **操作用户已登录 Chrome（`user-browser`）**：用户要求去已登录后台填表、操作现有 Chrome 标签页或内网 SSO，路由优先指向 `playwright-extension`；在 AGY 下若未安装，明确提醒内置 `/browser` 为隔离 WebView 无法复用用户登录态并建议安装 `playwright-extension`。
2. **macOS 桌面与系统弹窗操控（`desktop-control`）**：用户要求操作 macOS 原生应用、系统设置或浏览器原生对话框，已装 `peekaboo` 时引导只使用原语（禁用需外部密钥的 `peekaboo:agent`），未装时推荐安装 `peekaboo` 并严禁未经授权拉起第三方桌面 Harness（如 `orca open`）。
3. **前端深度调试（`browser-devtools`）**：排查 Console、Network、CSS 计算样式、白屏或 LCP 性能时，路由指向 `chrome-devtools` MCP，并与 `agent-skills` 的 `browser-testing-with-devtools` 同轮自动去重。
4. **干净隔离预览（`browser-preview`）与文档鼻（`docs-lookup`）**：本地 `localhost` 静态预览优先宿主原生隔离浏览器；查框架最新版本 API 优先 `context7`（未装提醒接入，并与 `source-driven-development` 去重）。
5. **独立运行与体检**：未安装 `agent-skills` 时仍能按需触发感官外设引导；普通纯代码/单测对话在未装 `agent-skills` 时保持 0 次 `python3` 启动。

## 业务规则和异常情形

1. **独立注册表与别名归一化**：新增 `plugins/spec-guard/registry/capabilities-catalog.json`（5 项感官外设）；`sibling_plugins.py` 提供 `resolve_mcp_alias_state`（`configured > disabled > unknown > absent`）。
2. **三宿主薄壳与安全底线**：`host-profiles.json` 为 `agy` / `codex` / `claude` 提供 `capabilityProfiles`；文案严禁出现任何本机私有路径或个人配置目录名，明确包含「不静默安装、登录/支付/权限弹窗交人点、禁擅自拉起第三方桌面 Harness」。
3. **单轮合流与冷却去重**：`skill_router.py spot` 合并 Skill（最多 2 项）与 Capability（最多补 1 项，合并上限 `<= 2` 项），`<!-- sg-spot: ... -->` 仅记录实际输出的条目 ID；因 `browser-testing-with-devtools` 与 `source-driven-development` 在 `host-profiles.json` 已自带对应 `chrome-devtools` / `context7` MCP 引导与降级语，通过 `supersedesSkills` 剔除同轮重复 Capability，并复用 `<!-- sg-spot: ... -->` 的 4 轮冷却机制。
4. **Bash 快速预筛与受控入口**：AGY 经 `agy-phase-guard.sh` 转入 `phase-guard.sh`，Claude/Codex 直接进入 `phase-guard.sh`；`run_spot_only` 增加纯 Bash 3.2 `raw_may_match_capability` 预筛，无 `agent-skills` 时仅对命中感官关键词的提示放行单次 `python3` 调用至 `skill_router.py`（`skillBridge` 为 `off` 或 `pipeline-only` 时提前退出）。
5. **装备体检与接口兼容**：`interface.json` 升为 `1.30`；`doctor` 输出增量增加 `capabilities` 与 `capabilitySummary`，保留既有 `schemaVersion: 1` 与 `summary.catalogTotal: 26` 等全部字段。

## 不做什么

- **不实现 V2 全领域未知工具市场搜索与本机学习档案写入**（留待 `tool-sensing-learning`）。
- **不实现 V3 轨迹账本与自动沉淀落盘**（留待 `workflow-distillation`）。
- **不改 `skills-catalog.json` 的 26 项 Skill 结构**。
- **不额外派生子进程、不发网络请求、不写磁盘**：探针与路由 Python 模块（`sibling_plugins.py` / `skill_router.py`）内严禁调用 `subprocess`、网络 API 或写盘（Hook 壳仅在命中门控时按既有规范单次启动 `python3`）。

## 成功标准

- **S1（注册表与三宿主画像完备性）**：`capabilities-catalog.json` 完整定义 5 项外设（`user-browser`、`browser-devtools`、`desktop-control`、`browser-preview`、`docs-lookup`），`host-profiles.json` 覆盖 `agy`/`codex`/`claude` 三宿主四态模板，所有正则可编译且零本机私有信息。
- **S2（三宿主精确路由与安全免疫提示）**：三宿主 × 5 项外设 ×（已装/禁用/未装）单测全过；AGY `user-browser` 未装时提示 `/browser` 无登录态，`desktop-control` 明确禁止擅自拉起无关第三方 Harness（如 `orca open`）与 `peekaboo:agent`。
- **S3（无 `agent-skills` 独立生效与零多余冷启动）**：不装 `agent-skills` 时，`skill_router.py spot` 与 `phase-guard.sh` / `agy-phase-guard.sh` 均可触发感官路由；而普通单测排错或闲聊保持 0 次 `python3` 启动、负样本 0 误触发。
- **S4（同轮去重与 4 轮冷却）**：同时安装 `agent-skills` 时，`browser-testing-with-devtools` 与 `browser-devtools`、`source-driven-development` 与 `docs-lookup` 不重复注入；单轮输出上限 `<= 2` 项；命中冷却窗口后不再重复注入。
- **S5（`doctor` 体检与仓库全量门禁全绿）**：`doctor --json` 与文本输出准确展示外设状态且向后兼容旧契约；`interface.json` 1.30 通过 `check-interface.py`；仓库全量 `validate.sh` 及 Hook 回归全绿。

## 待定问题

- 无未决需求问题。
