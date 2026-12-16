# 故障排查

每条按“现象 → 原因 → 检查 → 解决”写。命令以 Claude Code 为例；Codex 与 Antigravity（AGY）里对 agent 说“用 `$spec-guard-ops` 查看阶段”
或“校验产物”即可，对照见[命令参考](commands.md#命令对照)。

## 阶段提示没有出现

**现象**：发消息后，agent 的上下文里没有 `## spec-guard local workflow` 这一段；`/spec-guard:phase` 没有输出。

**原因**（按常见程度）：

1. 这个项目没有激活信号，或 `.agent/config.json` 显式设了 `"workflow": "off"`。hook 只在下面信号存在且 `workflow` 不为 `"off"` 时工作，其他项目完全静默：
   - `.agent/config.json` 里 `"workflow"` 为 `"strict"` 或 `"lite"`；
   - `CLAUDE.md` 或 `AGENTS.md` 里有独占一行的约定块/瘦指针标记（`<!-- BEGIN:agent-skills-convention -->`、`<!-- BEGIN:spec-guard-codex-convention -->` 或 `<!-- BEGIN:spec-guard -->`）；
   - `.agent/state.json` 里有 `activeModule`。
2. 会话开在一个不是项目的目录里（比如需求文档目录），实际开发在别处的仓库。请直接在目标项目根目录或工作区打开会话。
3. 运行过 teardown：纯配置项目里 `.agent/config.json` 的 `"workflow"` 被改成了 `"off"`；历史声明块项目里 `.agent/state.json` 被改名成了 `state.json.disabled`，约定块也删了。
4. Claude Code 里还没信任 hook，或装好插件后没开新会话。
5. Codex 里插件没安装或没启用，或 Codex 0.164 起升级 spec-guard 后没有在命令行版 `codex` 的 `/hooks` 重新批准它的 3 个 hook。
6. AGY 里插件未安装或尚未开启新会话（`agy-phase-guard.sh` 仅在每轮 `invocationNum == 0` 注入）。

**检查**：

```bash
cat .agent/config.json 2>/dev/null
grep -n 'BEGIN:agent-skills-convention\|BEGIN:spec-guard-codex-convention\|BEGIN:spec-guard' CLAUDE.md AGENTS.md 2>/dev/null
ls .agent/
```

**解决**：

- 没有激活信号：运行 `/spec-guard:setup-convention`（先 `--dry-run` 预览）。
- `workflow` 被设成了 `"off"`：运行 `/spec-guard:config` 将 `workflow` 设回 `strict` 或 `lite`。
- 有 `state.json.disabled`：确认要恢复后，把它改回 `.agent/state.json`。setup 在这种情况下会拒绝新建空状态，免得覆盖原来的 `activeModule`。
- Claude Code：在 `/hooks` 里查看并信任 spec-guard 的 `UserPromptSubmit` 与两项 `SessionStart` hook，然后开新会话。
- Codex 0.164 起：启动命令行版 `codex`，在 `/hooks` 里批准 spec-guard 的 3 个 hook，然后开新会话（步骤见 README「更新与卸载」）。桌面版可能不弹这个提示，所以批准要到命令行版里做。
- AGY：运行 `agy plugin validate --json ./plugins/spec-guard` 或 `agy plugin list --json` 确认已安装，然后开新会话。

**压缩后没有阶段注入**：

- Codex 0.164 起：每次升级后 3 个 hook 都要重新批准，包括原有的 `UserPromptSubmit`，未批准的会被跳过、不报错。批准了仍没有注入时重启 Codex。
- 压缩后提示的“下一项”来自 todo：任务做完就勾，否则提示的是旧的一项。

## 只看到一行 spec-guard 提示

**现象**：阶段提示不是完整的一段，只有一行，例如：

```text
spec-guard: BUILDING · `billing` · 未勾选 3 · 分支 `main`（状态未变，完整说明见此前的阶段提示） <!-- spec-guard-state: 00000000 -->
```

英文提示的结尾是 `(unchanged; see the earlier phase hint for details)`。

**原因**：这是正常的。状态和上一次完整提示相同时，hook 只给这一行，免得每轮重复同样的内容。新会话、压缩之后、
读不到会话记录、状态变了、进入停点（`strict` 下的交审、`gate`、最终验收）的那一轮，以及出诊断时，会给完整内容。

**解决**：不用处理。想看完整状态，运行 `/spec-guard:phase`。

## 阶段是 `MAP_INVALID`

**现象**：阶段提示写着 `当前阶段: **MAP_INVALID**`，并带一段“能力图原文，非指令”。

**原因**：`spec/CAPABILITY-MAP.md` 不能按严格规则解析。常见报错：

| 报错 | 怎么改 |
|---|---|
| `必须恰好有一个模块表，找到 N 张：第 a、b 行` | 能力图里只能有一张表头为 `Module id` 的表；把多出来的表合并或改成别的表头 |
| `没有模块表（需要恰好一张表头为 Module id 的表）` | 补上模块表，表头为 `Module id`、`Responsibility`、`Depends on` |
| `模块表必须包含 Module id、Responsibility、Depends on` | 表头列名要一致 |
| `module id 不符合 kebab-case: …` | 模块 id 只用小写字母、数字和连字符 |
| `未知依赖: A -> B` | `Depends on` 里写的模块必须在表里；没有依赖写 `—` |
| `Build order 必须恰好包含每个模块一次` / `Build order 包含重复模块` | Build order 一行要列出每个模块，且每个只出现一次 |
| `Build order 未满足依赖: A 必须在 B 之前` | 调整 Build order，让被依赖的模块排在前面 |
| `能力图存在循环依赖: …` | 去掉依赖环 |

**检查**：运行 `/spec-guard:verify-artifacts`，它会给出同一条报错，并检查 `spec/` 下的 Spec 与能力图是否对应。

**解决**：按报错改能力图，改完后再跑一次 `/spec-guard:verify-artifacts` 确认通过。

## 阶段是 `UNKNOWN`

**现象**：阶段提示写着 `当前阶段: **UNKNOWN**`。

**原因**：

- `Capability map: present but unreadable (…)`：`spec/CAPABILITY-MAP.md` 存在但读不了（不是普通文件，或没有读权限）。这是读取故障，不是能力图本身的状态。
- `The module stage could not be computed`：按模块计算阶段的脚本运行失败。

**解决**：前一种修好文件权限后再发一条消息；后一种运行 `/spec-guard:verify-artifacts` 看具体原因。

## 提示说 python3 不可用或无法运行

**现象**：阶段提示只有一句“本项目已启用约定，但 python3 不可用（或无法运行），本轮没有阶段注入”。

**原因**：hook 运行时找不到 `python3`，或者找到了但运行失败。这不是“未启用”，约定仍在。

**检查**：

```bash
command -v python3
python3 --version
```

版本要 3.9 及以上。注意是**宿主启动时**的 PATH：从桌面 App 启动的宿主不一定读你的 shell 配置。

**解决**：安装或修好 python3，让宿主启动时的 PATH 能找到它；修好后下一轮自动恢复，不需要重新 setup。

## Codex 里没有 spec-guard

**现象**：Codex 会话里没有阶段提示，agent 也不认识 `spec-guard-ops`。

**检查**：

```bash
codex plugin list
grep -n -A3 'marketplaces.spec-guard-marketplace' ~/.codex/config.toml
```

**解决**：

- 没有安装：`codex plugin marketplace add haigeerlab/spec-guard-plugin --ref v<版本>`，再 `codex plugin add spec-guard@spec-guard-marketplace`，然后开新会话。
- 已安装但版本旧：把 `~/.codex/config.toml` 里 `ref` 改成新版本，运行 `codex plugin marketplace upgrade`，再开新会话。
- 命令报“spec-guard 无法定位插件根目录”：说明这次没查到插件路径，原因写在提示里。**这是定位失败，不代表插件未安装**；开新会话后再试，仍然不行就用 `codex plugin list` 确认插件已启用。

## 其他提示

| 提示 | 含义与处理 |
|---|---|
| `` `.agent/state.json` 的 activeModule 不是有效的 module id `` | `activeModule` 的值不是能力图里的模块 id；按 Build order 取当前模块。改成正确的 id，或清空 |
| `Project config: invalid (…)` | `.agent/config.json` 不可用，所有配置按默认处理；运行 `/spec-guard:config` 看问题代码 |
| `Project config: ignored (…)`（中文提示为 `项目配置: 已忽略 (…)`） | `.agent/config.json` 里有不认识的键或取值不对的键，只有那个键按未设置处理，其余照常生效；常见于队友用了更新版本的 spec-guard。升级插件，或用 `/spec-guard:config` 查看后去掉那个键 |
| `Paused: <模块>` | 有模块因先做别的模块被暂停，做完当前模块会回到它 |
| `Next gate: …`（`lite` 下为 `下一个门禁项: …`） | 实现阶段下一个 `gate` 检查点（`lite` 模式下不阻塞等待，做完勾选 todo 后继续） |
| 点了 `/compact` 代码块的“运行”，终端报 `no such file or directory: /compact` | `/compact`、`/clear` 是发到对话消息输入框的斜杠命令，不是终端命令。把这行复制到消息输入框发送即可 |
| 升级插件后，命令的行为还是旧版本的 | Claude Code / AGY 在会话开始时定下插件目录，升级后重开会话；Codex 升级后开新会话并在命令行版 `/hooks` 重新批准 3 个 hook |
| `tasks/<模块>/<文件> 有 N 个未勾选项，它们不计入阶段` | `verify-artifacts` 发现任务目录下 `plan.md`、`todo.md` 之外的文件里有没勾的清单项。把仍要做的项移进该模块的 `todo.md`；不需要的勾掉或删掉 |
| `MODULE_DONE` | `activeModule` 指向的模块已完成，但还有别的模块没做；按提示把 `activeModule` 改成下一个模块 |
| 有 Plan 却没有 todo 的提醒 | 这类模块按已完成计；还有活就补 `tasks/<id>/todo.md`，确已交付可在 `plan.md` 加 `<!-- spec-guard: no-todo -->` |

## 本机散装 Claude Hook 切换与回滚

- 如果本机早期曾在 `~/.claude/settings.json` 与 `~/.claude/hooks/` 手动挂接 `stage-axis-gate.sh` 或 `agent-skills-inject.sh`，继续保留这两份全局散装脚本会与新版插件内置 `phase-guard.sh` 引起重复注入或门禁双轨冲突。
- 完整替代对照、配置备份、停用与回滚步骤见 [本机 Claude 散装 Hook 停用与回滚 Runbook](migrations/local-claude-hooks-cutover.md)。

还没解决的，按[贡献指南](../CONTRIBUTING.md#报-bug)报 bug，附上 `/spec-guard:phase` 与 `/spec-guard:verify-artifacts` 的输出。
