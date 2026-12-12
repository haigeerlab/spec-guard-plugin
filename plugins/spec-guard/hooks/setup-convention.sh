#!/usr/bin/env bash
# Install the local, file-backed multi-spec convention.  Remote tracker modes
# were retired and deliberately do not have a fallback.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

HOST="claude"
DRY=false
REPLACE=false
ACCEPT_REMOVALS=false
WITH_MD=false
WORKFLOW="strict"
for arg in "$@"; do
  case "$arg" in
    local) : ;;
    github|gitlab)
      echo "${arg} tracker mode was retired; no files were changed." >&2
      exit 2
      ;;
    --host=claude) HOST=claude ;;
    --host=codex) HOST=codex ;;
    --host=agy) HOST=agy ;;
    --lite) WORKFLOW=lite ;;
    --with-md) WITH_MD=true ;;
    --dry-run) DRY=true ;;
    --replace) REPLACE=true ;;
    --accept-removals) ACCEPT_REMOVALS=true ;;
    --dispatch|--no-dispatch)
      echo "${arg}: the build-task-dispatch rule was retired; no files were changed." >&2
      exit 2
      ;;
    *) echo "usage: setup-convention.sh [local] [--host=claude|--host=codex|--host=agy] [--lite] [--with-md] [--dry-run] [--replace [--accept-removals]]" >&2; exit 2 ;;
  esac
done
if [ "$ACCEPT_REMOVALS" = true ] && [ "$REPLACE" != true ]; then
  echo "--accept-removals only applies together with --replace; no files were changed." >&2
  exit 2
fi
if [ "$REPLACE" = true ] && [ "$WITH_MD" = true ]; then
  echo "--with-md cannot be combined with --replace; no files were changed." >&2
  exit 2
fi
if [ "$REPLACE" = true ] && [ "$WORKFLOW" = lite ]; then
  echo "--lite cannot be combined with --replace; update .agent/config.json workflow instead." >&2
  exit 2
fi

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$PROJECT"
ROOT="$(cd "$HERE/.." && pwd)"
if [ "$HOST" = codex ] || [ "$HOST" = agy ]; then
  LEGACY_TARGET=AGENTS.md
  LEGACY_TEMPLATE="$ROOT/templates/codex-block-local.md"
  LEGACY_RULE="$ROOT/templates/codex-dispatch-rule.md"
  LEGACY_BEGIN='<!-- BEGIN:spec-guard-codex-convention -->'
  LEGACY_END='<!-- END:spec-guard-codex-convention -->'
  OTHER=CLAUDE.md
  OTHER_BEGIN='<!-- BEGIN:agent-skills-convention -->'
  OTHER_END='<!-- END:agent-skills-convention -->'
else
  LEGACY_TARGET=CLAUDE.md
  LEGACY_TEMPLATE="$ROOT/templates/claude-block-local.md"
  LEGACY_RULE="$ROOT/templates/claude-dispatch-rule.md"
  LEGACY_BEGIN='<!-- BEGIN:agent-skills-convention -->'
  LEGACY_END='<!-- END:agent-skills-convention -->'
  OTHER=AGENTS.md
  OTHER_BEGIN='<!-- BEGIN:spec-guard-codex-convention -->'
  OTHER_END='<!-- END:spec-guard-codex-convention -->'
fi

THIN_TARGET=AGENTS.md
THIN_TEMPLATE="$ROOT/templates/thin-pointer.md"
THIN_BEGIN='<!-- BEGIN:spec-guard -->'
THIN_END='<!-- END:spec-guard -->'

BLOCK_TOOL="$HERE/managed-block.py"
# 已退役的 build-task-dispatch 规则段（D17）：旧块里这一行标记（独占一行，去首尾空白后相等）表示还带着它；
# 规则模板只作 --known 传给 managed-block.py，--replace 与 teardown 据此不需 --accept-removals 就移除整段。
DISPATCH_MARKER='<!-- spec-guard: build-task-dispatch -->'

