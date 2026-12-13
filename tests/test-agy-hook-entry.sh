#!/usr/bin/env bash
# Antigravity (AGY) manifest, hooks.json, and hook entry regression tests.
# Executes the exact commands registered in plugins/spec-guard/hooks.json with cwd=$PLUGIN.
set -euo pipefail

HOOKDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../plugins/spec-guard/hooks" && pwd)"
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
printf '%s\n' '{"version":1,"workflow":"strict","artifactLanguage":"zh-CN"}' > "$ACTIVE/.agent/config.json"

run_agy "$PRE_CMD" "{\"conversationId\":\"c2\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_injects_agy "已激活项目 PreInvocation 注入阶段提示" "IDLE" "/spec-guard:"
ok "已激活项目 PreInvocation 输出合法 AGY injectSteps JSON（默认 IDLE 起步）"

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

# 9. teardown --host=agy cleanly sets workflow=off while preserving state.json
CLAUDE_PROJECT_DIR="$ACTIVE" /bin/bash "$HOOKDIR/teardown-convention.sh" --host=agy >/dev/null
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$ACTIVE/.agent/config.json" \
  || fail "teardown --host=agy 后 .agent/config.json workflow 应为 off"
[ -f "$ACTIVE/.agent/state.json" ] || fail "纯配置 teardown 应保留 .agent/state.json"
rm -rf "$ACTIVE/.epiq"
run_agy "$PRE_CMD" "{\"conversationId\":\"c2\",\"workspacePaths\":[\"$ACTIVE\"],\"cwd\":\"$ACTIVE\",\"hookEventName\":\"PreInvocation\"}"
assert_empty_agy "teardown --host=agy 后 PreInvocation 恢复 {}"
ok "teardown --host=agy 后 PreInvocation 输出 {}"

# 10. PreInvocation invocationNum gating (0 and null pass; 1/2/"1"/true -> {}; SessionStart unaffected)
ACTIVE_GATE="$WORK/active-gate"
mkdir -p "$ACTIVE_GATE"
git -C "$ACTIVE_GATE" init -q
CLAUDE_PROJECT_DIR="$ACTIVE_GATE" /bin/bash "$HOOKDIR/setup-convention.sh" local --host=agy >/dev/null
mkdir -p "$ACTIVE_GATE/.epiq"
printf '%s\n' '{"projectId":"demo","stateBranch":"__epiq_state__","createdAt":"2026-01-01T00:00:00Z"}' > "$ACTIVE_GATE/.epiq/project.json"
for ok_inv in "0" "null"; do
  run_agy "$PRE_CMD" "{\"conversationId\":\"g1\",\"invocationNum\":${ok_inv},\"cwd\":\"$ACTIVE_GATE\",\"hookEventName\":\"PreInvocation\"}"
  assert_injects_agy "invocationNum=${ok_inv} 放行" "IDLE" ""
done
for bad_inv in "1" "2" "\"1\"" "true"; do
  run_agy "$PRE_CMD" "{\"conversationId\":\"g1\",\"invocationNum\":${bad_inv},\"cwd\":\"$ACTIVE_GATE\",\"hookEventName\":\"PreInvocation\"}"
  assert_empty_agy "invocationNum=${bad_inv} 在 PreInvocation 输出 {}"
done
run_agy "$START_CMD" "{\"conversationId\":\"g1\",\"invocationNum\":2,\"cwd\":\"$ACTIVE_GATE\",\"hookEventName\":\"SessionStart\"}"
assert_injects_agy "SessionStart 带非零 invocationNum 不受门控" "waiting-on-me" ""
ok "AGY PreInvocation invocationNum==0 门控及 SessionStart 例外"

# 11. No-Python fallback also enforces invocationNum==0
NOPY_BIN="$WORK/no-py-bin"
mkdir -p "$NOPY_BIN"
for tool in bash sh cat sed grep awk tr wc mktemp rm dirname basename env pwd mkdir head tail git printf; do
  tool_bin="$(command -v "$tool" 2>/dev/null || true)"
  if [ -n "$tool_bin" ] && [ -x "$tool_bin" ]; then
    ln -sf "$tool_bin" "$NOPY_BIN/$tool"
  fi
