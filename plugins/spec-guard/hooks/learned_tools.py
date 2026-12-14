#!/usr/bin/env python3
"""Local learned-tools store and confirm-gated management CLI for spec-guard (V2).

Reads and writes only under `state_paths.state_dir("learned-tools")`.
Read-only `load_store()` never creates directories, never writes files, never spawns subprocesses,
and never makes network requests.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
from typing import Any, Iterator

try:
    import state_paths
except ImportError:
    _SP_SPEC = importlib.util.spec_from_file_location(
        "state_paths",
        Path(__file__).resolve().with_name("state_paths.py"),
    )
    if _SP_SPEC is None or _SP_SPEC.loader is None:
        raise
    state_paths = importlib.util.module_from_spec(_SP_SPEC)
    _SP_SPEC.loader.exec_module(state_paths)

try:
    import sibling_plugins
except ImportError:
    _SIB_SPEC = importlib.util.spec_from_file_location(
        "sibling_plugins",
        Path(__file__).resolve().with_name("sibling_plugins.py"),
    )
    if _SIB_SPEC is None or _SIB_SPEC.loader is None:
        raise
    sibling_plugins = importlib.util.module_from_spec(_SIB_SPEC)
    _SIB_SPEC.loader.exec_module(sibling_plugins)

SCHEMA_VERSION = 1
STATE_NAME = "learned-tools"
STORE_FILENAME = "tools.json"
LOCK_FILENAME = ".tools.lock"
MAX_STORE_BYTES = 65536
MAX_ENTRIES = 100
MAX_TRIGGERS = 12
MAX_NOTE_CHARS = 160
DEFAULT_DISMISS_DAYS = 30
MAX_DISMISS_DAYS = 365
DEFAULT_STALE_DAYS = 90
MAX_STALE_DAYS = 3650
VALID_STATUSES = ("adopted", "dismissed")
VALID_KINDS = ("cli", "skill", "mcp", "plugin")
VALID_PRUNE_CATEGORIES = ("missing-tool", "stale", "expired-dismiss", "overlap")
DEFAULT_PRUNE_CATEGORIES = ("missing-tool", "stale", "expired-dismiss")

_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_TOOL_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,80}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f`]+")
_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class StoreError(Exception):
    """Raised on validation failure, unsafe path, or write verification mismatch."""

    def __init__(self, code: str, message: str, exit_code: int = 2) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


def sanitize_text(value: str, limit: int = MAX_NOTE_CHARS) -> str:
    cleaned = " ".join(_CONTROL_CHARS.sub(" ", str(value or "")).split())
    return cleaned[:limit].strip()


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc(value: Any) -> datetime | None:
    if not isinstance(value, str) or not _UTC_RE.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def store_dir() -> Path:
    """Canonical per-machine directory for V2 learned tools via `state_paths.py`."""
    return state_paths.state_dir(STATE_NAME)


def store_path() -> Path:
    """Canonical JSON store path (`<state_root>/learned-tools/tools.json`)."""
    return store_dir() / STORE_FILENAME


def _empty_store() -> dict[str, Any]:
    return {"schemaVersion": SCHEMA_VERSION, "entries": []}


def _validate_id(value: str, field: str = "id") -> str:
    raw = str(value or "").strip()
    if not raw or len(raw) > 64 or not _ID_RE.fullmatch(raw):
        raise StoreError(f"invalid-{field}", f"{field} must match kebab-case [a-z0-9-] (1..64 chars)")
    return raw


def _validate_kind(value: str) -> str:
    raw = str(value or "").strip().lower()
    if raw not in VALID_KINDS:
        raise StoreError("invalid-kind", f"kind must be one of {', '.join(VALID_KINDS)}")
    return raw


def _validate_tool(value: str) -> str:
    raw = str(value or "").strip()
    if not _TOOL_RE.fullmatch(raw):
        raise StoreError("invalid-tool", "tool must match [A-Za-z0-9._:@/-] (1..80 chars)")
    return raw


def _validate_triggers(triggers: list[str] | tuple[str, ...]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in triggers:
        item = sanitize_text(raw, limit=64)
        if not item:
            continue
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
        if len(cleaned) >= MAX_TRIGGERS:
            break
    if not cleaned:
        raise StoreError("missing-triggers", "at least one non-empty --trigger is required")
    return cleaned


def _check_no_symlink_components(target: Path) -> None:
    """Reject symlinks on the state root, store dir, and target file without rejecting OS prefixes like /var."""
    root = state_paths.state_root()
    candidates = [root, root / STATE_NAME, target.parent, target]
    seen: set[Path] = set()
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        try:
            if cand.is_symlink():
                raise StoreError("symlink-rejected", f"refusing symlink path: {cand.name}")
        except OSError as exc:
            raise StoreError("unreadable-path", f"cannot inspect path {cand.name}: {exc}") from exc


def _normalize_entry(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    eid = raw.get("id")
    domain = raw.get("domain")
    status = raw.get("status")
    kind = raw.get("kind")
    tool = raw.get("tool")
    triggers_raw = raw.get("triggers")
    if not isinstance(eid, str) or len(eid) > 64 or not _ID_RE.fullmatch(eid):
        return None
    if not isinstance(domain, str) or len(domain) > 64 or not _ID_RE.fullmatch(domain):
        return None
    if status not in VALID_STATUSES:
        return None
    if kind not in VALID_KINDS:
        return None
    if not isinstance(tool, str) or not _TOOL_RE.fullmatch(tool):
        return None
    if not isinstance(triggers_raw, list):
        return None
    triggers: list[str] = []
    seen_t: set[str] = set()
    for item in triggers_raw:
        if not isinstance(item, str):
            continue
        val = sanitize_text(item, limit=64)
        if val and val.lower() not in seen_t:
            seen_t.add(val.lower())
            triggers.append(val)
        if len(triggers) >= MAX_TRIGGERS:
            break
    if not triggers:
        return None

    cooldown = raw.get("cooldownUntil")
    cooldown_str = cooldown if (cooldown is None or parse_utc(cooldown) is not None) else None
    hit_raw = raw.get("hitCount", 0)
    hit_count = hit_raw if (type(hit_raw) is int and hit_raw >= 0) else 0
    created_at = raw.get("createdAt") if parse_utc(raw.get("createdAt")) is not None else None
    updated_at = raw.get("updatedAt") if parse_utc(raw.get("updatedAt")) is not None else None
    last_used = raw.get("lastUsedAt") if parse_utc(raw.get("lastUsedAt")) is not None else None
    note = sanitize_text(raw.get("note", "")) if isinstance(raw.get("note"), str) else ""

    return {
        "id": eid,
        "domain": domain,
        "status": status,
        "kind": kind,
        "tool": tool,
        "triggers": triggers,
        "note": note,
        "cooldownUntil": cooldown_str,
        "createdAt": created_at,
        "updatedAt": updated_at,
        "lastUsedAt": last_used,
        "hitCount": hit_count,
    }


def _reject_inside_git_repo(target: Path) -> None:
    """Refuse creating or writing learned-tools state inside a git repository working tree."""
    try:
        resolved = Path(os.path.abspath(str(target.parent))).resolve(strict=False)
    except (OSError, RuntimeError, ValueError) as exc:
        raise StoreError("unreadable-path", f"cannot inspect path {target.parent.name}: {exc}") from exc
    for ancestor in (resolved, *resolved.parents):
        try:
            if (ancestor / ".git").exists():
                raise StoreError(
                    "state-inside-repo",
                    "refusing to place learned-tools state inside a git repository",
                )
        except OSError as exc:
            raise StoreError("unreadable-path", f"cannot inspect path {ancestor.name}: {exc}") from exc


def _parse_and_normalize_store(raw_bytes: bytes) -> tuple[dict[str, Any], list[str]]:
    diagnostics: list[str] = []
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _empty_store(), ["invalid-store:learned-tools:json"]

    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA_VERSION or not isinstance(data.get("entries"), list):
        return _empty_store(), ["invalid-store:learned-tools:schema"]

    raw_entries = data["entries"]
    entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if len(raw_entries) > MAX_ENTRIES:
        diagnostics.append("truncated:learned-tools")
    for item in raw_entries[:MAX_ENTRIES]:
        norm = _normalize_entry(item)
        if norm is None:
            diagnostics.append("invalid-entry:learned-tools")
            continue
        if norm["id"] in seen_ids:
            continue
        seen_ids.add(norm["id"])
        entries.append(norm)
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, diagnostics


def _read_store_checked(path: Path) -> tuple[dict[str, Any], list[str], bool]:
    """Read and validate store file strictly. Returns `(store, diagnostics, exists_on_disk)`."""
    try:
        _check_no_symlink_components(path)
    except StoreError as exc:
        return _empty_store(), [f"{exc.code}:learned-tools"], True

    if not path.exists():
        return _empty_store(), [], False

    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(str(path), flags)
    except OSError as exc:
        return _empty_store(), [f"unreadable:learned-tools:{type(exc).__name__}"], True

    try:
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode):
                return _empty_store(), ["invalid-store:learned-tools:not-regular-file"], True
            if st.st_size > MAX_STORE_BYTES:
                return _empty_store(), ["oversized:learned-tools"], True
            raw = handle.read(MAX_STORE_BYTES + 1)
    except OSError:
        return _empty_store(), ["unreadable:learned-tools"], True

    if len(raw) > MAX_STORE_BYTES:
        return _empty_store(), ["oversized:learned-tools"], True
    store, diagnostics = _parse_and_normalize_store(raw)
    return store, diagnostics, True


def load_store(path: Path | None = None) -> tuple[dict[str, Any], list[str]]:
    """Read-only loader for hooks and CLI: never creates directories, never writes files."""
    target = path if path is not None else store_path()
    store, diagnostics, _exists = _read_store_checked(target)
    return store, diagnostics


def is_dismiss_active(entry: dict[str, Any], now: datetime | None = None) -> bool:
    """True while a `dismissed` entry's cooldown window is still active (None means permanent)."""
    if entry.get("status") != "dismissed":
        return False
    cooldown = entry.get("cooldownUntil")
    if cooldown is None:
        return True
    until = parse_utc(cooldown)
    if until is None:
        return False
    ref_now = now if now is not None else utc_now()
    return until > ref_now


