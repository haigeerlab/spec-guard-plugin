# 总体技术方案：`spec-guard` 跨三宿主按需融合层与项目接入演进

> **文档状态**：已通过 Codex `design-v1` 架构审查并完成修订（0 阻断，10 条建议全部收束）  
> **适用仓库**：`spec-guard-plugin`（目标承载插件 `plugins/spec-guard`）  
> **覆盖宿主**：Claude Code / OpenAI Codex / Antigravity（AGY）  
> **强约束基线**：严格遵守 `spec-guard-plugin` 仓库不变量——① Hook **纯只读、不写任何文件**；② 仅依赖 `bash`（macOS 3.2）、`git`、`python3`（3.9+ 标准库），零第三方依赖、零网络、零 `jq`；③ 探测失败一律优雅降级；④ `interface.json` 保持主版本 `1.x`（升次版本 `1.28 -> 1.29`）、`.agent/config.json` 保持 `version: 1`，零破坏下游活跃生态。

---

## 1. 背景、目标与兼容定调

### 1.1 问题与目标
1. **解决 `agent-skills` 被动触发漂移**：本机安装 `addyosmani/agent-skills`（26 个工程 Skill）后，纯提示词被动触发极不稳定，AI 在浏览器诊断、根因调试、安全/性能审计等场景高频漏触发；同时本机 Claude Code 散装手写 Hook（`~/.claude/hooks/agent-skills-inject.sh`、`~/.claude/hooks/stage-axis-gate.sh`）无法跨宿主或跨机器迁移。
2. **双形态正交模型（全局能力底座 × 项目流程守卫）**：
   - **形态 A（全局级 · `skillBridge`）**：安装 `spec-guard` 插件即在任意项目/目录自动生效（零全局 `.md` 写入）；在常规开发或小问题排查时，按「当前宿主能力画像 × 实盘已装 `agent-skills` × 外部 MCP 就绪态」高置信单点调度 1–2 个专业 Skill，**绝不把小任务拖入 Spec → Plan → Todo 重链路**。
   - **形态 B（项目级 · `workflow`）**：仅在需要大需求多模块治理的目标项目显式开启（`.agent/config.json` 设置 `workflow: "strict" | "lite"`）；**彻底瘦身项目接入方式**，不再向项目 `CLAUDE.md`/`AGENTS.md` 复制大段易变规则块；并与全局形态 A 正交叠加运行（同轮自动去重）。
3. **三层彻底解耦**：宿主能力画像（数据） × 宿主 Hook 接入协议（适配层） × 外部插件/MCP 环境探测（纯本地只读探针），新增宿主或上游 Skill 变更不耦合主路由逻辑。

### 1.2 生态兼容红线（绝对保护区）
对本机与仓库内正在活跃依赖 `spec-guard` 的下游系统保持 **100% 契约向后兼容**：
- **接口与配置版本**：`plugins/spec-guard/interface.json` 保持 `1.x`（升次版本 `1.28 -> 1.29`，只增量不删改）；`.agent/config.json` 保持 `version: 1`。
- **`autopilot-hub` 依赖契约**：保护 `map_view.py`（`/map --json`、`skillLog`、`gates`、`takeover.release*`）、`takeover` / `moduleTakeover` / `takeoverNarrowed` / `narrow`、`verification.py`、`review_mark.py`。
- **`module-crew` 依赖契约**：保护 `moduleConcurrency`、`checkout_role.py`、`module_scope.py`（`declaredScope` / `scopeOverlap` / `scopeCheck`）、`gate_tick.py` 与 `map_view.py`。
- **`decision-inbox` 依赖契约**：保护 `map_view.py` 的 `gates.total` 与审查状态输出。
- **本地 Epiq 账本联动**：保护 `.epiq/project.json` 触发的 `SessionStart fresh` 读回提醒、`compact` 核对提醒与 `cross-session-message` 记账提醒。