# 标记必须独占一行（与 managed-block.py、phase-guard 相同）；正文里提到标记不算已有声明块。
marker_lines() {  # $1=文件 $2=BEGIN $3=END
  [ -f "$1" ] || { echo 0; return; }
  grep -Ec "^[[:space:]]*($2|$3)[[:space:]]*$" "$1" || true
}

TARGET="$LEGACY_TARGET"
TEMPLATE="$LEGACY_TEMPLATE"
RULE="$LEGACY_RULE"
BEGIN="$LEGACY_BEGIN"
END="$LEGACY_END"
HAS_BLOCK=false
if [ "$(marker_lines "$LEGACY_TARGET" "$LEGACY_BEGIN" "$LEGACY_END")" -gt 0 ]; then
  HAS_BLOCK=true
elif [ "$REPLACE" = true ] && [ "$LEGACY_TARGET" = AGENTS.md ] && [ "$(marker_lines "$THIN_TARGET" "$THIN_BEGIN" "$THIN_END")" -gt 0 ]; then
  TARGET="$THIN_TARGET"
  TEMPLATE="$THIN_TEMPLATE"
  RULE="$THIN_TEMPLATE"
  BEGIN="$THIN_BEGIN"
  END="$THIN_END"
  HAS_BLOCK=true
fi

# 任何写入之前先校验已有声明块：重复、缺失或顺序错误都拒绝，不留下半完成的目录或文件。
if [ "$HAS_BLOCK" = true ]; then
  python3 -B "$BLOCK_TOOL" validate "$TARGET" "$BEGIN" "$END" >/dev/null || {
    echo "  ❌ ${TARGET} 的声明块标记无效，未改动任何文件；请先人工修正标记" >&2
    exit 1
  }
fi

HAS_THIN_BLOCK=false
if [ "$WITH_MD" = true ]; then
  if [ -L "$THIN_TARGET" ] || { [ -e "$THIN_TARGET" ] && [ ! -f "$THIN_TARGET" ]; }; then
    echo "  ❌ ${THIN_TARGET} 是符号链接或非普通文件，拒绝写入；未改动任何文件" >&2
    exit 1
  fi
  if [ -e "$THIN_TARGET" ] && { [ ! -r "$THIN_TARGET" ] || [ ! -w "$THIN_TARGET" ]; }; then
    echo "  ❌ ${THIN_TARGET} 不可读或不可写，拒绝写入；未改动任何文件" >&2
    exit 1
  fi
  if [ ! -f "$THIN_TEMPLATE" ] || [ ! -r "$THIN_TEMPLATE" ]; then
    echo "  ❌ 缺少或无法读取瘦指针模板 ${THIN_TEMPLATE}；未改动任何文件" >&2
    exit 1
  fi
  if [ "$(marker_lines "$THIN_TARGET" "$THIN_BEGIN" "$THIN_END")" -gt 0 ]; then
    python3 -B "$BLOCK_TOOL" validate "$THIN_TARGET" "$THIN_BEGIN" "$THIN_END" >/dev/null || {
      echo "  ❌ ${THIN_TARGET} 的瘦指针标记无效，未改动任何文件；请先人工修正标记" >&2
      exit 1
    }
    HAS_THIN_BLOCK=true
  fi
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

check_config_writable() {
  if [ -L ".agent/state.json" ] || { [ -e ".agent/state.json" ] && [ ! -f ".agent/state.json" ]; }; then
    echo "  ❌ .agent/state.json 是符号链接或非普通文件，拒绝写入；未改动任何文件" >&2
    exit 1
  fi
  python3 -B - "$HERE" "$(pwd)" "$REPLACE" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_config
root = Path(sys.argv[2])
replace = sys.argv[3] == "true"
for rel_dir in ("spec", "tasks", ".agent"):
    dp = root / rel_dir
    if dp.is_symlink() or (dp.exists() and not dp.is_dir()):
        print(f"  ❌ {rel_dir} is a symlink or not a directory in this project; no files were changed", file=sys.stderr)
        raise SystemExit(1)
if not replace:
    values, problems, _rest, _raw, _id, _mode, _existed = project_config.read_config_snapshot(root)
    bad = [p for p in problems if p in project_config.STRUCTURAL]
    if bad:
        print("  ❌ .agent/config.json invalid (%s); fix or remove it before setup, no files were changed" % ", ".join(bad), file=sys.stderr)
        raise SystemExit(1)
PY
}

