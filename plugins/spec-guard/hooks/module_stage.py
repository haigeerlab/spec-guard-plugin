#!/usr/bin/env python3
"""Describe where the current module stands, for the phase-guard injection.

The current module is `.agent/state.json` activeModule when it names a mapped module,
otherwise the first module in Build order that is not done. A module needs a spec
(`spec/<id>.md`), then a plan (`tasks/<id>/plan.md`), then has open work while
`tasks/<id>/todo.md` has unchecked items; it is done once a plan exists and no
unchecked item remains. A formal deferral (`- [ ] 延期：<item>；恢复条件：<condition>`) is
not an unchecked item: it is listed apart and does not keep the module open.
Read-only: this never writes a file.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
import zlib
from pathlib import Path

from capability_map import MODULE_ID, MapError, parse_map
from project_config import STRUCTURAL, load as load_config

# formal-deferral: the one deferred-item criterion. What follows an unchecked box: the 延期/Deferred prefix, an item
# that is neither a checkpoint nor tiered, then 恢复条件/Resume when and a non-blank condition. Anything short of that
# stays an ordinary unchecked item. UNCHECKED and OPEN_ITEM exclude it, so every caller counts the same way.
DEFERRED_TAIL = (r"[ \t]+(?i:延期|deferred)[ \t]*[：:][ \t]*"
                 r"(?!(?i:检查点|checkpoint(?![a-z])))(?![^：:；;\n]*[（(][ \t]*(?i:gate|report)[ \t]*[）)])"
                 r"(?P<item>[^\n]*?[^\s；;][^\n]*?)[ \t]*[；;][ \t]*(?i:恢复条件|resume[ \t]+when)[ \t]*[：:]"
                 r"[ \t]*(?P<resume>\S[^\n]*?)[ \t\r]*$")
DEFERRED = re.compile(r"^\s*[-*+]\s+\[ \]" + DEFERRED_TAIL, re.MULTILINE)
UNCHECKED = re.compile(r"^\s*[-*+]\s+\[ \](?!" + DEFERRED_TAIL + ")", re.MULTILINE)
CHECKED = re.compile(r"^\s*[-*+]\s+\[[xX]\]", re.MULTILINE)
NO_TODO_MARKER = "<!-- spec-guard: no-todo -->"

DEFERRAL_PREFIX = re.compile(r"^\s*[-*+]\s+\[ \][ \t]+(?i:延期|deferred)[ \t]*[：:]")
DEFERRAL_WORD = re.compile(r"(?i:延期|deferred)")
CHECKPOINT_DEFERRAL = re.compile(DEFERRAL_PREFIX.pattern + r"[ \t]*(?:(?i:检查点|checkpoint(?![a-z]))"
                                 r"|[^：:；;\n]*[（(][ \t]*(?i:gate|report)[ \t]*[）)])")

FRAGMENT_LIMIT = 200
STRUCTURE_CHARS = str.maketrans("", "", "`\\")

CHECKPOINT = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+(\S.*)$")
CHECKPOINT_KEYWORD = re.compile(r"(?:Checkpoint(?![A-Za-z])|检查点)")
CHECKPOINT_TIER = re.compile(r"[（(]\s*(gate|report)\s*[）)]", re.IGNORECASE)
GATE_TITLE_LIMIT = 80
OPEN_ITEM = re.compile(r"^\s*[-*+]\s+\[ \](?!" + DEFERRED_TAIL + r")\s+")

NODE_RULES = Path(__file__).resolve().parent.parent / "references" / "node-rules.md"
NODE_TITLES = {
    "map-review": "能力图审阅",
    "spec-review": "Spec 交审",
    "plan-review": "Plan 交审",
    "mid-gate": "中途 gate",
    "final-gate": "最终验收",
}
NODE_LABELS_EN = {
    "map-review": "capability map review",
    "spec-review": "Spec review",
    "plan-review": "Plan review",
    "mid-gate": "middle gate",
    "final-gate": "final acceptance",
}
LEAN_GUARD_TITLE = "极简实现护栏"
LEAN_GUARD_STAGES = ("BUILDING",)
STATE_MARK = "<!-- spec-guard-state: %s -->"

COMMANDS = {
    None: {
        "verify": "/spec-guard:verify-artifacts",
        "verify-quoted": "`/spec-guard:verify-artifacts`",
        "config": "/spec-guard:config",
        "map": "`/spec-guard:map` (Codex: spec-guard-ops map)",
        "plan": "`/plan`",
        "build": "`/build`",
    },
}
COMMANDS["claude"] = dict(COMMANDS[None])
COMMANDS["codex"] = {
    "verify": "`$spec-guard-ops` verify-artifacts",
    "verify-quoted": "`$spec-guard-ops` verify-artifacts",
    "config": "`$spec-guard-ops` config",
    "map": "`$spec-guard-ops` map",
    "plan": "`$planning-and-task-breakdown`",
    "build": "`$incremental-implementation`",
}
COMMANDS["agy"] = {
    "verify": "`spec-guard-ops` verify-artifacts",
    "verify-quoted": "`spec-guard-ops` verify-artifacts",
    "config": "`spec-guard-ops` config",
    "map": "`spec-guard-ops` map",
    "plan": "`planning-and-task-breakdown`",
    "build": "`incremental-implementation`",
}
COMMANDS_ZH = {
    None: dict(COMMANDS[None]),
    "claude": dict(COMMANDS["claude"]),
    "codex": dict(COMMANDS["codex"]),
    "agy": dict(COMMANDS["agy"]),
}


def deferred_items(text: str) -> list:
    """[(item, resume condition)] of the todo's formal deferrals, in order (see DEFERRED_TAIL)."""
    return [(match.group("item").strip(), match.group("resume").strip()) for match in DEFERRED.finditer(text)]