### 1.3 本期冻结区与明确非目标
- **本期冻结不动（黄区）**：`proposal-*`、`documentation-*`、`cost-report`、`usage_draft`、`milestone-mark`、`projectSections`、`reviewCadence`、`designReview`、`tracker.json`、`project_link.py`（`.agent/spec-guard-link.json`）。
- **明确非目标**：
  - 不复制或内置 `agent-skills` 26 份 `SKILL.md` 正文；
  - Hook 中不调用任何 LLM API 做意图分类（坚持纯本地词法/规则路由，空命中 `< 15ms`，全路径 `< 30ms`）；
  - 不写入或修改用户全局 `GEMINI.md` / `CLAUDE.md` / `AGENTS.md`；
  - 本期不新增第四宿主实现（Cursor/Windsurf 等仅在 `host-profiles.json` 结构层面保持可扩展）。

### 1.4 显式契约演进说明
- 原 `docs/design.md` 规定“无激活信号、也没有账本的项目必须静默退出”。本次升级引入全局形态 A 后，将该契约明确演进为：**无形态 B 激活信号的项目，在非 `UserPromptSubmit`、未装 `agent-skills` 或 Spot 低置信/日常输入时保持 100% 静默退出；仅当 `skillBridge` 为 `auto` 且命中高置信 Spot 意图时按需注入 1–2 行引导**。M2 将同步修订 `docs/design.md` 与 `test-phase-guard.sh`。

---

## 2. 三宿主能力画像与 26 项 Skill 分流规则

### 2.1 三宿主原生能力与接入机制差异（基于实盘核对）

> **关键归属修正**：`code-reviewer`、`security-auditor`、`test-engineer`、`accessibility-auditor`、`web-performance-auditor` 这 5 个子代理属于 `agent-skills` 插件自身挂载的 Persona，**不属于 AGY 原生自带**。在未装 `agent-skills` 或不挂载插件 Persona 的宿主（如 Codex）中，路由层不得假设其存在。

| 维度 | Claude Code | Codex (CLI / App) | Antigravity (AGY) |
| :--- | :--- | :--- | :--- |
| **纯原生子代理** | `Explore`、`Plan`、`general-purpose` | `explorer`、`worker`、`default` | `self`、`research`、`browser`、`image-generator` |
| **原生工程命令** | `/plan`、`/review`、`/security-review`、`/init`、`/compact` | `/plan`、`/review`、`/diff`、`/init`、`/compact` | `/plan`、`/grill-me`、`/goal`、`/boost`、`/teamwork`、`/browser`、`/compact`、`/schedule`、`/learn` |
| **原生浏览器能力** | 无（强依赖外部 MCP） | 有官方内置插件 `browser@openai-bundled` / `chrome@openai-bundled`（缺 DevTools 底层 MCP 时可降级） | 有内置 `browser` 子代理（擅长 UI 交互/截图，缺 DevTools 底层 DOM 样式/Network/Console 深度诊断） |
| **安装 `agent-skills` 后增益** | 26 Skills + 10 `/agent-skills:*` + 5 Persona 子代理 | 26 Skills（`@<skill>`，**无** 5 Persona 子代理） | 26 Skills + 5 Persona 子代理（**无**插件命令） |
| **Hook 接入入口** | `hooks/hooks.json` (`UserPromptSubmit` / `SessionStart`) | `hooks/hooks.json` (`UserPromptSubmit` / `SessionStart`) | 根 `hooks.json` → `hooks/agy-phase-guard.sh` (`PreInvocation` / `SessionStart`) |
| **输入/输出契约** | stdin `prompt`/`cwd`/`transcript_path` → stdout `hookSpecificOutput.additionalContext` | stdin `prompt`/`cwd`/`turn_id`/`transcript_path` → stdout `hookSpecificOutput.additionalContext` | stdin camelCase `lastUserInput`/`cwd`/`workspacePaths`/`invocationNum`/`transcriptPath` → stdout `injectSteps[].systemMessage.systemMessage` |

### 2.2 26 项 `agent-skills` 分流归口策略
1. **接管跳过（1 项）**：`using-agent-skills` —— 其发现树与路由职责由本融合层结构化接管，避免双重路由浪费上下文；仅在用户显式点名时放行。
2. **Pipeline 专属（5 项，小问题绝不触发）**：
   - `spec-driven-development`、`constraint-driven-development`、`planning-and-task-breakdown`、`incremental-implementation`、`shipping-and-launch`。