preview_workflow_config() {
  python3 -B - "$HERE" "$(pwd)" "$WORKFLOW" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_config
root = Path(sys.argv[2])
wf = sys.argv[3]
values, problems, _rest, _raw, _id, _mode, existed = project_config.read_config_snapshot(root)
if any(p in project_config.STRUCTURAL for p in problems):
    raise SystemExit(1)
if values.get("workflow") == wf and existed:
    print("  ⏭ .agent/config.json already sets workflow=%s" % wf)
    raise SystemExit(0)
action = "update" if existed else "create"
print("  • %s .agent/config.json (version=1, workflow=%s)" % (action, wf))
PY
}

preview_replace_block() {
  if [ -L "$TARGET" ] || [ ! -f "$TARGET" ] || [ ! -r "$TARGET" ] || [ ! -w "$TARGET" ]; then
    printf '  ❌ %s 不可读写或是符号链接，未改动任何文件\n' "$TARGET" >&2
    return 1
  fi
  BODY="$(mktemp)" || return 1
  block_content > "$BODY" || return 1
  # convention-block-local-lines：本地段原样保留；删除模板以外的行须 --accept-removals（managed-block.py 判定）。
  printf '  • replace the convention block in %s\n' "$TARGET"
  retired_status
  PREVIEW="$(python3 -B "$BLOCK_TOOL" replace "$TARGET" "$BEGIN" "$END" "$BODY" --known "$TEMPLATE" --known "$RULE" --dry-run)" || return 1
  printf '%s\n' "$PREVIEW" | sed 's/^/    /'
}

preview_thin_pointer() {
  [ "$WITH_MD" = true ] || return 0
  if [ -L "$THIN_TARGET" ] || { [ -e "$THIN_TARGET" ] && [ ! -f "$THIN_TARGET" ]; }; then
    printf '  ❌ %s 不可读写或是符号链接，未改动任何文件\n' "$THIN_TARGET" >&2
    return 1
  fi
  if [ "$HAS_THIN_BLOCK" = true ]; then
    printf '  ⏭ %s already has the spec-guard pointer block\n' "$THIN_TARGET"
    return
  fi
  if [ "$(marker_lines "$THIN_TARGET" '<!-- BEGIN:spec-guard-codex-convention -->' '<!-- END:spec-guard-codex-convention -->')" -gt 0 ]; then
    python3 -B "$BLOCK_TOOL" validate "$THIN_TARGET" '<!-- BEGIN:spec-guard-codex-convention -->' '<!-- END:spec-guard-codex-convention -->' >/dev/null || {
      printf '  ❌ %s 的声明块标记无效，未改动任何文件；请先人工修正标记\n' "$THIN_TARGET" >&2
      return 1
    }
    printf '  ⏭ %s already has a legacy convention block; skipped --with-md pointer\n' "$THIN_TARGET"
    return
  fi
  printf '  • append a thin pointer block (%s) to %s\n' "$THIN_BEGIN" "$THIN_TARGET"
}

check_config_writable

