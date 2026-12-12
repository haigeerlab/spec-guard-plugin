#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────
# teardown-convention.sh —— 从当前项目移除 spec-guard 约定（确定性执行）
#
# 支持两代接入方式：
#   1. 纯配置接入（v2，.agent/config.json workflow=strict|lite）：
#      原子将 .agent/config.json 中的 workflow 设为 "off"（保留 spec/、tasks/ 与 .agent/state.json），
#      必要时一并移除 --with-md 写入的 AGENTS.md 瘦指针块（<!-- BEGIN:spec-guard -->）。
#   2. 历史声明块接入（CLAUDE.md / AGENTS.md 约定块）：
#      借助 managed-block.py 安全拆除声明块（本地段 <!-- BEGIN:spec-guard-local --> 内容保留），
#      无 .agent/config.json active workflow 时把 .agent/state.json 改名为 .agent/state.json.disabled。
#
# 用法:
#   bash teardown-convention.sh [--host=claude|--host=codex|--host=agy] [--dry-run] [--keep-state] [--accept-removals]
# ─────────────────────────────────────────────────────────────
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1

DRY=false; KEEP=false; ACCEPT=false; HOST=claude; SEEN=""; HOST_SET=false
for a in "$@"; do
  case " $SEEN " in *" $a "*) echo "重复参数: $a" >&2; exit 2 ;; esac
  SEEN="$SEEN $a"
  case "$a" in
    --dry-run)    DRY=true ;;
    --keep-state) KEEP=true ;;
    --accept-removals) ACCEPT=true ;;
    --host=claude) [ "$HOST_SET" = false ] || { echo "host 只能指定一次" >&2; exit 2; }; HOST=claude; HOST_SET=true ;;
    --host=codex)  [ "$HOST_SET" = false ] || { echo "host 只能指定一次" >&2; exit 2; }; HOST=codex; HOST_SET=true ;;
    --host=agy)    [ "$HOST_SET" = false ] || { echo "host 只能指定一次" >&2; exit 2; }; HOST=agy; HOST_SET=true ;;
    --host=*)      echo "host 必须是 claude、codex 或 agy" >&2; exit 2 ;;
    *)             echo "未知参数: $a" >&2; exit 2 ;;
  esac
done

ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "${ROOT}" 2>/dev/null || { echo "❌ 进不去项目根: ${ROOT}" >&2; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLOCK_TOOL="$HERE/managed-block.py"
[ -f "$BLOCK_TOOL" ] || { echo "❌ 缺少声明块安全工具: $BLOCK_TOOL" >&2; exit 1; }

THIN_INSTRUCTIONS=AGENTS.md
THIN_TEMPLATE="$HERE/../templates/thin-pointer.md"
THIN_MARK_B="<!-- BEGIN:spec-guard -->"
THIN_MARK_E="<!-- END:spec-guard -->"

case "$HOST" in
  claude)
    TEMPLATE="$HERE/../templates/claude-block-local.md"
    RULE="$HERE/../templates/claude-dispatch-rule.md"
    INSTRUCTIONS=CLAUDE.md
    MARK_B="<!-- BEGIN:agent-skills-convention -->"
    MARK_E="<!-- END:agent-skills-convention -->"
    OTHER_HOST=Codex
    OTHER_INSTRUCTIONS=AGENTS.md
    OTHER_MARK_B="<!-- BEGIN:spec-guard-codex-convention -->"
    ;;
  codex|agy)
    TEMPLATE="$HERE/../templates/codex-block-local.md"
    RULE="$HERE/../templates/codex-dispatch-rule.md"
    INSTRUCTIONS=AGENTS.md
    MARK_B="<!-- BEGIN:spec-guard-codex-convention -->"
    MARK_E="<!-- END:spec-guard-codex-convention -->"
    OTHER_HOST=Claude
    OTHER_INSTRUCTIONS=CLAUDE.md
    OTHER_MARK_B="<!-- BEGIN:agent-skills-convention -->"
    ;;