3. **Spot 高置信自动路由（12 高频域 + 8 显式强意图域，含双语双信号与排除词）**：
   - **12 高频核心域**：`debugging-and-error-recovery`、`browser-testing-with-devtools`（强依赖 `chrome-devtools` MCP，三宿主按画像降级）、`test-driven-development`、`code-review-and-quality`（与 `delegate` 协同分层）、`code-simplification`、`security-and-hardening`、`performance-optimization`（可选 `chrome-devtools`/Lighthouse）、`accessibility-engineering`（可选 `axe-core`/`pa11y`）、`frontend-ui-engineering`（与 `modern-web-guidance` 协同）、`api-and-interface-design`、`source-driven-development`（可选 `context7` MCP）、`git-workflow-and-versioning`。
   - **8 显式强意图域**：`interview-me`（AGY 下避让 `/grill-me`）、`idea-refine`、`doubt-driven-development`（主会话限定，防嵌套子代理）、`context-engineering`、`ci-cd-and-automation`、`deprecation-and-migration`、`documentation-and-adrs`、`observability-and-instrumentation`。

---

## 3. 目录布局与分层设计

保持既有 `plugins/spec-guard/hooks/` 对外入口路径稳定（保护 `interface.json 1.x` 中所有既有相对命令路径不被打断），采用增量分层结构：

```text
plugins/spec-guard/
├── interface.json                  # 【增量】升次版本 1.28 -> 1.29，追加 skillBridge 只读体检入口
├── hooks.json                      # AGY 根级 hook 入口（保持不变，指向 agy-phase-guard.sh）
├── registry/                       # 【新增】声明式事实源（纯 JSON，无宿主耦合代码）
│   ├── skills-catalog.json         # 26 项 Skill 元数据、Spot 双语信号、MCP 依赖与降级键
│   └── host-profiles.json          # claude / codex / agy 三宿主能力画像、策略覆写与调用语法
├── hooks/
│   ├── sibling_plugins.py          # 【扩展】三宿主只读探针（+ agent-skills 实盘 / MCP / 搭档插件）
│   ├── skill_router.py             # 【新增】纯函数双轨路由引擎 + 只读 CLI（spot / pipeline / doctor）
│   ├── session_context.py          # 【扩展】补齐 AGY transcript.jsonl 只读解析与 Spot 冷却提取
│   ├── phase-guard.sh              # 【升级】Spot 快路径 + 形态 B 新开关 + 双轨合流去重
│   ├── agy-phase-guard.sh          # 【升级】补齐 invocationNum == 0 门控 + 透传 Spot 上下文
│   ├── module_stage.py             # 【重构】用 skill_router.route_pipeline() 替换硬编码 SKILL_TABLE
│   ├── project_config.py           # 【扩展】workflow 支持 off|strict|lite；新增 skillBridge；清理死键
│   ├── setup-convention.sh         # 【升级】默认纯 .agent/config.json 零 .md 接入（--with-md 可选薄指针）
│   ├── teardown-convention.sh      # 【升级】支持将 workflow 置 off 干净停用，兼容旧块拆卸
│   └── migrate_convention.py       # 【新增】老项目一键剥离旧 .md 声明块并迁移到 .agent/config.json
├── skills/
│   └── skill-bridge/SKILL.md       # 【新增】Codex / AGY 侧体检与使用说明入口
└── commands/
    └── skill-bridge.md             # 【新增】Claude Code 侧 /spec-guard:skill-bridge 命令
```

**M4 打包瘦身说明**：将 `plugins/spec-guard/hooks/test_*` 与 `test-*` 迁至仓库根 `tests/hooks/`，并同步更新 `scripts/validate.sh`、`scripts/check-tests-registered.py` 及打包排除清单，使发布插件包体积直降 ~1.75 MB，且不改变任何运行时脚本路径。

---

## 4. 核心数据契约（Schema）