@contextmanager
def _locked_store_dir(target: Path) -> Iterator[None]:
    """Ensure parent dir exists (outside git repos, non-symlink) and serialize confirm writes with flock."""
    _reject_inside_git_repo(target)
    _check_no_symlink_components(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    _check_no_symlink_components(target)
    lock_path = target.parent / LOCK_FILENAME
    if lock_path.is_symlink():
        raise StoreError("symlink-rejected", f"refusing symlink lock path: {lock_path.name}")
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(lock_path), flags, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _serialize_and_validate(data: dict[str, Any]) -> bytes:
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    encoded = payload.encode("utf-8")
    if len(encoded) > MAX_STORE_BYTES:
        raise StoreError("oversized-store", f"store exceeds {MAX_STORE_BYTES} bytes")
    parsed, diags = _parse_and_normalize_store(encoded)
    if diags or parsed != data:
        raise StoreError("invalid-store", "store failed pre-write normalization consistency check")
    return encoded


def _atomic_write_store(target: Path, data: dict[str, Any]) -> None:
    encoded = _serialize_and_validate(data)
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".tools-", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(tmp_fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp_path), str(target))
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise

    readback, diags, exists = _read_store_checked(target)
    if not exists or diags or readback != data:
        raise StoreError("write-verify-failed", "readback mismatch after atomic write", exit_code=4)


