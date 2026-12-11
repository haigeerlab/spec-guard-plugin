#!/usr/bin/env python3
"""Read-only session facts for the phase hint: the location, the host and the state code of the last injection.

Only those three facts leave this module; no other transcript content does.
Anything unreadable is "unknown" (None), never a guess.
"""
from __future__ import annotations

import json
import os
import re
import select
import subprocess
import sys
import time

from module_stage import safe_fragment

TAIL_LIMIT = 4 * 1024 * 1024
INPUT_LIMIT = 1024 * 1024
INPUT_WAIT = 1.0


def _is_compaction(record) -> bool:
    """True when `record` is a host's compaction record: Claude's compact_boundary, Codex's compacted, or AGY CHECKPOINT."""
    if not isinstance(record, dict):
        return False
    return ((record.get("type") == "system" and record.get("subtype") == "compact_boundary")
            or record.get("type") == "compacted"
            or (record.get("type") == "CHECKPOINT" and record.get("source") in (None, "SYSTEM")))


def tail_lines(transcript_path) -> list | None:
    """The whole lines in the last TAIL_LIMIT bytes of the transcript, or None when it cannot be read."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return None
    try:
        with open(transcript_path, "rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            start = max(0, size - TAIL_LIMIT)
            handle.seek(start)
            tail = handle.read(TAIL_LIMIT)
    except OSError:
        return None
    lines = tail.split(b"\n")
    return lines[1:] if start > 0 else lines  # the first line was cut by the window


def _records(lines):
    """The JSON records among `lines`, newest first."""
    for line in reversed(lines):
        try:
            yield json.loads(line)
        except ValueError:
            continue


# quiet-injection (D5): the state code of the last spec-guard injection, so the hook can give one line when nothing
# changed.  Only what a host recorded as injected context counts -- Claude's hook_additional_context attachment and
# Codex's developer message -- never user or assistant text, where an agent may have quoted a code.  Only the code
# leaves this module.
_STATE = re.compile(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->")
_OURS = re.compile(r"(?m)^(## spec-guard local workflow|spec-guard: )")
_FULL_OURS = re.compile(r"(?m)^## spec-guard local workflow")
_SPOT_MARKER = re.compile(r"<!-- sg-spot: ([a-z0-9,-]+) -->")
_SKILL_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _injected(record) -> list:
    """The texts `record` holds as hook-injected context, newest last; [] for any other record."""
    if not isinstance(record, dict):
        return []
    if record.get("type") == "attachment":
        attachment = record.get("attachment")
        if isinstance(attachment, dict) and attachment.get("type") == "hook_additional_context":
            content = attachment.get("content")
            return [text for text in (content if isinstance(content, list) else [content]) if isinstance(text, str)]
    payload = record.get("payload") if record.get("type") == "response_item" else None
    if isinstance(payload, dict) and payload.get("type") == "message" and payload.get("role") == "developer":
        content = payload.get("content")
        return [item.get("text") for item in (content if isinstance(content, list) else [])
                if isinstance(item, dict) and item.get("type") == "input_text" and isinstance(item.get("text"), str)]
    if (record.get("type") == "SYSTEM_MESSAGE"
            and record.get("source") in ("SYSTEM_SDK", "SYSTEM")
            and isinstance(record.get("content"), str)):
        return [record["content"]]
    return []


def _is_user_turn(record) -> bool:
    """True when `record` marks a human user turn across AGY, Claude Code, or Codex."""
    if not isinstance(record, dict):
        return False
    rtype = record.get("type")
    if rtype == "USER_INPUT":
        return True
    if rtype == "user" and not record.get("isSidechain"):
        msg = record.get("message")
        content = msg.get("content") if isinstance(msg, dict) else record.get("content")
        if isinstance(content, list):
            return any(isinstance(item, dict) and item.get("type") != "tool_result" for item in content)
        return True
    payload = record.get("payload") if rtype == "response_item" else None
    if isinstance(payload, dict) and payload.get("type") == "message" and payload.get("role") == "user":
        return True
    return False


def _is_assistant_turn(record) -> bool:
    """True when `record` marks a model/assistant reply across AGY, Claude Code, or Codex."""
    if not isinstance(record, dict):
        return False
    rtype = record.get("type")
    if rtype == "assistant" and not record.get("isSidechain"):
        return True
    payload = record.get("payload") if rtype == "response_item" else None
    if isinstance(payload, dict) and payload.get("type") == "message" and payload.get("role") == "assistant":
        return True
    if rtype in ("PLANNER_RESPONSE", "ASSISTANT_RESPONSE"):
        return True
    if record.get("source") == "MODEL" and rtype != "USER_INPUT":
        return True
    return False


def spot_cooldown_ids(lines, max_turns: int = 4) -> list[str]:
    """Extract `<!-- sg-spot: ... -->` skill ids within a `max_turns`-turn window (turns 1..max_turns cooled, turn max_turns+1 released).

    Groups hook injections with their owning user turn regardless of whether the host persists hook context
    before or after the user record, and treats a trailing unanswered user record as the active invocation turn.
    """
    post_compaction: list[dict] = []
    for record in _records(lines or []):
        if _is_compaction(record):
            break
        post_compaction.append(record)
    post_compaction.reverse()

    turns: list[dict] = []
    pending_ids: list[str] = []
    for record in post_compaction:
        rec_ids: list[str] = []
        for text in _injected(record):
            for match in _SPOT_MARKER.finditer(text):
                for raw_id in match.group(1).split(","):
                    sid = raw_id.strip()
                    if _SKILL_ID.match(sid) and sid not in rec_ids:
                        rec_ids.append(sid)
        if rec_ids:
            if turns and not turns[-1]["has_reply"]:
                for sid in rec_ids:
                    if sid not in turns[-1]["ids"]:
                        turns[-1]["ids"].append(sid)
            else:
                for sid in rec_ids:
                    if sid not in pending_ids:
                        pending_ids.append(sid)

        if _is_user_turn(record):
            turns.append({"ids": list(pending_ids), "has_user": True, "has_reply": False})
            pending_ids.clear()
        elif _is_assistant_turn(record):
            if turns:
                turns[-1]["has_reply"] = True

    if pending_ids:
        turns.append({"ids": list(pending_ids), "has_user": False, "has_reply": False})
    if not turns:
        return []

    last = turns[-1]
    current_turn_idx = len(turns) - 1 if (last["has_user"] and not last["has_reply"] and not last["ids"]) else len(turns)
    found: list[str] = []
    seen: set[str] = set()
    for idx in range(len(turns) - 1, -1, -1):
        if current_turn_idx - idx >= max_turns:
            break
        for sid in turns[idx]["ids"]:
            if sid not in seen:
                seen.add(sid)
                found.append(sid)
    return found


def last_full_injection(lines, state_code: str | None = None) -> str | None:
    """Newest post-compaction full `spec-guard` injection (`## spec-guard local workflow`), stopping at first match.

    When `state_code` is provided, requires the injection's state marker to match it so cross-state/cross-project
    full hints never leak into a quiet-injection deduplication lookup.
    """
    for record in _records(lines or []):
        if _is_compaction(record):
            return None
        for text in reversed(_injected(record)):
            if _FULL_OURS.search(text):
                if state_code is not None:
                    codes = _STATE.findall(text)
                    if not codes or codes[-1] != state_code:
                        return None
                return text
    return None


def last_state(lines) -> str | None:
    """State code of the newest spec-guard injection in the tail; None when a compaction is newer or none is found.

    An injection without a code (a diagnostic) also gives None, so the next turn is full again.
    """
    for record in _records(lines or []):
        if _is_compaction(record):
            return None
        for text in reversed(_injected(record)):
            if _OURS.search(text):
                found = _STATE.findall(text)
                return found[-1] if found else None
    return None


# A Codex rollout's first record carries the whole base instructions (19-24 KB measured on 2026-10-08); the read
# stays bounded but leaves ample room.
FIRST_RECORD_LIMIT = 1 << 20


def _first_record(transcript_path):
    """The transcript's first record, or None when it is missing, cut off or not JSON."""
    if not isinstance(transcript_path, str) or not transcript_path:
        return None
    try:
        with open(transcript_path, "rb") as handle:
            first = handle.readline(FIRST_RECORD_LIMIT)
        if not first.endswith(b"\n"):  # cut off at the limit (or no line end at all): not a whole record
            return None
        return json.loads(first)
    except (OSError, ValueError):
        return None


