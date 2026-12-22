# spec-guard 状态机与业务流转（FLOWS-AND-STATES）

> 本文件描述 `spec-guard` 的阶段判定状态机、双工作流模式分流与配置写盘流程。
> **最后核对**：2026-12-22（基线提交 `4fc300c8`）

---

## 1. 多模块阶段判定状态机（`module_stage.py`）

```mermaid
flowchart LR
  IDLE["IDLE<br/>已激活无能力图"] --> MAP_ONLY["MAP_ONLY<br/>有能力图无模块 Spec"]
  MAP_ONLY --> NEEDS_SPEC["NEEDS_SPEC<br/>缺 spec/<id>.md"]
  NEEDS_SPEC --> NEEDS_PLAN["NEEDS_PLAN<br/>缺 tasks/<id>/plan.md"]
  NEEDS_PLAN --> BUILDING["BUILDING<br/>todo.md 有未勾项"]
  BUILDING --> MODULE_DONE["MODULE_DONE<br/>本模块完成，仍有后续"]
  MODULE_DONE --> NEEDS_SPEC
  MODULE_DONE --> DONE["DONE<br/>全部模块完成"]
```

- **当前模块解析**：优先取 `.agent/state.json` 的 `activeModule`（若存在于能力图中）；否则取 `Build order` 中第一个未完成的模块。
- **阶段计算分工**：`module_stage.py` 计算 `NEEDS_SPEC`/`NEEDS_PLAN`/`BUILDING`/`MODULE_DONE`/`DONE`（及错误态 `MAP_INVALID`/`UNKNOWN`）；`IDLE`/`MAP_ONLY` 分别由 `phase-guard.sh` 与 `lite_cli.py` 发出（未激活仓库直接静默退出）。
- **注入节流（`session_context.py`）**：状态变更或上下文压缩后注入完整指引；状态未变化时仅注入单行摘要，避免浪费上下文。
- **正式延期处理**：符合 `- [ ] 延期：<项>；恢复条件：<条件>` 的条目不阻塞模块进入 `MODULE_DONE` / `DONE`，会在 `map` 与收口提示中单独列出；检查点条目不允许使用延期格式。
- **里程碑与 `MS-Final` 收口提示**：由 `milestone_hints.py` 在 `MODULE_DONE` 与 `DONE` 阶段输出收口对照提醒。

---

## 2. 工作流模式分流（`strict` / `lite` / `off`）

| 模式（`.agent/config.json` `workflow`） | Hook 注入行为 | 阶段停点 | 交付核验 |
|---|---|---|---|
| `strict`（默认） | 完整注入阶段提示与 `node-rules.md` 节点规则 | 保留 `gate` 人工确认停点 | `/spec-guard:verify-artifacts` |
| `lite` | 无阻塞轻量摘要（`MAP_ONLY`/`NEEDS_SPEC` 提示不停下交审；`BUILDING` 阶段极简护栏不含 `交审` 字样） | 无阻塞推进，保留本地资产断点续跑 | `lite_cli.py status` / `delivery-check`（5 层交付资产检查） |
| `off` | 完全静默退出 | 不注入 | 按需手动运行校验命令 |

---

## 3. 约定安装、配置更新与收紧流程

1. **`setup-convention`**：先执行只读预览（展示将写入的 `.agent/config.json` 与可选 `--with-md` 指针块），用户明确批准后再原子写入；支持 `--lite`、`--replace`、`--dry-run`。
2. **`config` / `takeover narrow`**：
   - `project_config.py` 对 `.agent/config.json` 执行严格校验（拒绝软链、超限与未知结构错误），通过原子临时文件替换写盘。
   - `narrow` 仅用于向更保守方向收紧权限并记录 `source`（`autopilot` / `module-crew` / `user`）与 `reason`。
3. **`teardown-convention`**：先预览，批准后停用或移除约定配置，**始终保留用户的 `spec/` 与 `tasks/`**。
