# spec-guard 术语与字典（GLOSSARY）

> 本文件是 `spec-guard` 术语、阶段枚举、配置键、退出码、环境变量与受控用词的单一字典；所有取值均以源码和 `plugins/spec-guard/interface.json`（`2.0`）为准。
> **最后核对**：2026-12-22（基线提交 `4fc300c8`）

---

## 1. 统一用词约定（由 `tests/test_workflow_checkpoints.py` 强制校验）

| 用词 | 唯一语义 |
|---|---|
| **审查** | 技术检查与事实核对 |
| **批准** | 用户的决策拍板 |
| **验收** | 最终交付验收 |

---

## 2. 7 个工作流阶段枚举（`module_stage.py`）

| 阶段 | 含义 |
|---|---|
| `IDLE` | 已激活但尚无 `spec/CAPABILITY-MAP.md`（未激活仓库直接静默退出） |
| `MAP_ONLY` | 存在 `spec/CAPABILITY-MAP.md`，尚无模块规格 |
| `NEEDS_SPEC` | 当前模块缺少 `spec/<id>.md` |
| `NEEDS_PLAN` | 当前模块有 `spec/<id>.md`，缺少 `tasks/<id>/plan.md` |
| `BUILDING` | 存在 `plan.md`，且 `todo.md` 仍有未勾项（不含正式延期项） |
| `MODULE_DONE` | 当前模块存在 `plan.md` 且已无未勾项，但后续模块未全部完成 |
| `DONE` | 能力图内全部模块均已完成 |

- **正式延期语法**：`- [ ] 延期：<项>；恢复条件：<条件>`（英文：`Deferred:` / `Resume when:`）；不计入普通未勾项。检查点（含 `检查点`/`Checkpoint` 或 `(gate)`/`(report)`）不允许用正式延期跳过。

---

## 3. `.agent/config.json` 配置键与默认值（`project_config.py`）

文件限制：`MAX_BYTES = 65536`（`64 KiB`）、`MAX_DEPTH = 64`、`version = 1`。

| 配置键 | 默认值 | 合法值 / 说明 |
|---|---|---|
| `version` | `1`（必填） | 配置协议版本 |
| `workflow` | `"strict"` | `"off"` \| `"strict"` \| `"lite"` |
| `reviewCadence` | `"separate"` | `"separate"`（Spec/Plan 分开）\| `"combined"`（合并呈现） |
| `moduleConcurrency` | `"off"` | `"off"` \| `"on"` |
| `takeover` | `"none"` | 预设名（`none` / `design` / `merge` / `autopilot`）或对象 `{design, merge, release, preset?}` |
| `moduleTakeover` | `{}` | 按模块 ID 覆盖接管档位 |
| `takeoverNarrowed` | `{}` | 记录被收紧的来源与原因（`autopilot` / `module-crew` / `user`） |
| `projectSections` | `{}` | 为流程文档自定义附加小节（单名上限 `40` 字符、最多 `10` 条，禁含 `\|#\r\n`） |
| `designReview` | `"off"` | `"off"` \| `"on"`（可选设计审查开关） |
| `skillBridge` | `"auto"` | `"auto"` \| `"pipeline-only"` \| `"off"` |
| `reuseMap` | `"on"` | `"off"` \| `"on"`（复用映射开关） |
| `artifactLanguage` | 按项目配置 | 合法 BCP-47 语言标签正则 `[a-z]{2,3}(-[A-Z][a-z]{3})?(-[A-Z]{2})?`（仅 `zh-CN` 触发中文提示，其余按英文回退） |

### 3.1 `takeover` 维度与预设

- `design`：`human` \| `reviewer`
- `merge`：`human` \| `auto`
- `release`：`human` \| `prepare` \| `auto-confirm` \| `auto`
- 预设：`none`（全 `human`）、`design`（`reviewer/human/human`）、`merge`（`reviewer/auto/human`）、`autopilot`（`reviewer/auto/auto-confirm`）
- 旧键兼容（只读不写）：`plan` 预设按 `none` 读取；`spec`/`plan` 子项仅兼容旧流程模块。
- 结构性损坏（`STRUCTURAL`）：`unreadable`、`not-json`、`not-an-object`、`depth-exceeded`、`version-invalid`（整份配置判不可用，不降级为默认）。

---

## 4. `map_view.py` 退出码（`interface.json` `2.0`）

| 退出码 | 含义 |
|---|---|
| `0` | 成功输出模块进度视图 |
| `2` | 用法错误或 `--project` 不是目录 |
| `3` | 项目无能力图（非错误状态） |
| `4` | 能力图或模块文件不可读 |

---

## 5. 关键环境变量

| 变量名 | 使用位置 | 说明 |
|---|---|---|
| `SPEC_GUARD_STATE_DIR` | `hooks/state_paths.py` | 覆盖本机状态根目录（默认 `~/.spec-guard`） |
| `SPEC_GUARD_HOST` | `hooks/phase-guard.sh`、`agy-phase-guard.sh` | 显式指定宿主（`claude` / `codex` / `agy`）以切换命令提示文案 |
| `SPEC_GUARD_AGY_OUTPUT` | `hooks/agy-phase-guard.sh`、`phase-guard.sh` | 设为 `1` 时输出 AGY `injectSteps` JSON 格式 |
| `SPEC_GUARD_PERMISSION_MODE` | `hooks/phase-guard.sh` | 传递当前宿主权限模式以适配提示 |
| `SPEC_GUARD_MAP_NOW` | `hooks/map_view.py` | 测试/快照固定当前时间戳 |
| `CLAUDE_PROJECT_DIR` | `hooks/phase-guard.sh`、`hooks/map_view.py`、`hooks/{setup,teardown}-convention.sh`、`hooks/verify-artifacts.sh` | 指定目标项目根目录（`agy-phase-guard.sh` 负责解析工作区后写入并传给 `phase-guard.sh`） |
| `SG_VALIDATE_JOBS` | `scripts/validate.sh` | 设为 `1` 时串行运行测试便于排查 |
