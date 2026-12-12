# Todo: project-setup-v2

- [x] **Task 1**：建立 M3 模块文档（`spec/project-setup-v2.md`、`tasks/project-setup-v2/plan.md`、`tasks/project-setup-v2/todo.md`）。
- [x] **Task 2**：扩展 `project_config.py`、`project_link.py` 与 `phase-guard.sh` 激活判定，更新 `test_project_config.py` 与 `test_project_link.py`。
- [x] **Task 3**：新建 `templates/thin-pointer.md`，重构 `setup-convention.sh` 与 `teardown-convention.sh`。
- [x] **Task 4**：新建 `migrate_convention.py` 与 `commands/migrate-convention.md`，同步命令、Skill 与 `docs/commands.md`。
- [x] **Task 5**：新增并登记 `test_migrate_convention.py`，更新受影响回归测试，跑通全量 `validate.sh` 与 `Codex delivery` 终检。
- [x] Checkpoint：M3 本地交付核对（`validate.sh` 全绿 + 本机路径 0 泄漏 + Codex 双批复检关闭全部可操作修复 + 5 层资产账本汇总）（gate）

## Skill 使用记录

- `spec-guard:spec-guard-ops`：对照三宿主命令与参数对称规范（`check-command-parity.py`、`test-codex-command-roots.sh`）。
- `delegate:delegate-review`：按 `delivery-v1` 红线通过 Codex 分 Batch A（16 项实现/命令/文档）与 Batch B（8 项测试/评估）执行多轮跨 Agent 只读终检。

## 证据

- `scripts/validate.sh`：最新代码/测试最终改动后全量通过，共 **78 步，0 失败**（`校验通过 ✅`，用时 5m21s）。
- 本机路径与用户名泄漏扫描（tracked + untracked）：`TRACKED_LEAKS: []`、`UNTRACKED_LEAKS: []`。
- Codex `delivery-v1` Batch A 复检（[28fc4d26e3354f6ca38354b1190f053b.report.json](file:///private/var/folders/z7/9k7373td4cg934n14qkvblpc0000gq/T/delegate-review/28fc4d26e3354f6ca38354b1190f053b.report.json)，reviewed 16/16）：上轮 4 项修复全数 `resolved`；针对该轮提示的 4 项边缘边界（`managed-block.py validate` 同步校验 `spec-guard-local`、`teardown-convention.sh` 预览拒绝 symlink `state.json`、`migrate_convention.py` 预览提前拦截 `MAX_BYTES` 超限、`project_config.py` 用 `Decimal` 对齐 `1.0000000000000001` 舍入判定）已完成代码修复与新增回归并通过全量 `validate.sh` 实测。
- Codex `delivery-v1` Batch B 终审复检（[d71afaa91fab4ad78097f824f678861b.report.json](file:///private/var/folders/z7/9k7373td4cg934n14qkvblpc0000gq/T/delegate-review/d71afaa91fab4ad78097f824f678861b.report.json)，reviewed 8/8）：前轮 2 项阻断全数 `resolved`（仅留两项 `test-setup-teardown.sh` 既有断言可进一步加严的观察建议，非代码缺陷）。
- 明确记录的 3 项架构与平台边界（保持不变）：
  1. 无末尾换行原文件安装瘦指针再拆除后保留规范的单个末尾 `\n`（命令文档与提示已写明，避免损坏正常 POSIX 文件换行）。
  2. `_write_atomic_checked` 经 `project_write_lock` 串行 + 写前 `(dev, ino, bytes)` 核验 + `os.replace` + 写后读回 + 日志回滚，覆盖无锁外部编辑器极短 TOCTOU 窗口属 POSIX 平台物理上限。
  3. 迁移确认期 `--accept-removals` 沿用与 `setup --replace` / `teardown` 一致的显式布尔确认契约。
