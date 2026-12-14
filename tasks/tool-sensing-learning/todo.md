# Todo: tool-sensing-learning

- [x] Task 1：新增 `plugins/spec-guard/hooks/learned_tools.py`
- [x] Task 2：新增 `registry/sensing-policy.json` 并扩展 `host-profiles.json`
- [x] Task 3：扩展 `sibling_plugins.py`、`skill_router.py` 与 `phase-guard.sh`
- [x] Task 4：新增 `commands/learned-tools.md` 并同步 skill、`interface.json` (`1.31`) 与文档
- [x] Task 5：补全 `tests/test_skill_bridge.py`、`test_state_paths.py` 与回归测试
- [x] Task 6：全量本地校验与 Codex `delivery-v2` 审查终检

## Skill 使用记录

- `spec-guard-ops`：按能力图、文档基线与 `doc-skeletons.md` 规范落盘 `tool-sensing-learning` 需求、方案、回归与计划。
- `delegate-review`：通过 Codex 对规划文档与交付补丁执行只读审查。

## 证据

- 本地校验（`263a30da` 全量 + 方案 A 精确收口后重跑）：
  - `/bin/bash scripts/validate.sh`（`263a30da`）：78 步并行全绿（192.2s，退出码 0）。
  - `python3 -B tests/test_skill_bridge.py`：48 passed（方案 A 补丁后重跑通过）。
  - `/bin/bash tests/test-phase-guard.sh`：521 cases passed（方案 A 补丁后重跑通过）。
  - `/bin/bash tests/test-agy-hook-entry.sh`：19 cases passed（方案 A 补丁后重跑通过）。
  - `python3 -B tests/test_project_link.py`（42 passed）、`python3 -B tests/test_state_paths.py`（10 passed）、`/bin/bash tests/test-verify-artifacts.sh`（148 passed）：于 `263a30da` 基线通过（全局命令 `learned-tools.md` 按 `EntryPointsFollow` 例外入 `tests/test_project_link.py`）。
- Codex 审查记录：
  - `design-v1`：`840c22c5440d482d8c292548bd84b398.report.json`（`0 blocking`，6 条轻量建议已按需吸收）。
  - `delivery-v2` 第 1 轮：`2e5b6b6f86ab45ecb8124d89807c91e9.report.json`（9 blocking）+ `79a4c3f0ed184d1ead2e7538ee3710b9.report.json`（4 blocking），共 13 项已全部修复并提交于 `263a30da`。
  - `delivery-v2` 第 2 轮：`e5fc4b958de1497694f2d3fd5f677a89.report.json` + `c0460204296f4532827944f8f47f527a.report.json`，第 1 轮 13/13 全部 `resolved`；新发现 2 项 1 行级 blocking 已按用户裁决「方案 A」精确收口并本地重跑通过。
- T4 路径校验：`git diff --name-only main` 零 `.github/`、`scripts/`、`plugin.json`、`marketplace.json` 改动。
