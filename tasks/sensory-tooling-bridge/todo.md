# Todo: sensory-tooling-bridge

- [x] Task 1：新增 `registry/capabilities-catalog.json` 并扩展 `host-profiles.json`
- [x] Task 2：扩展 `sibling_plugins.py` 与 `skill_router.py` 外设路由及 `doctor`
- [x] Task 3：扩展 `phase-guard.sh` 纯 Bash 感官快速预筛
- [x] Task 4：更新 `interface.json` (`1.30`)、文档与版本号断言
- [x] Task 5：补全 `tests/test_skill_bridge.py` 测试矩阵与跨通道去重回归
- [x] Task 6：全量校验、实机 `doctor` 自检与 Codex 审查终检

## Skill 使用记录

- `spec-guard-ops`：按能力图与 `doc-skeletons.md` 规范建立 `sensory-tooling-bridge` 文档骨架并推进验证。
- `delegate-review`：通过 Codex 对规划文档与代码交付执行两轮只读审查。

## 证据

- Codex `design-v1` 第 1 轮（报告 `7eab76c4181d400f904eb11c597b246e`）：`reviewed=4/4`、`0 blocking`、7 条建议已吸收至整体 PRD 与技术方案。
- Codex `design-v1` 第 2 轮（报告 `2b2c99e1ad6f4bd6aa28cde05dd8964e`）：`reviewed=4/4`、`recheck.items=[]`、`0 blocking`、5 条建议已润色落地。
- Codex `delivery-v2` 第 1 轮（报告 `0433b7d77e9d484a96806f2d721b7f57`）：发现 4 项阻断（预筛概念问答 0 Python、disabled 浏览器映为 degraded、Codex 预览文案修正、三宿主矩阵测试），已逐项修复。
- Codex `delivery-v2` 第 2 轮（报告 `ff67fddb2a8845838ac4d487ed584421`）：解决 2 项阻断，剩余 1 项新阻断 + 2 项未关闭，触发「2 轮熔断」交人裁决并执行专业推荐方案：
  1. 修复 `skill_router.py` Pipeline↔Spot 同轮能力去重缺陷并在 `test_skill_bridge.py` 补全回归；
  2. 合并收紧 `test_skill_bridge.py` 中 AGY `desktop-control` 安全语义断言；
  3. 豁免 `phase-guard.sh` 纯 Bash `\u` 转义顺序边界（真实三宿主用 UTF-8，仅极罕见 `ensure_ascii=True` 载荷交 Python 层拒绝，避免引入子进程或 UTF-16 查表过度设计）。
- `python3 -B tests/test_skill_bridge.py`：40 项单测全部通过（`Ran 40 tests in 5.578s - OK`）。
- `/bin/bash tests/test-agy-hook-entry.sh`：19 项回归全部通过（exit 0）。
- `/bin/bash tests/test-verify-artifacts.sh`：148 项回归全部通过（exit 0）。
- `/bin/bash tests/test-phase-guard.sh`：521 项回归全部通过（exit 0）。
- `/bin/bash scripts/validate.sh`：全量 78 步全部通过（`校验通过 ✅`，用时 161.1s，exit 0）。
- 本机实机 `skill_router.py doctor --project . --host agy`：`感官与外设（眼/手/鼻）：就绪=5 降级=0 缺失=0`（`playwright-extension` / `chrome-devtools` / `peekaboo` / `browser` / `context7`）。