def host_from_hook_input(text, transcript_path) -> str | None:
    """"codex" when the hook input itself says so (codex-command-wording), else None.

    Codex's UserPromptSubmit input carries its own `turn_id` extension (codex-rs/hooks/src/schema.rs) and a Codex
    rollout starts with a session_meta record; Claude Code's input has neither (measured 2026-10-09). The input
    never proves Claude, so phase-guard.sh decides the rest from the environment.
    """
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        data = None
    if isinstance(data, dict) and "turn_id" in data:
        return "codex"
    record = _first_record(transcript_path)
    if isinstance(record, dict) and record.get("type") == "session_meta":
        return "codex"
    if isinstance(data, dict) and any(key in data for key in ("invocationNum", "lastUserInput", "workspacePaths")):
        return "agy"
    return None


def transcript_path_from_hook_input(text) -> str | None:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    path = data.get("transcript_path")
    if not isinstance(path, str) or not path:
        path = data.get("transcriptPath")
    return path if isinstance(path, str) and path else None


def _git(root, *args) -> str | None:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def root_from_hook_input(text, fallback: str) -> str:
    """Git root of the hook input's `cwd` (or `workspacePaths[0]`), else `fallback`.

    A desktop worktree session can hand the hook a project directory that is the main checkout while the
    conversation runs in a linked worktree; the input's `cwd` is where the session actually is.
    """
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return fallback
    if not isinstance(data, dict):
        return fallback
    cwd = data.get("cwd")
    if not isinstance(cwd, str) or not cwd or not os.path.isdir(cwd):
        cwd = None
        wps = data.get("workspacePaths")
        if isinstance(wps, list):
            for wp in wps:
                if isinstance(wp, str) and wp and os.path.isdir(wp):
                    cwd = wp
                    break
    if not cwd:
        return fallback
    return _git(cwd, "rev-parse", "--show-toplevel") or fallback


