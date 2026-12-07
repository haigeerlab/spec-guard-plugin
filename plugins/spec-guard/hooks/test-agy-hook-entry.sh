#!/usr/bin/env bash
# Antigravity (AGY) manifest, hooks.json, and hook entry regression tests.
# Executes the exact commands registered in plugins/spec-guard/hooks.json with cwd=$PLUGIN.
set -euo pipefail

HOOKDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN="$(cd "$HOOKDIR/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PASS=0

fail() { echo "  ❌ $1" >&2; exit 1; }
ok() { echo "  ✅ $1"; PASS=$((PASS + 1)); }

# 1. Validate .antigravity-plugin/plugin.json and root hooks.json structure
python3 - "$PLUGIN" <<'PY' || fail "AGY manifest 或 hooks.json 结构不符合规范"
import json, pathlib, sys
plugin = pathlib.Path(sys.argv[1])
claude = json.loads((plugin / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
codex = json.loads((plugin / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
agy = json.loads((plugin / ".antigravity-plugin" / "plugin.json").read_text(encoding="utf-8"))
allowed = {"name", "displayName", "version", "description", "author",
           "homepage", "repository", "logo", "suggestedPrompts", "disabled"}
assert agy["name"] == claude["name"] == codex["name"], "name mismatch"
assert agy["version"] == claude["version"] == codex["version"], "version mismatch"
assert set(agy) <= allowed, f"unknown AGY fields: {set(agy) - allowed}"
assert isinstance(agy.get("description"), str) and agy["description"].strip()

hooks = json.loads((plugin / "hooks.json").read_text(encoding="utf-8"))
assert "hooks" not in hooks and len(hooks) >= 1
spec = hooks["spec-guard"]
for event in ("PreInvocation", "SessionStart"):
    handlers = spec[event]
    assert isinstance(handlers, list) and handlers
    for h in handlers:
        assert "matcher" not in h and "hooks" not in h
        assert h.get("type") == "command"
        assert h.get("command", "").startswith("./hooks/")
PY
ok ".antigravity-plugin/plugin.json 与 hooks.json 结构符合 AGY 规范"

PRE_CMD="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["spec-guard"]["PreInvocation"][0]["command"])' "$PLUGIN/hooks.json")"
START_CMD="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["spec-guard"]["SessionStart"][0]["command"])' "$PLUGIN/hooks.json")"

run_agy() { # $1=cmd $2=stdin_json
  set +e
  OUT="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PLUGIN_ROOT="$PLUGIN" /bin/sh -c "$1" <<<"$2" 2>&1)"
  RC=$?
  set -e
}

assert_empty_agy() {
  [ "$RC" -eq 0 ] || fail "$1: exit $RC ($OUT)"
  python3 -c 'import json,sys; assert json.loads(sys.argv[1]) == {}, sys.argv[1]' "$OUT" \
    || fail "$1: 未激活应输出 {}，实际: $OUT"
}

assert_injects_agy() {
  [ "$RC" -eq 0 ] || fail "$1: exit $RC ($OUT)"
  python3 -c '
import json, sys
d = json.loads(sys.argv[1])
steps = d.get("injectSteps")
assert isinstance(steps, list) and len(steps) == 1, d
msg = steps[0]["systemMessage"]["systemMessage"]
assert isinstance(msg, str) and sys.argv[2] in msg, msg
if sys.argv[3]:
    assert sys.argv[3] not in msg, msg
' "$OUT" "$2" "${3:-}" || fail "$1: 输出不符合 AGY injectSteps 或内容不匹配: $OUT"
}

# 2. Unrelated inactive workspace (must NOT pick up plugin repo's own AGENTS.md!)
INACTIVE="$WORK/inactive"
mkdir -p "$INACTIVE"
git -C "$INACTIVE" init -q
run_agy "$PRE_CMD" "{\"conversationId\":\"c1\",\"workspacePaths\":[\"$INACTIVE\"],\"cwd\":\"$INACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_empty_agy "未激活项目 PreInvocation 输出 {}"
ok "未激活项目 PreInvocation 输出 {}（不误读插件仓 AGENTS.md）"

run_agy "$START_CMD" "{\"conversationId\":\"c1\",\"workspacePaths\":[\"$INACTIVE\"],\"cwd\":\"$INACTIVE\",\"hookEventName\":\"SessionStart\"}"
assert_empty_agy "未激活项目 SessionStart 输出 {}"
ok "未激活项目 SessionStart 输出 {}"

# 3. Missing/invalid cwd and workspacePaths -> {}
run_agy "$PRE_CMD" "{\"conversationId\":\"c1\",\"workspacePaths\":[\"$WORK/missing\"],\"cwd\":\"$WORK/also-missing\",\"hookEventName\":\"PreInvocation\"}"
assert_empty_agy "无效目录输入输出 {}"
ok "无效 cwd 与 workspacePaths 时输出 {}"

# 4. Active AGY project via setup-convention.sh --host=agy and cwd
ACTIVE="$WORK/active"
mkdir -p "$ACTIVE"
git -C "$ACTIVE" init -q
CLAUDE_PROJECT_DIR="$ACTIVE" /bin/bash "$HOOKDIR/setup-convention.sh" local --host=agy >/dev/null
printf '%s\n' '{"version":1,"artifactLanguage":"zh-CN"}' > "$ACTIVE/.agent/config.json"

run_agy "$PRE_CMD" "{\"conversationId\":\"c2\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "已激活项目 PreInvocation 注入阶段提示" "MAP_ONLY" "/spec-guard:"
ok "已激活项目 PreInvocation 输出合法 AGY injectSteps JSON"

# Also check BUILDING/DONE stage wording uses AGY skill style (not /spec-guard:add-module)
mkdir -p "$ACTIVE/spec" "$ACTIVE/tasks/alpha"
printf '%s\n' '# Capability Map' '| Module id | Responsibility | Depends on |' '|---|---|---|' '| alpha | x | — |' '' 'Build order: alpha' > "$ACTIVE/spec/CAPABILITY-MAP.md"
printf '%s\n' '<!-- spec-guard: review approved -->' > "$ACTIVE/spec/alpha.md"
printf '%s\n' '<!-- spec-guard: review approved -->' > "$ACTIVE/tasks/alpha/plan.md"
printf '%s\n' '- [x] done' > "$ACTIVE/tasks/alpha/todo.md"
run_agy "$PRE_CMD" "{\"conversationId\":\"c2\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "DONE 阶段使用 AGY skill 提示写法" '`spec-guard-ops` add-module' '/spec-guard:add-module'
ok "DONE 阶段提示使用 AGY skill 写法（不含 /spec-guard:add-module）"

# 5. Missing cwd falls back to workspacePaths[0]
run_agy "$PRE_CMD" "{\"conversationId\":\"c3\",\"workspacePaths\":[\"$ACTIVE\"],\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "缺省 cwd 回退 workspacePaths[0]" "DONE" ""
ok "缺省 cwd 时正确回退到 workspacePaths[0]"

run_agy "$PRE_CMD" "{\"conversationId\":\"c3\",\"cwd\":\"$WORK/missing\",\"workspacePaths\":[\"$ACTIVE\"],\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "无效 cwd 回退 workspacePaths[0]" "DONE" ""
ok "无效 cwd 时正确回退到 workspacePaths[0]"

# 6. SessionStart without .epiq/project.json -> {}, with .epiq/project.json -> open-commitments reminder
run_agy "$START_CMD" "{\"conversationId\":\"c4\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"SessionStart\"}"
assert_empty_agy "无账本时 SessionStart 输出 {}"
ok "无 .epiq/project.json 时 SessionStart 输出 {}"

mkdir -p "$ACTIVE/.epiq"
printf '%s\n' '{"projectId":"demo","stateBranch":"__epiq_state__","createdAt":"2026-01-01T00:00:00Z"}' > "$ACTIVE/.epiq/project.json"
run_agy "$START_CMD" "{\"conversationId\":\"c4\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"SessionStart\"}"
assert_injects_agy "有账本时 SessionStart 注入读回提醒" "waiting-on-me" ""
ok "有 .epiq/project.json 时 SessionStart 注入本地事项账本读回提醒"

# 7. lastUserInput with <cross-session-message> triggers receipt hint in PreInvocation
run_agy "$PRE_CMD" "{\"conversationId\":\"c4\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"lastUserInput\":\"<cross-session-message from-session=\\\"local_1\\\" from-name=\\\"peer\\\">hi</cross-session-message>\",\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "lastUserInput 跨会话消息触发记账提醒" "peer" ""
ok "lastUserInput 跨会话消息触发记账提醒"

# 8. Per-session project link using AGY conversationId
SESSION_DIR="$WORK/session-dir"
mkdir -p "$SESSION_DIR/.agent"
printf '{"version":2,"sessions":{"agy-conv-99":"%s"}}\n' "$ACTIVE" > "$SESSION_DIR/.agent/spec-guard-link.json"
run_agy "$PRE_CMD" "{\"conversationId\":\"agy-conv-99\",\"workspacePaths\":[\"$SESSION_DIR\"],\"cwd\":\"$SESSION_DIR\",\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "AGY conversationId 匹配会话级项目指向" "关联项目" ""
ok "AGY conversationId 正确匹配会话级项目指向"

# 9. teardown --host=agy cleanly disables convention
CLAUDE_PROJECT_DIR="$ACTIVE" /bin/bash "$HOOKDIR/teardown-convention.sh" --host=agy >/dev/null
rm -rf "$ACTIVE/.epiq"
run_agy "$PRE_CMD" "{\"conversationId\":\"c2\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_empty_agy "teardown --host=agy 后 PreInvocation 恢复 {}"
ok "teardown --host=agy 后 PreInvocation 输出 {}"

echo "AGY hook entry regression passed (${PASS} cases)"