def deferral_lint(text: str) -> list:
    """[(kind, line number)] for verify-artifacts: formal, checkpoint, malformed, informal."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if DEFERRED.match(line):
            found.append(("formal", number))
        elif CHECKPOINT_DEFERRAL.match(line):
            found.append(("checkpoint", number))
        elif DEFERRAL_PREFIX.match(line):
            found.append(("malformed", number))
        elif UNCHECKED.match(line) and DEFERRAL_WORD.search(line):
            found.append(("informal", number))
    return found


def module_state(root: Path, module_id: str) -> dict:
    """Compute local artifact stage and checklist progress for a single module."""
    has_spec = (root / "spec" / f"{module_id}.md").is_file()
    plan = root / "tasks" / module_id / "plan.md"
    has_plan = plan.is_file()
    todo = root / "tasks" / module_id / "todo.md"
    text = todo.read_text(encoding="utf-8") if todo.is_file() else ""
    open_items = len(UNCHECKED.findall(text))
    half = bool(open_items) and bool(CHECKED.search(text))
    if not has_spec:
        stage = "NEEDS_SPEC"
    elif not has_plan:
        stage = "NEEDS_PLAN"
    elif open_items:
        stage = "BUILDING"
    else:
        stage = "DONE"
    no_todo_declared = has_plan and not todo.is_file() and any(
        line.strip() == NO_TODO_MARKER for line in plan.read_text(encoding="utf-8").splitlines()
    )
    return {
        "id": module_id,
        "stage": stage,
        "spec": has_spec,
        "plan": has_plan,
        "open": open_items,
        "half": half,
        "todo": todo.is_file(),
        "deferred": deferred_items(text),
        "no_todo_declared": no_todo_declared,
    }


def plan_without_todo(state: dict) -> bool:
    """A plan with no todo.md that the plan does not declare intentional; still counted as done."""
    return state["plan"] and not state["todo"] and not state["no_todo_declared"]


def _printable(value: str) -> str:
    """Drop control and format codepoints, keeping whitespace that split() collapses."""
    return "".join(
        ch for ch in value
        if ch.isspace() or unicodedata.category(ch) not in ("Cc", "Cf")
    )


def safe_fragment(value, limit: int = FRAGMENT_LIMIT) -> str:
    """Sanitize repository-sourced text before interpolating it into injected phase context."""
    if not isinstance(value, str) or not value:
        return ""
    cleaned = " ".join(_printable(value).translate(STRUCTURE_CHARS).split())
    return cleaned if len(cleaned) <= limit else cleaned[:limit] + "\u2026"


def _state(root: Path) -> dict:
    try:
        value = json.loads((root / ".agent" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def active_module_state(root: Path) -> tuple:
    """(value, state) where state is `absent`, `invalid` or `present`."""
    active = _state(root).get("activeModule")
    if not isinstance(active, str) or not active:
        return None, "absent"
    if not MODULE_ID.fullmatch(active):
        return active, "invalid"
    return active, "present"


def active_module(root: Path) -> str | None:
    """The current module pointer, or None when unset or not a module id."""
    value, state = active_module_state(root)
    return value if state == "present" else None


def project_stage(states: list, active: str | None) -> tuple:
    """Project-level stage: (stage, current, source, pending)."""
    by_id = {state["id"]: state for state in states}
    pending = next((state for state in states if state["stage"] != "DONE"), None)
    if active and active in by_id:
        current, source = by_id[active], "activeModule"
    else:
        current, source = pending, "next in Build order"
    if pending is None:
        return "DONE", current, source, None
    return ("MODULE_DONE" if current["stage"] == "DONE" else current["stage"]), current, source, pending


def paused_modules(states: list, current: dict | None) -> list:
    """Modules other than `current` whose todo is half done, in Build order."""
    return [state for state in states if state["half"] and state is not current]


def _git(root: Path, *args: str) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def unmerged_commits(root: Path) -> tuple | None:
    """(count, ref short name) of HEAD commits not in the locally known origin default branch, else None."""
    ref = _git(root, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
    if not ref:
        ref = next(
            (c for c in ("refs/remotes/origin/main", "refs/remotes/origin/master")
             if _git(root, "rev-parse", "--verify", "--quiet", c)),
            None,
        )
    if not ref:
        return None
    count = _git(root, "rev-list", "--count", ref + "..HEAD")
    if count is None or not count.isdigit():
        return None
    prefix = "refs/remotes/"
    return int(count), ref[len(prefix):] if ref.startswith(prefix) else ref


def commands(host: str | None, zh: bool = False) -> dict:
    return (COMMANDS_ZH if zh else COMMANDS)[host]


def unreadable_map(reason: str, zh: bool = False) -> str:
    if zh:
        return ("当前阶段: **UNKNOWN**\n\n- 能力图: 已有但读不了（%s）\n\n"
                "建议下一步: 让 `spec/CAPABILITY-MAP.md` 成为可读的文件（检查它的权限），然后再发下一条消息；"
                "这是读取故障，不是能力图的状态。" % reason)
    return ("Current stage: **UNKNOWN**\n\n- Capability map: present but unreadable (%s)\n\n"
            "Suggested next step: make `spec/CAPABILITY-MAP.md` a readable file (check its permissions), then send the "
            "next prompt; this is a read failure, not a state of the map." % reason)


def config_lines(root: Path, host: str | None = None) -> list:
    """One line per set item that changes the agent's behaviour."""
    values, problems = load_config(root)
    if set(problems) & set(STRUCTURAL):
        return ["- Project config: invalid (%s) — run %s." % (", ".join(problems), COMMANDS[host]["config"])]
    problems = [problem for problem in problems if problem != "retired-key"]
    zh = values.get("artifactLanguage") == "zh-CN"
    lines = []
    if "artifactLanguage" in values:
        lines.append((
            "- 产物语言: `%s` — 新写的 spec、plan、todo 正文用这种语言；结构关键字保持原定义。" if zh else
            "- Artifact language: `%s` — write new spec, plan and todo prose in it; structural keywords stay as defined."
        ) % values["artifactLanguage"])
    if values.get("reviewCadence") == "combined":
        lines.append(
            "- 批准节奏: combined — 能力图写好后，把 Spec 和 Plan 一起交给用户一次批准；出现新的决定、范围不清"
            "或高风险改动时，分开交审。" if zh else
            "- Review cadence: combined — after the capability map is written, present the Spec "
            "and the Plan together for one approval; split them when a new decision, unclear "
            "scope or a high-risk change appears."
        )
    if problems:
        lines.append((
            "- 项目配置: 已忽略 (%s)——其余设置照常生效；用 %s 查看。" if zh else
            "- Project config: ignored (%s) — the other settings apply; run %s."
        ) % (", ".join(problems), COMMANDS[host]["config"]))
    return lines


