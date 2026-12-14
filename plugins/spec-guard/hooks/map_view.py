#!/usr/bin/env python3
"""Read-only module progress table for one project, as a table or as JSON (map-view).

Every fact comes from files spec-guard already owns -- the capability map, each module's
Spec / Plan / todo, `.agent/state.json` -- plus local git refs.  Stages, progress, suspension,
review markers and the next gate are taken from `module_stage`; this script only maps them to
six display states, follows the dependency graph, and renders.  It never writes, never fetches.

Exit codes: 0 ok, 2 usage, 3 no capability map, 4 map or module file unreadable.
The JSON contract (schemaVersion 1) is specified in spec/map-view.md; fields added since interface 1.15 (important,
designApproval, requirementReview, skillLog and the rest) are described in interface.json only, which wins.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from capability_map import MapError, parse_map
from module_stage import (SUSPEND_MARKER, UNCHECKED, _git, acceptance_record, active_module, codex_round_records, codex_route, effective_review, effective_tier, external_review_state, flow_marker, important,
                          design_approval, file_review_state, module_state, requirement_confirm, requirement_review,
                          skill_log,
                          gate_checkpoints, milestone_blocking, next_gate, overall_design, project_stage, release_preauth,
                          unmerged_commits)
from checkout_role import MARKER, read_marker
from module_scope import Scope, ScopeError, overlap, parse as parse_scope
from project_config import (ITEMS as TAKEOVER_ITEMS, SCOPE_PROJECT, load as load_config, module_concurrency,
                            module_preset, module_takeovers, summary as config_summary, takeover_wider)
import usage_draft

SCHEMA_VERSION = 1
REASON_LINE = re.compile(r"^<!-- spec-guard: suspended-reason: (.*) -->$")
STATUSES = ("done", "in_progress", "suspended", "blocked", "ready", "not_ready")
ICONS = {"done": "✅", "in_progress": "🔨", "suspended": "⏸", "blocked": "⛔", "ready": "🟢", "not_ready": "○"}
AWAITING = ("pending", "revised", "invalid")
# interface.json mapView.values.reviewApprovedBy (codex-approval, interface 1.15); null is written as JSON null.
APPROVED_BY = ("user", "codex", "auto", "null")  # auto: since 1.21 (plan-auto-approve)
# interface.json mapView.values.codexRoute (codex-route-guard, interface 1.16); null is written as JSON null.
CODEX_ROUTE = ("null", "takeover", "important", "pre-declared", "requirement", "auto")  # requirement: 1.19; auto: 1.21
REVIEW_WORDS = {"approved": "✔", "codex-approved": "Codex ✔", "pending": "待批准", "revised": "改过待重审", "invalid": "标记无效",
                "none": "无标记"}
REQUIREMENT_WORDS = {"confirmed": "✔", "pending": "待确认", "revised": "改过待重新确认", "invalid": "标记无效"}
RESPONSIBILITY_LIMIT = 40
CHECKED_LINE = re.compile(r"^\s*[-*+]\s+\[[xX]\]")
DIFF_FILE = re.compile(r"^diff --git a/\S+ b/tasks/([^/\s]+)/todo\.md$")
TODO_PATH = re.compile(r"^tasks/([^/\s]+)/todo\.md$")
SPEC_PATH = re.compile(r"^spec/([^/\s]+)\.md$")
COMMIT_SEP = "\x1e"
PROGRESS_FIELDS = ("uncommittedTicks", "startedAt", "head.committedAt", "reviewCadence", "gates")  # interface.json progressFacts
DEFERRAL_FIELDS = ("deferred", "deferredTotal")  # interface.json deferral (formal-deferral, interface 1.12)
MILESTONE_FIELDS = ("milestoneStop",)  # interface.json milestoneStop (milestone-stop, interface 1.13)
ACCEPTANCE_FIELDS = ("marker", "sha")  # interface.json mapView.acceptance (codex-final-acceptance, interface 1.15)
# interface.json mapView.reviewRounds (review-rounds-in-map, interface 1.17): the keys of one round entry.
REVIEW_ROUND_FIELDS = ("round", "blocking", "sha256")
# interface.json mapView.designApproval (design-review, interface 1.20): the object and the keys of one round entry.
DESIGN_APPROVAL_FIELDS = ("status", "approvedBy", "reviewerVendor", "sameVendor", "reportSha256", "rounds", "reason",
                          "reasons", "riskList")
DESIGN_ROUND_FIELDS = REVIEW_ROUND_FIELDS + ("vendor", "sameVendor", "reportSha256")
# interface.json mapView.flow (flow-doc-skeletons, interface 1.18): the steps of a flow v2 module before its Plan.
FLOW_STEPS = {"NEEDS_DESIGN": "design", "NEEDS_REGRESSION": "regression"}
# interface.json mapView.takeover (takeover-config, interface 1.15)
# takeover-redefine (interface 1.22): the three items, the deprecated old-flow pair, and why design is forced.
# sg-gate-flow (interface 1.26): the release pre-authorisation and the preset the effective takeover names.
TAKEOVER_FIELDS = (*TAKEOVER_ITEMS, "spec", "plan", "designForcedBy", "source", "widerThanProject", "narrowed",
                   "releasePreauth", "preset")
# takeover-narrow: the record fields /map shows; the caller-written reason stays out of it.
NARROWED_FIELDS = ("from", "source", "at")


class Unreadable(Exception):
    """A file the table depends on cannot be read."""


def suspended_reason(text: str) -> str | None:
    """The reason line right after the suspension marker, or None."""
    lines = [line.strip() for line in text.splitlines()]
    for index, line in enumerate(lines):
        if line == SUSPEND_MARKER and index + 1 < len(lines):
            match = REASON_LINE.match(lines[index + 1])
            return match.group(1) if match else None
    return None


def clean(text: str) -> str:
    """Project text for a table cell: no control characters, no column separators."""
    return "".join(ch for ch in text if unicodedata.category(ch)[0] != "C" and ch != "|").strip()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    except (OSError, UnicodeError) as error:
        raise Unreadable("%s: %s" % (path, error))


def _gates(todo: str) -> dict:
    """map-gate-count: {total, done} of the todo's gate checkpoints, by the same criterion as the next gate."""
    gates = gate_checkpoints(todo)
    return {"total": len(gates), "done": sum(1 for _, _, checked in gates if checked)}


