# Todo: skill-bridge-core

- [x] Task 1：创建声明式注册中心 `registry/skills-catalog.json` 与 `registry/host-profiles.json`
- [x] Task 2：扩展 `hooks/sibling_plugins.py` 三宿主零子进程只读探针
- [x] Task 3：实现 `hooks/skill_router.py` 双轨路由引擎与 `doctor` CLI
- [x] Task 4：新增 `skill-bridge` Skill / Command 与 `docs/commands.md` 登记
- [x] Task 5：编写 `hooks/test_skill_bridge.py` 全面单测并登记进 `scripts/validate.sh`
- [x] Task 6：全量验证（`test_skill_bridge.py` + `validate.sh`）与 Codex 终检

## Skill 使用记录

- `spec-guard-ops`：按模块级 `tasks/skill-bridge-core/` 推进 M1 并遵循共享校验与零局部污染约束。
- `delegate-review`：对 M1 全部 10 个改动文件执行多轮跨 Agent 只读 `Codex delivery` 终检，聚焦安全边界、TOML 解析、入口逐字节一致与单次读取回归。

## 证据

- 定向单测与回归（最新代码实跑全部退出 0）：
  - `python3 -B plugins/spec-guard/hooks/test_skill_bridge.py`：28 tests passed（10.056s）
  - `python3 -B plugins/spec-guard/hooks/test_sibling_plugins.py`：33 tests passed（0.090s）
  - `python3 -B plugins/spec-guard/hooks/test_project_link.py`：42 tests passed（21.009s）
  - `bash evals/test-codex-command-roots.sh`：`Command plugin-root regression passed`
- 全量校验：`bash scripts/validate.sh` 退出 0（77 步 8 并行，用时 292.8s，`校验通过 ✅`）。
- 跨 Agent 只读终检：`delegate-review`（`codex` / `delivery-v1`，报告 `948a98d02b8f455b8c240275110947cd.report.json`，reviewed=10/11）。保留 3 条已评估不阻断交付的超边缘说明：无关表极畸形空键 `= 1` / 入口非目标表转义差异、历史保留区行 208–220 与多市场截断回退差异、以及已有入口侧 `.claude` 软链断言对应的探针侧重复断言。

