#!/usr/bin/env python3
"""Maintainer-only, read-only self-observation report (self-observation-report).

Reads the stage hints and tool friction signals hosts recorded in their own session logs
(Claude Code transcripts, Codex rollouts, AGY transcripts), and lists suspected problems.
It writes no file, contacts nothing, and is not shipped with the plugin.
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import os
import re
import sys
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

FRACTION = re.compile(r"\.(\d+)")


def parse_iso(text):
    """ISO time to aware UTC; fractions of any length are normalised to six digits for Python 3.9."""
    text = FRACTION.sub(lambda match: "." + (match.group(1) + "000000")[:6], text.strip().replace("Z", "+00:00"), count=1)
    return datetime.fromisoformat(text).astimezone(timezone.utc)

HEADINGS = ("## spec-guard ", "## agent-skills 链路状态")
STAGE = re.compile(r"(?:当前阶段|Current stage): \*\*(.+?)\*\*")
# quiet-injection: while the state code is unchanged the hint is one line, `spec-guard: <STAGE> · …`.
BRIEF = re.compile(r"^spec-guard: ([A-Z_]+) · .*<!-- spec-guard-state: [0-9a-f]{8} -->")
SUGGESTION_PREFIXES = ("Suggested next step:", "建议下一步:")
# phase-guard's own fallback sentences when python3 is missing or cannot run (no heading).
PYTHON3_PREFIX = "spec-guard: "
PYTHON3_STAGE = "python3 故障"
DIAGNOSTIC_STAGES = {"UNKNOWN", "MAP_INVALID", "?", PYTHON3_STAGE}
EXAMPLES = 3
# Fixtures and throwaway checkouts live here; their injections say nothing about real use.
TEMP_PREFIXES = ("/private/tmp/", "/private/var/folders/", "/tmp/", "/var/folders/")
MIN_SPAN = timedelta(hours=24)
UNOBSERVABLE = (
    "hook 进程失败：三个宿主（Claude Code / Codex / AGY）都不记录 hook 崩溃或无输出，看不到就不报，不等于没有。",
    "插件版本：注入文本不含版本号，只报首次与末次出现时间。",
)
AGY_WORKSPACE_RE = re.compile(r"(?m)(?:^|\])\s*Workspace:\s*(/[^\r\n]+)")
SAFE_TOOL_RE = re.compile(r"[^A-Za-z0-9_.:-]+")
ZERO_EXIT_RE = re.compile(r"(?mi)^(?:(?:Command|Process) exited with code|Exit code:)\s*0\b")
NONZERO_EXIT_RE = re.compile(r"(?mi)^(?:(?:Command|Process) exited with code|Exit code:)\s*[1-9]\d*\b")
S4_PLAN_RE = re.compile(
    r"(?i)(?:plan mode is on|editing tools are refused|"
    r"plan mode[^\n]{0,60}(?:read-only|blocked|refused|denied|disabled)|"
    r"cannot (?:edit|write)[^\n]{0,40}plan mode)"
)
S4_SANDBOX_RE = re.compile(
    r"(?i)(?:operation not permitted|permission denied|read-only file system|"
    r"sandbox[^\n]{0,40}(?:error|block|denied|refus|restrict))"
)


def _numbered_rows(path):
    """(line number, row) for every JSON object line; other lines still advance the count."""
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for number, line in enumerate(handle, 1):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield number, row


def _safe_iter_files(root, pattern):
    """Yield files matching `pattern` under `root`, skipping symlinks and symlinked directories."""
    base = Path(root)
    if base.is_symlink() or not base.is_dir():
        return
    for path in sorted(base.glob(pattern)):
        if path.is_symlink() or not path.is_file():
            continue
        cur = path.parent
        unsafe = False
        while cur != base and cur != cur.parent:
            if cur.is_symlink():
                unsafe = True
                break
            cur = cur.parent
        if not unsafe:
            yield path


def _segment_single(text):
    """(stage, suggestion) when text starts directly with a spec-guard injection, else None."""
    stripped = text.lstrip()
    if stripped.startswith(PYTHON3_PREFIX) and "python3" in text:
        return PYTHON3_STAGE, ""
    brief = BRIEF.match(stripped)
    if brief:
        return brief.group(1), ""
    if not stripped.startswith(HEADINGS):
        return None
    match = STAGE.search(text)
    suggestion = next((line.strip() for line in text.splitlines()
                       if line.strip().startswith(SUGGESTION_PREFIXES)), "")
    return (match.group(1).strip() if match else "?"), suggestion


def _segment(text):
    """(stage, suggestion) when text (raw or <SYSTEM_MESSAGE>-wrapped) holds a spec-guard injection."""
    if not isinstance(text, str):
        return None
    direct = _segment_single(text)
    if direct is not None:
        return direct
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith(HEADINGS) or BRIEF.match(stripped) or (stripped.startswith(PYTHON3_PREFIX) and "python3" in stripped):
            tail = lines[idx:]
            if tail and tail[-1].strip() == "</SYSTEM_MESSAGE>":
                tail = tail[:-1]
            return _segment_single("\n".join(tail))
    return None


def _event(host, when, project, session, line, parsed):
    stage, suggestion = parsed
    return {"time": when, "host": host, "project": os.path.realpath(project) if project else "?",
            "session": session or "?", "line": line, "stage": stage, "suggestion": suggestion}


def _when(text, since, counter):
    """Parsed time if at or after since; None otherwise.  Unparseable times are counted."""
    try:
        moment = parse_iso(text)
    except (AttributeError, TypeError, ValueError):
        counter[0] += 1
        return None
    return moment if moment >= since else None


def read_claude(claude_home, since):
    events, unparsed = [], [0]
    for path in _safe_iter_files(claude_home, "projects/*/*.jsonl"):
        for number, row in _numbered_rows(path):
            attachment = row.get("attachment")
            if row.get("type") != "attachment" or not isinstance(attachment, dict) \
                    or attachment.get("type") != "hook_additional_context":
                continue
            contents = attachment.get("content")
            segments = [s for s in map(_segment, contents if isinstance(contents, list) else [contents]) if s]
            if not segments:
                continue
            when = _when(row.get("timestamp"), since, unparsed)
            if when is None:
                continue
            events += [_event("claude", when, row.get("cwd"), row.get("sessionId"), number, s) for s in segments]
    return events, unparsed[0]


def read_codex(codex_home, since):
    events, unparsed = [], [0]
    for path in _safe_iter_files(codex_home, "sessions/*/*/*/*.jsonl"):
        project = thread = None
        for number, row in _numbered_rows(path):
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            if row.get("type") == "session_meta":
                source = payload.get("source")
                if isinstance(source, dict) and "subagent" in source:
                    break
                project, thread = payload.get("cwd"), payload.get("id")
                continue
            if row.get("type") != "response_item" or payload.get("role") != "developer":
                continue
            content = payload.get("content")
            segments = [s for s in (_segment(item.get("text")) for item in content if isinstance(item, dict))
                        if s] if isinstance(content, list) else []
            if not segments:
                continue
            when = _when(row.get("timestamp"), since, unparsed)
            if when is None:
                continue
            events += [_event("codex", when, project, thread, number, s) for s in segments]
    return events, unparsed[0]


def _agy_workspace(content):
    match = AGY_WORKSPACE_RE.search(content)
    return match.group(1).strip() if match else None


def read_agy(agy_home, since):
    events, unparsed = [], [0]
    for path in _safe_iter_files(agy_home, "brain/*/.system_generated/logs/transcript.jsonl"):
        session = path.parents[2].name
        project = None
        for number, row in _numbered_rows(path):
            if not project and isinstance(row.get("cwd"), str) and row.get("cwd"):
                project = row["cwd"]
            if row.get("type") != "SYSTEM_MESSAGE" or row.get("source") not in ("SYSTEM_SDK", "SYSTEM"):
                continue
            content = row.get("content")
            if not isinstance(content, str):
                continue
            if not project:
                project = _agy_workspace(content)
            seg = _segment(content)
            if not seg:
                continue
            when = _when(row.get("created_at") or row.get("timestamp"), since, unparsed)
            if when is None:
                continue
            events.append(_event("agy", when, project, session, number, seg))
    return events, unparsed[0]


def _safe_tool(name):
    cleaned = SAFE_TOOL_RE.sub("_", str(name or "").strip()).strip("_")
    return cleaned[:40] if cleaned else "tool"


def _s4_category(text):
    if not isinstance(text, str) or not text:
        return None
    if S4_PLAN_RE.search(text):
        return "plan-mode-write"
    if S4_SANDBOX_RE.search(text):
        return "sandbox-or-permission"
    return None


def _is_nonzero_exit(text):
    if not isinstance(text, str) or not text:
        return False
    head = "\n".join(text.splitlines()[:6])
    if ZERO_EXIT_RE.search(head):
        return False
    return bool(NONZERO_EXIT_RE.search(head))


class _FrictionTracker:
    """Tracks per-session tool failure streaks (S3) and hard permission/Plan-Mode refusals (S4)."""

    def __init__(self):
        self.streaks = {}
        self.out = []

    def record(self, when, host, project, session, line, tool, failed, s4_cat=None):
        t = _safe_tool(tool)
        if not failed:
            self.flush_tool(t)
            return
        proj = os.path.realpath(project) if project else "?"
        ev = {"time": when, "host": host, "project": proj,
              "session": session or "?", "line": line, "tool": t}
        self.streaks.setdefault(t, []).append(ev)
        if s4_cat:
            self.out.append(dict(ev, kind="S4", category=s4_cat))

    def flush_tool(self, tool):
        run = self.streaks.pop(tool, None)
        if run:
            self.out.append({"kind": "S3_RUN", "project": run[0]["project"], "tool": tool, "items": run})

    def flush_all(self):
        for tool in list(self.streaks):
            self.flush_tool(tool)


def _claude_result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(x.get("text", "")) for x in content if isinstance(x, dict))
    return ""


def read_claude_friction(claude_home, since):
    tracker, unparsed = _FrictionTracker(), [0]
    for path in _safe_iter_files(claude_home, "projects/*/*.jsonl"):
        tools = {}
        for number, row in _numbered_rows(path):
            if row.get("isSidechain"):
                continue
            rtype = row.get("type")
            msg = row.get("message")
            content = msg.get("content") if isinstance(msg, dict) else row.get("content")
            if not isinstance(content, list):
                continue
            if rtype == "assistant":
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "tool_use" and item.get("id"):
                        tools[item["id"]] = item.get("name")
            elif rtype == "user":
                results = [i for i in content if isinstance(i, dict) and i.get("type") == "tool_result"]
                if not results:
                    continue
                when = _when(row.get("timestamp"), since, unparsed)
                if when is None:
                    continue
                for item in results:
                    tool_name = tools.get(item.get("tool_use_id"), "tool")
                    failed = item.get("is_error") is True
                    err_text = _claude_result_text(item.get("content")) if failed else ""
                    tracker.record(when, "claude", row.get("cwd"), row.get("sessionId"),
                                   number, tool_name, failed, _s4_category(err_text))
        tracker.flush_all()
    return tracker.out, unparsed[0]


def _codex_eval_output(raw_output):
    if isinstance(raw_output, str):
        text = raw_output
    elif isinstance(raw_output, (dict, list)):
        text = json.dumps(raw_output, ensure_ascii=False)
    else:
        return False, None
    failed = None
    body_text = text
    if text.lstrip().startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                meta = obj.get("metadata") if isinstance(obj.get("metadata"), dict) else {}
                code = obj.get("exit_code") if "exit_code" in obj else meta.get("exit_code")
                if isinstance(code, int) and not isinstance(code, bool):
                    failed = code != 0
                if isinstance(obj.get("output"), str):
                    body_text = obj["output"]
        except ValueError:
            pass
    if failed is None:
        failed = _is_nonzero_exit(body_text) or _is_nonzero_exit(text)
    s4 = _s4_category(body_text) if failed else None
    return bool(failed), s4


def read_codex_friction(codex_home, since):
    tracker, unparsed = _FrictionTracker(), [0]
    for path in _safe_iter_files(codex_home, "sessions/*/*/*/*.jsonl"):
        project = thread = None
        calls = {}
        for number, row in _numbered_rows(path):
            payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
            rtype = row.get("type")
            if rtype == "session_meta":
                source = payload.get("source")
                if isinstance(source, dict) and "subagent" in source:
                    tracker.flush_all()
                    break
                project, thread = payload.get("cwd"), payload.get("id")
                continue
            if rtype != "response_item":
                continue
            ptype = payload.get("type")
            if ptype in ("function_call", "custom_tool_call") and payload.get("call_id"):
                calls[payload["call_id"]] = payload.get("name")
            elif ptype in ("function_call_output", "custom_tool_call_output"):
                when = _when(row.get("timestamp"), since, unparsed)
                if when is None:
                    continue
                tool_name = calls.get(payload.get("call_id"), "tool")
                failed, s4 = _codex_eval_output(payload.get("output"))
                tracker.record(when, "codex", project, thread, number, tool_name, failed, s4)
        tracker.flush_all()
    return tracker.out, unparsed[0]


def read_agy_friction(agy_home, since):
    tracker, unparsed = _FrictionTracker(), [0]
    for path in _safe_iter_files(agy_home, "brain/*/.system_generated/logs/transcript.jsonl"):
        session = path.parents[2].name
        project = None
        queue = deque()
        for number, row in _numbered_rows(path):
            if not project and isinstance(row.get("cwd"), str) and row.get("cwd"):
                project = row["cwd"]
            rtype = row.get("type")
            if rtype == "SYSTEM_MESSAGE" and not project and isinstance(row.get("content"), str):
                project = _agy_workspace(row["content"])
                continue
            if rtype == "PLANNER_RESPONSE" and row.get("status") in (None, "DONE"):
                tcs = row.get("tool_calls")
                if isinstance(tcs, list):
                    for tc in tcs:
                        if isinstance(tc, dict):
                            queue.append(tc.get("name"))
                continue
            if rtype != "GENERIC" or row.get("source") != "MODEL":
                continue
            status = row.get("status")
            if status not in ("DONE", "ERROR"):
                continue
            tool_name = queue.popleft() if queue else "tool"
            when = _when(row.get("created_at") or row.get("timestamp"), since, unparsed)
            if when is None:
                continue
            content = row.get("content") if isinstance(row.get("content"), str) else ""
            err = row.get("error") if isinstance(row.get("error"), str) else ""
            failed = status == "ERROR" or _is_nonzero_exit(content)
            s4 = _s4_category(err) or (_s4_category(content) if failed else None)
            tracker.record(when, "agy", project, session, number, tool_name, failed, s4)
        tracker.flush_all()
    return tracker.out, unparsed[0]


def is_temp(project):
    return project.startswith(TEMP_PREFIXES)


def normalise(text):
    return re.sub(r"\d+", "<n>", re.sub(r"`[^`]*`", "<id>", text))


def _short_id(text):
    """Four hex digits from CRC-32: a display id, not the capability-map fingerprint (hooks/spec-digest.py)."""
    return "%04x" % (zlib.crc32(text.encode("utf-8")) & 0xFFFF)


def project_hash(project):
    return _short_id(project)


def _fingerprint(signal, stage, suggestion):
    return "F-" + _short_id("%s|%s|%s" % (signal, stage, suggestion))


def _s1_runs(events, min_repeat):
    """Runs of unchanged (stage, suggestion) per project, long enough and at least MIN_SPAN from first to last."""
    by_project = {}
    for item in events:
        if item["stage"] not in DIAGNOSTIC_STAGES:
            by_project.setdefault(item["project"], []).append(item)
    for items in by_project.values():
        items.sort(key=lambda e: (e["time"], e["line"]))
        run = []
        for item in items + [None]:
            # Raw text, not normalised: a falling count or a new module id is progress, not repetition.
            key = None if item is None else (item["stage"], item["suggestion"])
            if run and key != (run[0]["stage"], run[0]["suggestion"]):
                if len(run) >= min_repeat and run[-1]["time"] - run[0]["time"] >= MIN_SPAN:
                    yield run
                run = []
            if item is not None:
                run.append(item)


def findings(events, min_repeat=20, friction_events=None, min_fail_streak=3):
    groups = {}

    def add(signal, items, raw_suggestion=None):
        for item in items:
            suggestion = normalise(raw_suggestion if raw_suggestion is not None else item["suggestion"])
            stage_val = item["stage"]
            key = _fingerprint(signal, stage_val, suggestion)
            groups.setdefault(key, {"fingerprint": key, "signal": signal, "stage": stage_val,
                                    "suggestion": suggestion, "items": []})["items"].append(item)

    add("S2", [e for e in events if e["stage"] in DIAGNOSTIC_STAGES])
    for run in _s1_runs(events, min_repeat):
        add("S1", run)
    for fev in (friction_events or ()):
        if fev.get("kind") == "S3_RUN" and len(fev.get("items") or ()) >= min_fail_streak:
            s3_items = [dict(it, stage=fev["tool"], suggestion="") for it in fev["items"]]
            add("S3", s3_items, raw_suggestion="同一工具连续失败")
        elif fev.get("kind") == "S4":
            label = "%s (%s)" % (fev["category"], fev["tool"])
            add("S4", [dict(fev, stage=label, suggestion="")], raw_suggestion="")
    out = []
    for group in groups.values():
        items = sorted(group.pop("items"), key=lambda e: (e["time"], e["line"]))
        group.update({
            "count": len(items),
            "sessions": len({e["session"] for e in items}),
            "projects": sorted({project_hash(e["project"]) for e in items}),
            "first": items[0]["time"], "last": items[-1]["time"],
            "examples": [{"project": project_hash(e["project"]), "session": e["session"][:6], "line": e["line"],
                          "host": e["host"]} for e in items[:EXAMPLES]],
        })
        out.append(group)
    return sorted(out, key=lambda f: (-f["count"], f["fingerprint"]))


def _iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _since(text):
    match = re.fullmatch(r"(\d+)d", text)
    if not match:
        raise argparse.ArgumentTypeError("--since 需要形如 14d 的天数")
    return datetime.now(timezone.utc) - timedelta(days=int(match.group(1)))


SIGNAL_NAMES = {"S1": "重复未变", "S2": "诊断态", "S3": "工具连续撞墙", "S4": "权限/沙箱/只读拒绝"}


def render(found, scanned, unparsed, reveal, excluded=0):
    lines = ["spec-guard 自观测报告（只读；扫描到 %d 段注入，无法解析 %d 行；已排除临时目录中的 %d 段）"
             % (scanned, unparsed, excluded), ""]
    if not found:
        lines.append("没有发现疑似问题。")
    for item in found:
        lines.append("[%s] %s %s  阶段 %s：%d 次 / %d 个会话 / %d 个项目" % (
            item["fingerprint"], item["signal"], SIGNAL_NAMES[item["signal"]], item["stage"],
            item["count"], item["sessions"], len(item["projects"])))
        if item["suggestion"]:
            lines.append("       建议行: %s" % item["suggestion"])
        lines.append("       %s → %s；项目 %s" % (_iso(item["first"]), _iso(item["last"]),
                                               ", ".join("project#" + p for p in item["projects"])))
        for ex in item["examples"]:
            lines.append("       例: %s project#%s 会话 %s 第 %d 行" % (ex["host"], ex["project"], ex["session"], ex["line"]))
    lines += ["", "无法观测:"] + ["- " + text for text in UNOBSERVABLE]
    if reveal:
        lines += ["", "项目对照（--reveal，仅限本机）:"] + ["- project#%s  %s" % (h, p) for h, p in sorted(reveal.items())]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="spec-guard maintainer self-observation report (read-only)")
    parser.add_argument("--since", type=_since, default="14d")
    parser.add_argument("--min-repeat", type=int, default=20)
    parser.add_argument("--min-fail-streak", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--reveal", action="store_true")
    parser.add_argument("--claude-home", default=str(Path.home() / ".claude"))
    parser.add_argument("--codex-home", default=str(Path.home() / ".codex"))
    parser.add_argument("--agy-home", default=str(Path.home() / ".gemini" / "antigravity"))
    args = parser.parse_args(argv)
    claude, claude_bad = read_claude(Path(args.claude_home), args.since)
    codex, codex_bad = read_codex(Path(args.codex_home), args.since)
    agy, agy_bad = read_agy(Path(args.agy_home), args.since)
    claude_f, claude_f_bad = read_claude_friction(Path(args.claude_home), args.since)
    codex_f, codex_f_bad = read_codex_friction(Path(args.codex_home), args.since)
    agy_f, agy_f_bad = read_agy_friction(Path(args.agy_home), args.since)
    all_injections = claude + codex + agy
    events = [e for e in all_injections if not is_temp(e["project"])]
    friction = [e for e in claude_f + codex_f + agy_f if not is_temp(e["project"])]
    excluded = len(all_injections) - len(events)
    unparsed = claude_bad + codex_bad + agy_bad + claude_f_bad + codex_f_bad + agy_f_bad
    found = findings(events, args.min_repeat, friction_events=friction, min_fail_streak=args.min_fail_streak)
    reveal = {project_hash(e["project"]): e["project"] for e in events + friction} if args.reveal else {}
    if args.json:
        data = {"scanned": len(events), "unparsed": unparsed, "excluded_temp": excluded,
                "unobservable": list(UNOBSERVABLE),
                "findings": [dict(f, first=_iso(f["first"]), last=_iso(f["last"])) for f in found]}
        if reveal:
            data["reveal"] = reveal
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(render(found, len(events), unparsed, reveal, excluded))
    return 0


if __name__ == "__main__":
    sys.exit(main())