### 4.1 `registry/skills-catalog.json`
```json
{
  "schemaVersion": 1,
  "upstream": "addyosmani/agent-skills",
  "skills": [
    {
      "id": "browser-testing-with-devtools",
      "stage": "verify",
      "scope": "both",
      "pipelinePositions": ["final"],
      "spot": {
        "enabled": true,
        "priority": 95,
        "actionPatterns": ["排查|调试|诊断|检查|看下|复现|debug|inspect|trace|verify"],
        "domainPatterns": ["控制台|console|network|网络请求|白屏|DOM|样式错乱|devtools|页面报错|接口返回"],
        "excludePatterns": ["^(什么是|解释一下|介绍一下|what\\s+is|explain\\b)"]
      },
      "requires": {
        "requiredMcp": ["chrome-devtools"],
        "optionalMcp": []
      },
      "companions": ["chrome-devtools-plugin"],
      "degradeKey": "browser-fallback"
    }
  ]
}
```
- **匹配纪律**：
  - `scope` 枚举：`"skip"`（1 项）、`"pipeline"`（5 项）、`"spot"` / `"both"`（其余 20 项）。
  - **双信号强命中**：Spot 规则要求 `actionPatterns` 与 `domainPatterns` **同时命中**（仅少数无歧义强专有词如 `devtools`、`wcag`、`stack trace` 可单信号高分直击），且未命中 `excludePatterns`。
  - 每轮最多返回 `2` 个最高优先级 Skill；全文件正则在单次进程启动时编译，匹配耗时 `< 2ms`。

### 4.2 `registry/host-profiles.json`
```json
{
  "schemaVersion": 1,
  "hosts": {
    "agy": {
      "nativeCapabilities": ["subagent:browser", "subagent:research", "cmd:/plan", "cmd:/grill-me"],
      "supportsPluginPersonas": true,
      "invokeTemplate": "已匹配单点专业 Skill `{id}`（先 `read_file` 加载 `{skillPath}` 再按其 SOP 执行）",
      "degradeMessages": {
        "browser-fallback": "未检测到 `chrome-devtools` MCP 配置，请改用原生 `browser` 子代理做页面交互与截图检查（如需控制台/网络/DOM 底层诊断再配置该 MCP）。"
      },
      "overrides": {
        "interview-me": { "role": "complement", "note": "用户未主动调用 /grill-me 且需求仍模糊时拉起" },
        "code-review-and-quality": { "role": "fill", "persona": "code-reviewer", "companionNote": "若装有 delegate，高风险/跨模块终审优先走 delegate:review" },
        "frontend-ui-engineering": { "role": "fill", "companionNote": "若装有 modern-web-guidance，先查现代 Web API 指南再按组件 SOP 实现" },
        "browser-testing-with-devtools": { "role": "complement", "mcpConfiguredNote": "检测到已配置 `chrome-devtools` MCP，若当前会话未连通再回退原生 `browser` 子代理" }
      }
    },
    "codex": {
      "nativeCapabilities": ["cmd:/plan", "cmd:/review", "subagent:explorer", "subagent:worker"],
      "supportsPluginPersonas": false,
      "invokeTemplate": "已匹配单点专业 Skill `{id}`（加载 `{skillPath}` 或用 `@{id}` 执行）",
      "degradeMessages": {
        "browser-fallback": "未检测到 `chrome-devtools` MCP 配置；若已启用 Codex 内置浏览器（browser/chrome）可先用其完成页面排查。"
      },
      "overrides": {
        "browser-testing-with-devtools": { "role": "fill", "mcpConfiguredNote": "检测到已配置 `chrome-devtools` MCP，若当前会话未授权或未启动再回退内置浏览器" }
      }
    },
    "claude": {
      "nativeCapabilities": ["cmd:/plan", "cmd:/review", "cmd:/security-review", "subagent:Explore", "subagent:Plan"],
      "supportsPluginPersonas": true,
      "invokeTemplate": "已匹配单点专业 Skill `{id}`（优先加载 `{id}` 并按其步骤执行）",
      "degradeMessages": {
        "browser-fallback": "未检测到 `chrome-devtools` MCP 配置，暂无法直接操作浏览器 DevTools；可先静态排查或配置 chrome-devtools MCP 后复现。"
      },
      "overrides": {
        "browser-testing-with-devtools": { "role": "fill", "mcpConfiguredNote": "检测到已配置 `chrome-devtools` MCP，若当前会话未连通请按提示配置或排查" }
      }
    }
  }
}
```

### 4.3 `.agent/config.json`（保持 `version: 1`，正交双开关）
- `workflow`：合法值扩展为 `("off", "strict", "lite")`；
  - **兼容激活语义**：
    - 存在 `.agent/config.json` 且显式指定 `"workflow": "off"`：**强制停用形态 B**（优先级高于历史 `state.json`）；
    - 未写 `workflow` 但存在旧激活信号（`CLAUDE.md`/`AGENTS.md` 约定块或带 `activeModule` 的 `.agent/state.json`）：按原默认 `"strict"` 激活形态 B；
    - 无旧激活信号且无 `workflow`（或 `workflow: "off"`）：形态 B 处于未激活态。
