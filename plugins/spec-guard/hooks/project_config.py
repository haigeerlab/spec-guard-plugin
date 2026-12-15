"""Read, check and set the project configuration in `.agent/config.json`.

This is the only parser of that file: the phase hint, verify-artifacts and the config
command all call `load`.  A missing file means "nothing configured" and changes no
behaviour.  Anything else that is not a valid document is reported, never read as the
defaults, so a typo can never look like a setting that took effect.

`.agent/config.json` is repository content and the phase hint injects what this module
reports into an agent's context.  So problems are a fixed vocabulary of codes: no key
name, value or parse error from the file is ever echoed.  Reading uses `read_text`
(no symlink following, bounded size) and writing uses atomic temp-file replacement.
"""
from __future__ import annotations

import argparse
import contextlib
import difflib
import fcntl
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from capability_map import MODULE_ID
from state_paths import ENV as STATE_ENV, legacy_in_use, state_root

MAX_BYTES = 65536
MAX_DEPTH = 64

RELATIVE_PATH = Path(".agent") / "config.json"
VERSION = 1
LANGUAGE_TAG = re.compile(r"[a-z]{2,3}(-[A-Z][a-z]{3})?(-[A-Z]{2})?\Z")
CADENCES = ("separate", "combined")
WORKFLOWS = ("off", "strict", "lite")
SKILL_BRIDGE_MODES = ("auto", "pipeline-only", "off")
CONCURRENCY = ("off", "on")
# autonomy-tier: what each tier allows is defined by module-crew; spec-guard only stores, reads and reports it.
TIERS = ("strict", "standard", "relaxed")
# takeover-config / takeover-redefine: who does each step, from strictest to widest.  A preset expands to all three
# items; a custom object may omit items, which read as human.  Callers (autopilot, module-crew) act on it; spec-guard
# only stores it.  The requirement and a flow v2 Plan are not configurable (requirement-confirm-gate, plan-auto-approve).
ITEMS = {"design": ("human", "reviewer"), "merge": ("human", "auto"),
         "release": ("human", "prepare", "auto-confirm", "auto")}
HUMAN = {item: values[0] for item, values in ITEMS.items()}
PRESETS = {"none": dict(HUMAN), "design": dict(HUMAN, design="reviewer"),
           "merge": dict(HUMAN, design="reviewer", merge="auto"),
           # sg-gate-flow (rule 17): never the factory default; a project or module names it to use it.
           "autopilot": dict(HUMAN, design="reviewer", merge="auto", release="auto-confirm")}
# sg-gate-flow (rule 19): a custom object may name a preset; the items it writes override that preset's.
PRESET_KEY = "preset"
# takeover-redefine (assumptions 4, 5; Q1 A): the old values are read, never written.  The preset `plan` reads as
# none; the custom items spec and plan no longer apply to flow v2 modules.  Old-flow modules keep their old meaning
# through legacy(): who approves their Spec and Plan.
LEGACY_ITEMS = {"spec": ("human", "codex"), "plan": ("human", "codex")}
LEGACY_PRESETS = {"plan": dict(HUMAN)}
LEGACY_OF_PRESET = {"none": {"spec": "human", "plan": "human"}, "plan": {"spec": "human", "plan": "codex"},
                    "design": {"spec": "human", "plan": "codex"}, "merge": {"spec": "codex", "plan": "codex"},
                    "autopilot": {"spec": "codex", "plan": "codex"}}
ALL_ITEMS = {**ITEMS, **LEGACY_ITEMS}
LEGACY_NOTE = ("note: takeover=plan is read as none; to keep the second reviewer approving, set design "
               "(needs the user's words)")
LEGACY_ITEMS_NOTE = "note: spec and plan no longer apply to flow v2 modules; old-flow modules still read them"
# Q14 and 8.4 of the S101 plan: spec-guard stores these release values and only hints at the limits; autopilot enforces them.
RELEASE_LIMITS = ("note: the four pipeline plugins (spec-guard, module-crew, delegate, agent-relay) release at most at prepare",
                  "note: release=auto is only for projects that can roll back quickly; autopilot enforces both limits")
# config-per-key: a file with one of these problems is unusable as a whole; every other problem
# belongs to one key and leaves the rest of the file in effect.
STRUCTURAL = ("unreadable", "not-json", "not-an-object", "depth-exceeded", "version-invalid")
DEFAULTS = {"reviewCadence": "separate", "moduleConcurrency": "off", "takeover": "none", "moduleTakeover": {},
            "takeoverNarrowed": {}, "projectSections": {}, "designReview": "off", "workflow": "strict",
            "skillBridge": "auto", "reuseMap": "on"}
# project-sections: which flow v2 documents a project may extend, and the limits on one section name.
SECTION_DOCS = {"requirement": ("requirement", "small", "bug"), "design": ("design",), "regression": ("regression",)}
SECTION_LIMIT, SECTION_COUNT = 40, 10
SECTION_FORBIDDEN = re.compile(r"[|#\r\n]")


_BUILTIN_SECTIONS = {
    "requirement": ("目标", "给谁用", "使用场景", "业务规则和异常情形", "不做什么", "成功标准", "待定问题",
                    "Objective", "Users", "Scenarios", "Rules and exceptions", "Out of scope", "Success criteria",
                    "Open questions"),
    "small": ("做法", "回归用例", "Approach", "Regression cases"),
    "bug": ("复现步骤", "预期结果", "回归用例", "Steps to reproduce", "Expected result", "Regression cases"),
    "design": ("现状调研", "影响面", "实现方案", "接口和数据改动", "风险与回滚", "方案取舍",
               "Current state", "Impact", "Implementation", "Interface and data changes", "Risks and rollback",
               "Alternatives"),
    "regression": ("用例清单", "成功标准对照", "受影响的老功能",
                   "Cases", "Success criteria coverage", "Affected existing features"),
}


def read_text(path: Path) -> tuple[str | None, str]:
    """Return (text, state) without following a link or reading unbounded.

    Only a path with nothing at all at it is `absent`.  A dangling link, a link to a
    real file, a directory, a device, a fifo, something larger than `MAX_BYTES` and
    bytes that are not UTF-8 are all `invalid`.
    """
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError:
        return (None, "invalid" if os.path.lexists(path) else "absent")
    except OSError:
        return None, "invalid"
    try:
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None, "invalid"
            raw = stream.read(MAX_BYTES + 1)
    except OSError:
        return None, "invalid"
    if len(raw) > MAX_BYTES:
        return None, "invalid"
    try:
        return raw.decode("utf-8"), "configured"
    except UnicodeDecodeError:
        return None, "invalid"


def valid_sections(value: Any) -> bool:
    """project-sections: {document: [section name, ...]} for requirement, design and regression."""
    if not isinstance(value, dict):
        return False
    for doc, names in value.items():
        if doc not in SECTION_DOCS or not isinstance(names, list) or not names or len(names) > SECTION_COUNT:
            return False
        builtin = {name for group in SECTION_DOCS[doc] for name in _BUILTIN_SECTIONS[group]}
        seen = set()
        for name in names:
            if not isinstance(name, str):
                return False
            clean = name.strip()
            if not clean or len(clean) > SECTION_LIMIT or SECTION_FORBIDDEN.search(name) or clean in seen or clean in builtin:
                return False
            seen.add(clean)
    return True