echo '═══ Spec Guard local convention ═══'
# replace-only-existing：--replace 只替换已有块、从不新建。目标文件没有块时，在任何写入之前拒绝（--dry-run 同样），
# 并按另一侧文件里有没有块提示该在哪一侧运行；另一侧只看标记是否独占一行，不校验它的结构。
if [ "$REPLACE" = true ] && [ "$HAS_BLOCK" != true ]; then
  OTHER_MARKERS=0
  if [ -f "$OTHER" ]; then
    OTHER_MARKERS="$(grep -Ec "^[[:space:]]*($OTHER_BEGIN|$OTHER_END)[[:space:]]*$" "$OTHER" || true)"
  fi
  if [ "$OTHER_MARKERS" -eq 0 ] && [ "$HOST" = claude ] && [ -f "$THIN_TARGET" ]; then
    OTHER_MARKERS="$(grep -Ec "^[[:space:]]*($THIN_BEGIN|$THIN_END)[[:space:]]*$" "$THIN_TARGET" || true)"
  fi
  if [ "$OTHER_MARKERS" -gt 0 ] && [ "$HOST" = codex ]; then
    HINT='约定块在 CLAUDE.md：去掉 --host=codex（Claude 侧 /spec-guard:setup-convention --replace）'
  elif [ "$OTHER_MARKERS" -gt 0 ] && [ "$HOST" = agy ]; then
    HINT='约定块在 CLAUDE.md：去掉 --host=agy（Claude 侧 /spec-guard:setup-convention --replace）'
  elif [ "$OTHER_MARKERS" -gt 0 ]; then
    HINT='约定块在 AGENTS.md：改用 --host=codex（或 --host=agy）（Claude 侧 /spec-guard:setup-convention --replace --host=codex，Codex/AGY 侧 spec-guard-ops 的 setup 一节）'
  else
    HINT='要新建纯配置约定，去掉 --replace 再运行'
  fi
  printf '  ❌ %s 里没有约定块，--replace 只替换已有块；%s。未改动任何文件\n' "$TARGET" "$HINT" >&2
  exit 1
fi
# review-residual-fixes（C3）：--replace 会被拒（要删模板外的行、没给 --accept-removals）时，在建任何目录或文件之前就停下。
if [ "$HAS_BLOCK" = true ] && [ "$REPLACE" = true ] && [ "$DRY" != true ]; then
  CHECK_FLAG=""
  [ "$ACCEPT_REMOVALS" = true ] && CHECK_FLAG=--accept-removals
  if ! python3 -B "$BLOCK_TOOL" replace "$TARGET" "$BEGIN" "$END" "$TEMPLATE" --known "$TEMPLATE" --known "$RULE" \
      ${CHECK_FLAG:+"$CHECK_FLAG"} --check; then
    printf '  ❌ %s was not changed; no files or directories were created\n' "$TARGET" >&2
    exit 1
  fi
fi

BODY=""
SETUP_SNAP=""
SETUP_RB_FAILED=false
run_setup_transaction() {
  python3 -B - "$HERE" "$BLOCK_TOOL" "$(pwd)" "$SETUP_SNAP" \
    "$HOST" "$WORKFLOW" "$REPLACE" "$ACCEPT_REMOVALS" "$WITH_MD" \
    "$LEGACY_TARGET" "$LEGACY_TEMPLATE" "$LEGACY_RULE" "$LEGACY_BEGIN" "$LEGACY_END" \
    "$THIN_TARGET" "$THIN_TEMPLATE" "$THIN_BEGIN" "$THIN_END" \
    "$OTHER" "$OTHER_BEGIN" "$OTHER_END" "$DISPATCH_MARKER" <<'PY'
from __future__ import annotations

import importlib.util
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import project_config

spec = importlib.util.spec_from_file_location("managed_block", Path(sys.argv[2]))
if spec is None or spec.loader is None:
    raise SystemExit(1)
managed_block = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed_block)

root = Path(sys.argv[3])
snap = Path(sys.argv[4])
host, wf = sys.argv[5], sys.argv[6]
replace_mode = sys.argv[7] == "true"
accept_removals = sys.argv[8] == "true"
with_md = sys.argv[9] == "true"
legacy_target, legacy_tpl, legacy_rule, legacy_begin, legacy_end = sys.argv[10:15]
thin_target, thin_tpl_path, thin_begin, thin_end = sys.argv[15:19]
other_target, other_begin, other_end, dispatch_marker = sys.argv[19:23]

tx = project_config.ProjectTransaction(root, snap)


def _has_marker_text(text: str, begin_m: str, end_m: str) -> bool:
    pat = re.compile(r"^\s*(?:" + re.escape(begin_m) + "|" + re.escape(end_m) + r")\s*$", re.M)
    return bool(pat.search(text))