- `skillBridge`：合法值 `("auto", "pipeline-only", "off")`，缺省继承全局默认 `"auto"`。
- **环境变量覆写**：`SPEC_GUARD_SKILL_BRIDGE=auto|pipeline-only|off`（优先级高于项目 `.agent/config.json`）。
- **退役键清理策略（M3 / `migrate`）**：为保护 `version: 1` 下未迁移老项目对 `retired-key` 与 `config unset --key` 的兼容，**`project_config.py` 保留对 `autonomyTier` / `moduleAutonomy` 的识别与 `unset` 兼容**；改由 `migrate_convention.py` 在迁移预览中明确列出并在用户确认后移除这两个已退役键。

### 4.4 `interface.json`（`1.28 -> 1.29` 增量契约）
- 仅在顶层**新增** `skillBridge` 描述字段（声明 `hooks/skill_router.py doctor --project <project-root> --host <host> --json` 入口与 `schemaVersion: 1`），**不修改、不删除**任何已有字段（`mapView`、`moduleConcurrency`、`scopeCheck`、`checkoutRole`、`reviewMark`、`reviewKinds`、`gateTick`、`scopeOverlap`、`declaredScope`、`takeover`、`moduleTakeover`、`takeoverNarrow`、`regressionView`、`verification` 全部原样保留）。

---

## 5. 三宿主只读探测引擎（扩展 `sibling_plugins.py`）

严格遵循现有 `sibling_plugins.py` 规范：纯本地文件只读、**严禁启动任何子进程**（避免超时与沙箱拦截）、单文件读取上限 `65536` 字节、目录枚举上限 `200` 项、解析符号链接后必须位于当前可信扫描根之内且目标为普通文件（`stat.S_ISREG`）、渲染路径前做控制字符/反引号净化、任意读取异常优雅降级为 `unknown` 或空集：

1. **`detect_agent_skills(project, host)`**：
   - 返回 `{"installed": bool, "version": str | None, "skills": dict[str, str], "personas": list[str], "sources": list[str]}`。
   - **双源扫描与信任优先级**（原生插件目录优先，其次用户级通用 skills 目录，最后项目级 `.claude/skills` / `.agents/skills`；项目级目录同样校验不得通过软链越出项目根）：
     - **Claude Code**：强制传入纯文件回调 `claude_plugin_root(Path(project), "agent-skills", main_checkout_local_settings_from_files)`（严禁走默认 `git` 子进程回调）+ `${CLAUDE_CONFIG_DIR:-~/.claude}/skills/` + `<project>/.claude/skills/` + `<project>/.agents/skills/`；
     - **Codex**：`codex_plugin_cache("agent-skills")`（按 SemVer 取最新版本子目录）+ `${CODEX_HOME:-~/.codex}/skills/` + `~/.agents/skills/` + `<project>/.agents/skills/`；
     - **AGY**：`agy_plugin_root("agent-skills")` + `~/.agents/skills/` + `<project>/.agents/skills/`。
   - **实盘交集校验**：逐项检查 `<skill_dir>/SKILL.md` 是否为可信根内普通可读文件（排除悬空或越界软链）；读取插件根 `plugin.json` 获取 `version`；当宿主支持插件 Persona（`claude` / `agy`）时扫描插件 `agents/*.md` 收集实际可用的 Persona 名单。
2. **`detect_mcp_servers(project, host)`**：
   - 返回 `dict[str, str]`，每个服务状态为 `"configured"` / `"disabled"` / `"unknown"`（名称归一化为小写连字符形式，如 `chrome_devtools` 统一为 `chrome-devtools`）；**配置态不等于运行时已授权或已连上**，路由层仅据此输出条件式提示。
   - **作用域覆盖优先级**：插件内置 → 用户全局 → 项目级（后加载层可覆写或显式禁用前层；文件损坏/超限报 `"unknown"` 诊断）。
   - **Claude Code**：已启用插件 `.mcp.json` → `~/.claude.json`（全局与 `projects[project]`）→ `<project>/.mcp.json`；
   - **Codex**：`${CODEX_HOME:-~/.codex}/config.toml` → `<project>/.codex/config.toml`（纯正则解析 `[mcp_servers.<name>]` 及 `enabled = false`，同时识别内置插件 `browser@openai-bundled` / `chrome@openai-bundled`）；
   - **AGY**：已启用插件 `mcp_config.json` → `${ANTIGRAVITY_CONFIG_DIR:-~/.gemini/config}/mcp_config.json` → `<project>/.agents/mcp_config.json`。