esac
STATE=".agent/state.json"

# 标记必须独占一行（与 managed-block.py、phase-guard 相同）；正文里提到标记不算声明块。
has_marker_line() {  # $1=文件 $2=标记
  grep -Eq "^[[:space:]]*$2[[:space:]]*$" "$1" 2>/dev/null
}

for _chk in "$INSTRUCTIONS" "$THIN_INSTRUCTIONS"; do
  if [ -L "$_chk" ] || { [ -e "$_chk" ] && [ ! -f "$_chk" ]; }; then
    printf '  ❌ %s 是符号链接或非普通文件，拒绝写入；未改动任何文件\n' "$_chk" >&2
    exit 1
  fi
done
HAS_TARGET_MARKER=false
if [ -f "$INSTRUCTIONS" ]; then
  if has_marker_line "$INSTRUCTIONS" "$MARK_B" || has_marker_line "$INSTRUCTIONS" "$MARK_E"; then
    HAS_TARGET_MARKER=true
  fi
fi
HAS_THIN_MARKER=false
if [ -f "$THIN_INSTRUCTIONS" ]; then
  if has_marker_line "$THIN_INSTRUCTIONS" "$THIN_MARK_B" || has_marker_line "$THIN_INSTRUCTIONS" "$THIN_MARK_E"; then
    HAS_THIN_MARKER=true
  fi
fi

# 任何无效的目标声明块都要在 config / state 处理前拒绝，避免半完成状态。
if [ "$HAS_TARGET_MARKER" = true ]; then
  python3 -B "$BLOCK_TOOL" validate "$INSTRUCTIONS" "$MARK_B" "$MARK_E" >/dev/null || exit 1
fi
if [ "$HAS_THIN_MARKER" = true ]; then
  python3 -B "$BLOCK_TOOL" validate "$THIN_INSTRUCTIONS" "$THIN_MARK_B" "$THIN_MARK_E" >/dev/null || exit 1
fi
if [ "$HAS_TARGET_MARKER" != true ] && [ "$HAS_THIN_MARKER" != true ] && [ "$ACCEPT" = true ]; then
  echo "--accept-removals 只在 ${INSTRUCTIONS} 或 ${THIN_INSTRUCTIONS} 有约定块时可用" >&2
  exit 2
fi

CUR_WORKFLOW=""
CONFIG_INVALID=false
if [ -f ".agent/config.json" ] || [ -L ".agent/config.json" ]; then
  CFG_STATUS="$(python3 -B - "$HERE" "$(pwd)" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_config
root = Path(sys.argv[2])
values, problems = project_config.load(root)
if any(p in project_config.STRUCTURAL for p in problems):
    print("INVALID:" + ",".join(problems))
elif "workflow" in values:
    print("WF:" + values["workflow"])
else:
    print("NONE")
PY
)"
  case "$CFG_STATUS" in
    INVALID:*) CONFIG_INVALID=true ;;
    WF:*) CUR_WORKFLOW="${CFG_STATUS#WF:}" ;;
  esac
fi

HAS_ACTIVE_WORKFLOW=false
case "$CUR_WORKFLOW" in
  strict|lite) HAS_ACTIVE_WORKFLOW=true ;;
esac

if [ "$CONFIG_INVALID" = true ]; then
  echo "  ⚠️ .agent/config.json 结构无效，跳过修改 workflow" >&2
fi

act()  { [ "$DRY" = true ] && printf '  [dry-run] %s\n' "$1" || printf '  ✅ %s\n' "$1"; }
skip() { printf '  ⏭  %s\n' "$1"; }
note() { printf '  ℹ  %s\n' "$1"; }

echo "═══ 移除 spec-guard 约定 ═══"
echo "  作用目录: ${ROOT}"

DID=0
OTHER_ACTIVE=false
if [ -f "$OTHER_INSTRUCTIONS" ] && has_marker_line "$OTHER_INSTRUCTIONS" "$OTHER_MARK_B"; then
  OTHER_ACTIVE=true