def _review(root: Path, module: str) -> dict:
    spec = file_review_state(root / "spec" / (module + ".md"), "spec")
    plan = file_review_state(root / "tasks" / module / "plan.md", "plan")
    for state, path in ((spec, "spec/%s.md" % module), (plan, "tasks/%s/plan.md" % module)):
        if state == "unreadable":
            raise Unreadable(path)
    return {"spec": spec, "plan": plan}


def _approved_by(root: Path, module: str) -> dict:
    """codex-approval: who approved each file in effect -- user, codex (only where the takeover allows it) or None."""
    review = _review(root, module)
    return {kind: effective_review(root, module, kind, review[kind])[1] for kind in ("spec", "plan")}


def _review_rounds(root: Path, module: str) -> dict:
    """review-rounds-in-map: the Codex round lines of the Spec and the Plan, as facts; a missing file has none."""
    rounds = {}
    for kind, relative in (("spec", "spec/%s.md" % module), ("plan", "tasks/%s/plan.md" % module)):
        path = root / relative
        if not path.is_file():
            rounds[kind] = []
            continue
        try:
            rounds[kind] = codex_round_records(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            raise Unreadable(relative)
    return rounds


def _design_approval(root: Path, module: str) -> dict | None:
    """design-review: module_stage.design_approval with the published keys only; an unreadable design fails the view."""
    path = root / "tasks" / module / "design.md"
    if path.exists():
        try:
            path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            raise Unreadable("tasks/%s/design.md" % module)
    approval = design_approval(root, module)
    return None if approval is None else {key: approval[key] for key in DESIGN_APPROVAL_FIELDS}


def _external_review(root: Path, module: str) -> str:
    # plugin-interface: the same reading as the phase hint's external-review line (delegate-review-hint).
    state = external_review_state(root, module)
    if state is None:
        raise Unreadable("spec/%s.md or tasks/%s/todo.md" % (module, module))
    return state


def _closure(start: str, edges: dict) -> set:
    seen, stack = set(), list(edges.get(start, ()))
    while stack:
        node = stack.pop()
        if node not in seen:
            seen.add(node)
            stack.extend(edges.get(node, ()))
    return seen


def _head(root: Path) -> dict:
    sha = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    if not sha:
        return {"sha": None, "branch": None, "unmerged": None, "unpushed": None, "committedAt": None}
    branch = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD") or None
    merged = unmerged_commits(root)
    unpushed = None
    if branch:
        upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
        count = _git(root, "rev-list", "--count", "@{upstream}..HEAD") if upstream else None
        if upstream and count and count.isdigit():
            unpushed = {"count": int(count), "upstream": upstream}
    return {"sha": sha, "branch": branch,
            "unmerged": {"count": merged[0], "base": merged[1]} if merged else None, "unpushed": unpushed,
            "committedAt": _git(root, "log", "-1", "--format=%cI") or None}


def history(root: Path) -> tuple:
    """(state, ticks, suspended_write) from committed history of tasks/*/todo.md.

    state is `complete`, `shallow` or `unavailable`.  ticks maps a module to [newest, oldest, count]
    over the commits that raised its number of checked items; suspended_write maps it to the
    commit time of the newest commit that touched the suspend marker, or None when that commit
    removed it.  One `git log` for every module; nothing in the working tree is looked at.
    """
    if not _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        return "unavailable", {}, {}
    try:
        done = subprocess.run(["git", "-C", str(root), "log", "--no-color", "--no-renames", "-U0", "-p",
                               "--format=" + COMMIT_SEP + "%H%x00%cI", "--", ":(glob)tasks/*/todo.md"],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return "unavailable", {}, {}
    if done.returncode != 0:
        return "unavailable", {}, {}
    ticks, suspended = {}, {}
    for chunk in done.stdout.split(COMMIT_SEP)[1:]:
        header, _, body = chunk.partition("\n")
        when = header.partition("\x00")[2].strip()
        counts = {}
        module = None
        for line in body.splitlines():
            match = DIFF_FILE.match(line)
            if match:
                module = match.group(1)
                counts.setdefault(module, [0, 0, False, False])
                continue
            if module is None or line.startswith(("+++", "---")) or not line[:1] in ("+", "-"):
                continue
            entry = counts[module]
            added = line[0] == "+"
            text = line[1:]
            if CHECKED_LINE.match(text):
                entry[0 if added else 1] += 1
            if text.strip() == SUSPEND_MARKER:
                entry[2 if added else 3] = True
        for module, (plus, minus, marker_added, marker_removed) in counts.items():
            if plus > minus:
                entry = ticks.setdefault(module, [when, when, 0])
                entry[1] = when  # commits come newest first, so the last one seen is the oldest
                entry[2] += 1
            if module not in suspended and (marker_added or marker_removed):
                suspended[module] = when if marker_added else None
    state = "shallow" if _git(root, "rev-parse", "--is-shallow-repository") == "true" else "complete"
    return state, ticks, suspended


def _version() -> str | None:
    try:
        manifest = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"
        value = json.loads(manifest.read_text(encoding="utf-8")).get("version")
        return value if isinstance(value, str) else None
    except (OSError, ValueError, AttributeError):
        return None


def _title(map_path: Path) -> str | None:
    for line in _read(map_path).splitlines():
        if line.startswith("# "):
            return line[2:].strip() or None
    return None


def _scope(root: Path, module: str) -> dict | None:
    """map-startable: the module's concurrency boundary as JSON, judged only by module_scope.parse."""
    path = root / "spec" / ("%s.md" % module)
    if not path.is_file():
        return None
    try:
        scope = parse_scope(path.read_text(encoding="utf-8"))
    except ScopeError as error:
        return {"error": error.code}
    except (OSError, UnicodeError):
        return {"error": "unreadable"}
    return None if scope is None else {"exclusive": list(scope.exclusive), "shared": list(scope.shared)}


SCAN_BUDGET = 10.0  # seconds for one /map's worktree scan; later worktrees get path, branch and head only


def _worktree_list(root: Path) -> list:
    """`git worktree list --porcelain -z` as dicts; an empty list when git cannot say."""
    try:
        done = subprocess.run(["git", "-C", str(root), "worktree", "list", "--porcelain", "-z"],
                              capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    records, record = [], {}
    for field in done.stdout.split("\0"):
        if not field:
            if record:
                records.append(record)
            record = {}
            continue
        key, _, value = field.partition(" ")
        record[key] = value
    if record:
        records.append(record)
    return records


def _todo_progress(path: Path) -> tuple:
    """(progress, todo state) for another worktree's todo.md."""
    if not os.path.lexists(path):
        return None, "missing"
    try:
        if path.is_symlink() or not path.is_file():
            return None, "unreadable"
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None, "unreadable"
    done = len(re.findall(r"^\s*[-*+]\s+\[[xX]\]", text, re.MULTILINE))
    return {"done": done, "total": done + len(UNCHECKED.findall(text))}, "ok"


def scan_worktrees(root: Path, budget: float = SCAN_BUDGET) -> dict:
    """checkout-role: {module id: worktree entry} for the other worktrees of this project that carry a module role.

    The current checkout's switch authorises reading the other markers; their own configuration is not consulted.
    At most three git calls per worktree; after `budget` seconds only path, branch and head are filled in.
    """
    started = time.monotonic()
    here = root.resolve()
    current_head = _git(root, "rev-parse", "HEAD")
    found = {}
    for record in _worktree_list(root):
        path = Path(record.get("worktree", ""))
        if not record.get("worktree") or "bare" in record or "prunable" in record or not path.is_dir():
            continue
        if path.resolve() == here:
            continue
        raw = _git(path, "rev-parse", "--git-path", MARKER)
        if not raw:
            continue
        kind, module = read_marker(Path(raw) if os.path.isabs(raw) else path / raw)
        if kind != "module":
            continue
        if module in found:
            found[module].setdefault("duplicates", []).append(str(path))
            continue
        branch = record.get("branch")
        entry = {"path": str(path), "branch": branch[len("refs/heads/"):] if branch and branch.startswith("refs/heads/")
                 else branch, "head": record.get("HEAD"), "progress": None, "todo": None, "dirty": None, "merged": None}
        if time.monotonic() - started < budget:
            entry["progress"], entry["todo"] = _todo_progress(path / "tasks" / module / "todo.md")
            status = _git(path, "status", "--porcelain")
            entry["dirty"] = None if status is None else bool(status)
            if entry["head"] and current_head:
                try:
                    done = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", entry["head"], current_head],
                                          capture_output=True, timeout=5)
                    entry["merged"] = {0: True, 1: False}.get(done.returncode)
                except (OSError, subprocess.SubprocessError):
                    entry["merged"] = None
        found[module] = entry
    return found


def _concurrency(root: Path, parsed, modules: list) -> dict:
    """The fields map-startable adds when moduleConcurrency is on."""
    worktrees = scan_worktrees(root)
    for m in modules:
        m["scope"] = _scope(root, m["id"])
        m["worktree"] = worktrees.get(m["id"])
    open_ = [m for m in modules if m["status"] in ("in_progress", "ready")
             and m["scope"] is not None and "error" not in m["scope"]]
    conflicts = []
    for index, first in enumerate(open_):
        for second in open_[index + 1:]:
            paths = overlap(Scope(tuple(first["scope"]["exclusive"]), ()), Scope(tuple(second["scope"]["exclusive"]), ()))
            if paths:
                conflicts.append({"modules": [first["id"], second["id"]], "paths": paths})
    return {
        "moduleConcurrency": "on",
        "buildOrderGroups": parsed.declared_groups,
        "startable": {"modules": [m["id"] for m in modules if m["status"] == "ready"], "conflicts": conflicts},
    }


def progress_facts(root: Path, modules: list) -> tuple:
    """map-progress-facts: ({module: uncommitted ticks}, {module: first commit time of spec/<id>.md}), or (None, None).

    Uncommitted ticks are the checked items of the working-tree todo minus those at HEAD, never below 0; an untracked
    todo counts every checked item.  Three git calls for every module.  Facts only: no threshold, readers judge.
    """
    if not _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        return None, None
    diff = _git(root, "diff", "--no-color", "--no-renames", "--no-ext-diff", "-U0", "HEAD", "--",
                ":(glob)tasks/*/todo.md")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "--", ":(glob)tasks/*/todo.md")
    added = _git(root, "log", "--no-color", "--no-renames", "--diff-filter=A", "--name-only",
                 "--format=@%cI", "--", ":(glob)spec/*.md")  # not COMMIT_SEP: _git strips it as whitespace
    if diff is None or untracked is None or added is None:
        return None, None
    net, module = {}, None
    for line in diff.splitlines():
        match = DIFF_FILE.match(line)
        if match:
            module = match.group(1)
            continue
        if module is None or line.startswith(("+++", "---")) or line[:1] not in ("+", "-"):
            continue
        if CHECKED_LINE.match(line[1:]):
            net[module] = net.get(module, 0) + (1 if line[0] == "+" else -1)
    done = {m["id"]: m["progress"]["done"] for m in modules}
    for line in untracked.splitlines():
        match = TODO_PATH.match(line.strip())
        if match:
            net[match.group(1)] = done.get(match.group(1), 0)
    started, when = {}, None
    for line in added.splitlines():
        if line.startswith("@"):
            when = line[1:].strip()
            continue
        match = SPEC_PATH.match(line.strip())
        if match and when:
            started[match.group(1)] = when  # newest first, so the last one kept is the oldest
    return {key: max(value, 0) for key, value in net.items()}, started


def _milestone_stop(root: Path, modules: list):
    """milestone-stop: usage_draft.stop over this view's statuses; None, the stop, or an error that is never None."""
    try:
        found = usage_draft.stop(str(root), {m["id"] for m in modules if m["status"] == "done"},
                                 {m["id"] for m in modules})
    except Exception as error:  # a failed probe is not "no stop"
        return {"error": "unreadable", "detail": "%s: %s" % (type(error).__name__, error)}
    if found is None:
        return None
    if found["status"] == "unverified":
        return {"error": "unreadable", "detail": found["reason"]}
    # sg-gate-flow (interface 1.26): blocking is false only when every module of the milestone names autopilot.
    return dict({key: found[key] for key in ("file", "milestone", "modules", "usages")},
                blocking=milestone_blocking(root, found["modules"]))


def _review_cadence(root: Path) -> dict:
    # map-progress-facts: the same effective value and source that /spec-guard:config shows.
    item = next(i for i in config_summary(root) if i["key"] == "reviewCadence")
    return {"value": item["value"], "source": item["source"]}


def _effective_takeover(root: Path, module: str, items: dict) -> dict:
    """takeover-redefine (assumption 7): design as in effect.  sg-review-rules (rule 10): nothing forces it any more, so
    designForcedBy is always null (kept for interface compatibility)."""
    return {**items, "designForcedBy": None}


def _narrowed(record):
    """takeover-narrow: where the module's effective takeover was narrowed from, without the reason."""
    return {field: record[field] for field in NARROWED_FIELDS} if record else None


def build(root: Path) -> dict:
    map_path = root / "spec" / "CAPABILITY-MAP.md"
    parsed = parse_map(map_path)
    rows = {row.module_id: row for row in parsed.rows}
    order = list(parsed.order) or [row.module_id for row in parsed.rows]
    states = []
    for module in order:
        try:
            states.append(module_state(root, module))
        except (OSError, UnicodeError) as error:
            raise Unreadable("tasks/%s: %s" % (module, error))
    stage, current, source, _pending = project_stage(states, active_module(root))
    concurrent = module_concurrency(root)
    # startable-current-module: with the switch on, a current module that is only the next one in Build order
    # (no Spec, no Plan, no activeModule) has not been started by anyone, so it stays ready and can be picked.
    claimed = current if current is not None and (source == "activeModule" or not concurrent) else None
    by_id = {state["id"]: state for state in states}
    deps = {module: list(rows[module].depends_on) for module in order}
    dependents = {module: [] for module in order}
    for module in order:
        for dep in deps[module]:
            dependents.setdefault(dep, []).append(module)
    position = {module: index + 1 for index, module in enumerate(order)}

    status = {}
    for module in order:
        state = by_id[module]
        if state["stage"] == "DONE":
            status[module] = "done"
        elif state["suspended"]:
            status[module] = "suspended"
        elif state["spec"] or state["plan"] or (claimed is not None and claimed["id"] == module):
            status[module] = "in_progress"
    for module in order:
        if module in status:
            continue
        upstream = _closure(module, deps)
        if any(status.get(dep) == "suspended" for dep in upstream):
            status[module] = "blocked"
        elif all(status.get(dep) == "done" for dep in deps[module]):
            status[module] = "ready"
        else:
            status[module] = "not_ready"

    project_takeover, takeovers = module_takeovers(root, order)
    config_values = load_config(root)[0]
    narrowings, own = config_values.get("takeoverNarrowed", {}), config_values.get("moduleTakeover", {})
    modules = []
    for module in order:
        state, value = by_id[module], status[module]
        todo_path = root / "tasks" / module / "todo.md"
        todo = _read(todo_path)
        done_items = len(re.findall(r"^\s*[-*+]\s+\[[xX]\]", todo, re.MULTILINE))
        blocks = sorted((m for m in _closure(module, dependents) if status[m] != "done"), key=position.get)
        upstream = _closure(module, deps)
        modules.append({
            "id": module, "position": position[module], "responsibility": rows[module].responsibility or "",
            "dependsOn": deps[module], "status": value,
            "step": (None if value != "in_progress" else
                     "spec" if not state["spec"] else FLOW_STEPS.get(state["stage"])
                     or ("plan" if not state["plan"] else "build")),
            "progress": {"done": done_items, "total": done_items + state["open"]},
            "suspendedReason": suspended_reason(todo) if value == "suspended" else None,
            "blockedOn": (sorted((m for m in upstream if status[m] == "suspended"), key=position.get)
                          if value == "blocked" else []),
            "missingDeps": [d for d in deps[module] if status[d] != "done"] if value == "not_ready" else [],
            "blocks": {"count": len(blocks), "ids": blocks},
            "review": _review(root, module),
            "reviewApprovedBy": _approved_by(root, module),
            "codexRoute": {kind: codex_route(root, module, kind) or None for kind in ("spec", "plan")},
            "reviewRounds": _review_rounds(root, module),
            "tier": effective_tier(root, module)["tier"],
            "requirementConfirm": requirement_confirm(root, module),
            "requirementReview": requirement_review(root, module),
            "skillLog": skill_log(root, module),
            "overallDesign": overall_design(root, module),  # sg-gate-flow (interface 1.26)
            "designApproval": _design_approval(root, module),
            "important": ({"reasons": reasons} if (reasons := important(root, module)) else None),
            # codex-final-acceptance: Codex's final acceptance record (git directory) of a merge=auto module, or null.
            "acceptance": acceptance_record(root, module),
            # verification-criteria (interface 1.24): the recorded pre-merge verification of a flow v2 module, or null.
            "verification": _verification(root, module),
            "externalReview": _external_review(root, module),
            "gates": _gates(todo) if todo_path.is_file() else None,
            "deferred": [{"item": item, "resumeWhen": resume} for item, resume in state["deferred"]],
            "takeover": {**_effective_takeover(root, module, takeovers[module][0]), "source": takeovers[module][1],
                         "widerThanProject": takeover_wider(takeovers[module][0], project_takeover),
                         "narrowed": _narrowed(narrowings.get(module if module in own else SCOPE_PROJECT)),
                         "releasePreauth": release_preauth(root, module), "preset": module_preset(root, module)},
        })

    state, ticks, suspended_write = history(root)
    if state == "unavailable" and _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        print("map-view: 读不出 git 历史，不给勾选与挂起时间。", file=sys.stderr)
    for m in modules:
        newest, oldest, count = ticks.get(m["id"], (None, None, 0))
        m["lastTickAt"] = newest
        m["firstTickAt"] = oldest
        m["tickCommits"] = None if state == "unavailable" else count
        m["suspendedAt"] = suspended_write.get(m["id"]) if m["status"] == "suspended" else None
    uncommitted, started = (None, None) if state == "unavailable" else progress_facts(root, modules)
    for m in modules:
        m["uncommittedTicks"] = None if uncommitted is None else uncommitted.get(m["id"], 0)
        m["startedAt"] = None if started is None else started.get(m["id"])

    suspended = [m for m in modules if m["status"] == "suspended"]
    suspended.sort(key=lambda m: (-m["blocks"]["count"], m["position"]))
    awaiting = [{"id": m["id"], "kind": kind, "review": m["review"][kind]}
                for m in modules for kind in ("spec", "plan")
                if not (kind == "plan" and m["codexRoute"]["plan"] == "auto")  # plan-auto-approve: never waits
                and (m["review"][kind] in AWAITING or (m["review"][kind] == "codex-approved"
                                                     and m["reviewApprovedBy"][kind] is None)
                or (kind == "spec" and (m["requirementConfirm"] or {}).get("status") in ("pending", "revised")))]
    active = current["id"] if current is not None and stage != "DONE" else None
    data = {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "generator": {"name": "spec-guard", "version": _version()},
        "project": {"root": str(root), "title": _title(map_path)},
        "head": _head(root),
        "stage": stage,
        "activeModule": active,
        "nextGate": (next_gate(root, active) or None) if active else None,
        "totals": {key: sum(1 for m in modules if m["status"] == key) for key in STATUSES},
        "bottlenecks": [{"id": m["id"], "suspendedReason": m["suspendedReason"], "blocks": m["blocks"]["ids"]}
                        for m in suspended],
        "awaitingReview": awaiting,
        "modules": modules,
        "history": state,
        "reviewCadence": _review_cadence(root),
        "deferredTotal": sum(len(m["deferred"]) for m in modules),
        "milestoneStop": _milestone_stop(root, modules),
        "usageVerification": _usage_verification(root),
    }
    if concurrent:
        data.update(_concurrency(root, parsed, modules))
    return data


VERIFICATION_FIELDS = ("verdict", "patchId", "notes", "reportSha256", "current")  # interface.json mapView.verification


def _verification(root: Path, module: str) -> dict | None:
    """verification-criteria: null for an old-flow module or without a record."""
    if not flow_marker(root, module)["v2"]:
        return None
    import verification
    return verification.verification_state(root, module)


def _usage_verification(root: Path) -> dict:
    """verification-criteria (Q2 A): {name: record or null} for each spec/usage/<name>.regression.md."""
    import regression_view
    import verification
    folder = root / "spec" / "usage"
    found = {}
    for path in sorted(folder.glob("*.regression.md")) if folder.is_dir() else []:
        name = path.name[: -len(".regression.md")]
        if regression_view.USAGE_NAME.fullmatch(name):
            found[name] = verification.verification_state(root, usage=name)
    return found


def _now() -> datetime:
    fixed = os.environ.get("SPEC_GUARD_MAP_NOW")
    if fixed:
        try:
            return datetime.fromisoformat(fixed)
        except ValueError:
            pass
    return datetime.now().astimezone()


def _elapsed(stamp: str | None, now: datetime) -> str | None:
    """`不到 1 小时`, `N 小时` or `N 天` since a commit time; None when there is no time."""
    if not stamp:
        return None
    try:
        delta = now - datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    if delta < timedelta(hours=1):
        return "不到 1 小时"
    if delta < timedelta(days=1):
        return "%d 小时" % (delta.total_seconds() // 3600)
    return "%d 天" % delta.days


def _suspended_label(m: dict, now: datetime) -> str:
    reason = clean(m["suspendedReason"] or "") or "未记原因"
    since = _elapsed(m.get("suspendedAt"), now)
    return reason + ("，已挂 " + since if since else "")


def _status_cell(m: dict, now: datetime, concurrent: bool = False, head_at: str | None = None) -> str:
    value = m["status"]
    if value == "done":
        return "✅ 已完成（延期 %d）" % len(m["deferred"]) if m["deferred"] else "✅ 已完成"
    if value == "in_progress":
        if m["step"] == "spec":
            return "🔨 写 Spec"
        if m["step"] == "plan":
            return "🔨 写 Plan"
        if m["step"] == "design":
            return "🔨 写技术方案"
        if m["step"] == "regression":
            return "🔨 写回归文档"
        since = _elapsed(m.get("lastTickAt"), now)
        pending = ""
        if m.get("uncommittedTicks"):
            committed = _elapsed(head_at, now)
            pending = "，%d 项勾选未提交%s" % (m["uncommittedTicks"], "（最后一次提交 %s前）" % committed if committed else "")
        return "🔨 进行中 %d/%d%s%s" % (m["progress"]["done"], m["progress"]["total"],
                                      "，上次勾选 %s前" % since if since else "", pending)
    if value == "suspended":
        tail = "，挡住 %d 个" % m["blocks"]["count"] if m["blocks"]["count"] else ""
        return "⏸ 挂起（%s）%s" % (_suspended_label(m, now), tail)
    if value == "blocked":
        return "⛔ 阻塞：等 " + "、".join(m["blockedOn"])
    if value == "ready":
        return "🟢 可以开始 · 可同时开工" if concurrent else "🟢 可以开始"
    return "○ 未就绪：缺 " + "、".join(m["missingDeps"])


def _worktree_suffix(m: dict) -> str:
    """checkout-role: the other worktree's progress for a module, when one carries its role."""
    wt = m.get("worktree")
    if not wt:
        return ""
    progress = wt["progress"]
    parts = [" · worktree %d/%d" % (progress["done"], progress["total"]) if progress else " · worktree 进度未知"]
    if wt["dirty"]:
        parts.append("有未提交改动")
    if wt["merged"] is False:
        parts.append("未合入")
    elif wt["merged"] is None:
        parts.append("合入未知")
    return " ".join(parts)


def _review_cell(root: Path, m: dict) -> str:
    parts = []
    confirm = m.get("requirementConfirm")
    if confirm:  # requirement-confirm-gate: a v2 requirement shows whether the user confirmed it, never a Codex tick
        parts.append("需求 " + REQUIREMENT_WORDS[confirm["status"]])
    elif (root / "spec" / (m["id"] + ".md")).is_file():
        parts.append("Spec " + REVIEW_WORDS[m["review"]["spec"]])
    if (root / "tasks" / m["id"] / "plan.md").is_file():
        parts.append("Plan " + REVIEW_WORDS[m["review"]["plan"]])
    return " ".join(parts) or "—"


def _responsibility(text: str) -> str:
    text = clean(text)
    return text if len(text) <= RESPONSIBILITY_LIMIT else text[:RESPONSIBILITY_LIMIT] + "…"


def _span(group: list) -> str:
    first, last = group[0]["position"], group[-1]["position"]
    return str(first) if first == last else "%d–%d" % (first, last)


def render(data: dict, root: Path, expand_all: bool) -> str:
    modules = data["modules"]
    totals = data["totals"]
    stamp = data["generatedAt"][:16].replace("T", " ")
    title = clean(data["project"]["title"] or root.name)
    lines = ["%s · %d 个模块 · %s · %s" % (title, len(modules),
                                         " ".join("%s %d" % (ICONS[k], totals[k]) for k in STATUSES), stamp)]
    by_id = {m["id"]: m for m in modules}
    now = _now()
    if data["bottlenecks"]:
        parts = []
        for item in data["bottlenecks"]:
            reason = _suspended_label(by_id[item["id"]], now)
            tail = "→ 挡住 %d 个：%s" % (len(item["blocks"]), "、".join(item["blocks"])) if item["blocks"] else "→ 没有挡住其他模块"
            parts.append("%s 挂起（%s）%s" % (item["id"], reason, tail))
        lines.append("关键卡点：" + "；".join(parts))
    else:
        lines.append("关键卡点：无")
    kinds = {"spec": "Spec", "plan": "Plan"}
    confirms = {m["id"]: m["requirementConfirm"] for m in data["modules"] if m.get("requirementConfirm")}
    lines.append("待批准：" + ("、".join(
        "%s %s（%s）" % (a["id"], kinds[a["kind"]],
                        "需求" + REQUIREMENT_WORDS[confirms[a["id"]]["status"]] if a["kind"] == "spec" and a["id"] in confirms
                        else REVIEW_WORDS[a["review"]])
        for a in data["awaitingReview"]) or "无"))
    if data["nextGate"]:
        lines.append("下一个 gate：" + clean(data["nextGate"]))
    stop = data.get("milestoneStop")
    if stop and stop.get("error"):
        lines.append("里程碑停点：未判定（%s）" % clean(stop["detail"]))
    elif stop:
        lines.append("里程碑停点：%s 的 %s（模块 %s 已全部完成，未确认%s）"
                     % (clean(stop["file"]), clean(stop["milestone"]), clean("、".join(stop["modules"])),
                        "" if stop.get("blocking", True) else "；workflow=lite，不阻塞"))
    head = data["head"]
    merged = ("%d 个提交（相对 %s）" % (head["unmerged"]["count"], head["unmerged"]["base"])
              if head["unmerged"] else "判断不了")
    pushed = "%d 个提交" % head["unpushed"]["count"] if head["unpushed"] else "判断不了"
    notes = {"shallow": "（浅克隆：较早的勾选可能看不到）",
             "unavailable": "（没有 git 历史：不显示勾选与挂起时间）"}
    concurrent = data.get("moduleConcurrency") == "on"
    if concurrent and data["startable"]["conflicts"]:
        lines.append("并行边界重叠：" + "；".join("%s 与 %s（%s）" % (c["modules"][0], c["modules"][1], clean("、".join(c["paths"])))
                                              for c in data["startable"]["conflicts"]))
    lines.append("未合入主线：%s；未推送：%s%s" % (merged, pushed, notes.get(data["history"], "")))
    lines += ["", "| 位 | 模块 | 作用 | 状态 | 审查 |", "|---|---|---|---|---|"]

    done = [m for m in modules if m["status"] == "done"]
    last_done = done[-1]["id"] if done else None
    shown = []
    group = []
    for m in modules:
        expand = (expand_all or m["status"] in ("in_progress", "suspended", "blocked", "ready") or m["id"] == last_done
                  or bool(m["deferred"]))
        if expand:
            if group:
                shown.append(group)
                group = []
            shown.append(m)
            continue
        if group and group[-1]["status"] != m["status"]:
            shown.append(group)
            group = []
        group.append(m)
    if group:
        shown.append(group)
    for item in shown:
        if isinstance(item, list):
            if item[0]["status"] == "done":
                label, icon = "其余 %d 个已完成" % len(item), "✅"
            else:
                label, icon = "%d 个未就绪" % len(item), "○"
            lines.append("| %s | %s | | %s | |" % (_span(item), label, icon))
        else:
            lines.append("| %d | %s | %s | %s | %s |" % (item["position"], item["id"],
                                                         _responsibility(item["responsibility"]),
                                                         _status_cell(by_id[item["id"]], now, concurrent, data["head"]["committedAt"])
                                                         + _worktree_suffix(item),
                                                         _review_cell(root, item)))
    deferred = [(m["id"], d) for m in modules for d in m["deferred"]]
    if deferred:
        lines += ["", "延期项："] + ["- %s · %s · 恢复条件：%s" % (module, _responsibility(d["item"]), _responsibility(d["resumeWhen"]))
                                   for module, d in deferred]
    return "\n".join(lines) + "\n"


def _default_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, timeout=10)
        if top.returncode == 0 and top.stdout.strip():
            return Path(top.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.cwd()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="只读的单项目模块进度表")
    parser.add_argument("--project")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)
    root = Path(args.project) if args.project else _default_root()
    if not root.is_dir():
        print("map-view: 项目路径不存在或不是目录：%s" % root, file=sys.stderr)
        return 2
    root = root.resolve()

    def fail(code: int, error: str, message: str, detail: str | None = None) -> int:
        print("map-view: " + message, file=sys.stderr)
        if args.json:
            body = {"schemaVersion": SCHEMA_VERSION, "error": error}
            if detail is not None:
                body["detail"] = detail
            print(json.dumps(body, ensure_ascii=False))
        return code

    if not (root / "spec" / "CAPABILITY-MAP.md").is_file():
        return fail(3, "no-capability-map", "没有能力图（spec/CAPABILITY-MAP.md），这个项目没有启用 spec-guard 的多模块约定。")
    try:
        data = build(root)
    except (MapError, Unreadable, OSError, UnicodeError) as error:
        return fail(4, "unreadable", "读不出能力图或模块文件：%s" % error, str(error))
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render(data, root, args.all))
    return 0


if __name__ == "__main__":
    sys.exit(main())
