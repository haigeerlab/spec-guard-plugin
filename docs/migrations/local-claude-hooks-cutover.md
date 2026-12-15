# 迁移指南：本机 Claude 散装 Hook 停用与回滚 Runbook

> **版本说明（`v0.110.0`）**：`skill-bridge`（跨宿主关键词路由与外设能力探测胶水层）已于 `v0.110.0` 移除；现行插件仅保留纯配置零入侵接入（`.agent/config.json`）与内置 `phase-guard.sh` / `session_context.py` 轻量阶段注入。下方 Runbook 仍可用于停用早期个人 `~/.claude/hooks/` 中的散装脚本。
>
> 适用范围：早期在个人环境通过 `~/.claude/hooks/` 与 `~/.claude/settings.json` 手动挂接 `stage-axis-gate.sh` 或 `agent-skills-inject.sh` 的 Claude Code 用户。
> 注意：本指南只操作当前用户目录下的 `~/.claude/`（可用 `$HOME/.claude/` 引用），**不会也不应影响其他无关的个人 Hook**（例如语言提醒、通知提醒、提交规范校验等）。

## 一、能力替代对照

升级至集成 `skill-bridge`（跨三宿主按需融合胶水层）与纯配置零入侵接入（`setup-convention` / `project-setup-v2`）的 `spec-guard` 插件版本后，原先依赖本机散装脚本提供的能力已由插件内建机制完整接管：

| 原散装脚本（`~/.claude/hooks/`） | 原先职责 | 插件替代机制 | 说明 |
|---|---|---|---|
| `agent-skills-inject.sh` | 会话起步或提示词阶段静态注入 `agent-skills` 目录触发提示 | 插件内置 `skill-bridge` + `session-context`（`SessionStart` / `UserPromptSubmit`） | 按当前宿主能力画像与前置 MCP 可用性动态路由单点 Skill（未装 `agent-skills` 时自动降级，不再盲目注入或抢占重链路） |
| `stage-axis-gate.sh` | 本地拦截阶段越界与门禁校验 | 插件内置 `phase-guard.sh`、`session-context.py` 与项目内 `.agent/state.json` / `.agent/config.json` 门禁 | 跟随插件版本随装随升，消除本机手写脚本与仓库 Spec 状态机规则漂移风险 |

继续保留两份全局散装 Hook 会导致重复注入、旧版路径硬编码与门禁规则双轨冲突，应在确认三宿主插件正常工作后按本 Runbook 安全停用。

## 二、切换前：三宿主验收清单

在停用 `~/.claude/hooks/` 中的旧脚本之前，建议先重装或更新插件，并在三个宿主各开一个干净会话核对基础行为正常：

1. **Claude Code**
   - 重新安装并启用新版 `spec-guard` 插件后新开会话。
   - 先临时检查插件自身是否真实接管（避免仍启用的散装脚本掩盖插件 Hook 缺失）：确认插件清单与 Hook 注册已加载后，在一个受控测试项目内分别验证**允许推进**（例如查看 `/spec-guard:phase` 与 `skill-bridge` 单点建议输出，确认来源含插件 `CLAUDE_PLUGIN_ROOT` 而不是 `~/.claude/hooks/`）以及**阶段门禁拦截**（例如在未到实施阶段或未批准时触发应阻断操作，确认插件内置 `phase-guard.sh` 正常拦截）。
2. **Codex**
   - 更新插件后新开会话；若命令行版 `codex` 提示 `/hooks` 授权，按提示完成插件 Hook 批准。
   - 在受控项目内验证能力图、`skill-bridge` 路由提示与门禁触发均来自插件。
3. **Antigravity（AGY）**
   - 确认插件技能与 Hook 入口就绪，工作区与三宿主共享 `.agent/` 状态读取与单点补位触发正常。

若以上三宿主中任一宿主尚未完成重装验证，可暂缓切换，不影响现有开发；本 Runbook 可随时回滚。

## 三、安全停用步骤

> **重要**：所有删除配置仅针对 `stage-axis-gate.sh` 与 `agent-skills-inject.sh` 两条挂接记录，切勿整段覆盖或清空 `~/.claude/settings.json` 中的 `hooks` 对象，以免误删你的其他个人 Hook。

### 1. 独占创建唯一备份并绑定切换标识

使用 `mktemp` 在 `~/.claude/` 独占创建备份文件与归档目录（彻底杜绝同秒并发或重试覆盖），复制成功后才报告 `CUTOVER_ID`：

```bash
BACKUP="$(mktemp "$HOME/.claude/settings.json.bak.XXXXXX")" || exit 1
CUTOVER_ID="${BACKUP##*.}"
ARCHIVE_DIR="$HOME/.claude/hooks/.disabled/cutover-${CUTOVER_ID}"
mkdir -p "$HOME/.claude/hooks/.disabled" && mkdir "$ARCHIVE_DIR" || { rm -f "$BACKUP"; exit 1; }
if ! cp "$HOME/.claude/settings.json" "$BACKUP"; then
  rm -f "$BACKUP"; rmdir "$ARCHIVE_DIR" 2>/dev/null || true
  echo "❌ 配置备份失败，已中止" >&2
  exit 1
fi
printf '✅ 已独占保存备份与归档目录（CUTOVER_ID=%s）:\n  backup=%s\n  archive=%s\n' \
  "$CUTOVER_ID" "$BACKUP" "$ARCHIVE_DIR"
```

### 2. 精确核对并移除目标 Hook 挂接项

先查看当前配置中引用了这两份脚本的位置：

