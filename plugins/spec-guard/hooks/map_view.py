#!/usr/bin/env python3
"""Read-only module progress table for one project, as a table or as JSON (map-view).

Every fact comes from files spec-guard already owns -- the capability map, each module's
Spec / Plan / todo, `.agent/state.json` -- plus local git refs. Never writes, never fetches.

Exit codes: 0 ok, 2 usage, 3 no capability map, 4 map or module file unreadable.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

from capability_map import MapError, parse_map
from module_stage import (_git, active_module, gate_checkpoints, module_state, next_gate,
                          project_stage, unmerged_commits)
from project_config import (ITEMS as TAKEOVER_ITEMS, SCOPE_PROJECT, load as load_config,
                            module_concurrency, module_preset, module_takeovers,
                            summary as config_summary, takeover_wider)

SCHEMA_VERSION = 1
STATUSES = ("done", "in_progress", "ready", "not_ready")
ICONS = {"done": "✅", "in_progress": "🔨", "ready": "🟢", "not_ready": "○"}
RESPONSIBILITY_LIMIT = 40
CHECKED_LINE = re.compile(r"^\s*[-*+]\s+\[[xX]\]")
DIFF_FILE = re.compile(r"^diff --git a/\S+ b/tasks/([^/\s]+)/todo\.md$")
TODO_PATH = re.compile(r"^tasks/([^/\s]+)/todo\.md$")
SPEC_PATH = re.compile(r"^spec/([^/\s]+)\.md$")
COMMIT_SEP = "\x1e"
PROGRESS_FIELDS = ("uncommittedTicks", "startedAt", "head.committedAt", "reviewCadence", "gates")
DEFERRAL_FIELDS = ("deferred", "deferredTotal")
TAKEOVER_FIELDS = (*TAKEOVER_ITEMS, "source", "widerThanProject", "narrowed", "preset")
NARROWED_FIELDS = ("from", "source", "at")


class Unreadable(Exception):
    """A file the table depends on cannot be read."""


def clean(text: str) -> str:
    """Project text for a table cell: no control characters, no column separators."""
    return "".join(ch for ch in text if unicodedata.category(ch)[0] != "C" and ch != "|").strip()


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    except (OSError, UnicodeError) as error:
        raise Unreadable("%s: %s" % (path, error))


def _gates(todo: str) -> dict:
    """map-gate-count: {total, done} of the todo's gate checkpoints, by the same criterion as nextGate."""
    gates = gate_checkpoints(todo)
    return {"total": len(gates), "done": sum(1 for _, _, checked in gates if checked)}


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
    return {
        "sha": sha,
        "branch": branch,
        "unmerged": {"count": merged[0], "base": merged[1]} if merged else None,
        "unpushed": unpushed,
        "committedAt": _git(root, "log", "-1", "--format=%cI") or None,
    }


def history(root: Path) -> tuple:
    """(state, ticks) from committed history of tasks/*/todo.md."""
    if not _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        return "unavailable", {}
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "log", "--no-color", "--no-renames", "-U0", "-p",
             "--format=" + COMMIT_SEP + "%H%x00%cI", "--", ":(glob)tasks/*/todo.md"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return "unavailable", {}
    if done.returncode != 0:
        return "unavailable", {}
    ticks = {}
    for chunk in done.stdout.split(COMMIT_SEP)[1:]:
        header, _, body = chunk.partition("\n")
        when = header.partition("\x00")[2].strip()
        counts = {}
        module = None
        for line in body.splitlines():
            match = DIFF_FILE.match(line)
            if match:
                module = match.group(1)
                counts.setdefault(module, [0, 0])
                continue
            if module is None or line.startswith(("+++", "---")) or line[:1] not in ("+", "-"):
                continue
            if CHECKED_LINE.match(line[1:]):
                counts[module][0 if line[0] == "+" else 1] += 1
        for module, (plus, minus) in counts.items():
            if plus > minus:
                entry = ticks.setdefault(module, [when, when, 0])
                entry[1] = when
                entry[2] += 1
    state = "shallow" if _git(root, "rev-parse", "--is-shallow-repository") == "true" else "complete"
    return state, ticks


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


def progress_facts(root: Path, modules: list) -> tuple:
    """map-progress-facts: ({module: uncommitted ticks}, {module: first commit time of spec/<id>.md}), or (None, None)."""
    if not _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        return None, None
    diff = _git(root, "diff", "--no-color", "--no-renames", "--no-ext-diff", "-U0", "HEAD", "--",
                ":(glob)tasks/*/todo.md")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "--", ":(glob)tasks/*/todo.md")
    added = _git(root, "log", "--no-color", "--no-renames", "--diff-filter=A", "--name-only",
                 "--format=@%cI", "--", ":(glob)spec/*.md")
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
            started[match.group(1)] = when
    return {key: max(value, 0) for key, value in net.items()}, started


def _review_cadence(root: Path) -> dict:
    item = next(i for i in config_summary(root) if i["key"] == "reviewCadence")
    return {"value": item["value"], "source": item["source"]}