fi

# 前置全量检查：预览和正式执行共用 `.agent` 目录类型与状态冲突校验。
if [ "$KEEP" != true ] && [ "$OTHER_ACTIVE" != true ]; then
  if ! python3 -B - "$HERE" "$(pwd)" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import project_config
ok, _ = project_config.verify_agent_dir(Path(sys.argv[2]), require_exists=False)
raise SystemExit(0 if ok else 1)
PY
  then
    printf '  ❌ .agent 是符号链接或非目录；未改动任何文件\n' >&2
    exit 1
  fi
  if [ "$HAS_ACTIVE_WORKFLOW" = true ]; then
    if [ -L ".agent/config.json" ] || [ ! -w ".agent" ] || [ ! -w ".agent/config.json" ]; then
      printf '  ❌ .agent/config.json 不可写或是符号链接；未改动任何文件\n' >&2
      exit 1
    fi
  elif [ "$CUR_WORKFLOW" != off ] && [ -f "$STATE" ]; then
    if [ -e "${STATE}.disabled" ] || [ -L "${STATE}.disabled" ]; then
      printf '  ❌ %s 与 %s.disabled 并存；请先人工核对，未改动任何文件\n' "$STATE" "$STATE" >&2
      exit 1
    fi
  fi
fi

BACKUP_DIR=""
RB_FAILED=false
cleanup_backup() {
  [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ] || return 0
  if [ -f "$BACKUP_DIR/tx_clean" ]; then
    rm -rf "$BACKUP_DIR" 2>/dev/null || true
  else
    RB_FAILED=true
    printf '  ⚠️ 备份目录已保留以便人工恢复: %s\n' "$BACKUP_DIR" >&2
  fi
}

if [ "$DRY" = true ]; then
  # ── 1a. 指令文件的历史声明块（dry-run） ──
  if [ "$HAS_TARGET_MARKER" = true ]; then
    N=$(python3 -B "$BLOCK_TOOL" validate "$INSTRUCTIONS" "$MARK_B" "$MARK_E") || exit 1
    PREVIEW="$(python3 -B "$BLOCK_TOOL" remove "$INSTRUCTIONS" "$MARK_B" "$MARK_E" --known "$TEMPLATE" --known "$RULE" --known "$THIN_TEMPLATE" --dry-run)" || exit 1
    act "${INSTRUCTIONS} 声明块将移除（${N} 行，标记外正文不动，并回收安装时追加的边界分隔空行）"
    printf '%s\n' "$PREVIEW" | sed 's/^/    /'
    DID=1
  else
    skip "${INSTRUCTIONS} 里没有声明块"
  fi

  # ── 1b. AGENTS.md 瘦指针块（dry-run） ──
  if [ "$HAS_THIN_MARKER" = true ]; then
    N=$(python3 -B "$BLOCK_TOOL" validate "$THIN_INSTRUCTIONS" "$THIN_MARK_B" "$THIN_MARK_E") || exit 1
    PREVIEW="$(python3 -B "$BLOCK_TOOL" remove "$THIN_INSTRUCTIONS" "$THIN_MARK_B" "$THIN_MARK_E" --known "$THIN_TEMPLATE" --dry-run)" || exit 1
    act "${THIN_INSTRUCTIONS} 瘦指针块将移除（${N} 行，标记外正文不动，并回收安装时追加的边界分隔空行）"
    printf '%s\n' "$PREVIEW" | sed 's/^/    /'
    DID=1
  fi

  # ── 2. 停用激活信号（dry-run） ──
  if [ "$HAS_ACTIVE_WORKFLOW" = true ]; then
    if [ "$KEEP" = true ]; then
      note "保留 .agent/config.json workflow=${CUR_WORKFLOW}（--keep-state）—— **hook 仍会激活**"
    elif [ "$OTHER_ACTIVE" = true ]; then
      note "保留 .agent/config.json workflow=${CUR_WORKFLOW}—— ${OTHER_HOST} 声明块仍在，host 继续激活"
    else
      act ".agent/config.json workflow (${CUR_WORKFLOW}) → off（hook 就此停用，spec/tasks 与 state.json 保留）"
      DID=1
    fi
  elif [ "$CUR_WORKFLOW" = off ]; then
    skip ".agent/config.json workflow 已是 off"
  elif [ -L "${STATE}" ] || { [ -e "${STATE}" ] && [ ! -f "${STATE}" ]; }; then
    if [ "${KEEP}" != true ] && [ "$OTHER_ACTIVE" != true ]; then
      printf '  ❌ %s 是符号链接或非普通文件；未改动任何文件\n' "${STATE}" >&2
      exit 1
    fi
  elif [ -f "${STATE}" ]; then
    if [ "${KEEP}" = true ]; then
      note "保留 ${STATE}（--keep-state）—— **hook 仍会激活**，项目变成零足迹模式"
    elif [ "$OTHER_ACTIVE" = true ]; then
      note "保留 ${STATE}—— ${OTHER_HOST} 声明块仍在，host 继续激活"
    else
      act "${STATE} → ${STATE}.disabled（hook 就此停用，模块状态保留）"
      DID=1
    fi
  else
    skip "没有 ${STATE}"
  fi

  echo ""
  if [ "${DID}" -eq 0 ]; then
    if [ "$HAS_ACTIVE_WORKFLOW" = true ] && [ "$KEEP" = true ]; then
      echo "本项目当前仍以纯配置模式启用（workflow=${CUR_WORKFLOW}，因 --keep-state 保留，未改动任何文件）。"
      exit 0
    fi
    echo "本项目没有启用 spec-guard 约定，什么都没做。"
    exit 2
  fi
