#!/usr/bin/env bash
# Antigravity (AGY) hook adapter for phase-guard.sh.
# Reads AGY camelCase JSON on stdin, resolves cwd (falling back to workspacePaths[0]),
# runs phase-guard.sh with SPEC_GUARD_HOST=agy, and emits AGY injectSteps JSON (or {}).
set -u

case "${BASH_SOURCE[0]}" in */*) HOOKDIR="${BASH_SOURCE[0]%/*}" ;; *) HOOKDIR=. ;; esac
HOOKDIR="$(cd "$HOOKDIR" && pwd)"

empty_out() {
  printf '%s\n' '{}'
  exit 0
}

agy_msg_out() {
  if command -v python3 >/dev/null 2>&1; then
    python3 -B -c '
import json, sys
print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": sys.stdin.read()}}]}, ensure_ascii=False))
' 2>/dev/null && exit 0
  fi
  printf '%s\n' '{"injectSteps":[{"systemMessage":{"systemMessage":"spec-guard: 本项目已启用约定，但 python3 不可用，本轮没有阶段注入。这不是「未启用」；安装 python3 后恢复。"}}]}'
  exit 0
}

if ! command -v python3 >/dev/null 2>&1; then
  RAW=""
  if [ ! -t 0 ]; then
    IFS= read -r -n 65536 -d '' -t 1 RAW || true
  fi
  PROJECT_DIR=""
  re_cwd='"cwd"[[:space:]]*:[[:space:]]*"([^"\\]*)"'
  re_wp='"workspacePaths"[[:space:]]*:[[:space:]]*\[[[:space:]]*"([^"\\]*)"'
  if [[ $RAW =~ $re_cwd ]] && [ -n "${BASH_REMATCH[1]}" ] && [ -d "${BASH_REMATCH[1]}" ]; then
    PROJECT_DIR="${BASH_REMATCH[1]}"
  elif [[ $RAW =~ $re_wp ]] && [ -n "${BASH_REMATCH[1]}" ] && [ -d "${BASH_REMATCH[1]}" ]; then
    PROJECT_DIR="${BASH_REMATCH[1]}"
  fi
  [ -n "$PROJECT_DIR" ] || empty_out
  OUT="$(SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" "$@" </dev/null 2>/dev/null)" || empty_out
  [ -n "$OUT" ] || empty_out
  printf '%s\n' '{"injectSteps":[{"systemMessage":{"systemMessage":"spec-guard: 本项目已启用约定，但 python3 不可用，本轮没有阶段注入。这不是「未启用」；安装 python3 后恢复。"}}]}'
  exit 0
fi

PARSED="$(python3 -B -c '
import json, os, select, sys, time

def read_stdin(fd):
    if os.isatty(fd):
        return ""
    deadline = time.monotonic() + 1.0
    chunks = []
    size = 0
    while True:
        left = deadline - time.monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            return ""
        chunk = os.read(fd, 65536)
        if not chunk:
            return b"".join(chunks).decode("utf-8", "replace")
        size += len(chunk)
        if size > 1048576:
            return ""
        chunks.append(chunk)

raw = read_stdin(0)
try:
    data = json.loads(raw) if raw.strip() else {}
except Exception:
    data = {}
if not isinstance(data, dict):
    data = {}

project_dir = ""
cwd = data.get("cwd")
if isinstance(cwd, str) and cwd and os.path.isdir(cwd):
    project_dir = cwd
else:
    wps = data.get("workspacePaths")
    if isinstance(wps, list):
        for wp in wps:
            if isinstance(wp, str) and wp and os.path.isdir(wp):
                project_dir = wp
                break

norm = dict(data)
if project_dir:
    norm["cwd"] = project_dir
tp = data.get("transcriptPath")
if isinstance(tp, str) and tp and "transcript_path" not in norm:
    norm["transcript_path"] = tp
cid = data.get("conversationId")
if isinstance(cid, str) and cid and "session_id" not in norm:
    norm["session_id"] = cid
lui = data.get("lastUserInput")
if isinstance(lui, str) and lui and "prompt" not in norm:
    norm["prompt"] = lui

print(project_dir)
print(json.dumps(norm, ensure_ascii=False))
' 2>/dev/null)" || PARSED=""

PROJECT_DIR="${PARSED%%$'\n'*}"
NORM_INPUT=""
case "$PARSED" in *$'\n'*) NORM_INPUT="${PARSED#*$'\n'}" ;; esac

[ -n "$PROJECT_DIR" ] || empty_out

OUT="$(printf '%s' "$NORM_INPUT" | SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" "$@" 2>/dev/null)"
RC=$?
if [ "$RC" -ne 0 ]; then
  printf '%s' "spec-guard: phase-guard.sh 执行失败(非零退出),本轮没有链路状态注入。这不是「未启用」—— 未启用时它静默退 0。" | agy_msg_out
fi

[ -n "$OUT" ] || empty_out

CONVERTED="$(printf '%s' "$OUT" | python3 -B -c '
import json, sys
raw = sys.stdin.read().strip()
if not raw:
    print("{}")
    raise SystemExit(0)
data = json.loads(raw)
ctx = (data.get("hookSpecificOutput") or {}).get("additionalContext")
if isinstance(ctx, str) and ctx:
    print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": ctx}}]}, ensure_ascii=False))
else:
    print("{}")
' 2>/dev/null)" || CONVERTED=""

[ -n "$CONVERTED" ] || empty_out
printf '%s\n' "$CONVERTED"