def _load_strict_for_write(target: Path) -> dict[str, Any]:
    store, diags, exists = _read_store_checked(target)
    if exists and diags:
        raise StoreError("corrupt-store", f"existing store cannot be safely updated ({', '.join(diags)}); inspect or reset")
    return store


def _apply_adopt(
    store: dict[str, Any],
    eid: str,
    domain: str,
    kind: str,
    tool: str,
    triggers: list[str],
    note: str,
    now_str: str,
    *,
    preserve_usage: bool = False,
) -> tuple[dict[str, Any], str]:
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            next_last_used = (cur.get("lastUsedAt") or now_str) if preserve_usage else now_str
            next_hits = int(cur.get("hitCount", 0)) if preserve_usage else int(cur.get("hitCount", 0)) + 1
            cur.update({
                "domain": domain,
                "status": "adopted",
                "kind": kind,
                "tool": tool,
                "triggers": triggers,
                "note": note,
                "cooldownUntil": None,
                "updatedAt": now_str,
                "lastUsedAt": next_last_used,
                "hitCount": next_hits,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "updated"
    if len(entries) >= MAX_ENTRIES:
        raise StoreError("capacity-reached", f"store reached limit of {MAX_ENTRIES} entries")
    entries.append({
        "id": eid,
        "domain": domain,
        "status": "adopted",
        "kind": kind,
        "tool": tool,
        "triggers": triggers,
        "note": note,
        "cooldownUntil": None,
        "createdAt": now_str,
        "updatedAt": now_str,
        "lastUsedAt": now_str,
        "hitCount": 0,
    })
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "created"


def upsert_adopted_locked(
    eid: str,
    domain: str,
    kind: str,
    tool: str,
    triggers: list[str],
    note: str,
    *,
    preserve_usage: bool = False,
    confirm: bool = True,
    path: Path | None = None,
) -> tuple[dict[str, Any], str]:
    """Validate and preview/atomically adopt or update one entry (usable by V3 journal linking)."""
    clean_id = _validate_id(eid, "id")
    clean_domain = _validate_id(domain, "domain")
    clean_kind = _validate_kind(kind)
    clean_tool = _validate_tool(tool)
    clean_triggers = _validate_triggers(triggers)
    clean_note = sanitize_text(note)
    target = path if path is not None else store_path()
    now_str = format_utc(utc_now())

    if not confirm:
        _reject_inside_git_repo(target)
        cur_store = _load_strict_for_write(target)
        next_store, op = _apply_adopt(
            cur_store, clean_id, clean_domain, clean_kind, clean_tool,
            clean_triggers, clean_note, now_str, preserve_usage=preserve_usage,
        )
        _serialize_and_validate(next_store)
        entry = next(e for e in next_store["entries"] if e["id"] == clean_id)
        return entry, op

    with _locked_store_dir(target):
        cur_store = _load_strict_for_write(target)
        next_store, op = _apply_adopt(
            cur_store, clean_id, clean_domain, clean_kind, clean_tool,
            clean_triggers, clean_note, now_str, preserve_usage=preserve_usage,
        )
        _atomic_write_store(target, next_store)
    entry = next(e for e in next_store["entries"] if e["id"] == clean_id)
    return entry, op


def _apply_dismiss(
    store: dict[str, Any],
    eid: str,
    domain: str,
    kind: str,
    tool: str,
    triggers: list[str],
    days: int,
    note: str,
    now: datetime,
) -> tuple[dict[str, Any], str]:
    now_str = format_utc(now)
    until_str = None if days == 0 else format_utc(now + timedelta(days=days))
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            cur.update({
                "domain": domain,
                "status": "dismissed",
                "kind": kind,
                "tool": tool,
                "triggers": triggers,
                "note": note,
                "cooldownUntil": until_str,
                "updatedAt": now_str,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "updated"
    if len(entries) >= MAX_ENTRIES:
        raise StoreError("capacity-reached", f"store reached limit of {MAX_ENTRIES} entries")
    entries.append({
        "id": eid,
        "domain": domain,
        "status": "dismissed",
        "kind": kind,
        "tool": tool,
        "triggers": triggers,
        "note": note,
        "cooldownUntil": until_str,
        "createdAt": now_str,
        "updatedAt": now_str,
        "lastUsedAt": None,
        "hitCount": 0,
    })
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "created"


def _apply_remove(store: dict[str, Any], eid: str) -> tuple[dict[str, Any], str]:
    entries = [e for e in store["entries"] if e["id"] != eid]
    if len(entries) == len(store["entries"]):
        raise StoreError("not-found", f"entry not found: {eid}")
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "removed"


def _apply_touch(store: dict[str, Any], eid: str, now_str: str) -> tuple[dict[str, Any], str]:
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            if cur["status"] != "adopted":
                raise StoreError("not-adopted", f"only adopted entries can be touched: {eid}")
            cur.update({
                "updatedAt": now_str,
                "lastUsedAt": now_str,
                "hitCount": int(cur.get("hitCount", 0)) + 1,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "touched"
    raise StoreError("not-found", f"entry not found: {eid}")


def _load_default_sensing_policy() -> dict[str, Any]:
    path = Path(__file__).resolve().parent.parent / "registry" / "sensing-policy.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"domains": []}
    except (OSError, ValueError):
        return {"domains": []}


def _resolve_cli_host(host: str) -> str:
    if host in ("claude", "codex", "agy"):
        return host
    if os.environ.get("ANTIGRAVITY_CONFIG_DIR") or os.environ.get("AGY_PROJECT"):
        return "agy"
    if os.environ.get("CODEX_HOME") or os.environ.get("CODEX_THREAD_ID"):
        return "codex"
    return "claude"


def _probe_host_snapshot(project: str | Path, host: str) -> dict[str, Any]:
    agent_skills = sibling_plugins.detect_agent_skills(project, host)
    mcps, _m_diag = sibling_plugins.detect_mcp_servers_with_diagnostics(project, host)
    companions = sibling_plugins.detect_companions(project, host)
    return {
        "agent_skills": agent_skills,
        "mcps": mcps,
        "companions": companions,
    }


def _norm_mcp_alias(name: str) -> str:
    return re.sub(r"[-_]+", "-", str(name or "").strip().lower())


def audit_store(
    store: dict[str, Any],
    project: str | Path,
    host: str,
    env_snapshot: dict[str, Any],
    policy: dict[str, Any] | None = None,
    stale_days: int = DEFAULT_STALE_DAYS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Read-only metabolic health audit across adopted and dismissed learned-tools entries (FR-6)."""
    ref_now = now if now is not None else utc_now()
    eff_policy = policy if isinstance(policy, dict) else _load_default_sensing_policy()
    proj = Path(project)
    mcps = (env_snapshot or {}).get("mcps") or {}
    installed_skills = ((env_snapshot or {}).get("agent_skills") or {}).get("skills") or {}
    companions = (env_snapshot or {}).get("companions") or {}

    domain_policy: dict[str, dict[str, Any]] = {}
    for d in eff_policy.get("domains") or []:
        if isinstance(d, dict) and isinstance(d.get("id"), str) and d["id"]:
            domain_policy[d["id"]] = d

    entries = store.get("entries") or []
    adopted_by_domain: dict[str, int] = {}
    for item in entries:
        if isinstance(item, dict) and item.get("status") == "adopted":
            dom = str(item.get("domain") or "")
            adopted_by_domain[dom] = adopted_by_domain.get(dom, 0) + 1

    # Cache readonly plugin lookups within this single audit pass.
    plugin_state_cache: dict[str, str] = {}

    def _plugin_state(plugin_name: str) -> str:
        if plugin_name not in plugin_state_cache:
            plugin_state_cache[plugin_name] = sibling_plugins.probe_plugin_state_readonly(proj, host, plugin_name)
        return plugin_state_cache[plugin_name]

    items: list[dict[str, Any]] = []
    counts = {
        "total": len(entries),
        "adopted": 0,
        "dismissed": 0,
        "healthy": 0,
        "missingTool": 0,
        "stale": 0,
        "expiredDismiss": 0,
        "overlap": 0,
    }

    for item in entries:
        if not isinstance(item, dict):
            continue
        eid = str(item.get("id") or "")
        domain = str(item.get("domain") or "")
        status = str(item.get("status") or "")
        kind = str(item.get("kind") or "")
        tool = str(item.get("tool") or "")
        issues: list[str] = []
        overlap_with: list[str] = []

        if status == "dismissed":
            counts["dismissed"] += 1
            if not is_dismiss_active(item, now=ref_now):
                issues.append("expired-dismiss")
                counts["expiredDismiss"] += 1
        else:
            counts["adopted"] += 1
            # 1. Readiness check (`missing-tool`)
            ready = False
            if kind == "cli":
                ready = bool(shutil.which(tool))
            elif kind == "mcp":
                mcp_state, _mname = sibling_plugins.resolve_mcp_alias_state(mcps, [tool])
                ready = mcp_state == "configured"
            elif kind == "plugin":
                ready = (companions.get(tool) is True) or (_plugin_state(tool) == "enabled")
            elif kind == "skill":
                ready = tool in installed_skills
            if not ready:
                issues.append("missing-tool")
                counts["missingTool"] += 1

            # 2. Age check (`stale`)
            ref_ts = parse_utc(item.get("lastUsedAt")) or parse_utc(item.get("updatedAt")) or parse_utc(item.get("createdAt"))
            if ref_ts is not None and (ref_now - ref_ts) > timedelta(days=stale_days):
                issues.append("stale")
                counts["stale"] += 1

            # 3. Overlap check (`overlap`): same-domain duplicates OR newly enabled official plugin/MCP
            if adopted_by_domain.get(domain, 0) > 1:
                overlap_with.append(f"domain:{domain}")
            d_info = domain_policy.get(domain) or {}
            mcp_aliases = d_info.get("mcpAliases") or []
            if mcp_aliases:
                official_mcp_state, official_mcp = sibling_plugins.resolve_mcp_alias_state(mcps, mcp_aliases)
                if official_mcp_state == "configured" and official_mcp:
                    if kind != "mcp" or _norm_mcp_alias(tool) != official_mcp:
                        overlap_with.append(f"mcp:{official_mcp}")
            official_plugin_candidates = [domain]
            for cand in mcp_aliases:
                if isinstance(cand, str) and cand and "-" not in cand and cand not in official_plugin_candidates:
                    official_plugin_candidates.append(cand)
            if domain == "browser-devtools":
                official_plugin_candidates.append("chrome-devtools-plugin")
            for p_cand in official_plugin_candidates:
                if kind == "plugin" and tool == p_cand:
                    continue
                if bool(companions.get(p_cand)) or _plugin_state(p_cand) == "enabled":
                    overlap_with.append(f"plugin:{p_cand}")
                    break
            if overlap_with:
                issues.append("overlap")
                counts["overlap"] += 1

        if not issues:
            counts["healthy"] += 1
        items.append({
            "id": eid,
            "domain": domain,
            "status": status,
            "kind": kind,
            "tool": tool,
            "healthy": not issues,
            "issues": issues,
            "overlapWith": overlap_with,
            "lastUsedAt": item.get("lastUsedAt"),
            "hitCount": item.get("hitCount", 0),
        })

    return {"summary": counts, "staleDays": stale_days, "items": items}


def _parse_ids_arg(raw_ids: str | None) -> list[str]:
    if raw_ids is None:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for part in str(raw_ids).split(","):
        val = part.strip()
        if not val:
            continue
        vid = _validate_id(val, "id")
        if vid not in seen:
            seen.add(vid)
            out.append(vid)
    return out


def _format_mutation_text(payload: dict[str, Any]) -> str:
    mode = "已写入" if payload["written"] else "预览（未写入，确认后追加 --confirm）"
    lines = [
        f"learned-tools {payload['action']}：{mode}",
        f"  档案路径：{payload['path']}",
    ]
    entry = payload.get("entry")
    if isinstance(entry, dict):
        lines.append(
            f"  条目：{entry['id']} [{entry['status']}] {entry['kind']}:{entry['tool']} "
            f"(domain={entry['domain']}, triggers={','.join(entry['triggers'])})"
        )
        if entry.get("cooldownUntil"):
            lines.append(f"  冷却截止：{entry['cooldownUntil']}")
    elif payload["action"] == "reset":
        lines.append(f"  将清空条目数：{payload.get('removedCount', 0)}")
    elif payload["action"] == "prune":
        removed_ids = payload.get("removedIds") if payload["written"] else payload.get("candidateIds")
        lines.append(f"  涉及条目：{', '.join(removed_ids or []) or '无'}")
        if payload.get("skippedHealthyIds"):
            lines.append(f"  已跳过恢复健康条目：{', '.join(payload['skippedHealthyIds'])}")
    return "\n".join(lines)


def _format_audit_text(payload: dict[str, Any]) -> str:
    sm = payload["summary"]
    lines = [
        f"learned-tools audit（宿主：{payload['host']}，stale>{payload['staleDays']}d）",
        f"  档案路径：{payload['path']}",
        f"  汇总：总计={sm['total']} 健康={sm['healthy']} 缺失工具={sm['missingTool']} "
        f"长期未用={sm['stale']} 冷却过期={sm['expiredDismiss']} 重叠冲突={sm['overlap']}",
    ]
    for item in payload["items"]:
        tag = "healthy" if item["healthy"] else ",".join(item["issues"])
        lines.append(f"  - [{tag}] {item['id']} ({item['domain']}) -> {item['kind']}:{item['tool']}")
    return "\n".join(lines)


def _format_list_text(payload: dict[str, Any]) -> str:
    entries = payload["entries"]
    lines = [
        f"spec-guard learned-tools（共 {len(entries)} 条）",
        f"  档案路径：{payload['path']}",
    ]
    if payload["diagnostics"]:
        lines.append(f"  诊断：{', '.join(payload['diagnostics'])}")
    if not entries:
        lines.append("  （当前没有任何本机学习条目）")
        return "\n".join(lines)
    for item in entries:
        extra = ""
        if item["status"] == "dismissed":
            state = "冷却中" if item["cooldownActive"] else "冷却已过期"
            until = item["cooldownUntil"] or "永久"
            extra = f" [{state}: {until}]"
        lines.append(
            f"  - [{item['status']}] {item['id']} ({item['domain']}) -> {item['kind']}:{item['tool']}{extra}"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage spec-guard local learned-tools store", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List local learned-tools entries (read-only)", allow_abbrev=False)
    p_list.add_argument("--status", default="all", choices=("all", "adopted", "dismissed"))
    p_list.add_argument("--json", action="store_true", dest="as_json")

    p_adopt = sub.add_parser("adopt", help="Preview or confirm adding/updating an adopted tool mapping", allow_abbrev=False)
    p_adopt.add_argument("--id", required=True)
    p_adopt.add_argument("--domain", required=True)
    p_adopt.add_argument("--kind", required=True)
    p_adopt.add_argument("--tool", required=True)
    p_adopt.add_argument("--trigger", action="append", default=[], required=True)
    p_adopt.add_argument("--note", default="")
    p_adopt.add_argument("--confirm", action="store_true")
    p_adopt.add_argument("--json", action="store_true", dest="as_json")

    p_dismiss = sub.add_parser("dismiss", help="Preview or confirm dismissing a recommendation with cooldown", allow_abbrev=False)
    p_dismiss.add_argument("--id", required=True)
    p_dismiss.add_argument("--domain", required=True)
    p_dismiss.add_argument("--kind", default="mcp")
    p_dismiss.add_argument("--tool", default="none")
    p_dismiss.add_argument("--trigger", action="append", default=[], required=True)
    p_dismiss.add_argument("--days", type=int, default=DEFAULT_DISMISS_DAYS)
    p_dismiss.add_argument("--note", default="")
    p_dismiss.add_argument("--confirm", action="store_true")
    p_dismiss.add_argument("--json", action="store_true", dest="as_json")

    p_remove = sub.add_parser("remove", help="Preview or confirm removing one entry by id", allow_abbrev=False)
    p_remove.add_argument("--id", required=True)
    p_remove.add_argument("--confirm", action="store_true")
    p_remove.add_argument("--json", action="store_true", dest="as_json")

    p_reset = sub.add_parser("reset", help="Preview or confirm clearing all learned-tools entries", allow_abbrev=False)
    p_reset.add_argument("--confirm", action="store_true")
    p_reset.add_argument("--json", action="store_true", dest="as_json")

    p_touch = sub.add_parser("touch", help="Preview or confirm refreshing hitCount and lastUsedAt for an entry", allow_abbrev=False)
    p_touch.add_argument("--id", required=True)
    p_touch.add_argument("--confirm", action="store_true")
    p_touch.add_argument("--json", action="store_true", dest="as_json")

    p_audit = sub.add_parser("audit", help="Read-only metabolic health check for learned-tools", allow_abbrev=False)
    p_audit.add_argument("--host", default="auto", choices=("auto", "claude", "codex", "agy"))
    p_audit.add_argument("--project", default=".")
    p_audit.add_argument("--stale-days", type=int, default=DEFAULT_STALE_DAYS)
    p_audit.add_argument("--json", action="store_true", dest="as_json")

    p_prune = sub.add_parser("prune", help="Preview or confirm pruning stale/missing/expired entries in tools.json only", allow_abbrev=False)
    p_prune.add_argument("--category", action="append", choices=VALID_PRUNE_CATEGORIES, default=[])
    p_prune.add_argument("--ids", default="")
    p_prune.add_argument("--stale-days", type=int, default=DEFAULT_STALE_DAYS)
    p_prune.add_argument("--host", default="auto", choices=("auto", "claude", "codex", "agy"))
    p_prune.add_argument("--project", default=".")
    p_prune.add_argument("--confirm", action="store_true")
    p_prune.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args(argv)
    target = store_path()

    try:
        if args.command == "list":
            store, diags = load_store(target)
            now = utc_now()
            rows = []
            for item in store["entries"]:
                if args.status != "all" and item["status"] != args.status:
                    continue
                rows.append({**item, "cooldownActive": is_dismiss_active(item, now=now)})
            payload = {
                "schemaVersion": SCHEMA_VERSION,
                "path": str(target),
                "diagnostics": diags,
                "count": len(rows),
                "entries": rows,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_list_text(payload))
            return 0

        if args.command == "audit":
            if args.stale_days < 1 or args.stale_days > MAX_STALE_DAYS:
                raise StoreError("invalid-days", f"--stale-days must be between 1 and {MAX_STALE_DAYS}")
            host = _resolve_cli_host(args.host)
            store, diags = load_store(target)
            snap = _probe_host_snapshot(args.project, host)
            audit_res = audit_store(store, args.project, host, snap, stale_days=args.stale_days)
            payload = {
                "schemaVersion": SCHEMA_VERSION,
                "path": str(target),
                "host": host,
                "diagnostics": diags,
                **audit_res,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_audit_text(payload))
            return 0

        if args.command == "prune":
            if args.stale_days < 1 or args.stale_days > MAX_STALE_DAYS:
                raise StoreError("invalid-days", f"--stale-days must be between 1 and {MAX_STALE_DAYS}")
            host = _resolve_cli_host(args.host)
            categories = list(dict.fromkeys(args.category)) if args.category else list(DEFAULT_PRUNE_CATEGORIES)
            requested_ids = _parse_ids_arg(args.ids)

            def _select_prune(cur: dict[str, Any], bound_ids: list[str] | None, snap: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str], list[str]]:
                audit_res = audit_store(cur, args.project, host, snap, stale_days=args.stale_days)
                by_id = {item["id"]: item for item in audit_res["items"]}
                candidates: list[str] = []
                skipped_healthy: list[str] = []
                missing_ids: list[str] = []
                if bound_ids is not None:
                    for eid in bound_ids:
                        item = by_id.get(eid)
                        if item is None:
                            missing_ids.append(eid)
                        elif not any(c in categories for c in item["issues"]):
                            skipped_healthy.append(eid)
                        else:
                            candidates.append(eid)
                else:
                    for item in audit_res["items"]:
                        if any(c in categories for c in item["issues"]):
                            candidates.append(item["id"])
                cand_set = set(candidates)
                next_store = {
                    "schemaVersion": SCHEMA_VERSION,
                    "entries": [e for e in cur["entries"] if e["id"] not in cand_set],
                }
                return next_store, candidates, skipped_healthy, missing_ids

            if not args.confirm:
                _reject_inside_git_repo(target)
                cur_store = _load_strict_for_write(target)
                snap = _probe_host_snapshot(args.project, host)
                next_store, cand_ids, skipped_healthy, missing_ids = _select_prune(
                    cur_store, requested_ids if requested_ids else None, snap
                )
                _serialize_and_validate(next_store)
                payload = {
                    "schemaVersion": SCHEMA_VERSION,
                    "path": str(target),
                    "host": host,
                    "action": "prune",
                    "written": False,
                    "categories": categories,
                    "candidateIds": cand_ids,
                    "skippedHealthyIds": skipped_healthy,
                    "missingIds": missing_ids,
                    "userAssetsTouched": False,
                }
                print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
                return 0

            if not requested_ids:
                raise StoreError("missing-ids", "prune --confirm requires explicit --ids from preview")
            with _locked_store_dir(target):
                cur_store = _load_strict_for_write(target)
                snap = _probe_host_snapshot(args.project, host)
                next_store, removed_ids, skipped_healthy, missing_ids = _select_prune(cur_store, requested_ids, snap)
                if removed_ids:
                    _atomic_write_store(target, next_store)
                    written = True
                else:
                    written = False
            payload = {
                "schemaVersion": SCHEMA_VERSION,
                "path": str(target),
                "host": host,
                "action": "prune",
                "written": written,
                "categories": categories,
                "removedIds": removed_ids,
                "skippedHealthyIds": skipped_healthy,
                "missingIds": missing_ids,
                "userAssetsTouched": False,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
            return 0

        if args.command == "adopt":
            eid = _validate_id(args.id, "id")
            domain = _validate_id(args.domain, "domain")
            kind = _validate_kind(args.kind)
            tool = _validate_tool(args.tool)
            triggers = _validate_triggers(args.trigger)
            note = sanitize_text(args.note)

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                now_str = format_utc(utc_now())
                updated, op = _apply_adopt(cur, eid, domain, kind, tool, triggers, note, now_str)
                entry = next(e for e in updated["entries"] if e["id"] == eid)
                return updated, {"action": "adopt", "operation": op, "entry": entry}

        elif args.command == "dismiss":
            eid = _validate_id(args.id, "id")
            domain = _validate_id(args.domain, "domain")
            kind = _validate_kind(args.kind)
            tool = _validate_tool(args.tool)
            triggers = _validate_triggers(args.trigger)
            if args.days < 0 or args.days > MAX_DISMISS_DAYS:
                raise StoreError("invalid-days", f"--days must be between 0 and {MAX_DISMISS_DAYS}")
            note = sanitize_text(args.note)

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                updated, op = _apply_dismiss(cur, eid, domain, kind, tool, triggers, args.days, note, utc_now())
                entry = next(e for e in updated["entries"] if e["id"] == eid)
                return updated, {"action": "dismiss", "operation": op, "entry": entry}

        elif args.command == "remove":
            eid = _validate_id(args.id, "id")

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                removed_entry = next((e for e in cur["entries"] if e["id"] == eid), None)
                updated, op = _apply_remove(cur, eid)
                return updated, {"action": "remove", "operation": op, "entry": removed_entry}

        elif args.command == "touch":
            eid = _validate_id(args.id, "id")

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                now_str = format_utc(utc_now())
                updated, op = _apply_touch(cur, eid, now_str)
                entry = next(e for e in updated["entries"] if e["id"] == eid)
                return updated, {"action": "touch", "operation": op, "entry": entry}

        else:  # reset
            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                return _empty_store(), {
                    "action": "reset",
                    "operation": "cleared",
                    "removedCount": len(cur["entries"]),
                    "entry": None,
                }

        if not args.confirm:
            _reject_inside_git_repo(target)
            cur_store = _load_strict_for_write(target)
            next_store, meta = mutate(cur_store)
            _serialize_and_validate(next_store)
            payload = {
                "schemaVersion": SCHEMA_VERSION,
                "path": str(target),
                "written": False,
                **meta,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
            return 0

        with _locked_store_dir(target):
            cur_store = _load_strict_for_write(target)
            next_store, meta = mutate(cur_store)
            _atomic_write_store(target, next_store)
        payload = {
            "schemaVersion": SCHEMA_VERSION,
            "path": str(target),
            "written": True,
            **meta,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
        return 0

    except StoreError as exc:
        if getattr(args, "as_json", False):
            print(json.dumps({"error": exc.code, "detail": str(exc)}, ensure_ascii=False))
        else:
            print(f"{exc.code}: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