def _validate_block(lines, begin_m: str, end_m: str):
    start, finish = managed_block.locate_lines(lines, begin_m, end_m, error_cls=managed_block.BlockError)
    managed_block.local_section(lines[start + 1 : finish], error_cls=managed_block.BlockError)
    return start, finish


with project_config.project_write_lock(root):
    try:
        ok_agent, _ = project_config.verify_agent_dir(root, require_exists=False)
        if not ok_agent:
            print("  ❌ .agent 是符号链接或非目录，未改动任何文件", file=sys.stderr)
            tx.mark_clean()
            raise SystemExit(1)
        for dname in ("spec", "tasks", ".agent"):
            dp = root / dname
            if dp.is_symlink() or (dp.exists() and not dp.is_dir()):
                print(f"  ❌ {dname} 是符号链接或非目录，未改动任何文件", file=sys.stderr)
                tx.mark_clean()
                raise SystemExit(1)

        _, dis_state, _, _ = project_config.read_file_snapshot(
            root / ".agent" / "state.json.disabled", max_bytes=None, root=root
        )
        if dis_state != "absent":
            print("  ❌ 发现 .agent/state.json.disabled；请先人工核对或恢复，未改动任何文件", file=sys.stderr)
            tx.mark_clean()
            raise SystemExit(1)

        state_path = root / ".agent" / "state.json"
        _st_raw, st_state, _st_id, _st_mode = project_config.read_file_snapshot(state_path, max_bytes=None, root=root)
        if st_state == "invalid":
            print("  ❌ .agent/state.json 是符号链接或非普通文件，拒绝写入", file=sys.stderr)
            tx.mark_clean()
            raise SystemExit(1)

        # Re-detect and validate target Markdown blocks & local sections inside lock BEFORE any writes.
        replace_spec = None
        if replace_mode:
            target_name, tpl_path, rule_path, begin_m, end_m = (
                legacy_target, legacy_tpl, legacy_rule, legacy_begin, legacy_end
            )
            t_raw, t_state, t_id, t_mode = project_config.read_file_snapshot(root / target_name, max_bytes=None, root=root)
            if t_state == "invalid":
                print(f"  ❌ {target_name} 不可读写或是符号链接，未改动任何文件", file=sys.stderr)
                tx.mark_clean()
                raise SystemExit(1)
            t_text = t_raw.decode("utf-8") if t_raw is not None else ""
            if not (t_state == "present" and _has_marker_text(t_text, begin_m, end_m)):
                if legacy_target == "AGENTS.md":
                    th_raw, th_state, th_id, th_mode = project_config.read_file_snapshot(root / thin_target, max_bytes=None, root=root)
                    th_text = th_raw.decode("utf-8") if th_raw is not None else ""
                    if th_state == "present" and _has_marker_text(th_text, thin_begin, thin_end):
                        target_name, tpl_path, rule_path, begin_m, end_m = (
                            thin_target, thin_tpl_path, thin_tpl_path, thin_begin, thin_end
                        )
                        t_raw, t_state, t_id, t_mode, t_text = th_raw, th_state, th_id, th_mode, th_text
                    else:
                        print(f"  ❌ {target_name} 里没有约定块，--replace 只替换已有块；未改动任何文件", file=sys.stderr)
                        tx.mark_clean()
                        raise SystemExit(1)
                else:
                    print(f"  ❌ {target_name} 里没有约定块，--replace 只替换已有块；未改动任何文件", file=sys.stderr)
                    tx.mark_clean()
                    raise SystemExit(1)
            t_lines = io.StringIO(t_text, newline="").readlines()
            try:
                start, finish = _validate_block(t_lines, begin_m, end_m)
            except managed_block.BlockError as exc:
                print(f"  ❌ {target_name} 的声明块标记无效：{exc}；未改动任何文件", file=sys.stderr)
                tx.mark_clean()
                raise SystemExit(1)
            retired_rule = any(ln.strip() == dispatch_marker for ln in t_lines[start + 1 : finish])
            with open(tpl_path, "r", encoding="utf-8", newline="") as handle:
                body_lines = handle.readlines()
            replace_plan = managed_block.plan_replace_lines(
                t_lines, begin_m, end_m, body_lines, [tpl_path, rule_path], error_cls=managed_block.BlockError
            )
            if replace_plan["needs_accept"] and not accept_removals:
                managed_block._refuse(replace_plan["needs_accept"])
            replace_spec = (root / target_name, replace_plan["output_text"], t_raw, t_id, t_mode, retired_rule, target_name)

        thin_spec = None
        if not replace_mode and with_md:
            thin_path = root / thin_target
            th_raw, th_state, th_id, th_mode = project_config.read_file_snapshot(thin_path, max_bytes=None, root=root)
            if th_state == "invalid":
                print(f"  ❌ {thin_target} 不可读写或是符号链接，未改动任何文件", file=sys.stderr)
                tx.mark_clean()
                raise SystemExit(1)
            th_text = th_raw.decode("utf-8") if th_raw is not None else ""
            th_lines = io.StringIO(th_text, newline="").readlines()
            if _has_marker_text(th_text, thin_begin, thin_end):
                try:
                    _validate_block(th_lines, thin_begin, thin_end)
                except managed_block.BlockError as exc:
                    print(f"  ❌ {thin_target} 的瘦指针标记无效：{exc}；未改动任何文件", file=sys.stderr)
                    tx.mark_clean()
                    raise SystemExit(1)
                thin_spec = ("skip-thin", None)
            elif _has_marker_text(th_text, "<!-- BEGIN:spec-guard-codex-convention -->", "<!-- END:spec-guard-codex-convention -->"):
                try:
                    _validate_block(th_lines, "<!-- BEGIN:spec-guard-codex-convention -->", "<!-- END:spec-guard-codex-convention -->")
                except managed_block.BlockError as exc:
                    print(f"  ❌ {thin_target} 的约定块标记无效：{exc}；未改动任何文件", file=sys.stderr)
                    tx.mark_clean()
                    raise SystemExit(1)
                thin_spec = ("skip-codex", None)
            else:
                tpl_text = Path(thin_tpl_path).read_text(encoding="utf-8")
                if tpl_text and not tpl_text.endswith("\n"):
                    tpl_text += "\n"
                pointer_block = f"{thin_begin}\n{tpl_text}{thin_end}\n"
                if th_state == "present":
                    sep = "" if not th_text else ("\n\n" if not th_text.endswith("\n") else "\n")
                    out_text = th_text + sep + pointer_block
                    thin_spec = ("write", (thin_path, out_text, True, th_raw, th_id, th_mode))
                else:
                    thin_spec = ("write", (thin_path, pointer_block, False, b"", None, 0o644))

        for dname in ("spec", "tasks", ".agent"):
            dp = root / dname
            if not dp.exists():
                dp.mkdir()
                tx.record_created_dir(dname)

        if not replace_mode:
            values, problems, rest, cfg_raw, cfg_id, cfg_mode, cfg_existed = project_config.read_config_snapshot(root)
            if any(p in project_config.STRUCTURAL for p in problems):
                print("  ❌ .agent/config.json invalid; fix or remove it before setup", file=sys.stderr)
                raise SystemExit(1)
            if values.get("workflow") == wf and cfg_existed:
                print("  ⏭ .agent/config.json already sets workflow=%s" % wf)
            else:
                updated = dict(values)
                updated["workflow"] = wf
                rest.pop("workflow", None)
                after = project_config.render(updated, rest)
                _written, written_cfg_id = tx.commit_write(
                    root / project_config.RELATIVE_PATH, after, cfg_existed, cfg_raw, cfg_id, cfg_mode, create_parent=True
                )
                rb_vals, rb_probs, rb_rest, _rb_raw, rb_id, _rb_mode, rb_existed = project_config.read_config_snapshot(root)
                if (
                    not rb_existed
                    or rb_id != written_cfg_id
                    or any(p in project_config.STRUCTURAL for p in rb_probs)
                    or rb_vals != updated
                    or rb_rest != rest
                ):
                    print("  ❌ .agent/config.json readback mismatch", file=sys.stderr)
                    raise SystemExit(1)
                print("  ✅ updated .agent/config.json (workflow=%s)" % wf)

        if st_state == "absent":
            tx.commit_write(state_path, b'{"activeModule":""}\n', False, b"", None, 0o644, create_parent=True)
            print("  ✅ created .agent/state.json (local only)")
        else:
            print("  ⏭ .agent/state.json already exists; it was not changed")

        if replace_spec is not None:
            r_path, r_out, r_raw, r_id, r_mode, r_retired, r_name = replace_spec
            tx.commit_write(r_path, r_out, True, r_raw, r_id, r_mode)
            print(f"  ✅ updated {r_name}")
            if r_retired:
                print("  • retired build-task-dispatch rule section will be removed")
        elif thin_spec is not None:
            kind, payload = thin_spec
            if kind == "skip-thin":
                print(f"  ⏭ {thin_target} already has the spec-guard pointer block")
            elif kind == "skip-codex":
                print(f"  ⏭ {thin_target} already has a legacy convention block; skipped --with-md pointer")
            elif kind == "write":
                p_path, p_out, p_ex, p_raw, p_id, p_mode = payload
                tx.commit_write(p_path, p_out, p_ex, p_raw, p_id, p_mode)
                print(f"  ✅ updated {thin_target} (thin pointer)")
        tx.mark_clean()
    except SystemExit as exc:
        if exc.code in (0, None):
            tx.mark_clean()
            raise
        if not (snap / "tx_clean").exists():
            ok, errs = tx.rollback()
            if not ok:
                for err in errs:
                    print(f"  ⚠️ 回滚跳过或失败：{err}", file=sys.stderr)
        raise
    except Exception as exc:
        ok, errs = tx.rollback()
        if not ok:
            for err in errs:
                print(f"  ⚠️ 回滚跳过或失败：{err}", file=sys.stderr)
        print(f"  ❌ setup 失败：{exc}", file=sys.stderr)
        raise SystemExit(1)
