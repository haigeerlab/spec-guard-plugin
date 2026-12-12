# Todo: skill-bridge-hooks

- [x] Task 1：建立 M2 模块文档（Spec / Plan / Todo）
- [x] Task 2：扩展 `hooks/session_context.py`（AGY transcript 解析与 4 轮只读冷却）
- [x] Task 3：扩展 `hooks/skill_router.py`（`--hook-input`/`--hook-output`、项目桥接配置与双轨去重）
- [x] Task 4：升级 `hooks/agy-phase-guard.sh`（`invocationNum == 0`）与 `hooks/phase-guard.sh`（统一激活、Spot 快路径与合流）
- [x] Task 5：改造 `hooks/module_stage.py` 接入 `route_pipeline()`、升级 `interface.json` 至 `1.29` 并更新 checker 与 `docs/design.md`
- [x] Task 6：补齐 5 套回归测试、全量 `validate.sh` 校验与 Codex 只读终检

## Skill 使用记录

- 实现：incremental-implementation、test-driven-development（按三宿主 Hook 与只读冷却契约逐步扩展并先测后改）
- 审查：delegate:review（调用 Codex `delivery-v1` 完成 4 轮只读终检与复审，并逐条修复真实缺陷）

## 证据

- `scripts/validate.sh`：最终代码修改后全部 77 步 8 并行通过，退出码 `0`（`校验通过 ✅`，用时 266.2s；含 `check-bash32.py`、`check-state-paths.py`、`check-interface.py`、`test_session_context.py`、`test_skill_bridge.py`、`test_sg_skill_map.py`、`test_map_view.py`、`test-agy-hook-entry.sh`、`test-phase-guard.sh` 与 `scripts/test-checkers.sh`）
- `python3 -B plugins/spec-guard/hooks/test_sg_skill_map.py`：19 项单测全部通过（`Ran 19 tests in 4.675s OK`）
- `delegate:review`（Codex `delivery-v1`，4 轮复审）：覆盖全部 M2 变更文件与 `spec/skill-bridge-hooks.md`，已修复英文 quiet-injection 去重、动态 `skill_line` 状态码与去重探测、`DONE + requirement_wait` 角色 `host` 透传、`SPEC_GUARD_SKILL_BRIDGE=auto` 覆盖优先级、`config.json` 普通文件先验/Unicode 转义/闭合检查、`AGY` 无 Python 顶层扫描及 `SessionStart` 透传、`skillBridge.command` 严校与 `-B` 文档示例
- `git push`：未执行；未触碰 M3/M4 文件（`project_config.py`、`setup-convention.sh`、`teardown-convention.sh`、`project_link.py`）
