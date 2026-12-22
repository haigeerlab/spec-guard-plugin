# 决策：确立 `workflow: "lite"` 无阻塞模式与 `autopilot-hub` 协同边界

状态：已接受（2026-12-22）。

## 背景

随着 `autopilot-hub` 承担通用研发治理、4 步前置门禁、调试二连败熔断与远端 `t4-guard` 硬拦截，单模块或常规迭代仓库不再需要强制停点；但在跨周多模块工程中，仍然需要按模块隔离的 `spec/<id>.md`、`tasks/<id>/` 断点续跑资产与 5 层交付检查。

## 决策

1. 在 `.agent/config.json` 中正式支持 `"workflow": "strict"`（默认，保留停点）、`"lite"`（无阻塞轻量推进，保留资产与 `lite_cli.py` 检查）与 `"off"`。
2. 同仓同时接入 `autopilot` 与 `spec-guard` 时，双方对 `takeover` 权限采用 `strict-min`（只紧不松）协同，且不在同一流程槽位重复推送。
3. 阶段提示与 `lite_cli.py` 保持纯本地只读，不向远端发起任何写操作。

## 备选方案

- **移除 `spec-guard` 所有阶段能力**：会让多模块大工程失去能力图校验与断点续跑接续能力。
- **在 `spec-guard` 内重复实现 PR 合并与远端门禁**：造成双轨规则分叉。

## 后果

- 正面：小仓单装 `autopilot-hub`，大仓按需叠加 `spec-guard`，职责正交无重复打扰。
- 负面：需要在 `module_stage.py` 与 `lite_cli.py` 之间维持统一的阶段与资产归类口径。