done
OUT_NOPY_1="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":1,\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_NOPY_1" || fail "无 Python 分支 invocationNum=1 应输出 {}"
OUT_NOPY_0="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":0,\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
grep -F "python3 不可用" >/dev/null <<<"$OUT_NOPY_0" || fail "无 Python 分支 invocationNum=0 应输出缺 python3 诊断: $OUT_NOPY_0"
OUT_NOPY_NESTED="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":2,\"nested\":{\"invocationNum\":0},\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_NOPY_NESTED" || fail "无 Python 分支嵌套 invocationNum=0 不得放行顶层 2: $OUT_NOPY_NESTED"
OUT_NOPY_NESTED_SS="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":2,\"nested\":{\"hookEventName\":\"SessionStart\",\"invocationNum\":0},\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_NOPY_NESTED_SS" || fail "无 Python 分支嵌套 hookEventName=SessionStart 不得豁免顶层 2: $OUT_NOPY_NESTED_SS"
OUT_NOPY_COMP_SS="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":{\"nested\":1},\"hookEventName\":\"SessionStart\",\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
grep -F "python3 不可用" >/dev/null <<<"$OUT_NOPY_COMP_SS" || fail "无 Python 分支复合 invocationNum 在后面还有顶层 SessionStart 时应按 SessionStart 放行: $OUT_NOPY_COMP_SS"
OUT_NOPY_COMP_BAD="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"invocationNum\":{\"nested\":1},\"hookEventName\":\"PreInvocation\",\"cwd\":\"$ACTIVE_GATE\"}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_NOPY_COMP_BAD" || fail "无 Python 分支复合 invocationNum 非 SessionStart 应输出 {}: $OUT_NOPY_COMP_BAD"
OUT_NOPY_UNCLOSED="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST PATH="$NOPY_BIN" bash -c "$PRE_CMD" <<<"{\"cwd\":\"$ACTIVE_GATE\",\"invocationNum\":1" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_NOPY_UNCLOSED" || fail "无 Python 分支未闭合 JSON 截断输入应输出 {}: $OUT_NOPY_UNCLOSED"
ok "无 Python 降级分支同样执行 invocationNum 门控（含防嵌套字段绕过与 SessionStart 优先级）"

# 12. Inactive workspace with agent-skills triggers Spot in AGY + cold-start zero __pycache__ check
PLUGIN_COPY="$WORK/plugin-copy"
cp -R "$PLUGIN" "$PLUGIN_COPY"
find "$PLUGIN_COPY" -name "__pycache__" -exec rm -rf {} +
AGY_CFG="$WORK/agy-home"
mkdir -p "$AGY_CFG/plugins/agent-skills/skills/browser-testing-with-devtools"
printf '%s\n' '{"name":"agent-skills","version":"0.6.19"}' > "$AGY_CFG/plugins/agent-skills/plugin.json"
printf '%s\n' '---' 'name: browser-testing-with-devtools' '---' > "$AGY_CFG/plugins/agent-skills/skills/browser-testing-with-devtools/SKILL.md"
OUT_SPOT="$(cd "$PLUGIN_COPY" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST \
  ANTIGRAVITY_CONFIG_DIR="$AGY_CFG" AGENTS_SKILLS_DIR="$WORK/empty-shared-skills" PLUGIN_ROOT="$PLUGIN_COPY" \
  /bin/sh -c "./hooks/agy-phase-guard.sh" <<<"{\"conversationId\":\"sp1\",\"invocationNum\":0,\"cwd\":\"$INACTIVE\",\"workspacePaths\":[\"$INACTIVE\"],\"lastUserInput\":\"用 chrome-devtools 排查控制台报错\"}" 2>&1)"
python3 -B -c '
import json, sys
d = json.loads(sys.argv[1])
msg = d["injectSteps"][0]["systemMessage"]["systemMessage"]
assert "browser-testing-with-devtools" in msg, msg
assert "browser" in msg and "chrome-devtools" in msg, msg
' "$OUT_SPOT" || fail "AGY 未激活项目 Spot 注入/降级不符合预期: $OUT_SPOT"
PYC_FOUND="$(find "$PLUGIN_COPY/hooks" -name "__pycache__")"
if [ -n "$PYC_FOUND" ]; then
  fail "AGY hook 冷启动不得产生 __pycache__: $PYC_FOUND"
fi
ok "AGY 未激活项目 Spot 注入、MCP 降级与零 __pycache__ 冷启动"

OUT_PAYLOAD_SS_LEDGER="$(cd "$PLUGIN" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST \
  bash -c "$PRE_CMD" <<<"{\"conversationId\":\"ss2\",\"invocationNum\":2,\"cwd\":\"$ACTIVE_GATE\",\"workspacePaths\":[\"$ACTIVE_GATE\"],\"hookEventName\":\"SessionStart\",\"lastUserInput\":\"用 chrome-devtools 排查控制台报错\"}" 2>&1)"
python3 -B -c '
import json, sys
msg = json.loads(sys.argv[1])["injectSteps"][0]["systemMessage"]["systemMessage"]
assert "waiting-on-me" not in msg and "IDLE" in msg, msg
' "$OUT_PAYLOAD_SS_LEDGER" || fail "payload SessionStart 在活跃项目应输出阶段提示（IDLE）而非账本提醒: $OUT_PAYLOAD_SS_LEDGER"

# Payload hookEventName=SessionStart on inactive workspace with agent-skills must forward SessionStart to phase-guard.sh (no Spot)
OUT_PAYLOAD_SS_SPOT="$(cd "$PLUGIN_COPY" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST \
  ANTIGRAVITY_CONFIG_DIR="$AGY_CFG" AGENTS_SKILLS_DIR="$WORK/empty-shared-skills" PLUGIN_ROOT="$PLUGIN_COPY" \
  /bin/sh -c "./hooks/agy-phase-guard.sh" <<<"{\"conversationId\":\"ss3\",\"invocationNum\":2,\"cwd\":\"$INACTIVE\",\"workspacePaths\":[\"$INACTIVE\"],\"hookEventName\":\"SessionStart\",\"lastUserInput\":\"用 chrome-devtools 排查控制台报错\"}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_PAYLOAD_SS_SPOT" || fail "payload SessionStart 应传给共享 Hook 并抑制未激活 Spot: $OUT_PAYLOAD_SS_SPOT"
ok "payload 指定 SessionStart 正确透传至共享 Hook 且不触发 Spot"

# 13. SPEC_GUARD_AGY_OUTPUT=1 emits AGY injectSteps directly; unset preserves hookSpecificOutput
OUT_DIRECT_ACTIVE="$(cd "$ACTIVE_GATE" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT \
  SPEC_GUARD_AGY_OUTPUT=1 SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$ACTIVE_GATE" \
  /bin/bash "$HOOKDIR/phase-guard.sh" <<<"{\"cwd\":\"$ACTIVE_GATE\",\"prompt\":\"继续\"}" 2>&1)"
python3 -B -c '
import json, sys
d = json.loads(sys.argv[1])
assert "hookSpecificOutput" not in d, d
assert "IDLE" in d["injectSteps"][0]["systemMessage"]["systemMessage"], d
' "$OUT_DIRECT_ACTIVE" || fail "SPEC_GUARD_AGY_OUTPUT=1 活跃项目应直出 AGY injectSteps JSON: $OUT_DIRECT_ACTIVE"

OUT_CLAUDE_ACTIVE="$(cd "$ACTIVE_GATE" && env -u SPEC_GUARD_AGY_OUTPUT -u CLAUDE_PLUGIN_ROOT \
  SPEC_GUARD_HOST=claude CLAUDE_PROJECT_DIR="$ACTIVE_GATE" \
  /bin/bash "$HOOKDIR/phase-guard.sh" <<<"{\"cwd\":\"$ACTIVE_GATE\",\"prompt\":\"继续\"}" 2>&1)"
python3 -B -c '
import json, sys
d = json.loads(sys.argv[1])
assert "injectSteps" not in d, d
assert d["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit", d
assert "IDLE" in d["hookSpecificOutput"]["additionalContext"], d
' "$OUT_CLAUDE_ACTIVE" || fail "未设 SPEC_GUARD_AGY_OUTPUT 时应保持 Claude/Codex hookSpecificOutput: $OUT_CLAUDE_ACTIVE"

OUT_DIRECT_SPOT="$(cd "$INACTIVE" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT \
  ANTIGRAVITY_CONFIG_DIR="$AGY_CFG" AGENTS_SKILLS_DIR="$WORK/empty-shared-skills" \
  SPEC_GUARD_AGY_OUTPUT=1 SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$INACTIVE" \
  /bin/bash "$HOOKDIR/phase-guard.sh" <<<"{\"cwd\":\"$INACTIVE\",\"prompt\":\"用 chrome-devtools 排查控制台报错\"}" 2>&1)"
python3 -B -c '
import json, sys
d = json.loads(sys.argv[1])
assert "hookSpecificOutput" not in d, d
assert "browser-testing-with-devtools" in d["injectSteps"][0]["systemMessage"]["systemMessage"], d
' "$OUT_DIRECT_SPOT" || fail "SPEC_GUARD_AGY_OUTPUT=1 未激活 Spot 应直出 AGY injectSteps JSON: $OUT_DIRECT_SPOT"
ok "SPEC_GUARD_AGY_OUTPUT=1 直出 AGY injectSteps 且保持 Claude/Codex 输出完全兼容"

# 14. Fast-path short-circuit: invocationNum=1 incurs 0 python3 calls; agy-phase-guard.sh has no post-convert wrapper
REAL_PY="$(command -v python3)"
SPY_BIN="$WORK/py-spy-bin"
SPY_LOG="$WORK/py-calls.log"
mkdir -p "$SPY_BIN"
cat > "$SPY_BIN/python3" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$*" >> "$SPY_LOG"
exec "$REAL_PY" "\$@"
EOF
chmod +x "$SPY_BIN/python3"

: > "$SPY_LOG"
OUT_FAST_SKIP="$(cd "$PLUGIN_COPY" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST \
  PATH="$SPY_BIN:$PATH" PLUGIN_ROOT="$PLUGIN_COPY" \
  /bin/sh -c "./hooks/agy-phase-guard.sh" <<<"{\"conversationId\":\"fast1\",\"invocationNum\":1,\"cwd\":\"$ACTIVE_GATE\",\"workspacePaths\":[\"$ACTIVE_GATE\"]}" 2>&1)"
python3 -B -c 'import json,sys; assert json.loads(sys.argv[1]) == {}' "$OUT_FAST_SKIP" || fail "快路径 invocationNum=1 应输出 {}: $OUT_FAST_SKIP"
PY_CALLS_SKIP="$(wc -l < "$SPY_LOG" | tr -d ' ')"
[ "$PY_CALLS_SKIP" -eq 0 ] || fail "invocationNum=1 快路径不应启动任何 python3 进程，实际调用 ${PY_CALLS_SKIP} 次"

: > "$SPY_LOG"
OUT_FAST_FIRST="$(cd "$PLUGIN_COPY" && env -u CLAUDE_PROJECT_DIR -u CLAUDE_PLUGIN_ROOT -u SPEC_GUARD_HOST \
  PATH="$SPY_BIN:$PATH" PLUGIN_ROOT="$PLUGIN_COPY" \
  /bin/sh -c "./hooks/agy-phase-guard.sh" <<<"{\"conversationId\":\"fast2\",\"invocationNum\":0,\"cwd\":\"$ACTIVE_GATE\",\"workspacePaths\":[\"$ACTIVE_GATE\"]}" 2>&1)"
python3 -B -c '
import json, sys
d = json.loads(sys.argv[1])
assert "IDLE" in d["injectSteps"][0]["systemMessage"]["systemMessage"], d
' "$OUT_FAST_FIRST" || fail "invocationNum=0 应输出合法 AGY injectSteps JSON: $OUT_FAST_FIRST"
PYC_FOUND_AFTER="$(find "$PLUGIN_COPY/hooks" -name "__pycache__")"
[ -z "$PYC_FOUND_AFTER" ] || fail "fast-path 冷启动不得产生 __pycache__: $PYC_FOUND_AFTER"
ok "invocationNum!=0 纯 Bash 零 Python 短路与冷启动零 __pycache__ 验证通过"

echo "AGY hook entry regression passed (${PASS} cases)"