def _narrowed(record):
    """Where the module's effective takeover was narrowed from, without the reason."""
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
        elif state["spec"] or state["plan"] or (claimed is not None and claimed["id"] == module):
            status[module] = "in_progress"
    for module in order:
        if module in status:
            continue
        if all(status.get(dep) == "done" for dep in deps[module]):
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
        modules.append({
            "id": module,
            "position": position[module],
            "responsibility": rows[module].responsibility or "",
            "dependsOn": deps[module],
            "status": value,
            "step": (
                None if value != "in_progress" else
                "spec" if not state["spec"] else "plan" if not state["plan"] else "build"
            ),
            "progress": {"done": done_items, "total": done_items + state["open"]},
            "missingDeps": [d for d in deps[module] if status[d] != "done"] if value == "not_ready" else [],
            "blocks": {"count": len(blocks), "ids": blocks},
            "gates": _gates(todo) if todo_path.is_file() else None,
            "deferred": [{"item": item, "resumeWhen": resume} for item, resume in state["deferred"]],
            "takeover": {
                **{k: takeovers[module][0][k] for k in TAKEOVER_ITEMS},
                "source": takeovers[module][1],
                "widerThanProject": takeover_wider(takeovers[module][0], project_takeover),
                "narrowed": _narrowed(narrowings.get(module if module in own else SCOPE_PROJECT)),
                "preset": module_preset(root, module),
            },
        })

    state, ticks = history(root)
    if state == "unavailable" and _git(root, "rev-parse", "--verify", "--quiet", "HEAD"):
        print("map-view: 读不出 git 历史，不给勾选时间。", file=sys.stderr)
    for m in modules:
        newest, oldest, count = ticks.get(m["id"], (None, None, 0))
        m["lastTickAt"] = newest
        m["firstTickAt"] = oldest
        m["tickCommits"] = None if state == "unavailable" else count
    uncommitted, started = (None, None) if state == "unavailable" else progress_facts(root, modules)
    for m in modules:
        m["uncommittedTicks"] = None if uncommitted is None else uncommitted.get(m["id"], 0)
        m["startedAt"] = None if started is None else started.get(m["id"])

    active = current["id"] if current is not None and stage != "DONE" else None
    return {
        "schemaVersion": SCHEMA_VERSION,
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "generator": {"name": "spec-guard", "version": _version()},
        "project": {"root": str(root), "title": _title(map_path)},
        "head": _head(root),
        "stage": stage,
        "activeModule": active,
        "nextGate": (next_gate(root, active) or None) if active else None,
        "totals": {key: sum(1 for m in modules if m["status"] == key) for key in STATUSES},
        "modules": modules,
        "history": state,
        "reviewCadence": _review_cadence(root),
        "deferredTotal": sum(len(m["deferred"]) for m in modules),
    }


def _now() -> datetime:
    fixed = os.environ.get("SPEC_GUARD_MAP_NOW")
    if fixed:
        try:
            return datetime.fromisoformat(fixed)
        except ValueError:
            pass
    return datetime.now().astimezone()


def _elapsed(stamp: str | None, now: datetime) -> str | None:
    """`不到 1 小时`, `N 小时` or `N 天` since a commit time; None when unavailable."""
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


def _status_cell(m: dict, now: datetime, head_at: str | None = None) -> str:
    value = m["status"]
    if value == "done":
        return "✅ 已完成（延期 %d）" % len(m["deferred"]) if m["deferred"] else "✅ 已完成"
    if value == "in_progress":
        if m["step"] == "spec":
            return "🔨 写 Spec"
        if m["step"] == "plan":
            return "🔨 写 Plan"
        since = _elapsed(m.get("lastTickAt"), now)
        pending = ""
        if m.get("uncommittedTicks"):
            committed = _elapsed(head_at, now)
            pending = "，%d 项勾选未提交%s" % (
                m["uncommittedTicks"], "（最后一次提交 %s前）" % committed if committed else ""
            )
        return "🔨 进行中 %d/%d%s%s" % (
            m["progress"]["done"], m["progress"]["total"],
            "，上次勾选 %s前" % since if since else "", pending,
        )
    if value == "ready":
        return "🟢 可以开始"
    return "○ 未就绪：缺 " + "、".join(m["missingDeps"])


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
    lines = ["%s · %d 个模块 · %s · %s" % (
        title, len(modules), " ".join("%s %d" % (ICONS[k], totals[k]) for k in STATUSES), stamp
    )]
    by_id = {m["id"]: m for m in modules}
    now = _now()
    if data["nextGate"]:
        lines.append("下一个 gate：" + clean(data["nextGate"]))
    head = data["head"]
    merged = ("%d 个提交（相对 %s）" % (head["unmerged"]["count"], head["unmerged"]["base"])
              if head["unmerged"] else "判断不了")
    pushed = "%d 个提交" % head["unpushed"]["count"] if head["unpushed"] else "判断不了"
    notes = {
        "shallow": "（浅克隆：较早的勾选可能看不到）",
        "unavailable": "（没有 git 历史：不显示勾选时间）",
    }
    lines.append("未合入主线：%s；未推送：%s%s" % (merged, pushed, notes.get(data["history"], "")))
    lines += ["", "| 位 | 模块 | 作用 | 状态 |", "|---|---|---|---|"]

    done = [m for m in modules if m["status"] == "done"]
    last_done = done[-1]["id"] if done else None
    shown = []
    group = []
    for m in modules:
        expand = expand_all or m["status"] in ("in_progress", "ready") or m["id"] == last_done or bool(m["deferred"])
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
            lines.append("| %s | %s | | %s |" % (_span(item), label, icon))
        else:
            lines.append("| %d | %s | %s | %s |" % (
                item["position"],
                item["id"],
                _responsibility(item["responsibility"]),
                _status_cell(by_id[item["id"]], now, data["head"]["committedAt"]),
            ))
    deferred = [(m["id"], d) for m in modules for d in m["deferred"]]
    if deferred:
        lines += ["", "延期项："] + [
            "- %s · %s · 恢复条件：%s" % (module, _responsibility(d["item"]), _responsibility(d["resumeWhen"]))
            for module, d in deferred
        ]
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
