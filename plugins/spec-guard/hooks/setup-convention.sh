#!/usr/bin/env bash
# Install the local, file-backed multi-spec convention.  Remote tracker modes
# were retired and deliberately do not have a fallback.
set -euo pipefail

HOST="claude"
DRY=false
REPLACE=false
ACCEPT_REMOVALS=false
for arg in "$@"; do
  case "$arg" in
    local) : ;;
    github|gitlab)
      echo "${arg} tracker mode was retired; no files were changed." >&2
      exit 2
      ;;
    --host=codex) HOST=codex ;;
    --host=agy) HOST=agy ;;
    --dry-run) DRY=true ;;
    --replace) REPLACE=true ;;
    --accept-removals) ACCEPT_REMOVALS=true ;;
    --dispatch|--no-dispatch)
      echo "${arg}: the build-task-dispatch rule was retired; no files were changed." >&2
      exit 2
      ;;
    *) echo "usage: setup-convention.sh [local] [--host=codex|--host=agy] [--dry-run] [--replace [--accept-removals]]" >&2; exit 2 ;;
  esac
done
if [ "$ACCEPT_REMOVALS" = true ] && [ "$REPLACE" != true ]; then
  echo "--accept-removals only applies together with --replace; no files were changed." >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$PROJECT"
ROOT="$(cd "$HERE/.." && pwd)"
if [ "$HOST" = codex ] || [ "$HOST" = agy ]; then
  TARGET=AGENTS.md
  TEMPLATE="$ROOT/templates/codex-block-local.md"
  RULE="$ROOT/templates/codex-dispatch-rule.md"
  BEGIN='<!-- BEGIN:spec-guard-codex-convention -->'
  END='<!-- END:spec-guard-codex-convention -->'
  OTHER=CLAUDE.md
  OTHER_BEGIN='<!-- BEGIN:agent-skills-convention -->'
  OTHER_END='<!-- END:agent-skills-convention -->'
else
  TARGET=CLAUDE.md
  TEMPLATE="$ROOT/templates/claude-block-local.md"
  RULE="$ROOT/templates/claude-dispatch-rule.md"
  BEGIN='<!-- BEGIN:agent-skills-convention -->'
  END='<!-- END:agent-skills-convention -->'
  OTHER=AGENTS.md
  OTHER_BEGIN='<!-- BEGIN:spec-guard-codex-convention -->'
  OTHER_END='<!-- END:spec-guard-codex-convention -->'
fi

BLOCK_TOOL="$HERE/managed-block.py"
# 已退役的 build-task-dispatch 规则段（D17）：旧块里这一行标记（独占一行，去首尾空白后相等）表示还带着它；
# 规则模板只作 --known 传给 managed-block.py，--replace 与 teardown 据此不需 --accept-removals 就移除整段。
DISPATCH_MARKER='<!-- spec-guard: build-task-dispatch -->'

# 标记必须独占一行（与 managed-block.py、phase-guard 相同）；正文里提到标记不算已有声明块。
marker_lines() {
  [ -f "$TARGET" ] || { echo 0; return; }
  grep -Ec "^[[:space:]]*($BEGIN|$END)[[:space:]]*$" "$TARGET" || true
}

# 任何写入之前先校验已有声明块：重复、缺失或顺序错误都拒绝，不留下半完成的目录或文件。
HAS_BLOCK=false
if [ "$(marker_lines)" -gt 0 ]; then
  python3 "$BLOCK_TOOL" validate "$TARGET" "$BEGIN" "$END" >/dev/null || {
    echo "  ❌ ${TARGET} 的声明块标记无效，未改动任何文件；请先人工修正标记" >&2
    exit 1
  }
  HAS_BLOCK=true
fi

dispatch_in_block() {
  awk -v b="$BEGIN" -v e="$END" -v m="$DISPATCH_MARKER" '
    {s=$0; gsub(/^[ \t\r]+|[ \t\r]+$/, "", s)}
    s==e {inb=0}
    inb && s==m {found=1}
    s==b {inb=1}
    END {exit found ? 0 : 1}' "$TARGET"
}
RETIRED_RULE=false
if [ "$HAS_BLOCK" = true ] && dispatch_in_block; then RETIRED_RULE=true; fi
retired_status() {
  [ "$RETIRED_RULE" = true ] || return 0
  printf '  • retired build-task-dispatch rule section will be removed\n'
}
# 写入内容＝基础模板；新建与 --replace 共用。标记旁的空行由 managed-block.py compose／replace 统一排。
block_content() {
  cat "$TEMPLATE"
}

# teardown 保留的状态不能被新的空 state 静默遮住；由用户先决定是否恢复。
if [ -e .agent/state.json.disabled ] || [ -L .agent/state.json.disabled ]; then
  if [ -e .agent/state.json ] || [ -L .agent/state.json ]; then
    echo '  ❌ .agent/state.json 与 .agent/state.json.disabled 并存；请先人工核对，未改动任何文件' >&2
  else
    echo '  ❌ 发现 .agent/state.json.disabled；确认要恢复后先改回 .agent/state.json，未改动任何文件' >&2
  fi
  exit 1
fi

