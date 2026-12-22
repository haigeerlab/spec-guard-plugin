# 架构决策记录（ADR）索引

本目录记录 `spec-guard-plugin` 中难以逆转的架构取舍与历史演进。仓库保留历史 `YYYY-MM-DD-<slug>.md` 命名序列与双向状态核验机制（由 `scripts/check-decision-supersession.py` 守门）。

## 生命周期说明

- 状态流转：`Proposed` → `Accepted` → (`Superseded` | `Deprecated`)。
- 历史决策文件**永不删除**，也不改写其原有决定正文。

## 索引表

| 日期 | 文件 | 主题 | 状态 |
|---|---|---|---|
| 2026-09-28 | [2026-09-28-initiative-rollover.md](2026-09-28-initiative-rollover.md) | 早期多阶段流转方案 | Superseded |
| 2026-09-28 | [2026-09-28-quick-insert.md](2026-09-28-quick-insert.md) | 快速插入模块规则 | Accepted |
| 2026-09-28 | [2026-09-28-single-capability-map.md](2026-09-28-single-capability-map.md) | 单一能力图约定 | Accepted |
| 2026-09-28 | [2026-09-28-xats-sunset.md](2026-09-28-xats-sunset.md) | XATS 传输退场 | Superseded |
| 2026-10-04 | [2026-10-04-a10-single-mac-promotion-gate.md](2026-10-04-a10-single-mac-promotion-gate.md) | 单机晋级门禁方案 | Superseded |
| 2026-10-04 | [2026-10-04-native-only-collaboration-sunset.md](2026-10-04-native-only-collaboration-sunset.md) | 纯原生协作退场记录 | Accepted |
| 2026-10-04 | [2026-10-04-phase-context-sanitization.md](2026-10-04-phase-context-sanitization.md) | 阶段提示上下文净化与固定诊断词表 | Accepted |
| 2026-10-04 | [2026-10-04-tracker-backend-default.md](2026-10-04-tracker-backend-default.md) | 项目级默认事项后端只预填不授权（历史） | Accepted |
| 2026-12-22 | [2026-12-22-workflow-lite-and-autopilot-boundary.md](2026-12-22-workflow-lite-and-autopilot-boundary.md) | `workflow: "lite"` 无阻塞模式与 `autopilot-hub` 协同边界 | Accepted |
| 2026-12-22 | [2026-12-22-retire-external-trackers-and-offline-only.md](2026-12-22-retire-external-trackers-and-offline-only.md) | 收敛至纯本地离线插件并升级 `interface.json` 至 `2.0` | Accepted |