def valid_takeover(value: Any) -> bool:
    """A takeover value as read: the new presets and items, or the old ones (takeover-redefine assumption 4)."""
    if isinstance(value, str):
        return value in PRESETS or value in LEGACY_PRESETS
    return isinstance(value, dict) and all(
        (item == PRESET_KEY and isinstance(value[item], str) and value[item] in PRESETS) or
        (isinstance(item, str) and item in ALL_ITEMS and value[item] in ALL_ITEMS[item]) for item in value)


def legacy_value(value: Any) -> bool:
    """takeover-redefine: an old value, which set refuses to write (the requirement item never existed)."""
    if isinstance(value, str):
        return value in LEGACY_PRESETS
    return isinstance(value, dict) and bool(set(value) & {"spec", "plan", "requirement"})


def expand(value: Any) -> dict[str, str]:
    """A valid takeover value as the three items, old values converted."""
    if isinstance(value, str):
        return dict(PRESETS.get(value) or LEGACY_PRESETS[value])
    return dict(PRESETS[value.get(PRESET_KEY, "none")], **{item: value[item] for item in ITEMS if item in value})


def legacy(value: Any) -> dict[str, str]:
    """takeover-redefine (Q1 A): who approves an old-flow module's Spec and Plan under this value.

    design=reviewer stands for the old plan=codex; an old item written in a custom object is read as written.
    """
    if isinstance(value, str):
        return dict(LEGACY_OF_PRESET[value])
    base = LEGACY_OF_PRESET[value.get(PRESET_KEY, "none")]
    if "design" in value:  # sg-gate-flow design review 1 #2: a written design still decides an unwritten plan
        plan = "codex" if value["design"] == "reviewer" else "human"
    else:
        plan = base["plan"]
    return {"spec": value.get("spec", base["spec"]), "plan": value.get("plan", plan)}


def all_items(value: Any) -> dict[str, str]:
    """The three items and the old-flow pair, as module_takeover returns them."""
    return {**expand(value), **legacy(value)}


def takeover_wider(items: dict[str, str], than: dict[str, str]) -> bool:
    return any(ITEMS[item].index(items[item]) > ITEMS[item].index(than[item]) for item in ITEMS)


# takeover-narrow: the order a step is taken back in (Q7, r3 Q13).  A preset steps down the preset ladder; a custom
# value hands back its outermost non-human item, release first; release goes straight back to human.
PRESET_LADDER = ("none", "design", "merge", "autopilot")
NARROW_ORDER = ("release", "merge", "design")
SOURCES = ("autopilot", "module-crew", "user")
REASON_MAX = 200
SCOPE_PROJECT = "project"
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")


def narrow_step(value: Any) -> Any:
    """The value one step stricter, or None when it is already the strictest."""
    if isinstance(value, str):
        if value in LEGACY_PRESETS:
            return "none"  # takeover-redefine: the old plan stands one step above none (AC6)
        index = PRESET_LADDER.index(value)
        return PRESET_LADDER[index - 1] if index else None
    items = expand(value)
    for item in NARROW_ORDER:
        if items[item] != "human":
            items[item] = "human"
            custom = {key: items[key] for key in ITEMS if items[key] != "human"}
            return custom or "none"
    # takeover-redefine: only old items left (e.g. {"plan": "codex"}); handing them back leaves none.
    return "none" if any(item != "human" for item in legacy(value).values()) else None


def narrower_or_equal(value: Any, than: Any) -> bool:
    return not takeover_wider(expand(value), expand(than))


def widen_steps(before: Any, after: Any) -> int:
    """How many narrow steps take `after` back to no wider than `before`; 0 when it is not wider."""
    steps, value = 0, after
    while not narrower_or_equal(value, before):
        value, steps = narrow_step(value), steps + 1
    return steps


def valid_reason(reason: Any) -> bool:
    return (isinstance(reason, str) and 0 < len(reason) <= REASON_MAX and reason.isprintable()
            and "\n" not in reason)


def valid_narrowed(value: Any) -> bool:
    """takeoverNarrowed: scope (project or a module id) -> {from, to, source, reason, at}."""
    return isinstance(value, dict) and all(
        isinstance(scope, str) and (scope == SCOPE_PROJECT or MODULE_ID.fullmatch(scope))
        and isinstance(record, dict) and set(record) == {"from", "to", "source", "reason", "at"}
        and valid_takeover(record["from"]) and valid_takeover(record["to"]) and record["source"] in SOURCES
        and valid_reason(record["reason"]) and isinstance(record["at"], str) and bool(STAMP.fullmatch(record["at"]))
        for scope, record in value.items())
VALIDATORS = {
    "artifactLanguage": lambda value: isinstance(value, str) and bool(LANGUAGE_TAG.fullmatch(value)),
    "reviewCadence": lambda value: value in CADENCES,
    "moduleConcurrency": lambda value: value in CONCURRENCY,
    "takeover": valid_takeover,
    # takeover-config: module id -> takeover value; the whole key is invalid when any entry is.
    "moduleTakeover": lambda value: isinstance(value, dict) and all(
        isinstance(key, str) and MODULE_ID.fullmatch(key) and valid_takeover(value[key]) for key in value),
    # takeover-narrow: written only by narrow (and kept in step by set); config cannot set or unset it.
    "takeoverNarrowed": valid_narrowed,
    "projectSections": valid_sections,
    # design-review: whether a normal flow v2 module's design goes to a second reviewer (old logic and cross-module always do).
    "designReview": lambda value: value in CONCURRENCY,
    "workflow": lambda value: value in WORKFLOWS,
    "skillBridge": lambda value: value in SKILL_BRIDGE_MODES,
    "reuseMap": lambda value: value in CONCURRENCY,
}
MANAGED = ("takeoverNarrowed",)
# takeover-config: retired keys (S101, "autonomyTier 退役吧"), not mapped to takeover.  A file that still has them is
# valid (problem "retired-key"), keeps them on writes and can unset them; they cannot be set.  Nothing reads their
# values any more: /map's autonomy field and module_tier were removed in interface 1.25.
RETIRED = {
    "autonomyTier": lambda value: value in TIERS,
    "moduleAutonomy": lambda value: isinstance(value, dict) and all(
        isinstance(key, str) and MODULE_ID.fullmatch(key) and value[key] in TIERS for key in value),
}
# Problems that leave the file in effect and do not fail `check`.
IGNORED = ("unknown-key", "retired-key")
# Per-module keys and what each entry must satisfy.
ENTRY_VALID = {"moduleTakeover": valid_takeover}
# Keys whose value is written one entry at a time with --module.
PER_MODULE = ("moduleTakeover",)
OWNED_ELSEWHERE: dict[str, str] = {}


