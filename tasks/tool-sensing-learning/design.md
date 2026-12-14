# 技术方案: tool-sensing-learning

需求文档：`spec/tool-sensing-learning.md`；总体技术方案：`spec/overall/agent-capability-evolution-design.md`。

## 现状调研

- `plugins/spec-guard/hooks/state_paths.py` 已统一提供 `~/.spec-guard/`（受 `SPEC_GUARD_STATE_DIR` 覆盖），`scripts/check-state-paths.py` 强制禁止 hooks 下其他 Python 模块直接引用非允许的家目录根。
- `plugins/spec-guard/hooks/skill_router.py`（接口 `1.30`）已在 `spot` 中合流 Skill（`<= 2`）与 V1 感官外设（剩余预算 `<= 1`），并扩展了 `doctor --json` 输出；但尚未具备本机学习档案加载、基于本机 `PATH` CLI 的反工具膨胀判断及跨领域感知路由。
- `plugins/spec-guard/hooks/phase-guard.sh` 在无 `agent-skills` 时通过 `raw_may_match_capability` 放行 V1 感官意图，其余普通对话 0 次 `python3` 启动。
- `scripts/check-command-parity.py`、`scripts/check-command-table.py` 与 `evals/test-codex-command-roots.sh` 共同守护新建 Slash 命令与 Codex Skill 入口的参数对称、文档表登记与规范根目录引导。

## 影响面

| 文件 | 改动内容 |
|---|---|
| `plugins/spec-guard/hooks/learned_tools.py` | 新增本机学习档案只读加载与预览/`--confirm` 管理 CLI（经 `state_paths.py` 派生路径） |
| `plugins/spec-guard/registry/sensing-policy.json` | 新增精简通用领域感知策略与 ~15 个代表域（CLI / MCP 别名） |
| `plugins/spec-guard/registry/host-profiles.json` | 为 `agy` / `codex` / `claude` 新增 `sensingProfile` 六态双语模板 |
| `plugins/spec-guard/hooks/sibling_plugins.py` | 复用既有只读探测逻辑提供 `is_plugin_enabled_readonly` |
| `plugins/spec-guard/hooks/skill_router.py` | 新增 `load_sensing_policy`、`match_learned_tools`、`match_sensing_intent`、`route_sensing` 并接入 `spot`/`doctor` |
| `plugins/spec-guard/hooks/phase-guard.sh` | 新增纯 Bash 3.2 `has_adopted_learned_tools` 与 `raw_may_match_sensing` 门控 |
| `plugins/spec-guard/commands/learned-tools.md` | 新增用户管理 `/spec-guard:learned-tools` 命令（含规范引导段） |
| `plugins/spec-guard/skills/spec-guard-ops/SKILL.md` | 新增 `## learned-tools` 对称路由与全部 CLI 参数 |
| `plugins/spec-guard/skills/skill-bridge/SKILL.md` | 同步 `doctor --json` 新增 `capabilities` / `learnedTools` 说明 |
| `plugins/spec-guard/interface.json` | 接口升 `1.31`，扩展 `skillBridge` 说明并新增 `learnedTools` 入口声明 |
| `docs/design.md`、`docs/commands.md`、`README.md`、`README.en.md` | 登记 `learned-tools` 本机状态布局、命令对照、接口 `1.31` 与功能说明 |
| `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map}.py`、`tests/test-phase-guard.sh` | 隔离 `SPEC_GUARD_STATE_DIR`、补全 V2 CLI/路由/冷却/冷启动单测并同步接口版本 `1.31` |

## 实现方案

1. **本机学习档案模块（`learned_tools.py`）**：仅依赖 Python 3.9+ 标准库与 `state_paths.py`；只读接口 `load_store()` 校验 symlink、文件大小（`<= 64 KB`）、条数上限（`<= 100`）并净化字符串字段；Hook 入口均已设置 `PYTHONDONTWRITEBYTECODE=1` 或 `-B` 禁止写字节码。写盘入口（`adopt`/`dismiss`/`remove`/`reset`）默认仅打印预览 diff，加 `--confirm` 后才创建非 symlink 父目录，通过 `fcntl.flock`（同目录非 symlink 锁文件）串行化读-改-写，再以「同目录写临时文件 + `fsync` + `os.replace` + 读回校验」原子落盘（读回不一致退出码 `4`）。
2. **跨领域感知策略（`sensing-policy.json` + `skill_router.py`）**：先过滤全局排除词与代码/单测排除词，先计算有效 `dismissed` 抑制范围再匹配同域/同 ID `adopted` 条目与领域双信号（避免同域 `adopted` 绕过冷却）；`route_sensing` 优先匹配未被冷却屏蔽的 `adopted` 学习条目（对 ASCII 触发词首尾加非字母数字边界、并做 CLI/MCP/Plugin/Skill 只读就绪检查），其次对未抑制命中按「`shutil.which` CLI → `sibling_plugins.resolve_mcp_alias_state` MCP → 宿主市场与开源参考引导」输出 1 行精简建议。
3. **合流与冷启动门控**：`spot` 在预算 `<= 2` 下依次分流 Skill → V1 外设 → V2 学习/感知（已有 V1 外设时不叠出泛化 `discover`）；`phase-guard.sh` 在无 `agent-skills` 且无有效普通文件 `adopted` 档案（`has_adopted_learned_tools` 限定 `-f`、`! -L`、`-r` 及最大行数上限防阻塞与超大文件）、`raw_may_match_capability` / `raw_may_match_sensing` 皆未命中时保持 0 次 `python3` 启动。

