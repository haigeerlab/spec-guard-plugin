"""Shared read-only project, milestone and final hints and optional harness/TEST-PLAN probes.

Extracted from `lite_cli.py` and `module_stage.py` to keep hook modules concise.
Uses Python 3.9+ standard library only and never writes to the workspace.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_TEST_PLAN_ENTRY_ID_RE = re.compile(r"^(?:(?:FN|SC|IX|TP|SEC|REL)-[A-Z0-9-]+|S\d+)$")
_TEST_PLAN_STATUS_HEADERS = frozenset({"status", "状态", "结果状态"})
_TRAILING_PAREN_RE = re.compile(r"\s*[（(][^）)]*[）)]\s*$")
_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")


def probe_harness_manifest(root: Path) -> dict | None:
    manifest_path = root / ".harness" / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"present": True, "valid": False, "deferredGates": [], "gatesByStage": {}}
    if not isinstance(data, dict):
        return {"present": True, "valid": False, "deferredGates": [], "gatesByStage": {}}
    gates = data.get("gates") if isinstance(data.get("gates"), dict) else {}
    deferred = []
    by_stage = {"module": [], "milestone": [], "final": []}
    for name, spec in gates.items():
        if not isinstance(spec, dict):
            continue
        stage = spec.get("stage", "module")
        if stage in by_stage:
            by_stage[stage].append(name)
        if spec.get("status") == "deferred":
            deferred.append(name)
    return {
        "present": True,
        "valid": True,
        "deferredGates": sorted(deferred),
        "gatesByStage": {k: sorted(v) for k, v in by_stage.items()},
    }


def probe_test_plan(root: Path) -> dict | None:
    plan_path = root / "docs" / "TEST-PLAN.md"
    if not plan_path.is_file():
        return None
    try:
        text = plan_path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return {"present": True, "readable": False, "pending": 0, "fail": 0, "blocked": 0}
    in_fence = False
    in_table = False
    status_col = None
    counts = {"pending": 0, "fail": 0, "blocked": 0}
    for raw_line in text.splitlines():
        if _FENCE_RE.match(raw_line):
            in_fence = not in_fence
            in_table = False
            status_col = None
            continue
        if in_fence:
            continue
        stripped = raw_line.strip()
        if not stripped.startswith("|"):
            in_table = False
            status_col = None
            continue
        inner = stripped[1:-1] if stripped.endswith("|") else stripped[1:]
        cells = [cell.strip() for cell in inner.split("|")]
        if all(cell and set(cell) <= set("-: ") for cell in cells):
            continue
        if not in_table:
            in_table = True
            status_col = None
            for idx, header in enumerate(cells):
                cleaned = _TRAILING_PAREN_RE.sub("", header.strip("`* ").lower()).strip()
                if cleaned in _TEST_PLAN_STATUS_HEADERS:
                    status_col = idx
                    break
            continue
        if status_col is None or not cells or status_col >= len(cells):
            continue
        entry_id = cells[0].strip("` ").strip()
        if not _TEST_PLAN_ENTRY_ID_RE.fullmatch(entry_id):
            continue
        st = cells[status_col].strip("` ").upper()
        if st == "PENDING":
            counts["pending"] += 1
        elif st == "FAIL":
            counts["fail"] += 1
        elif st == "BLOCKED":
            counts["blocked"] += 1
    return {"present": True, "readable": True, **counts}


def scope_modules(status: dict, target_module: str | None, scope: str) -> list[str]:
    all_mods = status.get("modules", [])
    if scope == "final":
        return [m["id"] for m in all_mods]
    if scope == "milestone" and target_module:
        target = next((m for m in all_mods if m["id"] == target_module), None)
        ms = target.get("milestone") if target else None
        if ms:
            return [m["id"] for m in all_mods if m.get("milestone") == ms]
    return [target_module] if target_module else []


def project_stage(states: list, active: str | None, passed: set | None = None) -> tuple:
    """Project-level stage: (stage, current, source, pending)."""
    by_id = {state["id"]: state for state in states}
    # Only the hint caller supplies map status. Keep file-based projections unchanged.
    pending = next((s for s in states if s["stage"] != "DONE"
                    and (passed is None or s["id"] not in passed)), None)
    if passed is not None:
        pending = next((s for s in states if s["open"]), pending)
    if active and active in by_id:
        current, source = by_id[active], "activeModule"
    else:
        current, source = pending, "next in Build order"
    if pending is None:
        if current and current["stage"] != "DONE":
            return current["stage"], current, source, current
        return "DONE", current, source, None
    return ("MODULE_DONE" if current["stage"] == "DONE" else current["stage"]), current, source, pending


def _map_only_hint(zh: bool, lite: bool, plan_mode: bool, notes: list) -> str:
    """First-module guidance after validating the map and checking for existing work."""
    if plan_mode:
        step = (
            "当前处于只读 Plan Mode：先完成需求调研与方案定稿并交用户确认（切勿在 Plan Mode 内强写仓库文件）；"
            "退出 Plan Mode 后的第一步再落盘能力图或模块 Spec。" if zh else
            "Currently in read-only Plan Mode: complete discovery and finalize the plan for user approval "
            "without writing repo files; write the capability map or first module spec as the first step after exiting Plan Mode."
        )
    elif lite:
        step = ("先跟用户确认第一个模块的需求，再在 `spec/` 下写第一份模块 Spec（workflow=lite：写完即可推进，不停下交审）。"
                if zh else "confirm the first module requirement, then write the first module spec under `spec/` "
                "(workflow=lite: proceed without review stop).")
    else:
        step = ("先跟用户确认第一个模块的需求已说完，再在 `spec/` 下写第一份模块 Spec 并交审。" if zh else
                "confirm with the user that the first module's requirement is complete, then write the first "
                "reviewed module spec under `spec/`.")
    header = ("当前阶段: **MAP_ONLY**\n\n- 能力图: 已有\n- 模块 Spec: 没有" if zh else
              "Current stage: **MAP_ONLY**\n\n- Capability map: present\n- Module specs: absent")
    return "\n".join([header, *notes]) + ("\n\n建议下一步: " if zh else "\n\nSuggested next step: ") + step


def initial_hint(states: list, passed: set, has_status: bool, active: dict | None,
                 zh: bool, lite: bool, plan_mode: bool, notes: list) -> tuple | None:
    """Add a conflict note for live work or return a project-only hint without changing artifact stages."""
    conflict = next((s for s in states if s["open"] and s["id"] in passed), None)
    if conflict:
        notes.append((
            "- 状态冲突：`%s` 标记为 PASS，但仍有未勾选项，保留现有待办。" if zh else
            "- Status conflict: `%s` is marked PASS but still has unchecked items. Keep the open work."
        ) % conflict["id"])
    if any(s["open"] for s in states) or all(s["stage"] == "DONE" for s in states):
        return None
    no_tasks = not any(s["plan"] or s["todo"] for s in states)
    has_specs = any(s["spec"] for s in states)
    if no_tasks and not has_specs and not passed and (not active or active is states[0]):
        return "MAP_ONLY", _map_only_hint(zh, lite, plan_mode, notes)
    if active and active["stage"] != "DONE":
        return None
    if len(passed) == len(states):
        label = "无活跃模块任务" if zh else "No active module tasks"
        message = ("能力图中 %d 个模块均已标记 PASS。" if zh else
                   "All %d modules are marked PASS in the capability map.") % len(states)
    elif has_specs and no_tasks and not has_status:
        label = "未定位到活跃任务" if zh else "No active task identified"
        message = ("已发现能力图和模块 Spec。如需继续建设，请指定目标模块。" if zh else
                   "Capability map and module specs found. Select a module to continue.")
    else:
        return None
    header = ("当前阶段: " if zh else "Current stage: ") + label
    return label, "\n".join([header, "", message, *notes])


def done_notes(
    states: list,
    rows_by_id: dict,
    has_status_col: bool,
    has_harness: bool,
    has_test_plan: bool,
    zh: bool,
    safe_fragment,
) -> tuple[tuple[str, ...], list[str]]:
    drifted_status = tuple(
        s["id"] for s in states
        if has_status_col and (rows_by_id[s["id"]].status or "").upper() != "PASS"
    )
    notes: list[str] = []
    if drifted_status:
        notes.append((
            "- 能力图 Status 同步提醒: 模块 %s 已完成但 Status 列尚非 PASS（如联用 arch-harness 请更新，确保门禁晋级正常触发）。"
            if zh else
            "- Status sync hint: completed module(s) %s are not yet marked PASS in the capability map "
            "(update Status so arch-harness gate promotion triggers)."
        ) % ", ".join("`%s`" % safe_fragment(m) for m in drifted_status[:5]))
    if has_harness or has_test_plan:
        final_action = (
            "运行 `arch-harness check --stage final`" if zh else "run `arch-harness check --stage final`"
        ) if has_harness else (
            "核销 `docs/TEST-PLAN.md`" if zh else "verify `docs/TEST-PLAN.md`"
        )
        notes.append((
            "- 全软件终验（MS-Final）: 交付前请%s，核销全量功能/场景测试零 PENDING/FAIL 并附截图（核心主链路按需录屏，本地可加 `--verify-evidence`），完成异厂商红线终检。"
            if zh else
            "- Final acceptance (MS-Final): %s before delivery, verify zero PENDING/FAIL in functional/scenario "
            "tests with screenshots (video on demand; add `--verify-evidence` locally), and complete redline review."
        ) % final_action)
    else:
        notes.append(
            "- 全软件终验（MS-Final）: 交付前请完成全量功能/场景验收并附实证（涉及 UI 附实拍截图，核心主链路按需录屏）与红线终检。"
            if zh else
            "- Final acceptance (MS-Final): complete end-to-end functional/scenario checks with evidence "
            "(UI screenshots, video on demand) and redline review before delivery."
        )
    return drifted_status, notes


def module_done_notes(
    module: str,
    states: list,
    rows_by_id: dict,
    has_status_col: bool,
    has_harness: bool,
    zh: bool,
    safe_fragment,
) -> tuple[str | None, bool, list[str]]:
    closed_milestone = None
    drifted_current = False
    notes: list[str] = []
    cur_row = rows_by_id.get(module)
    if cur_row is not None and has_status_col and (cur_row.status or "").upper() != "PASS":
        drifted_current = True
        notes.append((
            "- 能力图 Status 同步提醒: 模块 `%s` 已完成但 Status 列尚非 PASS（如联用 arch-harness 请更新，确保门禁晋级正常触发）。"
            if zh else
            "- Status sync hint: completed module `%s` is not yet marked PASS in the capability map "
            "(update Status so arch-harness gate promotion triggers)."
        ) % safe_fragment(module))
    if cur_row is not None and cur_row.milestone:
        ms_modules = [s for s in states if rows_by_id[s["id"]].milestone == cur_row.milestone]
        if ms_modules and all(s["stage"] == "DONE" for s in ms_modules):
            closed_milestone = cur_row.milestone
            ms_action = (
                "运行 `arch-harness check --stage milestone`" if zh else "run `arch-harness check --stage milestone`"
            ) if has_harness else (
                "核销 `docs/TEST-PLAN.md`" if zh else "verify `docs/TEST-PLAN.md`"
            )
            notes.append((
                "- 里程碑收口提醒（`%s`）: 该里程碑全部模块已完成，进入下一里程碑前请%s，完成跨模块功能/场景验收并附 UI 截图（如涉界面）。"
                if zh else
                "- Milestone closeout (%s): all modules in this milestone are done; %s for cross-module "
                "functional/scenario checks and UI screenshots before starting the next milestone."
            ) % (safe_fragment(closed_milestone), ms_action))
    return closed_milestone, drifted_current, notes
