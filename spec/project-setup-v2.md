# Spec: project-setup-v2

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

重构 `spec-guard` 形态 B 项目级接入与配置体系（M3），使默认接入实现零 `.md` 污染、可按模块或开关正交控制，并为存量老项目提供无损迁移路径：
1. **扩展 `.agent/config.json` 契约**：`project_config.py` 中 `workflow` 支持 `("off", "strict", "lite")`，新增正交字段 `skillBridge`（`("auto", "pipeline-only", "off")`，默认 `"auto"`），并保留对退役键 `autonomyTier` / `moduleAutonomy` 的识别与 `unset` 兼容（不主动破坏未迁移老项目）。
2. **激活判定对齐**：`project_link.py` 的 `enabled(root)` 与 `phase-guard.sh` 的 `has_workflow` 采用一致的判定逻辑（`.agent/config.json` 中 `workflow=off` 优先级高于旧 `.md` 块与 `.agent/state.json`，`workflow=strict|lite` 启用纯配置项目；同时兼容识别可选的瘦指针 `<!-- BEGIN:spec-guard -->` 块）。
3. **重构 `setup-convention.sh` / `teardown-convention.sh`**：
   - `setup-convention.sh` 默认采用**纯 `.agent/config.json` 零 `.md` 接入模式**：写入 `"version": 1` 与 `"workflow": "strict"`（传 `--lite` 时为 `"lite"`），仅当 `.agent/state.json` 不存在时新建，创建 `spec/`、`tasks/`、`.agent/`，**不预拷贝空白 `spec/CAPABILITY-MAP.md`**（使项目从干净 `IDLE` 起步），**默认不改写 `CLAUDE.md` / `AGENTS.md`**；
   - 仅显式传 `--with-md` 时，在 `AGENTS.md` 写入 4–5 行中性瘦指针块（`<!-- BEGIN:spec-guard -->` … `<!-- END:spec-guard -->`，模板 `templates/thin-pointer.md`）；保留 `--replace [--accept-removals]` 对存量老块及瘦指针的升级与保护；
   - `teardown-convention.sh` 在纯配置接入项目上默认将 `.agent/config.json` 中的 `workflow` 设为 `"off"`（保留 `spec/`、`tasks/` 与 `.agent/state.json`，不依赖 `.state.json.disabled`），同时保留对存量老 `.md` 块与 `AGENTS.md` 瘦指针块的拆除能力（保留 `<!-- BEGIN:spec-guard-local -->` 本地段）。
4. **新增 `migrate_convention.py` 一键迁移工具**：默认预览（`--dry-run`），传 `--confirm` 落盘；全量前置校验通过后再执行写入；扫描 `CLAUDE.md` / `AGENTS.md` 中的旧约定块并借助 `managed-block.py` 安全摘除模板行、原样保留 `<!-- BEGIN:spec-guard-local -->` 自定义内容与块外正文；补齐 `.agent/config.json` 的 `"workflow"`（未设则写入 `"strict"`，已有值保留）并清理退役键 `autonomyTier` / `moduleAutonomy`；同步提供 `/spec-guard:migrate-convention` 命令、`spec-guard-ops` 路由及 `docs/commands.md` 文档。

## 边界与不做

- **严禁触碰 `spec/`、`tasks/` 与 `.agent/state.json` 既有业务内容**：迁移工具 `migrate_convention.py` 仅改动受管 `.md` 声明块与 `.agent/config.json`；`teardown-convention.sh` 不删除用户的 `spec/` 与 `tasks/`。
- **不破坏既有同步检查器**：不改动 `templates/claude-block-local.md`，保证 `check-readme-sync.py`、`check-command-parity.py`、`check-command-names.py`、`test-codex-command-roots.sh` 全绿。
- **不涉足 M4 工作**：本模块不将 `plugins/spec-guard/hooks/test_*` / `test-*` 移出发布包，不修改本机 `~/.claude/hooks/` 或 `git push`。

## 验收标准

- **AC1（`project_config.py` 与 `project_link.py` 对齐）**：`workflow` 合法值为 `("off", "strict", "lite")`，`skillBridge` 合法值为 `("auto", "pipeline-only", "off")`（默认 `"auto"`），非法值在 `set` 时退出 `2` 且不写文件，文件内未知/非法键逐键容错、`retired-key` 可 `unset`；`project_link.enabled(root)` 与 `phase-guard.sh` 在纯配置、`workflow=off` 覆盖旧信号、瘦指针与旧块目录集合上 100% 一致。
- **AC2（`setup-convention.sh` 默认纯配置与可选项）**：默认运行不创建或修改 `CLAUDE.md`/`AGENTS.md`，不预创建空白 `spec/CAPABILITY-MAP.md`，写入 `.agent/config.json` 的 `workflow=strict`（`--lite` 写 `"lite"`）并保持 `IDLE` 初始状态；`--with-md` 在 `AGENTS.md` 写入 4–5 行中性瘦指针块且可幂等；`--replace` 仍完整保护老块 `spec-guard-local` 与非模板行；保留对 `.agent/state.json.disabled` 与损坏 `.agent/config.json` 的原子拒绝。
- **AC3（`teardown-convention.sh` 纯配置与旧块双兼容）**：纯配置项目 `teardown` 后 `.agent/config.json` 改为 `workflow="off"`，保留 `spec/`、`tasks/`、`.agent/state.json`，且 `phase-guard.sh`（Form B）静默；老块与瘦指针项目可移除声明块并保留本地段（必要时 `--accept-removals`）；未启用项目返回退出码 `2`。
- **AC4（`migrate_convention.py` 原子安全迁移）**：默认 `--dry-run` 不写任何文件；非模板行无 `--accept-removals` 或 `.agent/config.json` 结构损坏时整批前置拒绝、零部分写入；`--confirm` 成功移除双侧旧块、原样保留 `spec-guard-local` 与块外文本、补齐 `workflow`、移除 `autonomyTier`/`moduleAutonomy`、1 字节不碰 `spec/`、`tasks/`、`.agent/state.json`；二次运行幂等。
- **AC5（命令、Skill 与文档对称）**：新增 `commands/migrate-convention.md`、更新 `commands/{setup-convention,teardown-convention,config}.md`、`skills/spec-guard-ops/SKILL.md`、`docs/commands.md`，并通过 `check-command-parity.py`、`check-command-names.py`、`test-codex-command-roots.sh`、`test-codex-skill-teardown-history.sh`。
- **AC6（回归与跨 Agent 终检全绿）**：新增 `test_migrate_convention.py`（含模拟真实老项目脱敏夹具）并在 `scripts/validate.sh` 登记；更新 `test_project_config.py`、`test_project_link.py`、`test-setup-teardown.sh`、`test-agy-hook-entry.sh`；`map_view.py --json`、`lite_cli.py` 与全量 `scripts/validate.sh` 退出 `0`，通过 `Codex delivery` 只读终检且无本机路径泄漏。