## 接口和数据改动

| 接口/产物 | 说明 | 旧调用方 |
|---|---|---|
| `interface.json` (`1.30` → `1.31`) | `skillBridge` `doctor --json` 增量返回 `learnedTools`；顶层新增 `learnedTools` 入口声明 | 向后兼容，1.x 不破坏 |
| `skill_router.py spot --json` | 增量新增 `"sensing": [...]` 列表 | 保留 `matched`/`degraded`/`capabilities`/`lines`/`marker`/`text` |
| `~/.spec-guard/learned-tools/tools.json` | 本机学习档案 JSON（`schemaVersion: 1`，含 `adopted`/`dismissed` 条目与 `cooldownUntil`） | 仅本机状态目录，项目仓库无改动 |

## 风险与回滚

- **开发机真实档案干扰或误触发**：通过 `SPEC_GUARD_STATE_DIR` 隔离全部测试夹具，Hook 内 `globalExcludePatterns`、`excludePatterns` 与 ASCII 词边界防护误触，且可通过 `skillBridge=off|pipeline-only` 一键关闭。
- **回滚**：删去新增的 `learned_tools.py`、`sensing-policy.json`、`commands/learned-tools.md`，还原 `host-profiles.json`、`sibling_plugins.py`、`skill_router.py`、`phase-guard.sh`、`spec-guard-ops/SKILL.md`、`skill-bridge/SKILL.md`、`interface.json`（`1.31 -> 1.30`）、文档与 5 处测试文件即可完整回退，不涉及 T4 或迁移操作。

## 方案取舍

- **选项 A（采用）**：Hook 纯只读 + 精简 15 域锚点表 + 显式 `--confirm` CLI 管理 `~/.spec-guard/learned-tools/tools.json`。完全符合零重流程、零子进程、零静默写盘约束。
- **选项 B（放弃）**：每次用户提问时在 Hook 后台跑子进程查包管理器/写入 `hitCount`。破坏毫秒级只读不变量，且极易引发锁竞争与误判，不采用。

## 技术选型

Python 3.9+ 标准库（`json`、`re`、`shutil`、`datetime`、`tempfile`、`os`、`pathlib`）+ macOS Bash 3.2 内建语法，零第三方运行时依赖、零子进程、零网络请求。

## 架构图

```mermaid
flowchart LR
  IN["User Prompt"] --> PG["phase-guard.sh\ncapability | sensing | adopted 文件预筛"]
  PG --> SR["skill_router.py spot"]
  LT["learned_tools.py (只读 load_store)\n~/.spec-guard/learned-tools/tools.json"] --> SR
  SP["sensing-policy.json + host-profiles.json"] --> SR
  ENV["shutil.which (CLI) + sibling_plugins (MCP/Plugin)"] --> SR
  SR --> DEC{"预算 <= 2\n& 冷却检查"}
  DEC -- "adopted 命中" --> LOUT["1 行快反射 + learned-<id>"]
  DEC -- "dismissed 抑制" --> SILENT["静默抑制 (0 推销)"]
  DEC -- "未抑制感知命中" --> TRI["三段式反膨胀:\nCLI -> 已装禁用MCP -> 市场与开源引导"]
  CLI["/spec-guard:learned-tools\n(list / adopt / dismiss / remove / reset --confirm)"] --> LT
```

## 目录结构

- `plugins/spec-guard/hooks/{learned_tools.py,skill_router.py,sibling_plugins.py,phase-guard.sh}`
- `plugins/spec-guard/registry/{sensing-policy.json,host-profiles.json}`
- `plugins/spec-guard/commands/learned-tools.md`
- `plugins/spec-guard/skills/{spec-guard-ops,skill-bridge}/SKILL.md`
- `plugins/spec-guard/interface.json`
- `tests/{test_skill_bridge,test_state_paths,test_map_view,test_sg_skill_map}.py`、`tests/test-phase-guard.sh`

## 数据模型

`tools.json`（`schemaVersion: 1`）包含 `entries: [...]`，每条字段：`id`（kebab-case `1..64`）、`domain`、`status`（`adopted|dismissed`）、`kind`（`cli|skill|mcp|plugin`）、`tool`（安全标识符）、`triggers`（`1..12` 条触发词）、`note`（净化短说明）、`cooldownUntil`（`YYYY-MM-DDTHH:MM:SSZ` 或 `null`）、`createdAt`、`updatedAt`、`lastUsedAt`、`hitCount`。