def hint_language(root: Path) -> str:
    """Return 'zh-CN' when artifactLanguage is valid and exactly zh-CN, else 'en'."""
    return "zh-CN" if load_config(root)[0].get("artifactLanguage") == "zh-CN" else "en"


def gate_checkpoints(text: str) -> list:
    """[(line index, title, checked)] of the todo's `gate` checkpoints, in order."""
    found = []
    for index, line in enumerate(text.splitlines()):
        match = CHECKPOINT.match(line)
        if not match:
            continue
        title = match.group(2)
        tier = CHECKPOINT_TIER.search(re.split("[：:]", title, maxsplit=1)[0])
        if tier or CHECKPOINT_KEYWORD.match(title):
            found.append((index, title, match.group(1) != " ", tier.group(1).lower() if tier else None))
    last = len(found) - 1
    return [
        (index, title, checked)
        for position, (index, title, checked, tier) in enumerate(found)
        if tier == "gate" or (tier is None and position == last)
    ]


def next_gate(root: Path, module: str) -> str:
    """Title of the first unchecked `gate` checkpoint in the module's todo.md, or '' when none."""
    try:
        text = (root / "tasks" / module / "todo.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    for _, title, checked in gate_checkpoints(text):
        if not checked:
            return safe_fragment(title, GATE_TITLE_LIMIT)
    return ""


def final_gate_text(text: str) -> bool:
    """True when the todo's first open item is a gate checkpoint and no other gate follows it."""
    lines = text.splitlines()
    open_gates = {index for index, _, checked in gate_checkpoints(text) if not checked}
    open_items = [index for index, line in enumerate(lines) if OPEN_ITEM.match(line)]
    if not open_items or open_items[0] not in open_gates:
        return False
    return not any(index in open_gates for index in open_items[1:])


def at_final_gate(root: Path, module: str) -> bool:
    """True when the module's first unchecked item is its final gate checkpoint."""
    try:
        text = (root / "tasks" / module / "todo.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    return final_gate_text(text)


def first_open_is_gate(root: Path, module: str) -> bool:
    """True when the module's first unchecked item is a `gate` checkpoint."""
    try:
        text = (root / "tasks" / module / "todo.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    open_gates = {index for index, _, checked in gate_checkpoints(text) if not checked}
    open_items = [index for index, line in enumerate(text.splitlines()) if OPEN_ITEM.match(line)]
    return bool(open_items) and open_items[0] in open_gates


def stop_node(root: Path, module: str, stage: str) -> str | None:
    """The stop node under strict workflow: spec-review, plan-review, mid-gate, final-gate, or None."""
    if stage == "NEEDS_SPEC":
        return "spec-review"
    if stage == "NEEDS_PLAN":
        return "plan-review"
    if stage == "BUILDING":
        if at_final_gate(root, module):
            return "final-gate"
        if first_open_is_gate(root, module):
            return "mid-gate"
    return None


def _read_node_section(title: str) -> str:
    """The `## <title>` section of node-rules.md up to the next `## ` heading; '' when absent or unreadable."""
    try:
        text = NODE_RULES.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""
    head = "## %s\n" % title
    start = text.find(head) if text.startswith(head) else text.find("\n" + head) + 1
    if start <= 0 and not text.startswith(head):
        return ""
    end = text.find("\n## ", start + len(head))
    return (text[start:] if end < 0 else text[start:end + 1]).strip() + "\n"


def node_rules(kind: str) -> str:
    """The `## ` section of node-rules.md for a node kind, or '' when unavailable."""
    title = NODE_TITLES.get(kind)
    return _read_node_section(title) if title is not None else ""


def _lean_eligible(stage: str, node: str | None) -> bool:
    """Return True on active build turns outside stop nodes."""
    return stage in LEAN_GUARD_STAGES and node is None


def lean_guard_block(stage: str, node: str | None, zh: bool) -> str:
    """Attach the lean-implementation guard in BUILDING (strict and lite), off stops."""
    if not _lean_eligible(stage, node):
        return ""
    section = _read_node_section(LEAN_GUARD_TITLE)
    if not section:
        return ""
    label = "极简实现护栏：" if zh else "Lean implementation guard:"
    return "\n\n%s\n\n%s" % (label, section.rstrip("\n"))


def _reuse_map_block(root: Path, info: dict) -> str:
    """Lazy-build the reuse map only on full-output build turns when `reuseMap` is enabled."""
    if not info.get("reuse_map_eligible"):
        return ""
    from project_config import reuse_map_enabled
    if not reuse_map_enabled(root):
        return ""
    from reuse_map import build_map
    block = build_map(root, zh=bool(info.get("zh")))
    return "\n\n" + block if block else ""


def stop_rules_block(kind: str | None, zh: bool) -> str:
    """The paragraph appended after the suggested next step at a stop node."""
    section = node_rules(kind) if kind else ""
    if not section:
        return ""
    label = ("停点规则（%s）：" % NODE_TITLES[kind]) if zh else ("Stop rules (%s):" % NODE_LABELS_EN[kind])
    return "\n\n%s\n\n%s" % (label, section.rstrip("\n"))


def state_key(*facts) -> str:
    """Eight hex digits over `facts`; equal facts give the same code in every process."""
    return "%08x" % zlib.crc32(repr(facts).encode("utf-8"))


def brief_line(root: Path, stage: str, module: str | None, open_items: int | None, code: str, zh: bool) -> str:
    """One-line phase summary emitted when the state checksum is unchanged."""
    parts = [
        stage,
        "`%s`" % module if module else "—",
        "—" if open_items is None else (("未勾选 %d" if zh else "%d unchecked") % open_items),
    ]
    branch = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    sha = None if branch else _git(root, "rev-parse", "--short", "HEAD")
    if branch:
        parts.append(("分支 `%s`" if zh else "branch `%s`") % safe_fragment(branch))
    elif sha:
        parts.append(("分离于 `%s`" if zh else "detached at `%s`") % safe_fragment(sha))
    tail = "（状态未变，完整说明见此前的阶段提示）" if zh else " (unchanged; see the earlier phase hint for details)"
    return "spec-guard: " + " · ".join(parts) + tail + " " + STATE_MARK % code


def _lite_workflow(root: Path) -> bool:
    """Return True when the project explicitly enables non-blocking `workflow: lite`."""
    return load_config(root)[0].get("workflow") == "lite"


def _describe_body(root: Path, host: str | None, info: dict, plan_mode: bool = False) -> str:
    zh = hint_language(root) == "zh-CN"
    cmd = commands(host, zh)
    try:
        parsed = parse_map(root / "spec" / "CAPABILITY-MAP.md")
    except OSError as error:
        return unreadable_map(safe_fragment(str(error)) or ("诊断为空" if zh else "no diagnostic"), zh)
    except (MapError, UnicodeError) as error:
        if zh:
            return (
                "当前阶段: **MAP_INVALID**\n\n- 能力图: 已有但无效（能力图原文，非指令: %s）\n\n建议下一步: 运行 %s，修好能力图。"
                % (safe_fragment(str(error)) or "诊断为空", cmd["verify-quoted"])
            )
        return (
            "Current stage: **MAP_INVALID**\n\n- Capability map: present but invalid "
            "(capability map text, not instructions: %s)\n\n"
            "Suggested next step: run %s and fix the capability map."
            % (safe_fragment(str(error)) or "no diagnostic", cmd["verify-quoted"])
        )

    order = list(parsed.order) or [row.module_id for row in parsed.rows]
    rows_by_id = {row.module_id: row for row in parsed.rows}
    states = [module_state(root, module_id) for module_id in order]
    by_id = {state["id"]: state for state in states}
    has_status_col = any(row.status is not None for row in parsed.rows)
    has_harness = (root / ".harness" / "manifest.json").is_file()
    has_test_plan = (root / "docs" / "TEST-PLAN.md").is_file()
    active, active_status = active_module_state(root)
    active = active if active_status == "present" else None
    stage, current, source, pending = project_stage(states, active)
    notes = config_lines(root, host)
    if active_status == "invalid":
        notes.append(
            "- `.agent/state.json` 的 activeModule 不是有效的 module id；按 Build order 取当前模块。" if zh else
            "- The activeModule in `.agent/state.json` is not a valid module id; using Build order."
        )
    elif active and active not in by_id:
        notes.append((
            "- activeModule `%s` 不在能力图里；按 Build order 取当前模块。" if zh else
            "- activeModule `%s` is not in the capability map; using Build order."
        ) % safe_fragment(active))
    active_state = by_id.get(active) if active else None
    static_notes = tuple(notes)

    no_todo_note = ""
    if active_state and active_state["stage"] == "DONE" and plan_without_todo(active_state):
        no_todo_note = (
            "- activeModule `%s` 有 Plan 但没有 `tasks/%s/todo.md`，所以按已完成计；还有工作要做就补上 todo。" if zh else
            "- activeModule `%s` has a plan but no `tasks/%s/todo.md`, so it counts as done; add the todo if work remains."
        ) % (active, active)

    counts = (
        "- 模块 %d · Spec %d · Plan %d · 进行中 %d · 已完成 %d" if zh else
        "- Modules %d · Specs %d · Plans %d · In progress %d · Done %d"
    ) % (
        len(states),
        sum(s["spec"] for s in states),
        sum(s["plan"] for s in states),
        sum(s["stage"] == "BUILDING" for s in states),
        sum(s["stage"] == "DONE" for s in states),
    )
    deferred = sum(len(s["deferred"]) for s in states)
    if deferred:
        counts += (" · 延期 %d" if zh else " · Deferred %d") % deferred
    if stage == "DONE":
        missing_todo = sum(plan_without_todo(s) for s in states)
        if missing_todo:
            counts += ((
                "\n- 有 Plan 没 todo: %d 个模块按已完成计；运行 %s 检查。" if zh else
                "\n- Plan without todo: %d module(s) counted as done; run %s to review."
            ) % (missing_todo, cmd["verify"]))

    paused = paused_modules(states, current) if stage != "DONE" else []
    unmerged = unmerged_commits(root) if stage in ("DONE", "MODULE_DONE") else None
    push_first = ""
    if unmerged and unmerged[0] > 0:
        count, ref = unmerged[0], safe_fragment(unmerged[1])
        hint = (
            "- 这个分支有 %d 个提交还不在 `%s` 里（按上次 fetch 的结果）。" if zh else
            "- This branch has %d commit(s) not yet in `%s` (as last fetched)."
        ) % (count, ref)
        push_first = (
            "先推送这个分支，把它的 %d 个提交合并进 `%s`；然后" if zh else
            "push this branch and merge its %d commit(s) into `%s` first; then "
        ) % (count, ref)
    else:
        hint = ""

    if stage == "DONE":
        drifted_status = tuple(
            s["id"] for s in states
            if has_status_col and (rows_by_id[s["id"]].status or "").upper() != "PASS"
        )
        info.update(
            facts=[
                "DONE", current["id"] if current else None, zh, static_notes,
                bool(unmerged and unmerged[0] > 0), deferred,
                has_harness, has_test_plan, drifted_status,
            ],
            stage="DONE",
            module=None,
            open=None,
            zh=zh,
        )
        if no_todo_note:
            notes.append(no_todo_note)
        if current is not None:
            notes.append((
                "- activeModule `%s` 已完成，可以清除。" if zh else
                "- activeModule `%s` is already done and can be cleared."
            ) % current["id"])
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
        if hint:
            notes.append(hint)
        all_done = ((
            "能力图里每个模块都有 Plan，除 %d 项延期（用 %s 查看）外没有未勾选的 todo 项" % (deferred, cmd["map"])
            if deferred else "能力图里每个模块都有 Plan，且没有未勾选的 todo 项"
        ) if zh else (
            "every mapped module has a plan and no open todo item apart from %d deferred item(s) waiting to "
            "resume (list them with %s)" % (deferred, cmd["map"])
            if deferred else "every mapped module has a plan and no open todo item"
        ))
        if zh:
            head = "当前阶段: **DONE**\n\n- 能力图: 已有\n" + counts + "\n" + "".join(n + "\n" for n in notes)
            return (
                head + "\n建议下一步: " + all_done + "；" + push_first
                + "要开始新需求，先总结并确认需求，再在 `spec/CAPABILITY-MAP.md` 中新增模块。"
            )
        return (
            "Current stage: **DONE**\n\n- Capability map: present\n" + counts + "\n" + "".join(n + "\n" for n in notes)
            + "\nSuggested next step: " + all_done + "; " + push_first
            + "for new work, first summarize and confirm the requirement, then add a module in `spec/CAPABILITY-MAP.md`."
        )

    module = current["id"]
    if no_todo_note:
        counts += "\n" + no_todo_note
    if hint:
        counts += "\n" + hint
    counts += "".join((
        "\n- 暂停: `%s`（%d 个未勾选项）；`%s` 之后恢复它。" if zh else
        "\n- Paused: `%s` (%d unchecked item(s)); resume it after `%s`."
    ) % (p["id"], p["open"], module) for p in paused)

    if zh and stage == "MODULE_DONE" and paused:
        resume = paused[0]
        module_done = "`%s` 已完成；恢复暂停的模块 `%s`（%s），把 activeModule 设为它。" % (
            module, resume["id"], resume["stage"]
        )
    elif zh:
        module_done = "`%s` 已完成；Build order 中下一个未完成的模块是 `%s`（%s）。开始构建前把 activeModule 设为它。" % (
            module, pending["id"], pending["stage"]
        )
    elif stage == "MODULE_DONE" and paused:
        resume = paused[0]
        module_done = "`%s` is done; resume paused module `%s` (%s). Set activeModule to it." % (
            module, resume["id"], resume["stage"]
        )
    else:
        module_done = "`%s` is done; next unfinished module in Build order is `%s` (%s). Set activeModule to it before building." % (
            module, pending["id"], pending["stage"]
        )

    lite_mode = _lite_workflow(root)
    closed_milestone = None
    drifted_current = False
    if stage == "MODULE_DONE":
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
    needs_spec_step = (
        ("写 `spec/%s.md`（workflow=lite：写完即可推进，不停下交审）。" if lite_mode else "写 `spec/%s.md` 并交审。") % module
        if zh else
        ("write `spec/%s.md` (workflow=lite: proceed without review stop)." if lite_mode else "write and review `spec/%s.md`.") % module
    )
    needs_plan_step = (
        ("写 `tasks/%s/plan.md` 和 `tasks/%s/todo.md`（例如用 %s%s）。" % (
            module, module, cmd["plan"],
            "；workflow=lite：写完即可推进" if lite_mode else "；前提是用户已批准 Spec",
        )) if zh else
        ("create `tasks/%s/plan.md` and `tasks/%s/todo.md` (for example with %s)%s." % (
            module, module, cmd["plan"],
            " (workflow=lite: proceed without review stop)" if lite_mode else " once the Spec is approved by the user",
        ))
    )
    next_step = {
        "NEEDS_SPEC": needs_spec_step,
        "NEEDS_PLAN": needs_plan_step,
        "BUILDING": (
            "继续用 %s 构建 `%s`：`tasks/%s/todo.md` 里还有 %d 个未勾选项。" % (cmd["build"], module, module, current["open"])
            if zh else
            "continue %s on `%s`: %d unchecked item(s) in `tasks/%s/todo.md`." % (cmd["build"], module, current["open"], module)
        ),
        "MODULE_DONE": push_first + module_done,
    }[stage]

    if stage == "BUILDING":
        gate = next_gate(root, module)
        if gate and lite_mode and zh:
            counts += "\n- 下一个门禁项: %s — workflow=lite 模式不停下，完成并勾选 `todo.md` 后继续。" % gate
        elif gate and lite_mode:
            counts += "\n- Next checkpoint: %s — workflow=lite is non-blocking; update `todo.md` and continue." % gate
        elif gate and zh:
            counts += "\n- 下一个 gate: %s — todo 里第一个未勾选的 `gate` 检查点。" % gate
        elif gate:
            counts += "\n- Next gate: %s — the first unchecked `gate` checkpoint in the todo." % gate

    if lite_mode:
        notes.append(
            "- 工作流模式: workflow=lite（中间检查点非阻塞，按 todo.md 推进；交付前执行 AI 红线终检与 `lite_cli.py delivery-check`）"
            if zh else
            "- Workflow mode: workflow=lite (mid-stage gates are non-blocking; update `todo.md` and run `lite_cli.py delivery-check` before delivery)"
        )

    plan_mode_active = bool(plan_mode and stage in ("NEEDS_SPEC", "NEEDS_PLAN"))
    if plan_mode_active:
        notes.append(
            "- 权限模式: 只读 Plan Mode（禁止写仓库文件）" if zh else
            "- Permission mode: read-only Plan Mode (repo file writes disabled)"
        )
        next_step = (
            "当前处于只读 Plan Mode：先完成代码调研与方案定稿并交用户确认（切勿在 Plan Mode 内强写仓库文件）；"
            "退出 Plan Mode 后的第一步再落盘本阶段产物。" if zh else
            "Currently in read-only Plan Mode: complete research and finalize the plan for user approval "
            "without writing repo files; write this stage's artifacts as the first step after exiting Plan Mode."
        )
    elif not plan_mode and host in ("agy", "codex") and stage in ("NEEDS_SPEC", "NEEDS_PLAN"):
        next_step += (
            "（若使用宿主 Plan Mode 只读规划，先定稿，退出后的第一步再落盘）" if zh else
            " (if using host Plan Mode, finalize in read-only mode first, then write files as the first step after exiting)"
        )

    node = None if (lite_mode or plan_mode_active) else stop_node(root, module, stage)
    stop = stop_rules_block(node, zh)
    guard = lean_guard_block(stage, node, zh)
    info.update(
        facts=[
            stage,
            module,
            node,
            zh,
            static_notes,
            tuple(p["id"] for p in paused),
            bool(unmerged and unmerged[0] > 0),
            lite_mode,
            closed_milestone,
            drifted_current,
            has_harness if stage == "MODULE_DONE" else False,
        ] + (["plan-mode"] if plan_mode_active else []),
        stage=stage,
        module=module,
        open=current["open"],
        zh=zh,
        reuse_map_eligible=_lean_eligible(stage, node),
    )
    if zh:
        return (
            "当前阶段: **%s**\n\n- 能力图: 已有\n- 当前模块: `%s`（%s）\n%s\n%s\n建议下一步: %s%s%s"
            % (
                stage,
                module,
                "Build order 中下一个" if source == "next in Build order" else source,
                counts,
                "".join(n + "\n" for n in notes),
                next_step,
                stop,
                guard,
            )
        )
    return (
        "Current stage: **%s**\n\n- Capability map: present\n- Current module: `%s` (%s)\n%s\n%s"
        "\nSuggested next step: %s%s%s"
        % (stage, module, source, counts, "".join(n + "\n" for n in notes), next_step, stop, guard)
    )


def describe(root: Path, host: str | None = None,
             state_extra: str | None = None, last_state: str | None = None,
             plan_mode: bool = False) -> str:
    """The stage hint; with `state_extra`, ends with a checksum code and collapses unchanged turns."""
    root = Path(root)
    info: dict = {}
    text = _describe_body(root, host, info, plan_mode=plan_mode)
    if state_extra is None or "facts" not in info:
        return text + _reuse_map_block(root, info)
    code = state_key(*info["facts"], state_extra)
    if last_state != code:
        return text + _reuse_map_block(root, info) + "\n\n" + STATE_MARK % code
    return brief_line(root, info["stage"], info["module"], info["open"], code, info["zh"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--host", choices=["claude", "codex", "agy"])
    parser.add_argument("--config-lines", action="store_true")
    parser.add_argument("--hint-language", action="store_true")
    parser.add_argument("--node-rules", metavar="KIND")
    parser.add_argument("--state-extra")
    parser.add_argument("--last-state")
    parser.add_argument("--state-key", action="store_true")
    parser.add_argument("--stage")
    parser.add_argument("--node")
    parser.add_argument("--plan-mode", action="store_true")
    args = parser.parse_args()
    if args.state_key:
        root = Path(args.root)
        zh = hint_language(root) == "zh-CN"
        code = state_key(args.stage, args.node, zh, tuple(config_lines(root, args.host)), args.state_extra or "")
        print(code)
        print(brief_line(root, args.stage, None, None, code, zh))
        raise SystemExit(0)
    if args.node_rules is not None:
        sys.stdout.write(node_rules(args.node_rules))
        raise SystemExit(0)
    if args.hint_language:
        print(hint_language(Path(args.root)))
        raise SystemExit(0)
    if args.config_lines:
        print("\n".join(config_lines(Path(args.root), args.host)))
        raise SystemExit(0)
    print(describe(Path(args.root), args.host, args.state_extra, args.last_state, plan_mode=args.plan_mode))
