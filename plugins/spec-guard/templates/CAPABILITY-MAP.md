# Capability Map: [填写 Initiative 名称]

> 由 `/spec` 的 Phase 0 产出。**必须经人工审阅后才能往下走。**
> Addy 原文：把图搞错代价很大，审阅十行不算什么。

## 目标

[1-3 句话：这个 initiative 要解决什么问题、给谁用。]

<!-- 这一段是能力图的目标底本。
     改写目标涉及范围变化时先请用户确认；追加模块不需要改这里。
     标题必须是 `## 目标`（或 `## Goal`）。 -->

## 模块

| Module id | Responsibility | Depends on |
|---|---|---|
| example-a | 一句话说清这个模块负责什么 | — |
| example-b | ... | example-a |

Build order: example-a → example-b

<!-- Spec Guard 按严格串行推进。为兼容上游格式，逗号分组会按左到右顺序展开为单模块步骤，不代表并行授权。 -->
<!-- 与 arch-harness 联用时，可在模块表右侧追加可选列 `| Milestone | Status |`（如 `| M1 | PENDING |`），
     spec-guard 按列名动态解析且保持兼容 3 列表。 -->

---

## 审阅记录

<!-- 第一次审能力图时的自查清单：勾不勾都行，spec-guard 的工具不读也不校验这一节；能力图是否批准以对话里用户的答复为准。 -->

- [ ] 模块边界确认（砍掉或替换一个模块，不需要重写其他模块的需求）
- [ ] 依赖方向单向无环（互相依赖 = 它们本来就是一个模块）
- [ ] module id 已定稿（kebab-case，之后绝不改名 —— 同一个 id 同时是
      `spec/<id>.md`、`tasks/<id>/` 与 `.agent/state.json` 的 `activeModule`）
- [ ] 构建顺序符合依赖拓扑

审阅人：
日期：