PY
}
setup_cleanup() {
  [ -n "$BODY" ] && rm -f "$BODY" 2>/dev/null || true
  [ -n "$SETUP_SNAP" ] && [ -d "$SETUP_SNAP" ] || return 0
  if [ -f "$SETUP_SNAP/tx_clean" ]; then
    rm -rf "$SETUP_SNAP" 2>/dev/null || true
  else
    SETUP_RB_FAILED=true
    printf '  ⚠️ 备份目录已保留以便人工恢复: %s\n' "$SETUP_SNAP" >&2
  fi
}
trap setup_cleanup EXIT

if [ "$DRY" = true ]; then
  echo '  • create spec/, tasks/, and .agent/ when absent'
  if [ "$REPLACE" != true ]; then
    preview_workflow_config
  fi
  echo '  • create a local state file only when absent'
  if [ "$REPLACE" = true ]; then
    preview_replace_block || exit 1
  else
    preview_thin_pointer || exit 1
  fi
else
  SETUP_SNAP="$(mktemp -d "${TMPDIR:-/tmp}/spec-guard-setup-XXXXXX")"
  run_setup_transaction || exit 1
fi

if [ "$DRY" = true ]; then
  echo '（dry-run; no files were changed）'
else
  echo "Next: create spec/CAPABILITY-MAP.md when ready to plan modules, then write module specs and local task lists (mode: .agent/config.json workflow=${WORKFLOW})."
  echo 'Optional: set the artifact language with /spec-guard:config (Codex: spec-guard-ops config).'
  echo 'Review cadence: `separate` (default) reviews the Spec, then the Plan, one approval each -- for work with many decisions or high risk;'
  echo '  `combined` presents the Spec and the Plan together for one approval -- for small, fast steps. Set it with the same config command.'
fi