def _exceeds_depth(document: dict[str, Any], limit: int = MAX_DEPTH) -> bool:
    stack: list[tuple[Any, int]] = [(value, 0) for value in document.values()]
    while stack:
        val, depth = stack.pop()
        if isinstance(val, (dict, list)):
            nd = depth + 1
            if nd > limit:
                return True
            children = val.values() if isinstance(val, dict) else val
            for sub in children:
                stack.append((sub, nd))
    return False


def parse_document(text: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
    """Parse and validate a config document into (values, problems, rest)."""
    try:
        document = json.loads(text)
    except ValueError:
        return {}, ["not-json"], {}
    if not isinstance(document, dict):
        return {}, ["not-an-object"], {}
    if _exceeds_depth(document):
        return {}, ["depth-exceeded"], {}
    version = document.get("version")
    if isinstance(version, bool) or version != VERSION:
        return {}, ["version-invalid"], {}
    if isinstance(version, float):
        exact_version = json.loads(text, parse_float=Decimal).get("version")
        if exact_version != Decimal(VERSION):
            return {}, ["version-invalid"], {}
    problems = ["unknown-key"] if set(document) - {"version"} - set(VALIDATORS) - set(RETIRED) else []
    if set(document) & set(RETIRED):
        problems.append("retired-key")
    values = {}
    for key, valid in VALIDATORS.items():
        if key in document:
            if valid(document[key]):
                values[key] = document[key]
            else:
                problems.append(key + "-invalid")
    rest = {key: value for key, value in document.items() if key != "version" and key not in values}
    return values, problems, rest


@contextlib.contextmanager
def project_write_lock(root: Path):
    """Advisory flock serializing spec-guard writers per project without polluting the repo.

    Serializes `setup`, `teardown`, `migrate`, and `project_config` CLI across concurrent agents;
    uncoordinated external editors are still detected via (dev, ino, bytes) snapshots + atomic replace.
    """
    resolved = str(Path(root).resolve())
    digest = hashlib.sha256(resolved.encode("utf-8")).hexdigest()
    lock_dir = state_root() / "locks"
    try:
        lock_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        lock_dir = Path(tempfile.gettempdir()) / "spec-guard-locks"
        lock_dir.mkdir(parents=True, exist_ok=True)
    lock_path = lock_dir / ("%s.lock" % digest)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield lock_path
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


@contextlib.contextmanager
def _verified_parent(path: Path, root: Path | None = None, create_missing: bool = False):
    """Open `path.parent` without traversing symlinks, yielding `(dir_fd, path.name)`."""
    dir_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_DIRECTORY", 0)
    if root is None:
        fd = os.open(path.parent, dir_flags)
        try:
            yield fd, path.name
        finally:
            os.close(fd)
        return
    base = Path(root).resolve()
    raw_root = Path(root)
    parent = Path(path).parent
    try:
        rel_parent = parent.relative_to(raw_root)
    except ValueError:
        try:
            rel_parent = parent.relative_to(base)
        except ValueError:
            rel_parent = parent if not parent.is_absolute() else Path(os.path.relpath(parent, raw_root))
    cur_fd = os.open(base, dir_flags)
    try:
        for part in rel_parent.parts:
            if part in ("", "."):
                continue
            try:
                next_fd = os.open(part, dir_flags, dir_fd=cur_fd)
            except FileNotFoundError:
                if not create_missing:
                    raise
                try:
                    os.mkdir(part, dir_fd=cur_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(part, dir_flags, dir_fd=cur_fd)
            os.close(cur_fd)
            cur_fd = next_fd
        yield cur_fd, path.name
    finally:
        os.close(cur_fd)


def verify_agent_dir(root: Path, require_exists: bool = False) -> tuple[bool, str]:
    """Verify `<root>/.agent` is not a symlink or non-directory (optionally requiring existence)."""
    try:
        with _verified_parent(Path(root) / RELATIVE_PATH, root=root, create_missing=False):
            return True, "ok"
    except FileNotFoundError:
        return (not require_exists, "absent")
    except OSError:
        return False, "unsafe"


def _read_snapshot_in_dir(
    dir_fd: int, name: str, max_bytes: int | None = MAX_BYTES
) -> tuple[bytes | None, str, tuple[int, int] | None, int | None]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        descriptor = os.open(name, flags, dir_fd=dir_fd)
    except FileNotFoundError:
        try:
            os.lstat(name, dir_fd=dir_fd)
            return None, "invalid", None, None
        except FileNotFoundError:
            return None, "absent", None, None
        except OSError:
            return None, "invalid", None, None
    except OSError:
        return None, "invalid", None, None
    try:
        with os.fdopen(descriptor, "rb") as stream:
            st = os.fstat(stream.fileno())
            if not stat.S_ISREG(st.st_mode):
                return None, "invalid", None, None
            raw = stream.read(max_bytes + 1) if max_bytes is not None else stream.read()
    except OSError:
        return None, "invalid", None, None
    if max_bytes is not None and len(raw) > max_bytes:
        return None, "invalid", None, None
    return raw, "present", (st.st_dev, st.st_ino), (st.st_mode & 0o777)


def read_file_snapshot(
    path: Path, max_bytes: int | None = MAX_BYTES, root: Path | None = None
) -> tuple[bytes | None, str, tuple[int, int] | None, int | None]:
    """Read regular file bytes without following symlinks: (raw_bytes, state, (dev, ino), mode)."""
    try:
        with _verified_parent(Path(path), root=root, create_missing=False) as (dir_fd, name):
            return _read_snapshot_in_dir(dir_fd, name, max_bytes=max_bytes)
    except FileNotFoundError:
        return None, "absent", None, None
    except OSError:
        return None, "invalid", None, None


def read_config_snapshot(
    root: Path,
) -> tuple[dict[str, Any], list[str], dict[str, Any], bytes, tuple[int, int] | None, int | None, bool]:
    """Read, decode, and validate `.agent/config.json` in one pass."""
    raw, state, identity, mode = read_file_snapshot(Path(root) / RELATIVE_PATH, root=root)
    if state == "absent":
        return {}, [], {}, b"", None, None, False
    if raw is None:
        return {}, ["unreadable"], {}, b"", None, None, True
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return {}, ["unreadable"], {}, raw, identity, mode, True
    values, problems, rest = parse_document(text)
    return values, problems, rest, raw, identity, mode, True


def _write_atomic_checked(
    path: Path,
    content: str | bytes,
    expected_existed: bool,
    expected_bytes: bytes = b"",
    expected_id: tuple[int, int] | None = None,
    mode: int | None = None,
    before_replace=None,
    root: Path | None = None,
    create_parent: bool = False,
) -> tuple[bytes, tuple[int, int]]:
    """Stage temp file via verified dir_fd, run pre-commit hook, check target unchanged, and commit."""
    encoded = content if isinstance(content, bytes) else content.encode("utf-8")
    with _verified_parent(Path(path), root=root, create_missing=create_parent) as (dir_fd, name):
        tmp_name = ".spec-guard-tmp-%s" % secrets.token_hex(8)
        tmp_flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(tmp_name, tmp_flags, 0o600 if mode is None else mode, dir_fd=dir_fd)
        completed = False
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
                if mode is not None:
                    os.fchmod(handle.fileno(), mode)
                tmp_st = os.fstat(handle.fileno())
            tmp_id = (tmp_st.st_dev, tmp_st.st_ino)
            if before_replace is not None:
                before_replace(encoded, tmp_id)
            if not expected_existed:
                _cur_raw, cur_state, _cur_id, _ = _read_snapshot_in_dir(dir_fd, name, max_bytes=None)
                if cur_state != "absent":
                    raise FileExistsError(f"{name} created concurrently")
                os.link(tmp_name, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass
                completed = True
                return encoded, tmp_id
            cur_raw, cur_state, cur_id, _ = _read_snapshot_in_dir(dir_fd, name, max_bytes=None)
            if cur_state != "present" or cur_raw != expected_bytes or (expected_id is not None and cur_id != expected_id):
                raise FileExistsError(f"{name} changed concurrently")
            os.replace(tmp_name, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            completed = True
            return encoded, tmp_id
        finally:
            if not completed:
                try:
                    os.unlink(tmp_name, dir_fd=dir_fd)
                except OSError:
                    pass


def rollback_file_checked(
    path: Path,
    existed: bool,
    backup_bytes: bytes | None,
    orig_mode: int | None,
    expected_written_bytes: bytes | None,
    expected_written_id: tuple[int, int] | None,
    root: Path | None = None,
) -> tuple[bool, str]:
    """Verify current file matches what this operation wrote, then restore backup or unlink."""
    if expected_written_bytes is None or expected_written_id is None:
        return False, "missing rollback written snapshot"
    if existed and backup_bytes is None:
        return False, "missing original backup snapshot"
    cur_raw, cur_state, cur_id, _ = read_file_snapshot(path, max_bytes=None, root=root)
    if cur_state != "present" or cur_raw != expected_written_bytes or cur_id != expected_written_id:
        return False, "modified, replaced, or deleted concurrently"
    if not existed:
        try:
            with _verified_parent(Path(path), root=root, create_missing=False) as (dir_fd, name):
                chk_raw, chk_state, chk_id, _ = _read_snapshot_in_dir(dir_fd, name, max_bytes=None)
                if chk_state != "present" or chk_raw != expected_written_bytes or chk_id != expected_written_id:
                    return False, "modified, replaced, or deleted concurrently"
                os.unlink(name, dir_fd=dir_fd)
            return True, ""
        except OSError as exc:
            return False, str(exc)
    if backup_bytes is None:
        return False, "missing original backup snapshot"
    try:
        _, restored_id = _write_atomic_checked(
            path,
            backup_bytes,
            expected_existed=True,
            expected_bytes=expected_written_bytes,
            expected_id=expected_written_id,
            mode=orig_mode,
            root=root,
        )
    except (OSError, FileExistsError) as exc:
        return False, str(exc)
    rb_raw, rb_state, rb_id, _ = read_file_snapshot(path, max_bytes=None, root=root)
    if rb_state != "present" or rb_raw != backup_bytes or rb_id != restored_id:
        return False, "readback mismatch"
    return True, ""


def rollback_journal_entry(
    path: Path,
    existed: bool,
    before_bytes: bytes | None,
    before_id: tuple[int, int] | None,
    orig_mode: int | None,
    after_bytes: bytes | None,
    after_id: tuple[int, int] | None,
    root: Path | None = None,
) -> tuple[bool, str]:
    """Reconcile a pre-commit journal entry against disk state: undo if landed, no-op if never landed."""
    cur_raw, cur_state, cur_id, _ = read_file_snapshot(path, max_bytes=None, root=root)
    if (
        after_bytes is not None
        and after_id is not None
        and cur_state == "present"
        and cur_raw == after_bytes
        and cur_id == after_id
    ):
        return rollback_file_checked(path, existed, before_bytes, orig_mode, after_bytes, after_id, root=root)
    if not existed and cur_state == "absent":
        return True, ""
    if existed and before_bytes is not None and before_id is not None:
        if cur_state == "present" and cur_raw == before_bytes and cur_id == before_id:
            return True, ""
        return False, "modified, replaced, or deleted concurrently"
    return False, "incomplete rollback journal or concurrent modification"


def atomic_move_no_overwrite(
    src: Path,
    dst: Path,
    expected_bytes: bytes,
    expected_id: tuple[int, int],
    root: Path | None = None,
) -> tuple[bool, str]:
    """Move `src` -> `dst` inside one verified dir_fd without overwriting an existing `dst`."""
    try:
        with _verified_parent(Path(src), root=root, create_missing=False) as (dir_fd, src_name):
            dst_name = Path(dst).name
            cur_raw, cur_state, cur_id, _ = _read_snapshot_in_dir(dir_fd, src_name, max_bytes=None)
            if cur_state != "present" or cur_raw != expected_bytes or cur_id != expected_id:
                return False, "source changed concurrently"
            _, dst_state, _, _ = _read_snapshot_in_dir(dir_fd, dst_name, max_bytes=None)
            if dst_state != "absent":
                return False, "destination already exists"
            os.link(src_name, dst_name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            chk_raw, chk_state, chk_id, _ = _read_snapshot_in_dir(dir_fd, src_name, max_bytes=None)
            if chk_state != "present" or chk_raw != expected_bytes or chk_id != expected_id:
                try:
                    os.unlink(dst_name, dir_fd=dir_fd)
                except OSError:
                    pass
                return False, "source changed during move"
            try:
                os.unlink(src_name, dir_fd=dir_fd)
            except OSError as exc:
                try:
                    os.unlink(dst_name, dir_fd=dir_fd)
                except OSError:
                    pass
                return False, str(exc)
            return True, ""
    except FileExistsError:
        return False, "destination appeared concurrently"
    except OSError as exc:
        return False, str(exc)


def rollback_move_checked(
    src: Path,
    dst: Path,
    expected_bytes: bytes | None,
    expected_id: tuple[int, int] | None,
    root: Path | None = None,
) -> tuple[bool, str]:
    """Undo a forward move when `dst` still holds our file and `src` is absent."""
    if expected_bytes is None or expected_id is None:
        return False, "missing move snapshot"
    try:
        with _verified_parent(Path(src), root=root, create_missing=False) as (dir_fd, src_name):
            dst_name = Path(dst).name
            dst_raw, dst_state, dst_id, _ = _read_snapshot_in_dir(dir_fd, dst_name, max_bytes=None)
            _, src_state, _, _ = _read_snapshot_in_dir(dir_fd, src_name, max_bytes=None)
            if src_state != "absent":
                if src_state == "present":
                    src_raw, _, src_id, _ = _read_snapshot_in_dir(dir_fd, src_name, max_bytes=None)
                    if src_raw == expected_bytes and src_id == expected_id:
                        if dst_state == "absent":
                            return True, ""
                        if dst_state == "present" and dst_raw == expected_bytes and dst_id == expected_id:
                            os.unlink(dst_name, dir_fd=dir_fd)
                            return True, ""
                return False, "source path conflict"
            if dst_state != "present" or dst_raw != expected_bytes or dst_id != expected_id:
                return False, "destination modified or missing concurrently"
            os.link(dst_name, src_name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            os.unlink(dst_name, dir_fd=dir_fd)
            return True, ""
    except (OSError, FileExistsError) as exc:
        return False, str(exc)


class ProjectTransaction:
    """Shared journaled backup, atomic commit, and idempotent rollback across setup/teardown/migrate."""

    def __init__(self, root: Path, backup_dir: Path) -> None:
        self.root = Path(root)
        self.backup_dir = Path(backup_dir)
        self.journal_path = self.backup_dir / "journal.json"
        self.journal: list[dict[str, Any]] = []
        self.created_dirs: list[str] = []
        self._rolled_back = False
        self._rollback_ok = False
        self._rollback_errors: list[str] = []

    def _save_journal(self) -> None:
        self.journal_path.write_text(json.dumps(self.journal, ensure_ascii=False), encoding="utf-8")

    def record_created_dir(self, rel: str) -> None:
        self.created_dirs.append(rel)

    def commit_write(
        self,
        path: Path,
        content: str | bytes,
        existed: bool,
        before_bytes: bytes,
        before_id: tuple[int, int] | None,
        mode: int | None,
        create_parent: bool = False,
    ) -> tuple[bytes, tuple[int, int]]:
        idx = len(self.journal)
        bak_name: str | None = None
        if existed:
            bak_name = f"bak_{idx}.bin"
            (self.backup_dir / bak_name).write_bytes(before_bytes)
        entry: dict[str, Any] = {
            "op": "write",
            "rel": os.path.relpath(path, self.root),
            "existed": existed,
            "bak_name": bak_name,
            "before_id": list(before_id) if before_id is not None else None,
            "mode": mode,
            "after_name": None,
            "after_id": None,
        }
        self.journal.append(entry)
        self._save_journal()

        def _before_replace(encoded: bytes, tmp_id: tuple[int, int]) -> None:
            after_name = f"after_{idx}.bin"
            (self.backup_dir / after_name).write_bytes(encoded)
            entry["after_name"] = after_name
            entry["after_id"] = list(tmp_id)
            self._save_journal()

        return _write_atomic_checked(
            path,
            content,
            expected_existed=existed,
            expected_bytes=before_bytes,
            expected_id=before_id,
            mode=mode,
            before_replace=_before_replace,
            root=self.root,
            create_parent=create_parent,
        )

    def commit_move(self, src: Path, dst: Path, src_bytes: bytes, src_id: tuple[int, int]) -> None:
        idx = len(self.journal)
        bytes_name = f"move_{idx}.bin"
        (self.backup_dir / bytes_name).write_bytes(src_bytes)
        entry: dict[str, Any] = {
            "op": "move",
            "src_rel": os.path.relpath(src, self.root),
            "dst_rel": os.path.relpath(dst, self.root),
            "bytes_name": bytes_name,
            "id": list(src_id),
        }
        self.journal.append(entry)
        self._save_journal()
        ok, reason = atomic_move_no_overwrite(src, dst, src_bytes, src_id, root=self.root)
        if not ok:
            raise RuntimeError(f"停用 {entry['src_rel']} 失败（{reason}）")

    def mark_clean(self) -> None:
        (self.backup_dir / "tx_clean").touch()

    def _read_backup_bytes(self, name: str | None) -> tuple[bytes | None, str | None]:
        if not name:
            return None, None
        try:
            return (self.backup_dir / name).read_bytes(), None
        except OSError as exc:
            return None, f"failed reading backup {name}: {exc}"

    def rollback(self) -> tuple[bool, list[str]]:
        if self._rolled_back:
            return self._rollback_ok, list(self._rollback_errors)
        errors: list[str] = []
        try:
            for entry in reversed(self.journal):
                if entry["op"] == "move":
                    src = self.root / entry["src_rel"]
                    dst = self.root / entry["dst_rel"]
                    raw, raw_err = self._read_backup_bytes(entry.get("bytes_name"))
                    eid = tuple(entry["id"]) if entry.get("id") is not None else None
                    try:
                        s_raw, s_state, s_id, _ = read_file_snapshot(src, max_bytes=None, root=self.root)
                        _, d_state, _, _ = read_file_snapshot(dst, max_bytes=None, root=self.root)
                    except OSError as exc:
                        errors.append(f"{entry['src_rel']}: {exc}")
                        continue
                    if raw is not None and eid is not None and s_state == "present" and s_raw == raw and s_id == eid and d_state == "absent":
                        continue
                    if raw_err is not None:
                        errors.append(f"{entry['src_rel']}: {raw_err}")
                        continue
                    try:
                        ok, reason = rollback_move_checked(src, dst, raw, eid, root=self.root)
                    except OSError as exc:
                        ok, reason = False, str(exc)
                    if not ok:
                        errors.append(f"{entry['src_rel']}: {reason}")
                else:
                    p = self.root / entry["rel"]
                    bak_name = entry.get("bak_name")
                    after_name = entry.get("after_name")
                    before_bytes, bak_err = self._read_backup_bytes(bak_name)
                    if bak_err is not None:
                        errors.append(f"{entry['rel']}: {bak_err}")
                        continue
                    after_bytes, after_err = self._read_backup_bytes(after_name)
                    if after_err is not None:
                        errors.append(f"{entry['rel']}: {after_err}")
                        continue
                    before_id = tuple(entry["before_id"]) if entry.get("before_id") is not None else None
                    after_id = tuple(entry["after_id"]) if entry.get("after_id") is not None else None
                    try:
                        ok, reason = rollback_journal_entry(
                            p, entry["existed"], before_bytes, before_id, entry["mode"], after_bytes, after_id, root=self.root
                        )
                    except OSError as exc:
                        ok, reason = False, str(exc)
                    if not ok:
                        errors.append(f"{entry['rel']}: {reason}")
            for dname in reversed(self.created_dirs):
                dpath = self.root / dname
                try:
                    if dpath.is_dir() and not dpath.is_symlink() and not any(dpath.iterdir()):
                        dpath.rmdir()
                except OSError as exc:
                    errors.append(f"{dname}: {exc}")
        finally:
            self._rollback_errors = list(errors)
            self._rollback_ok = not errors
            self._rolled_back = True
            if self._rollback_ok:
                self.mark_clean()
        return self._rollback_ok, list(self._rollback_errors)


def load(root: Path) -> tuple[dict[str, Any], list[str]]:
    """(values, problems).  A STRUCTURAL problem empties `values`; any other problem drops only its key."""
    text, state = read_text(Path(root) / RELATIVE_PATH)
    if state == "absent":
        return {}, []
    if text is None:
        return {}, ["unreadable"]
    values, problems, _rest = parse_document(text)
    return values, problems


def module_takeover(root: Path, module_id: str) -> tuple[dict[str, str], str]:
    """takeover-config: the only reader of a module's effective takeover, as (four items, source)."""
    return module_takeovers(root, [module_id])[1][module_id]


def module_takeovers(root: Path, module_ids) -> tuple[dict[str, str], dict[str, tuple[dict[str, str], str]]]:
    """(project items, {id: (items, source)}) from one read of the file.

    A module's own entry wins; otherwise the project's takeover applies, else none.  An invalid key falls back to the
    next layer with the source "default (config invalid)".  spec-guard never caps a module at the project's value.
    """
    values, problems = load(root)
    if "takeover" in values:
        project, source = all_items(values["takeover"]), "takeover"
    elif _structural(problems) or "takeover-invalid" in problems:
        project, source = all_items("none"), "default (config invalid)"
    else:
        project, source = all_items("none"), "default"
    entries = values.get("moduleTakeover", {})
    if "moduleTakeover-invalid" in problems:
        source = "default (config invalid)"
    return project, {module: (all_items(entries[module]), "moduleTakeover") if module in entries
                     else (dict(project), source) for module in module_ids}


def module_preset(root: Path, module_id: str) -> str | None:
    """sg-gate-flow (rule 21): the preset the module's effective takeover names, or None for an object without one.

    The layer is the one module_takeovers reads (module entry, project, default); an invalid layer falls through the
    same way, so the name always matches the items that function returns.
    """
    values, problems = load(root)
    entries = {} if "moduleTakeover-invalid" in problems else values.get("moduleTakeover", {})
    if module_id in entries:
        value = entries[module_id]
    elif "takeover" in values:
        value = values["takeover"]
    else:
        value = "none"
    if isinstance(value, str):
        return value if value in PRESETS else "none"  # an old preset (plan) reads as none
    return value.get(PRESET_KEY)


def takeover_origin(root: Path, module_id: str) -> str:
    """takeover-redefine (assumption 8): where a module's takeover comes from, for the phase hint only.

    moduleTakeover, takeover, default, takeover-invalid (the project value is unusable) or moduleTakeover-invalid
    (the module inherits the project value because the per-module key is unusable).  /map's `source` is unchanged.
    """
    values, problems = load(root)
    if module_id in values.get("moduleTakeover", {}):
        return "moduleTakeover"
    if "moduleTakeover-invalid" in problems:
        return "moduleTakeover-invalid"
    if "takeover" in values:
        return "takeover"
    return "takeover-invalid" if _structural(problems) or "takeover-invalid" in problems else "default"


def _items_line(items: dict[str, str]) -> str:
    return " ".join("%s=%s" % (item, items[item]) for item in ITEMS)


def _legacy_line(value: Any) -> str:
    pair = legacy(value)
    return "old-flow modules: spec=%s plan=%s" % (pair["spec"], pair["plan"])


def _legacy_notes(value: Any) -> list[str]:
    """takeover-redefine: what an old value means now, for show and the set preview."""
    if isinstance(value, str):
        return [LEGACY_NOTE] if value in LEGACY_PRESETS else []
    return [LEGACY_ITEMS_NOTE] if isinstance(value, dict) and set(value) & set(LEGACY_ITEMS) else []


def module_concurrency(root: Path) -> bool:
    """module-concurrency-switch: the only reader of the switch.  Unset, `off`, an invalid value or file is off."""
    return load(root)[0].get("moduleConcurrency") == "on"


def reuse_map_enabled(root: Path) -> bool:
    """Return True unless `.agent/config.json` explicitly disables `reuseMap` (`"off"`)."""
    return load(root)[0].get("reuseMap", DEFAULTS["reuseMap"]) != "off"


def summary(root: Path) -> list[dict[str, Any]]:
    """Every configurable item with its effective value and where that value comes from."""
    values, problems = load(root)
    items = []
    for key in VALIDATORS:
        if key in values:
            value, source = values[key], str(RELATIVE_PATH)
        else:
            value, source = DEFAULTS.get(key, "unset"), "default"
        items.append({"key": key, "value": value, "source": source,
                      "editWith": "/spec-guard:config"})
    for item in items:
        if (set(problems) & set(STRUCTURAL)) or item["key"] + "-invalid" in problems:
            item["source"] = "default (config invalid)"
        # takeover-redefine: the value as read -- the three items and the old-flow pair -- next to the stored one.
        if item["key"] == "takeover":
            item["effective"], item["legacy"] = expand(item["value"]), legacy(item["value"])
        elif item["key"] == "moduleTakeover":
            item["effective"] = {module: expand(value) for module, value in item["value"].items()}
            item["legacy"] = {module: legacy(value) for module, value in item["value"].items()}
    return items


def _ignored(root: Path) -> bool:
    done = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", str(RELATIVE_PATH)],
                          capture_output=True, check=False)
    return done.returncode == 0


def render(values: dict[str, Any], rest: dict[str, Any] | None = None) -> str:
    """Canonical text, so rewriting the same values is a no-op diff.

    config-per-key: `rest` holds the file's other keys (unknown keys, invalid values) in file order; they
    are written back unchanged after the valid known keys, so a write never drops what it did not set.
    """
    document = {"version": VERSION, **{key: values[key] for key in VALIDATORS if key in values}, **(rest or {})}
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def _rest(root: Path, values: dict[str, Any]) -> dict[str, Any]:
    """The keys `load` did not return, in file order; only called when the file has no STRUCTURAL problem."""
    text, _ = read_text(Path(root) / RELATIVE_PATH)
    document = json.loads(text) if text is not None else {}
    return {key: value for key, value in document.items() if key != "version" and key not in values}


def _structural(problems: list[str]) -> bool:
    return bool(set(problems) & set(STRUCTURAL))


def _show(root: Path, as_json: bool) -> int:
    values, problems = load(root)
    items = summary(root)
    ignored = (root / RELATIVE_PATH).exists() and _ignored(root)
    if as_json:
        print(json.dumps({"items": items, "problems": problems, "gitignored": ignored},
                         ensure_ascii=False, sort_keys=True))
        return 0
    for item in items:
        print("%-16s %-24s source: %-26s edit: %s" % (item["key"], item["value"], item["source"], item["editWith"]))
        if item["key"] == "takeover":
            print("%-16s effective: %s · %s" % ("", _items_line(item["effective"]), _legacy_line(item["value"])))
            for note in _legacy_notes(item["value"]):
                print("%-16s %s" % ("", note))
        elif item["key"] == "moduleTakeover":
            for module, value in item["value"].items():
                print("%-16s %s: %s · %s" % ("", module, _items_line(item["effective"][module]), _legacy_line(value)))
                for note in _legacy_notes(value):
                    print("%-16s %s" % ("", note))
    if "retired-key" in problems:
        text, _ = read_text(root / RELATIVE_PATH)
        document = json.loads(text) if text is not None else {}
        for key in RETIRED:
            if key in document:
                print("%-16s retired, not in effect; set takeover instead (spec/takeover-config.md); "
                      "remove it with unset --key %s" % (key, key))
    if _structural(problems):
        print("\n%s is invalid (%s); its items fall back to defaults until it is fixed."
              % (RELATIVE_PATH, ", ".join(problems)))
    elif problems:
        print("\n%s: %s ignored; the other settings apply." % (RELATIVE_PATH, ", ".join(problems)))
    if ignored:
        print("\nwarning: %s is matched by .gitignore, so the team does not share this configuration."
              % RELATIVE_PATH)
    # runtime-state-layout: facts only; nothing here suggests deleting a directory that holds records.
    print("\nmachine state: %s%s" % (state_root(), " (from %s)" % STATE_ENV if os.environ.get(STATE_ENV) else ""))
    for legacy in legacy_in_use():
        print("legacy directory still read: %s (until %s exists)" % (legacy, state_root() / legacy.name))
    return 0


def _change(root: Path, key: str, value: str | None, confirm: bool, module: str | None = None) -> int:
    if key in OWNED_ELSEWHERE:
        print("%s is not stored in %s; change it with %s" % (key, RELATIVE_PATH, OWNED_ELSEWHERE[key]))
        return 2
    if key in RETIRED and (value is not None or module is not None):
        print("%s is retired (takeover-config); set takeover or moduleTakeover instead" % key)
        return 2
    if key in MANAGED:
        print("%s is kept by narrow and by set; it cannot be set or unset directly" % key)
        return 2
    if key not in VALIDATORS and key not in RETIRED:
        print("unknown-key: configurable keys are %s" % ", ".join(VALIDATORS))
        return 2
    if module is not None and key not in PER_MODULE:
        print("--module only applies to %s" % ", ".join(PER_MODULE))
        return 2
    if key in PER_MODULE and value is not None and module is None:
        print("%s is set one module at a time: add --module <module-id>" % key)
        return 2
    if module is not None and not MODULE_ID.fullmatch(module):
        print("%s-invalid: --module takes a kebab-case module id" % key)
        return 2
    if isinstance(value, str) and key == "projectSections":
        try:
            value = json.loads(value)
        except ValueError:
            print("projectSections-invalid: --value takes a JSON object, e.g. '{\"design\": [\"浏览器兼容\"]}'")
            return 2
    if isinstance(value, str) and value.startswith("{") and key in ("takeover", "moduleTakeover"):
        try:
            value = json.loads(value)
        except ValueError:
            print("%s-invalid: --value takes a preset name or a JSON object" % key)
            return 2
    if key in ("takeover", "moduleTakeover") and value is not None and legacy_value(value):
        print("takeover-legacy: plan, spec, plan and requirement are old values, read but no longer written; use "
              "none, design, merge or autopilot, or an object of design (human/reviewer), merge and release "
              "(it may name a preset to start from, e.g. {\"preset\": \"autopilot\", \"release\": \"human\"}). "
              "The old plan "
              "corresponds to design (needs the user's words)")
        return 2
    if module is not None and value is not None and not ENTRY_VALID[key](value):
        print("%s-invalid: see spec/%s.md for the accepted values"
              % (key, "module-autonomy" if key == "moduleAutonomy" else "takeover-config"))
        return 2
    if module is None and value is not None and not VALIDATORS[key](value):
        if key == "workflow":
            print("workflow-invalid: accepted values are %s" % ", ".join(WORKFLOWS))
        elif key == "skillBridge":
            print("skillBridge-invalid: accepted values are %s" % ", ".join(SKILL_BRIDGE_MODES))
        elif key == "reuseMap":
            print("reuseMap-invalid: accepted values are %s" % ", ".join(CONCURRENCY))
        else:
            print("%s-invalid: see spec/project-config.md for the accepted values" % key)
        return 2
    def _apply() -> int:
        prepared = _prepare_snapshot(root)
        if isinstance(prepared, int):
            return prepared
        values, rest, before, raw_before, id_before, mode_before, existed_before = prepared
        rest.pop(key, None)
        updated = dict(values)
        val = value
        if module is not None:
            entries = dict(values.get(key, {}))
            if val is None:
                entries.pop(module, None)
            else:
                entries[module] = val
            val = entries if entries else None
        if val is None:
            updated.pop(key, None)
        else:
            updated[key] = val
        if key in ("takeover", "moduleTakeover"):
            refused = _keep_narrowed(values, updated)
            if refused:
                print(refused)
                return 2
            rest.pop("takeoverNarrowed", None)
        after = render(updated, rest)
        _print_diff(before, after)
        shown = (val or {}).get(module) if module is not None else val
        if key in ("takeover", "moduleTakeover") and shown is not None:
            items = expand(shown)
            print("takeover: %s" % _items_line(items))
            print(_legacy_line(shown))
            old = values.get("moduleTakeover", {}).get(module) if module is not None else values.get("takeover")
            for note in (_legacy_notes(old) if old is not None else []):
                print(note.replace("note: ", "note: before this change, ", 1))
            if module is not None:
                project = expand(values["takeover"]) if "takeover" in values else dict(HUMAN)
                if takeover_wider(items, project):
                    print("note: %s 的接管档位宽于项目（%s）；spec-guard 不截断，按项目截断由调用方做"
                          % (module, _items_line(project)))
            if items["release"] in ("auto-confirm", "auto"):
                print("\n".join(RELEASE_LIMITS))
            retired = [name for name in RETIRED if name in rest]
            if retired:  # M3 rework: the takeover replaces them; say so where the user sets it
                one = len(retired) == 1
                print("note: %s %s retired and not in effect; the takeover above replaces %s. Remove with %s"
                      % (", ".join(retired), "is" if one else "are", "it" if one else "them",
                         " and ".join("unset --key %s" % name for name in retired)))
        return _commit(
            root, updated, rest, after, confirm,
            expected_existed=existed_before, expected_bytes=raw_before,
            expected_id=id_before, expected_mode=mode_before,
        )

    if confirm:
        with project_write_lock(root):
            return _apply()
    return _apply()


def _scope_value(values: dict[str, Any], scope: str) -> Any:
    project = values.get("takeover", DEFAULTS["takeover"])
    return project if scope == SCOPE_PROJECT else values.get("moduleTakeover", {}).get(scope, project)


def _keep_narrowed(values: dict[str, Any], updated: dict[str, Any]) -> str | None:
    """takeover-narrow: a narrowed scope widens one step at a time; the record goes once it is back at `from`.

    Edits `updated` in place and returns the refusal text, or None.
    """
    records = dict(values.get("takeoverNarrowed", {}))
    for scope, record in list(records.items()):
        before, after = _scope_value(values, scope), _scope_value(updated, scope)
        if isinstance(record["from"], str) and record["from"] in LEGACY_PRESETS and after in ("none", "design"):
            del records[scope]  # takeover-redefine (assumption 4): none or design restores a scope narrowed from plan
            continue
        if expand(before) == expand(after):
            continue
        if widen_steps(before, after) > 1:
            return ("takeover-narrowed: %s was narrowed (from %s); widen it one step at a time"
                    % (scope, _items_line(expand(record["from"]))))
        if narrower_or_equal(record["from"], after):
            del records[scope]
        else:
            records[scope] = dict(record, to=after)
    if records:
        updated["takeoverNarrowed"] = records
    else:
        updated.pop("takeoverNarrowed", None)
    return None


def _print_diff(before: str, after: str) -> None:
    diff = "".join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                        fromfile=str(RELATIVE_PATH) + " (current)",
                                        tofile=str(RELATIVE_PATH) + " (proposed)"))
    print(diff if diff else "no change: %s already has this value" % RELATIVE_PATH)


def _commit(
    root: Path,
    updated: dict[str, Any],
    rest: dict[str, Any],
    after: str,
    confirm: bool,
    expected_existed: bool | None = None,
    expected_bytes: bytes = b"",
    expected_id: tuple[int, int] | None = None,
    expected_mode: int | None = None,
) -> int:
    """Preview stops here; --confirm writes atomically inside project lock and reads back."""
    if not confirm:
        print("\npreview only; nothing was written. Re-run with --confirm to apply.")
        return 0
    if len(after.encode("utf-8")) > MAX_BYTES:
        print("config-unwritable: %s exceeds %d bytes" % (RELATIVE_PATH, MAX_BYTES))
        return 2
    path = root / RELATIVE_PATH
    try:
        if expected_existed is None:
            _written, written_id = _write_atomic_checked(
                path, after, expected_existed=path.is_file(),
                expected_bytes=path.read_bytes() if path.is_file() else b"",
                root=root, create_parent=True,
            )
        else:
            _written, written_id = _write_atomic_checked(
                path, after, expected_existed=expected_existed,
                expected_bytes=expected_bytes, expected_id=expected_id,
                mode=expected_mode, root=root, create_parent=True,
            )
    except (OSError, FileExistsError):
        print("config-unwritable: %s could not be written" % RELATIVE_PATH)
        return 2
    rb_vals, rb_probs, rb_rest, _rb_raw, rb_id, _rb_mode, rb_existed = read_config_snapshot(root)
    if (
        not rb_existed
        or rb_id != written_id
        or _structural(rb_probs)
        or rb_vals != updated
        or rb_rest != rest
    ):
        print("config-readback-mismatch: %s does not read back as written" % RELATIVE_PATH)
        return 2
    print("\nwrote %s" % RELATIVE_PATH)
    return 0


def _prepare_snapshot(root: Path):
    """Read once under verified `.agent` dir: `(values, rest, before, raw, identity, mode, existed)` or exit code."""
    ok, _state = verify_agent_dir(root, require_exists=False)
    if not ok:
        print("agent-directory-unsafe: %s is not a directory in this project" % RELATIVE_PATH.parent)
        return 2
    values, problems, rest, raw, identity, mode, existed = read_config_snapshot(root)
    if _structural(problems):
        print("%s is invalid (%s); fix or remove it before changing settings" % (RELATIVE_PATH, ", ".join(problems)))
        return 2
    before = render(values, rest) if existed else ""
    return values, rest, before, raw, identity, mode, existed


def _prepare(root: Path):
    """(values, rest, before text) for a write, or an exit code when the file or directory is unusable."""
    res = _prepare_snapshot(root)
    if isinstance(res, int):
        return res
    values, rest, before, _raw, _identity, _mode, _existed = res
    return values, rest, before


def _narrow(root: Path, module: str | None, source: str, reason: str, confirm: bool) -> int:
    """takeover-narrow: one step stricter for the project or one module; no user words needed."""
    if source not in SOURCES:
        print("narrow-invalid: --source is one of %s" % ", ".join(SOURCES))
        return 2
    if not valid_reason(reason):
        print("narrow-invalid: --reason is one printable line of at most %d characters" % REASON_MAX)
        return 2
    if module is not None and not MODULE_ID.fullmatch(module):
        print("narrow-invalid: --module takes a kebab-case module id")
        return 2

    def _apply() -> int:
        prepared = _prepare_snapshot(root)
        if isinstance(prepared, int):
            return prepared
        values, rest, before, raw_before, id_before, mode_before, existed_before = prepared
        project = values.get("takeover", DEFAULTS["takeover"])
        entries = dict(values.get("moduleTakeover", {}))
        scope = SCOPE_PROJECT if module is None else module
        current = project if module is None else entries.get(module, project)
        new = narrow_step(current)
        if new is None:
            print("already the strictest: %s is %s; nothing to narrow" % (scope, _items_line(expand(current))))
            return 0
        updated = dict(values)
        if module is None:
            updated["takeover"] = new
        else:
            entries[module] = new
            updated["moduleTakeover"] = entries
        records = dict(values.get("takeoverNarrowed", {}))
        first = records.get(scope, {}).get("from", current)
        records[scope] = {"from": first, "to": new, "source": source, "reason": reason,
                          "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        updated["takeoverNarrowed"] = records
        for key in ("takeover", "moduleTakeover", "takeoverNarrowed"):
            rest.pop(key, None)
        after = render(updated, rest)
        _print_diff(before, after)
        print("narrow %s: %s -> %s" % (scope, _items_line(expand(current)), _items_line(expand(new))))
        print("takeover: %s" % _items_line(expand(new)))
        return _commit(
            root, updated, rest, after, confirm,
            expected_existed=existed_before, expected_bytes=raw_before,
            expected_id=id_before, expected_mode=mode_before,
        )

    if confirm:
        with project_write_lock(root):
            return _apply()
    return _apply()


def main() -> int:
    parser = argparse.ArgumentParser(description="Show, check or set the spec-guard project configuration.")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="read-only summary of every item and its source")
    show.add_argument("--format", choices=("text", "json"), default="text")
    commands.add_parser("check", help="exit 1 when the configuration file is invalid")
    setter = commands.add_parser("set", help="preview, and with --confirm write")
    setter.add_argument("--key", required=True)
    setter.add_argument("--value", required=True)
    setter.add_argument("--module")
    setter.add_argument("--confirm", action="store_true")
    unsetter = commands.add_parser("unset", help="preview, and with --confirm remove one key")
    unsetter.add_argument("--key", required=True)
    unsetter.add_argument("--module")
    unsetter.add_argument("--confirm", action="store_true")
    narrower = commands.add_parser("narrow", help="one step stricter (takeover-narrow); preview unless --confirm")
    narrower.add_argument("--module")
    narrower.add_argument("--source", required=True)
    narrower.add_argument("--reason", required=True)
    narrower.add_argument("--confirm", action="store_true")
    for sub in (show, commands.choices["check"], setter, unsetter, narrower):
        sub.add_argument("--project", default=".")
    args = parser.parse_args()
    root = Path(args.project)
    if args.command == "show":
        return _show(root, args.format == "json")
    if args.command == "check":
        _, problems = load(root)
        if problems and set(problems) <= set(IGNORED):
            # config-per-key: an unknown key is most likely from a newer spec-guard, a retired one from an older one;
            # both are ignored, not errors.
            print("ok (ignored: %s)" % ", ".join(problems))
            return 0
        if problems:
            print("%s is invalid: %s" % (RELATIVE_PATH, ", ".join(problems)))
            return 1
        print("ok")
        return 0
    if args.command == "narrow":
        return _narrow(root, args.module, args.source, args.reason, args.confirm)
    return _change(root, args.key, getattr(args, "value", None), args.confirm, args.module)


if __name__ == "__main__":
    raise SystemExit(main())