def location_line(root, lang: str | None = None) -> str | None:
    """Branch (or detached commit) and worktree root of `root`, or None outside a git worktree.

    hint-language-follow: `lang` "zh-CN" gives the Chinese line; anything else the English one.
    """
    zh = lang == "zh-CN"
    top = _git(root, "rev-parse", "--show-toplevel")
    if not top:
        return None
    branch = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    if branch:
        head = ("分支 `%s`" if zh else "branch `%s`") % safe_fragment(branch)
    else:
        sha = _git(root, "rev-parse", "--short", "HEAD")
        if not sha:
            return None
        head = ("分离于 `%s`" if zh else "detached at `%s`") % safe_fragment(sha)
    if zh:
        return "位置: %s · worktree `%s`。请用户审阅或确认时，向用户说明这个位置。" % (head, safe_fragment(top))
    return ("Location: %s · worktree `%s`. State this location to the user whenever you ask them "
            "to review or confirm." % (head, safe_fragment(top)))


def read_hook_input(fd: int) -> str:
    """Hook input from fd, waiting at most INPUT_WAIT seconds; "" if it is over INPUT_LIMIT."""
    deadline = time.monotonic() + INPUT_WAIT
    chunks, size = [], 0
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            return ""  # the caller never closed stdin: treat the input as unavailable
        chunk = os.read(fd, 65536)
        if not chunk:
            return b"".join(chunks).decode("utf-8", "replace")
        size += len(chunk)
        if size > INPUT_LIMIT:
            return ""
        chunks.append(chunk)


def resolve_root_main(fallback: str) -> None:
    """`--resolve-root <fallback>`: the project root, then the hook input as one JSON line (empty if unusable)."""
    try:
        text = read_hook_input(sys.stdin.fileno())
        data = json.loads(text)
        line = json.dumps(data, ensure_ascii=False) if isinstance(data, dict) else ""
    except Exception:
        text, line = "", ""
    try:
        root = root_from_hook_input(text, fallback) if line else fallback
    except Exception:
        root = fallback
    print(root)
    print(line)


# receipt-hint-on-message: Claude Code delivers a message from another session as a prompt wrapped in
# <cross-session-message from-session="local_..." from-name="...">. Only the wrapper's two attributes are read.
_RECEIVED_TAG = re.compile(r"<cross-session-message\s[^>]*>")
_RECEIVED_SESSION = re.compile(r"^local_[A-Za-z0-9-]+$")


def received_from(text) -> tuple | None:
    """(sender name, session id) when the hook input's prompt is a forwarded session message, else None."""
    data = json.loads(text)
    prompt = data.get("prompt") if isinstance(data, dict) else None
    if not isinstance(prompt, str):
        return None
    prompt = prompt.lstrip()
    match = _RECEIVED_TAG.match(prompt) if prompt.startswith("<cross-session-message ") else None
    if not match:
        return None
    attributes = dict(re.findall(r'([a-z-]+)="([^"]*)"', match.group(0)))
    session = attributes.get("from-session", "")
    return (safe_fragment(attributes.get("from-name", ""), 79),
            session if _RECEIVED_SESSION.match(session) else "")


def main() -> None:
    if len(sys.argv) > 2 and sys.argv[1] == "--resolve-root":
        resolve_root_main(sys.argv[2])
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--received":
        try:
            found = received_from(read_hook_input(sys.stdin.fileno()))
        except Exception:
            found = None
        if found:
            print("received\t%s\t%s" % found)
        return
    if len(sys.argv) > 1 and sys.argv[1] == "--spot-cooldown":
        try:
            text = read_hook_input(sys.stdin.fileno())
            path = transcript_path_from_hook_input(text)
            ids = spot_cooldown_ids(tail_lines(path)) if path else []
        except Exception:
            ids = []
        print(",".join(ids))
        return
    try:
        text = read_hook_input(sys.stdin.fileno())
        path = transcript_path_from_hook_input(text)
    except Exception:  # a hook helper must never break the stage injection
        text, path = "", None
    try:
        last = last_state(tail_lines(path))
    except Exception:
        last = None
    try:
        lang = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--lang" else None
        location = location_line(sys.argv[1] if len(sys.argv) > 1 else ".", lang)
    except Exception:
        location = None
    try:
        host = host_from_hook_input(text, path)
    except Exception:
        host = None
    print(location or "")
    print(host or "")
    print(last or "")


if __name__ == "__main__":
    main()