install_block() {
  if [ "$HAS_BLOCK" = true ]; then
    if [ "$REPLACE" != true ]; then
      printf '  ⏭ %s already has a convention block (use --replace to update it)\n' "$TARGET"
      return
    fi
    BODY="$(mktemp)"
    trap 'rm -f "$BODY"' EXIT
    block_content > "$BODY"
    # convention-block-local-lines：本地段原样保留；删除模板以外的行须 --accept-removals（managed-block.py 判定）。
    if [ "$DRY" = true ]; then
      printf '  • replace the convention block in %s\n' "$TARGET"
      retired_status
      PREVIEW="$(python3 "$BLOCK_TOOL" replace "$TARGET" "$BEGIN" "$END" "$BODY" --known "$TEMPLATE" --known "$RULE" --dry-run)" || exit 1
      printf '%s\n' "$PREVIEW" | sed 's/^/    /'
      return
    fi
    ACCEPT_FLAG=""
    [ "$ACCEPT_REMOVALS" = true ] && ACCEPT_FLAG=--accept-removals
    set +e
    python3 "$BLOCK_TOOL" replace "$TARGET" "$BEGIN" "$END" "$BODY" --known "$TEMPLATE" --known "$RULE" \
      ${ACCEPT_FLAG:+"$ACCEPT_FLAG"} >/dev/null
    rc=$?
    set -e
    if [ "$rc" -ne 0 ]; then
      printf '  ❌ %s was not changed\n' "$TARGET" >&2
      exit 1
    fi
    printf '  ✅ updated %s\n' "$TARGET"
    retired_status
    return
  fi
  if [ "$DRY" = true ]; then
    printf '  • append a convention block to %s\n' "$TARGET"
    return
  fi
  BODY="$(mktemp)"
  trap 'rm -f "$BODY"' EXIT
  block_content > "$BODY"
  INNER="$(mktemp)"
  trap 'rm -f "$BODY" "$INNER"' EXIT
  python3 "$BLOCK_TOOL" compose "$BODY" > "$INNER" || exit 1
  [ -f "$TARGET" ] && printf '\n' >> "$TARGET"
  { printf '%s\n' "$BEGIN"; cat "$INNER"; printf '%s\n' "$END"; } >> "$TARGET"
  printf '  ✅ updated %s\n' "$TARGET"
}

echo '═══ Spec Guard local convention ═══'
# replace-only-existing：--replace 只替换已有块、从不新建。目标文件没有块时，在任何写入之前拒绝（--dry-run 同样），
# 并按另一侧文件里有没有块提示该在哪一侧运行；另一侧只看标记是否独占一行，不校验它的结构。
if [ "$REPLACE" = true ] && [ "$HAS_BLOCK" != true ]; then
  OTHER_MARKERS=0
  if [ -f "$OTHER" ]; then
    OTHER_MARKERS="$(grep -Ec "^[[:space:]]*($OTHER_BEGIN|$OTHER_END)[[:space:]]*$" "$OTHER" || true)"
  fi
  if [ "$OTHER_MARKERS" -gt 0 ] && [ "$HOST" = codex ]; then
    HINT='约定块在 CLAUDE.md：去掉 --host=codex（Claude 侧 /spec-guard:setup-convention --replace）'
  elif [ "$OTHER_MARKERS" -gt 0 ] && [ "$HOST" = agy ]; then
    HINT='约定块在 CLAUDE.md：去掉 --host=agy（Claude 侧 /spec-guard:setup-convention --replace）'
  elif [ "$OTHER_MARKERS" -gt 0 ]; then
    HINT='约定块在 AGENTS.md：改用 --host=codex（或 --host=agy）（Claude 侧 /spec-guard:setup-convention --replace --host=codex，Codex/AGY 侧 spec-guard-ops 的 setup 一节）'
  else
    HINT='要新建约定块，去掉 --replace 再运行'
  fi
  printf '  ❌ %s 里没有约定块，--replace 只替换已有块；%s。未改动任何文件\n' "$TARGET" "$HINT" >&2
  exit 1
fi
# review-residual-fixes（C3）：--replace 会被拒（要删模板外的行、没给 --accept-removals）时，在建任何目录或文件之前就停下。
if [ "$HAS_BLOCK" = true ] && [ "$REPLACE" = true ] && [ "$DRY" != true ]; then
  CHECK_FLAG=""
  [ "$ACCEPT_REMOVALS" = true ] && CHECK_FLAG=--accept-removals
  if ! python3 "$BLOCK_TOOL" replace "$TARGET" "$BEGIN" "$END" "$TEMPLATE" --known "$TEMPLATE" --known "$RULE" \
      ${CHECK_FLAG:+"$CHECK_FLAG"} --check; then
    printf '  ❌ %s was not changed; no files or directories were created\n' "$TARGET" >&2
    exit 1
  fi
fi
if [ "$DRY" = true ]; then
  echo '  • create spec/, tasks/, and .agent/ when absent'
  echo '  • create a local state file only when absent'
else
  mkdir -p spec tasks .agent
  if [ ! -f .agent/state.json ]; then
    printf '%s\n' '{"activeModule":""}' > .agent/state.json
    echo '  ✅ created .agent/state.json (local only)'
  else
    echo '  ⏭ .agent/state.json already exists; it was not changed'
  fi
  if [ ! -f spec/CAPABILITY-MAP.md ]; then
    cp "$ROOT/templates/CAPABILITY-MAP.md" spec/CAPABILITY-MAP.md
    echo '  ✅ created spec/CAPABILITY-MAP.md'
  else
    echo '  ⏭ spec/CAPABILITY-MAP.md already exists'
  fi
fi
install_block

if [ "$DRY" = true ]; then
  echo '（dry-run; no files were changed）'
else
  echo 'Next: review the capability map, then write module specs and local task lists.'
  echo 'Optional: set the artifact language with /spec-guard:config (Codex: spec-guard-ops config).'
  echo 'Review cadence: `separate` (default) reviews the Spec, then the Plan, one approval each -- for work with many decisions or high risk;'
  echo '  `combined` presents the Spec and the Plan together for one approval -- for small, fast steps. Set it with the same config command.'
fi