3. **`detect_companions(project, host)`**：
   - 复用 `sibling_plugins.py` 现有逻辑，探测 `delegate`、`modern-web-guidance-plugin`、`chrome-devtools-plugin` 及 Codex 内置 `browser` / `chrome` / `code-review` 的启用态，供路由层补充不冲突分工提示。

---

## 6. 核心机制与关键架构决策（ADR 摘要）

### ADR-1：AGY `PreInvocation` 防重复注入与跨宿主“零写入”会话去重
- **约束冲突点**：AGY `PreInvocation` 在单轮内每次模型调用都会触发（`invocationNum = 0, 1, 2...`），而 `spec-guard` 仓库不变量明确规定 **Hook 绝对禁止写文件**（`scripts/check-state-paths.py` 会拦下任何未登记的磁盘写入）。
- **方案**：
  1. **`agy-phase-guard.sh` 入口门控 `invocationNum == 0`**：
     - **仅作用于 `PreInvocation` 事件**（不误伤 `SessionStart`）：整数 `0` 或字段缺席时放行，非零整数或非法值直接输出 `{}` 并退出 `0`（`< 5ms`）；
     - 同步覆盖 `agy-phase-guard.sh` 的无 Python 降级分支（正则预检非零 `invocationNum` 直接放行退空）。
  2. **零写入会话级冷却去重（扩展 `session_context.py`）**：
     - M2 开发前先以本机 Claude / Codex / AGY 脱敏样本核实 `transcript` 落盘字段、可见时序与压缩标记，再扩展 `session_context.py` 的 `_injected()` 与 `_is_compaction()`，使其支持有界尾读 AGY `transcriptPath` 中的已注入 `systemMessage`（读不到或延迟落盘时安全退化为无冷却，不阻塞提示）；
     - Spot 轨每次注入在文本末尾附带极简隐式指纹注释 `<!-- sg-spot: id1,id2 -->`（与既有 `<!-- spec-guard-state: xxxxxxxx -->` 同构）；
     - 路由前只读扫描本会话**最近一次压缩之后、最近 4 轮用户交互窗口内**已出现过的 `sg-spot` 集合；同一 Skill 在冷却窗内不再重复注入（由显式点名或压缩边界复位，不做不可靠的隐式话题突变判断）。
- **结果**：共享 Hook 内所有 `python3` 调用**统一传递 `-B`**（或导出 `PYTHONDONTWRITEBYTECODE=1`），确保可写插件目录冷启动也零 `__pycache__` 写入，100% 遵守“Hook 只读不写文件”不变量。

### ADR-2：`phase-guard.sh` 双轨合流与 `< 15ms` 静默快路径
- **形态 B 未激活分支**（普通业务仓如 `x9-*`）：
  1. 若 `.epiq/project.json` 存在，先保留既有 Epiq 账本提醒逻辑；
  2. 若 `EVENT != UserPromptSubmit`（即 `SessionStart`）：非形态 B 项目不注入 Spot，直接静默退出 `0`；
  3. 检查 `SPEC_GUARD_SKILL_BRIDGE` 与 `.agent/config.json` 的 `skillBridge`：若为 `"off"` 或 `"pipeline-only"`，直接静默退出 `0`；
  4. 调用 `skill_router.py spot`：先对 `prompt` 执行纯内存正则双信号预检（`< 2ms`）；**未命中直接退出 `0`（不扫描任何外部插件或 MCP 目录）**；只有高置信命中才触发 `sibling_plugins.py` 探测并输出 1–2 行极简注入文本。
