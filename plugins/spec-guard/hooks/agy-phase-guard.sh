#!/usr/bin/env bash
# Antigravity (AGY) hook adapter for phase-guard.sh.
# Reads AGY camelCase JSON on stdin, resolves cwd (falling back to workspacePaths[0]),
# runs phase-guard.sh with SPEC_GUARD_HOST=agy, and emits AGY injectSteps JSON (or {}).
set -u
export PYTHONDONTWRITEBYTECODE=1

IS_SESSION_START=""
case "${1:-}" in
  SessionStart) IS_SESSION_START=1 ;;
esac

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

_agy_nopy_top_gate() {
  # Inspect only top-level depth-1 keys ("hookEventName", "invocationNum") in bash 3.2 without external processes.
  local s="$1" len="${#1}" i=0 depth=0 in_str=0 esc=0
  local next_key=0 col_key=0 got_key=0 val_mode=0 key="" val="" val_is_str=0
  local top_evt="" top_inv="" has_inv=0 esc_key=0 ch=""
  while [ "$i" -lt "$len" ]; do
    ch="${s:$i:1}"
    i=$((i + 1))
    if [ "$in_str" -eq 1 ]; then
      if [ "$esc" -eq 1 ]; then
        esc=0
        if [ "$col_key" -eq 1 ]; then esc_key=1; key="${key}${ch}"
        elif [ "$val_mode" -eq 1 ] && [ "$depth" -eq 1 ]; then val="${val}${ch}"; fi
        continue
      fi
      case "$ch" in
        '\')
          esc=1
          if [ "$col_key" -eq 1 ]; then esc_key=1
          elif [ "$val_mode" -eq 1 ] && [ "$depth" -eq 1 ]; then val="${val}${ch}"; fi ;;
        '"')
          in_str=0
          if [ "$col_key" -eq 1 ]; then
            col_key=0
            got_key=1
          elif [ "$val_mode" -eq 1 ] && [ "$depth" -eq 1 ]; then
            val="${val}\""
            val_mode=0
            [ "$key" = hookEventName ] && top_evt="$val"
            if [ "$key" = invocationNum ]; then has_inv=1; top_inv="$val"; fi
            key=""; got_key=0
          fi ;;
        *)
          if [ "$col_key" -eq 1 ]; then key="${key}${ch}"
          elif [ "$val_mode" -eq 1 ] && [ "$depth" -eq 1 ]; then val="${val}${ch}"; fi ;;
      esac
      continue
    fi
    case "$ch" in
      ' '| $'\t' | $'\n' | $'\r') continue ;;
      '"')
        in_str=1
        if [ "$depth" -eq 1 ] && [ "$next_key" -eq 1 ]; then
          key=""; col_key=1; next_key=0; got_key=0
        elif [ "$depth" -eq 1 ] && [ "$val_mode" -eq 1 ]; then
          val="\""; val_is_str=1
        fi ;;
      '{'|'[')
        if [ "$depth" -eq 0 ]; then
          [ "$ch" = '{' ] || {
            case "$s" in *'"invocationNum"'*) empty_out ;; esac
            return 0
          }
          depth=1; next_key=1; continue
        fi
        if [ "$depth" -eq 1 ] && [ "$val_mode" -eq 1 ]; then
          if [ "$key" = invocationNum ]; then has_inv=1; top_inv="__composite__"; fi
          val_mode=0; got_key=0
        fi
        depth=$((depth + 1)) ;;
      '}'|']')
        if [ "$depth" -eq 1 ] && [ "$val_mode" -eq 1 ]; then
          [ "$key" = invocationNum ] && { has_inv=1; top_inv="$val"; }
          val_mode=0; got_key=0
        fi
        depth=$((depth - 1))
        [ "$depth" -le 0 ] && break ;;
      ':')
        if [ "$depth" -eq 1 ] && [ "$got_key" -eq 1 ]; then
          val_mode=1; val=""; val_is_str=0
        fi ;;
      ',')
        if [ "$depth" -eq 1 ]; then
          if [ "$val_mode" -eq 1 ]; then
            [ "$key" = invocationNum ] && { has_inv=1; top_inv="$val"; }
            val_mode=0
          fi
          next_key=1; got_key=0; key=""
        fi ;;
      *)
        if [ "$depth" -eq 1 ] && [ "$val_mode" -eq 1 ]; then
          val="${val}${ch}"
        fi ;;
    esac
  done
  if [ -z "$IS_SESSION_START" ] && [ "$top_evt" = '"SessionStart"' ]; then
    IS_SESSION_START=1
  fi
  if [ -z "$IS_SESSION_START" ]; then
    if [ "$depth" -ne 0 ] || [ "$esc_key" -eq 1 ]; then
      empty_out
    fi
    if [ "$has_inv" -eq 1 ]; then
      case "$top_inv" in
        0|null) ;;
        *) empty_out ;;
      esac
    fi
  fi
}

if ! command -v python3 >/dev/null 2>&1; then
  RAW=""
  if [ ! -t 0 ]; then
    IFS= read -r -n 65536 -d '' -t 1 RAW || true
  fi
  if [ -z "$IS_SESSION_START" ] && [ -n "$RAW" ]; then
    _agy_nopy_top_gate "$RAW"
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
  if [ -n "$IS_SESSION_START" ] && [ "${1:-}" != SessionStart ]; then
    OUT="$(SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" SessionStart </dev/null 2>/dev/null)" || empty_out
  else
    OUT="$(SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" "$@" </dev/null 2>/dev/null)" || empty_out
  fi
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

is_ss = bool(sys.argv[1]) or data.get("hookEventName") == "SessionStart"
if not is_ss and "invocationNum" in data:
    inv = data["invocationNum"]
    if inv is not None and not (type(inv) is int and inv == 0):
        print("")
        print("")
        print("{}")
        raise SystemExit(0)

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

print("1" if is_ss else "")
print(project_dir)
print(json.dumps(norm, ensure_ascii=False))
' "$IS_SESSION_START" 2>/dev/null)" || PARSED=""

PAYLOAD_SS="${PARSED%%$'\n'*}"
PARSED_REST=""
case "$PARSED" in *$'\n'*) PARSED_REST="${PARSED#*$'\n'}" ;; esac
PROJECT_DIR="${PARSED_REST%%$'\n'*}"
NORM_INPUT=""
case "$PARSED_REST" in *$'\n'*) NORM_INPUT="${PARSED_REST#*$'\n'}" ;; esac

[ -n "$PROJECT_DIR" ] || empty_out

if [ -n "$PAYLOAD_SS" ] && [ "${1:-}" != SessionStart ]; then
  OUT="$(printf '%s' "$NORM_INPUT" | SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" SessionStart 2>/dev/null)"
else
  OUT="$(printf '%s' "$NORM_INPUT" | SPEC_GUARD_HOST=agy CLAUDE_PROJECT_DIR="$PROJECT_DIR" bash "$HOOKDIR/phase-guard.sh" "$@" 2>/dev/null)"
fi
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