else
  BACKUP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/spec-guard-bak-XXXXXX")" || { printf '  ❌ 无法创建备份目录，未改动任何文件\n' >&2; exit 1; }
  trap cleanup_backup EXIT
  python3 -B - "$HERE" "$BLOCK_TOOL" "$(pwd)" "$BACKUP_DIR" \
    "$INSTRUCTIONS" "$MARK_B" "$MARK_E" "$TEMPLATE" "$RULE" "$THIN_TEMPLATE" \
    "$THIN_INSTRUCTIONS" "$THIN_MARK_B" "$THIN_MARK_E" \
    "$OTHER_INSTRUCTIONS" "$OTHER_MARK_B" "$OTHER_HOST" "$KEEP" "$ACCEPT" \
    "${CLAUDE_PLUGIN_ROOT:-}" <<'PY'
from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import project_config
import project_link

spec = importlib.util.spec_from_file_location("managed_block", Path(sys.argv[2]))
if spec is None or spec.loader is None:
    raise SystemExit(1)
managed_block = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed_block)

root = Path(sys.argv[3])
bak = Path(sys.argv[4])
instr, mark_b, mark_e, tpl_p, rule_p, thin_tpl_p = sys.argv[5:11]
thin_instr, thin_b, thin_e = sys.argv[11:14]
other_instr, other_b, other_host = sys.argv[14:17]
keep, accept = sys.argv[17] == "true", sys.argv[18] == "true"
plugin_root = sys.argv[19]

tx = project_config.ProjectTransaction(root, bak)


def act(msg):
    print(f"  ✅ {msg}")


def skip(msg):
    print(f"  ⏭ {msg}")


def note(msg):
    print(f"  ℹ  {msg}")


def _abort_with_rollback(msg: str) -> None:
    ok, errs = tx.rollback()
    if ok:
        print(f"  ❌ {msg}，已恢复原文件", file=sys.stderr)
    else:
        for err in errs:
            print(f"  ⚠️ 回滚跳过或失败：{err}，保留当前文件与备份", file=sys.stderr)
        print(f"  ❌ {msg}；回滚不完整，备份已保留以便人工恢复", file=sys.stderr)
    raise SystemExit(1)