- **形态 B 已激活分支**（主力工程仓）：
  1. `module_stage.py` 原硬编码 `SKILL_TABLE`（包含非 `agent-skills` 的 `artifact-diagramming`）全面迁移至 `skill_router.route_pipeline()`，按当前 `host`、`installedSkills`、`mcps`、`companions` 动态生成 `- Skill：` 提示行；
  2. `todo.md` 的「`## Skill 使用记录`」解析、`skillLog` 字段与 `interface.json` 1.28 `mapView` 契约 **100% 保持不变**；
  3. 当 `EVENT == UserPromptSubmit` 且 `skillBridge == "auto"` 时，在阶段提示之后执行 `route_spot()`，自动剔除与本轮 Pipeline 重叠的 Skill，仅在发现额外单点专业诉求（如开发过程中突然排查报错/拆 commit）时追加 1 行补位提示。
- **指向目标一致性**：会话目录与 `.agent/spec-guard-link.json` 跟随的指向目标共用同一套 `workflow` 激活判定函数（纯配置目标、`off` 覆盖 `activeModule` 目标、会话专属指向与账本提醒完全一致）。

### ADR-3：收编本机 Claude 散装 Hook（`stage-axis-gate.sh` 与 `agent-skills-inject.sh`）
- 将 `~/.claude/hooks/stage-axis-gate.sh` 中经过实战验证的**高阶需求/重构/架构词触发“阶段轴 + 领域轴（先列 `ASSUMPTIONS`）”**机制，沉淀到 `skills-catalog.json` 的高阶定义域规则与提示文案中，使 Claude Code、Codex、AGY 三宿主统一享有该保护；
- 将 `~/.claude/hooks/agent-skills-inject.sh` 的动态按需调度能力彻底由 `skill_router.py` 替代；在 M4 三宿主实测验收全绿后，由切换 Runbook 指导停用那两份本机散装脚本，避免 Claude Code 出现双重注入。

### ADR-4：形态 B 新版安装与老项目迁移（`setup-convention.sh` / `teardown-convention.sh` / `migrate_convention.py`）
- **新版 `setup-convention.sh`**：
  - 默认采用 **纯 `.agent/config.json` 零 `.md` 接入模式**：原子创建/更新 `.agent/config.json`（写 `"workflow": "strict"` 或 `--lite` 指定 `"lite"`）与 `.agent/state.json`（仅在不存在时创建），按需建 `spec/`、`tasks/`，**不再预拷贝空白 `spec/CAPABILITY-MAP.md`**（让项目自然从 `IDLE` 起步）；
  - 若用户显式传 `--with-md`，才在 `AGENTS.md` 写入 4–5 行中性薄指针块（`<!-- BEGIN:spec-guard -->`）；保留既有 `--replace` 对老块兼容，确保已有单测与 `module-crew` 零破坏。
- **新版 `teardown-convention.sh`**：
  - 支持干净停用纯配置项目：把 `.agent/config.json` 的 `workflow` 设为 `"off"`（不删 `spec/`、`tasks/`，也不依赖 `.state.json.disabled` 改名补丁），同时保留对老块项目的完整拆卸能力。
- **新增 `migrate_convention.py`（默认 `--dry-run`，需 `--confirm` 落盘）**：
  - 扫描目标项目根 `CLAUDE.md` / `AGENTS.md` 中的旧约定块（`agent-skills-convention` / `spec-guard-codex-convention`），借助现有 `managed-block.py` 安全摘除模板行（**无损保留 `<!-- BEGIN:spec-guard-local -->` 内的项目自定义行**）；
  - 在 `.agent/config.json` 中补齐 `"workflow"` 字段（若原未设则显式写入 `"strict"`，已有设置原样保留），清除已退役死键（`autonomyTier`/`moduleAutonomy`）；
  - 1 字节不碰 `spec/`、`tasks/`、`.agent/state.json` 及块外任何 `.md` 内容。

---

## 7. 4 模块拆分与依赖顺序

