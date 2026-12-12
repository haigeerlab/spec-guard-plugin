# Spec: project-setup-v2

<!-- spec-guard: flow v2 tier=normal -->
<!-- spec-guard: overall-design spec/overall/agent-skills-bridge.md -->

## 目标

重构 `spec-guard` 形态 B 项目级接入与配置体系（M3），使默认接入实现零 `.md` 污染（纯 `.agent/config.json` 配置），支持按模块或正交开关（`workflow` / `skillBridge`）控制，并为存量老项目提供共享事务层与无损一键迁移路径。

## 给谁用

- 新接入 `spec-guard` 形态 B 的开源或内部项目维护者。
- 已接入旧版声明块（`CLAUDE.md` / `AGENTS.md`）且含自定义 `spec-guard-local` 段落的存量项目维护者。

## 使用场景

- 运行 `/spec-guard:setup-convention` 默认以纯配置接入（写 `.agent/config.json` 的 `workflow="strict"`，不写 `.md`、不预拷贝空白能力图）；传 `--with-md` 时按需写 4–5 行中性瘦指针块。
- 运行 `/spec-guard:teardown-convention` 将纯配置项目置为 `workflow="off"`（保留 `spec/` 与 `tasks/`），或安全拆除老块与瘦指针块。
- 老项目运行 `/spec-guard:migrate-convention`（默认 `--dry-run`，`--confirm` 落盘）安全摘除双侧受管旧声明块、无损保留 `spec-guard-local` 与块外正文，并补齐 `workflow`、移除退役死键。

## 业务规则和异常情形

1. **扩展 `.agent/config.json` 契约**：`project_config.py` 支持 `workflow` 取值 `("off", "strict", "lite")` 与 `skillBridge` 取值 `("auto", "pipeline-only", "off")`（默认 `"auto"`），非法值 `set` 退出 `2` 不写文件，文件内未知/非法键逐键容错、`retired-key` 可 `unset`。
2. **激活判定对齐**：`project_link.enabled(root)` 与 `phase-guard.sh` 对纯配置、`workflow=off` 覆盖旧信号、瘦指针（`templates/thin-pointer.md`）与老块目录集合 100% 一致。
3. **重构 `setup-convention.sh` / `teardown-convention.sh`**：`setup` 默认纯配置零 `.md`、`--lite` 写 `"lite"`、不预创建空白 `spec/CAPABILITY-MAP.md`；`--with-md` 写瘦指针；`--replace` 保护老块自定义段；对 `.agent/state.json.disabled` 与损坏配置原子拒绝；`teardown` 对纯配置改 `workflow="off"`，未启用返回退出码 `2`。
4. **新增 `migrate_convention.py` 一键迁移**：默认 `--dry-run`，前置全量校验失败整批拒绝、零部分写入；`--confirm` 借助 `managed-block.py` 摘除双侧旧块（保 `spec-guard-local` 与块外正文）、补 `workflow`、清 `autonomyTier`/`moduleAutonomy`，不碰 `spec/`、`tasks/`、`.agent/state.json`；同步命令 `commands/migrate-convention.md`、`skills/spec-guard-ops/SKILL.md`、`docs/commands.md`。

## 不做什么

- **严禁触碰 `spec/`、`tasks/` 与 `.agent/state.json` 既有业务内容**：迁移工具仅改动受管 `.md` 声明块与 `.agent/config.json`；`teardown-convention.sh` 不删除用户的 `spec/` 与 `tasks/`。
- **不破坏既有同步检查器**：不改动 `templates/claude-block-local.md`，保证 `check-readme-sync.py`、`check-command-parity.py`、`check-command-names.py`、`test-codex-command-roots.sh` 全绿。
- **不涉足 M4 工作**：本模块不将 `plugins/spec-guard/hooks/test_*` / `test-*` 移出发布包，不修改本机 `~/.claude/hooks/` 或执行 `git push`。

## 成功标准

- **S1（配置与激活契约对齐）**：`workflow` 与 `skillBridge` 校验、容错与 `unset` 通过单测，`project_link.enabled(root)` 与 `phase-guard.sh` 在全部激活形态下 100% 一致。
- **S2（`setup`/`teardown` 零入侵与双兼容）**：默认纯配置不写 `.md`、不预拷贝能力图，`--with-md` 与 `--replace` 合契约，纯配置 `teardown` 置 `workflow="off"` 且 `phase-guard` 静默。
- **S3（`migrate_convention.py` 原子安全迁移）**：`--dry-run` 只读、异常整批前拒、`--confirm` 无损保 `spec-guard-local` 与业务目录且二次运行幂等。
- **S4（对称性检查与回归全绿）**：`commands/migrate-convention.md`、`spec-guard-ops` 与 `docs/commands.md` 通过对称/命名检查，`test_migrate_convention.py`、`map_view`、`lite_cli` 与全量 `scripts/validate.sh` 通过。

## 待定问题

- 无；测试迁移与发布包瘦身交由 M4 收口。