```bash
grep -nE 'stage-axis-gate\.sh|agent-skills-inject\.sh' "$HOME/.claude/settings.json" || true
```

确认匹配行后，编辑 `~/.claude/settings.json`，**仅移除** `hooks` 数组下 `command` 指向 `stage-axis-gate.sh` 或 `agent-skills-inject.sh` 的对象；如果某个 `matcher` 条目因此变为空 `hooks: []`，一并清理该空 `matcher` 条目，同时原样保留其他所有 Hook（例如个人通知、语言提醒或安全规则脚本）。

修改后校验 JSON 语法是否合法：

```bash
python3 -m json.tool "$HOME/.claude/settings.json" > /dev/null
```

### 3. 归档（而非直接删除）旧脚本文件

将两份旧脚本移入本次专属归档目录 `$ARCHIVE_DIR`；先全部完成冲突前检再移动，避免半途报错：

```bash
for f in stage-axis-gate.sh agent-skills-inject.sh; do
  if [ -e "$ARCHIVE_DIR/$f" ]; then
    echo "❌ 归档目标已存在，已中止：$ARCHIVE_DIR/$f" >&2
    exit 1
  fi
done
for f in stage-axis-gate.sh agent-skills-inject.sh; do
  src="$HOME/.claude/hooks/$f"
  if [ -f "$src" ]; then
    mv "$src" "$ARCHIVE_DIR/$f" || { echo "❌ 归档失败：$src" >&2; exit 1; }
  fi
done
```

### 4. 新开 Claude Code 会话验证

完全退出或新开一个 Claude Code 会话（让插件缓存与配置重新加载）：
- 确认会话启动无 hook 脚本缺失报错；
- 确认阶段状态提示、门禁拦截（应放行/应阻断各验一次）与 `skill-bridge` 仅由插件触发一次，无重复上下文注入；
- 确认你保留的其他个人 Hook 仍按预期触发。

## 四、安全一键回滚步骤

> **重要**：切换后如果你又修改了其他无关设置或个人 Hook，**不要用 `cp` 整份覆盖** `~/.claude/settings.json`。下方单条回滚命令会先校验全量冲突，再原子恢复旧脚本，并用 Python 按原事件与 `matcher` **仅选择性补回**被移除的目标 Hook 对象（自动去重，绝不覆盖切换后的其他配置）。

```bash
# 将 <CUTOVER_ID> 替换为切换时输出的唯一标识
CUTOVER_ID="<CUTOVER_ID>" python3 - <<'PY'
import json, os, shutil, tempfile
from pathlib import Path

cid = os.environ["CUTOVER_ID"]
claude_dir = Path.home() / ".claude"
backup = claude_dir / ("settings.json.bak." + cid)
archive = claude_dir / "hooks" / ".disabled" / ("cutover-" + cid)
settings_path = claude_dir / "settings.json"
targets = ("stage-axis-gate.sh", "agent-skills-inject.sh")

if not backup.is_file() or not archive.is_dir():
    raise SystemExit(f"找不到对应备份或归档目录：{backup} / {archive}")

# 1. 预检全部目标脚本冲突，任一冲突立即中止、绝不留下半恢复状态
for name in targets:
    dst = claude_dir / "hooks" / name
    if dst.exists():
        raise SystemExit(f"目标脚本已存在，中止回滚以免覆盖：{dst}")

# 2. 解析并选择性补回两条目标 Hook 配置（保留其他个人配置与后增 Hook）
bak_data = json.loads(backup.read_text(encoding="utf-8"))
cur_data = json.loads(settings_path.read_text(encoding="utf-8"))
cur_hooks = cur_data.setdefault("hooks", {})
for event, matchers in bak_data.get("hooks", {}).items():
    if not isinstance(matchers, list):
        continue
    cur_list = cur_hooks.setdefault(event, [])
    for entry in matchers:
        matcher_val = entry.get("matcher")
        target_items = [
            h for h in entry.get("hooks", [])
            if any(t in str(h.get("command", "")) for t in targets)
        ]
        if not target_items:
            continue
        dest_entry = next((e for e in cur_list if e.get("matcher") == matcher_val), None)
        if dest_entry is None:
            dest_entry = {"matcher": matcher_val, "hooks": []} if matcher_val is not None else {"hooks": []}
            cur_list.append(dest_entry)
        existing_cmds = {str(h.get("command", "")) for h in dest_entry.setdefault("hooks", [])}
        for item in target_items:
            if str(item.get("command", "")) not in existing_cmds:
                dest_entry["hooks"].append(item)
                existing_cmds.add(str(item.get("command", "")))

# 3. 移动归档脚本回 ~/.claude/hooks/ 并原子写回 settings.json
for name in targets:
    src = archive / name
    if src.is_file():
        shutil.move(str(src), str(claude_dir / "hooks" / name))

fd, tmp_name = tempfile.mkstemp(prefix="settings.json.rollback.", dir=str(claude_dir))
try:
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(cur_data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp_name, str(settings_path))
except Exception:
    if os.path.exists(tmp_name):
        os.unlink(tmp_name)
    raise
print("rollback ok:", cid)
PY
python3 -m json.tool "$HOME/.claude/settings.json" > /dev/null
grep -nE 'stage-axis-gate\.sh|agent-skills-inject\.sh' "$HOME/.claude/settings.json"
```

重开 Claude Code 会话即回到切换前行为；确认新版插件长期稳定无误后，再自行清理历史 `.bak.*` 备份与 `~/.claude/hooks/.disabled/`。