| 模块 ID | 职责边界 | 依赖 | 独立验收目标 |
| :--- | :--- | :--- | :--- |
| **M1: `skill-bridge-core`** | 新增 `registry/{skills-catalog.json, host-profiles.json}`；扩展 `sibling_plugins.py`（实盘 `agent-skills`/MCP/搭档探针）；新增 `hooks/skill_router.py`（双轨路由 + `doctor`）；新增 `skills/skill-bridge/SKILL.md` 与 `commands/skill-bridge.md` | — | 30+ 中英正/负黄金样本单测（负样本 0% 误触发、正样本 >= 95%）；三宿主探测与缺失降级单测；路由延迟 `< 30ms`；`check-command-parity` 与 `check-local-paths` 通过 |
| **M2: `skill-bridge-hooks`** | 升级 `phase-guard.sh`（Spot 快路径 + 合流去重）；修复 `agy-phase-guard.sh`（`invocationNum==0`）；扩展 `session_context.py`（AGY transcript 只读解析 + `sg-spot` 冷却）；改造 `module_stage.py` 接入 `route_pipeline()`；`interface.json` 升至 `1.29` | M1 | `test-phase-guard.sh`、`test_sg_skill_map.py`、`test-agy-hook-entry.sh` 全绿；`check-interface.py`、`check-bash32.py`、`check-state-paths.py` 通过；三宿主端到端实测通过 |
| **M3: `project-setup-v2`** | 扩展 `project_config.py`（支持 `workflow` 取值 `off`/`strict`/`lite` 与 `skillBridge`，保留对退役键 `unset` 兼容）；升级 `setup-convention.sh` / `teardown-convention.sh` 支持纯配置零 `.md` 接入；新增 `migrate_convention.py`（含迁移清理退役键） | M1, M2 | `test_project_config.py`、`test-setup-teardown.sh`、老项目（`tab-leader`/`pwa-platform` 副本）`migrate` 回归全绿；验证 `module-crew status` / `autopilot-hub` 零回归 |
| **M4: `package-hygiene-and-cleanup`** | 剥离 `plugins/spec-guard/hooks/test_*` 与 `test-*` 出发布包（迁至仓库根 `tests/` 并更新 `validate.sh` / `check-tests-registered.py`）；输出 Claude 本机旧 Hook 下线 Runbook | M2, M3 | `validate.sh` 全量通过；插件包体积下降 > 50%；三宿主重装实测通过后安全停用本机 Claude 旧散装 Hook |

---

## 8. 核心回归与评测矩阵

1. **Spot 路由黄金样本集（≥ 32 条，纳入 `validate.sh`）**：
   - **正样本（≥ 20 条）**：覆盖 12 高频域 + 8 显式域的中英混合真实提示（报错定位、浏览器白屏/控制台/网络、TDD、常规审查、复杂度简化、安全审计、性能优化、WCAG 无障碍、前端 UI、API 契约、官方文档查证、Git 拆 commit、高阶架构/重构触发阶段轴等），断言命中 Skill、宿主模板格式、MCP 探测与降级分支、单轮上限 `<= 2`。
   - **负样本（≥ 12 条，要求 0% 误触发）**：日常寒暄与确认（“你好”“继续”“批准”“同意”）、纯概念解释（“什么是 TDD？”“解释一下 WCAG 2.2 AA”）、极简机械改动（“把按钮文案改成确认”“重命名这个局部变量”）、小 Bug 绝不误触发 `spec-driven-development`/`planning-and-task-breakdown` 等 5 项 Pipeline 专属 Skill。
2. **三宿主端到端矩阵（Claude Code / Codex / AGY × 4 场景）**：
   - S1：仅形态 A（普通仓）+ 已装 `agent-skills` + 有/无 `chrome-devtools` MCP 的触发与宿主差异化降级；
   - S2：形态 A + 形态 B 并存 + 同轮 Pipeline/Spot 去重 + 连续 3 轮同话题冷却及压缩后复位；
   - S3：未装 `agent-skills` 或仅装部分 Skill 子集时的静默降级与实盘交集；
   - S4：AGY 单轮 `invocationNum=0,1,2,3`（含 `PreInvocation` 非零值、无 Python 降级、`SessionStart` 独立事件及冷启动 `__pycache__` 零写入验证）。
3. **生态与仓库铁律校验**：
   - `/bin/bash scripts/validate.sh`（全量通过：JSON、Manifest、Interface、Local Paths、Bash 3.2、SIGPIPE、State Paths、Command Parity、Test Registration 等）；
   - **字段与行为快照比对**：固定同一样本项目的改前输出，逐项比对 `map_view.py --json`（`skillLog`、`gates.total`、`review`、`takeover`、`moduleConcurrency` 等）、`declaredScope`、`gate_tick.py` 退出码、`project_config.py` 退役键兼容及各外部命令行为，确保 `autopilot-hub`、`module-crew`、`decision-inbox` 零语义漂移。