def _probe_marker_locked(path: Path, *markers: str) -> str:
    raw, state, _id, _mode = project_config.read_file_snapshot(path, max_bytes=None, root=root)
    if state == "invalid":
        return "invalid"
    if state != "present" or raw is None:
        return "absent"
    text = raw.decode("utf-8", errors="replace")
    pat = re.compile(r"^\s*(?:" + "|".join(re.escape(m) for m in markers) + r")\s*$", re.M)
    return "present" if pat.search(text) else "absent"


with project_config.project_write_lock(root):
    target_probe = _probe_marker_locked(root / instr, mark_b, mark_e)
    if target_probe == "invalid":
        print(f"  ❌ {instr} 是符号链接或非普通文件，拒绝写入；未改动任何文件", file=sys.stderr)
        (bak / "tx_clean").touch()
        raise SystemExit(1)
    has_target = target_probe == "present"
    thin_probe = _probe_marker_locked(root / thin_instr, thin_b, thin_e)
    if thin_probe == "invalid":
        print(f"  ❌ {thin_instr} 是符号链接或非普通文件，拒绝写入；未改动任何文件", file=sys.stderr)
        (bak / "tx_clean").touch()
        raise SystemExit(1)
    has_thin = thin_probe == "present"
    if not has_target and not has_thin and accept:
        print(f"--accept-removals 只在 {instr} 或 {thin_instr} 有约定块时可用", file=sys.stderr)
        (bak / "tx_clean").touch()
        raise SystemExit(2)

    other_active = _probe_marker_locked(root / other_instr, other_b) == "present"
    values, problems, rest, cfg_raw, cfg_id, cfg_mode, cfg_existed = project_config.read_config_snapshot(root)
    cfg_structural = any(p in project_config.STRUCTURAL for p in problems)
    cur_wf = values.get("workflow") if (cfg_existed and not cfg_structural and isinstance(values.get("workflow"), str)) else ""
    has_active_wf = cur_wf in ("strict", "lite")

    if not keep and not other_active:
        ok_agent, _ = project_config.verify_agent_dir(root, require_exists=False)
        if not ok_agent:
            print("  ❌ .agent 是符号链接或非目录；未改动任何文件", file=sys.stderr)
            (bak / "tx_clean").touch()
            raise SystemExit(1)

    # Group block removals by target file path (fixes codex/agy coexistence of legacy + thin pointer in AGENTS.md).
    specs_by_file = OrderedDict()
    if has_target:
        specs_by_file.setdefault(instr, []).append({
            "kind": "声明块", "begin": mark_b, "end": mark_e, "known": [tpl_p, rule_p, thin_tpl_p], "label": instr
        })
    if has_thin:
        specs_by_file.setdefault(thin_instr, []).append({
            "kind": "瘦指针块", "begin": thin_b, "end": thin_e, "known": [thin_tpl_p], "label": thin_instr
        })

    md_plans = []
    for rel_md, specs in specs_by_file.items():
        md_path = root / rel_md
        raw, state, identity, mode = project_config.read_file_snapshot(md_path, max_bytes=None, root=root)
        if state != "present" or raw is None or identity is None or mode is None:
            print(f"  ❌ 无法备份 {rel_md}（缺失、非普通文件或符号链接），未改动任何文件", file=sys.stderr)
            (bak / "tx_clean").touch()
            raise SystemExit(1)
        try:
            cur_text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            print(f"  ❌ 无法解码 {rel_md}：{exc}", file=sys.stderr)
            (bak / "tx_clean").touch()
            raise SystemExit(1)
        cur_lines = io.StringIO(cur_text, newline="").readlines()
        notices = []
        for sp in specs:
            try:
                plan = managed_block.plan_remove_lines(cur_lines, sp["begin"], sp["end"], sp["known"], error_cls=managed_block.BlockError)
            except Exception as exc:
                print(f"声明块无效：{exc}", file=sys.stderr)
                (bak / "tx_clean").touch()
                raise SystemExit(1)
            if plan["needs_accept"] and not accept:
                print(
                    "these lines are not in the template and would be removed; move them into the local section "
                    "(%s ... %s) or re-run with --accept-removals:" % (managed_block.LOCAL_BEGIN, managed_block.LOCAL_END),
                    file=sys.stderr,
                )
                for ln in plan["needs_accept"]:
                    print("  - %s" % ln, file=sys.stderr)
                print(f"  ❌ {rel_md} 未改动，其他文件也未改动", file=sys.stderr)
                (bak / "tx_clean").touch()
                raise SystemExit(1)
            notices.append((sp["label"], sp["kind"], plan["removed_count"], plan["kept_local_lines"]))
            cur_text = plan["output_text"]
            cur_lines = io.StringIO(cur_text, newline="").readlines()
        md_plans.append({"path": md_path, "rel": rel_md, "raw": raw, "id": identity, "mode": mode, "out": cur_text, "notices": notices})

    # Plan config/state deactivation strictly from locked snapshots.
    cfg_plan = None
    state_move_plan = None
    if not keep and not other_active:
        if has_active_wf:
            updated = dict(values)
            updated["workflow"] = "off"
            rest.pop("workflow", None)
            after_cfg = project_config.render(updated, rest)
            cfg_plan = {"raw": cfg_raw, "id": cfg_id, "mode": cfg_mode, "after": after_cfg, "updated": updated, "rest": rest, "cur": cur_wf}
        elif cur_wf != "off":
            st_raw, st_state, st_id, _ = project_config.read_file_snapshot(root / ".agent" / "state.json", max_bytes=None, root=root)
            if st_state == "invalid":
                print("  ❌ .agent/state.json 是符号链接或非普通文件；未改动任何文件", file=sys.stderr)
                (bak / "tx_clean").touch()
                raise SystemExit(1)
            if st_state == "present" and st_raw is not None and st_id is not None:
                _, dis_state, _, _ = project_config.read_file_snapshot(root / ".agent" / "state.json.disabled", max_bytes=None, root=root)
                if dis_state != "absent":
                    print("  ❌ .agent/state.json 与 .agent/state.json.disabled 并存；请先人工核对，未改动任何文件", file=sys.stderr)
                    (bak / "tx_clean").touch()
                    raise SystemExit(1)
                state_move_plan = {"raw": st_raw, "id": st_id}

    did = 0
    try:
        for mp in md_plans:
            tx.commit_write(mp["path"], mp["out"], True, mp["raw"], mp["id"], mp["mode"])
            for label, kind, rcount, kcount in mp["notices"]:
                act(f"{label} {kind}已移除（{rcount} 行，标记外正文不动，回收安装时追加的单个边界分隔空行；原文件若无末尾换行，拆除后保留规范的末尾换行）")
                if kcount > 0:
                    note(f"本地段 {kcount} 行留在原位置（本地段标记已去掉）")
            did = 1
        if not has_target:
            skip(f"{instr} 里没有声明块")

        if has_active_wf or cfg_plan is not None:
            if keep:
                note(f"保留 .agent/config.json workflow={cur_wf}（--keep-state）—— **hook 仍会激活**")
            elif other_active:
                note(f"保留 .agent/config.json workflow={cur_wf}—— {other_host} 声明块仍在，host 继续激活")
            elif cfg_plan is not None:
                _written, written_cfg_id = tx.commit_write(
                    root / project_config.RELATIVE_PATH, cfg_plan["after"], True, cfg_plan["raw"], cfg_plan["id"], cfg_plan["mode"]
                )
                rb_vals, rb_probs, rb_rest, _rb_raw, rb_id, _rb_mode, rb_existed = project_config.read_config_snapshot(root)
                if (
                    not rb_existed
                    or rb_id != written_cfg_id
                    or any(p in project_config.STRUCTURAL for p in rb_probs)
                    or rb_vals != cfg_plan["updated"]
                    or rb_rest != cfg_plan["rest"]
                ):
                    raise RuntimeError(".agent/config.json readback mismatch")
                act(f".agent/config.json workflow ({cfg_plan['cur']}) → off（hook 就此停用，spec/tasks 与 state.json 保留）")
                did = 1
        elif cur_wf == "off":
            skip(".agent/config.json workflow 已是 off")
        elif (root / ".agent" / "state.json").is_file():
            if keep:
                note("保留 .agent/state.json（--keep-state）—— **hook 仍会激活**，项目变成零足迹模式")
            elif other_active:
                note(f"保留 .agent/state.json—— {other_host} 声明块仍在，host 继续激活")
            elif state_move_plan is not None:
                tx.commit_move(root / ".agent" / "state.json", root / ".agent" / "state.json.disabled", state_move_plan["raw"], state_move_plan["id"])
                act(".agent/state.json → .agent/state.json.disabled（hook 就此停用，模块状态保留）")
                did = 1
        else:
            skip("没有 .agent/state.json")

        print("")
        if did == 0:
            tx.mark_clean()
            if has_active_wf and keep:
                print(f"本项目当前仍以纯配置模式启用（workflow={cur_wf}，因 --keep-state 保留，未改动任何文件）。")
                (bak / "skip_footer").touch()
                raise SystemExit(0)
            print("本项目没有启用 spec-guard 约定，什么都没做。")
            raise SystemExit(2)

        if not keep and not other_active:
            hk = Path(plugin_root) / "hooks" / "phase-guard.sh" if plugin_root else Path(sys.argv[1]) / "phase-guard.sh"
            if not hk.is_file():
                hk = Path(sys.argv[1]) / "phase-guard.sh"
            if not hk.is_file():
                _abort_with_rollback(f"找不到 phase-guard.sh，无法验证 hook 已停用：{hk}")
            env = dict(os.environ)
            env["SPEC_GUARD_SKILL_BRIDGE"] = "off"
            env["CLAUDE_PROJECT_DIR"] = str(root)
            chk = subprocess.run(["bash", str(hk)], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env)
            out_chk = (chk.stdout + chk.stderr).strip()
            linked_ok = False
            if (root / ".agent" / "spec-guard-link.json").is_file() and chk.returncode == 0:
                self_off = not project_link.enabled(root)
                try:
                    add_ctx = json.loads(chk.stdout or "{}").get("hookSpecificOutput", {}).get("additionalContext", "")
                except ValueError:
                    add_ctx = ""
                if self_off and any(tok in add_ctx for tok in ("Linked project:", "关联项目:", "spec-guard-link.json", "link-project")):
                    linked_ok = True
            if chk.returncode == 0 and not out_chk:
                print("  ✅ 已验证：hook 不再注入任何内容")
            elif chk.returncode == 0 and linked_ok:
                print("  ✅ 已验证：本目录自身约定已停用（当前目录存在 .agent/spec-guard-link.json，hook 仍按指向注入目标项目状态或指向诊断）")
            else:
                if out_chk:
                    print(out_chk, file=sys.stderr)
                _abort_with_rollback(f"hook 仍在注入或执行失败（exit={chk.returncode}）—— 检查是否还有别的激活信号")
        elif other_active:
            note(f"{other_host} 声明块仍在，hook 继续激活")
        tx.mark_clean()
    except SystemExit:
        raise
    except Exception as exc:
        _abort_with_rollback(str(exc))
PY
  TX_RC=$?
  [ "$TX_RC" -eq 0 ] || exit "$TX_RC"
  [ ! -f "$BACKUP_DIR/skip_footer" ] || exit 0
fi

cat <<'EOF'

以下内容**保留**，确认不需要后自行删除：
  spec/                     你的能力图和模块规格
  tasks/                    你的计划文档
  .agent/state.json         模块状态与 activeModule（纯配置模式保留原名；历史块模式停用为 state.json.disabled）

远端 Issue 与本地事项账本不受影响。
插件本身仍然装着。要完全卸载：/plugin uninstall spec-guard
EOF
