#!/usr/bin/env python3
"""Local pattern-journal store and 4+1 distillation CLI for spec-guard (V3).

Reads and writes only under `state_paths.state_dir("pattern-journal")`.
Read-only `load_journal()` and `plan` never create directories, never write files,
never spawn subprocesses, and never make network requests.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import timedelta
import fcntl
import importlib.util
import json
import os
from pathlib import Path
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
    import learned_tools
except ImportError:
    _LT_SPEC = importlib.util.spec_from_file_location(
        "learned_tools",
        Path(__file__).resolve().with_name("learned_tools.py"),
    )
    if _LT_SPEC is None or _LT_SPEC.loader is None:
        raise
    learned_tools = importlib.util.module_from_spec(_LT_SPEC)
    _LT_SPEC.loader.exec_module(learned_tools)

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
STATE_NAME = "pattern-journal"
STORE_FILENAME = "journal.json"
LOCK_FILENAME = ".journal.lock"
MAX_STORE_BYTES = 65536
MAX_ENTRIES = 100
MAX_TRIGGERS = 12
MAX_SUMMARY_CHARS = 240
MAX_ARTIFACT_CHARS = 160
DEFAULT_DISMISS_DAYS = 30
MAX_DISMISS_DAYS = 365

VALID_SIGNALS = ("repeat", "workaround", "correction")
VALID_LEVELS = ("kb", "sop", "skill", "script", "mcp-proposal")
VALID_STATUSES = ("candidate", "distilled", "dismissed")

StoreError = learned_tools.StoreError
sanitize_text = learned_tools.sanitize_text
utc_now = learned_tools.utc_now
format_utc = learned_tools.format_utc
parse_utc = learned_tools.parse_utc
_validate_id = learned_tools._validate_id
_validate_triggers = learned_tools._validate_triggers
_reject_inside_git_repo = learned_tools._reject_inside_git_repo
_resolve_cli_host = learned_tools._resolve_cli_host


def store_dir() -> Path:
    """Canonical per-machine directory for V3 pattern journal via `state_paths.py`."""
    return state_paths.state_dir(STATE_NAME)


def store_path() -> Path:
    """Canonical JSON store path (`<state_root>/pattern-journal/journal.json`)."""
    return store_dir() / STORE_FILENAME


def _empty_store() -> dict[str, Any]:
    return {"schemaVersion": SCHEMA_VERSION, "entries": []}


def _validate_signal(value: str) -> str:
    raw = str(value or "").strip().lower()
    if raw not in VALID_SIGNALS:
        raise StoreError("invalid-signal", f"signal must be one of {', '.join(VALID_SIGNALS)}")
    return raw


def _validate_level(value: str | None) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    raw = str(value).strip().lower()
    if raw not in VALID_LEVELS:
        raise StoreError("invalid-level", f"level must be one of {', '.join(VALID_LEVELS)}")
    return raw


def _check_no_symlink_components(target: Path) -> None:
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
    signal = raw.get("signal")
    level = raw.get("level")
    status = raw.get("status")
    triggers_raw = raw.get("triggers")
    summary_raw = raw.get("summary")
    if not isinstance(eid, str) or len(eid) > 64 or not learned_tools._ID_RE.fullmatch(eid):
        return None
    if signal not in VALID_SIGNALS:
        return None
    if level is not None and level not in VALID_LEVELS:
        return None
    if status not in VALID_STATUSES:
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
    summary = sanitize_text(summary_raw, limit=MAX_SUMMARY_CHARS) if isinstance(summary_raw, str) else ""
    if not summary:
        return None

    artifact_ref = sanitize_text(raw.get("artifactRef", ""), limit=MAX_ARTIFACT_CHARS) if isinstance(raw.get("artifactRef"), str) else ""
    cooldown = raw.get("cooldownUntil")
    cooldown_str = cooldown if (cooldown is None or parse_utc(cooldown) is not None) else None
    created_at = raw.get("createdAt") if parse_utc(raw.get("createdAt")) is not None else None
    updated_at = raw.get("updatedAt") if parse_utc(raw.get("updatedAt")) is not None else None

    return {
        "id": eid,
        "signal": signal,
        "level": level,
        "status": status,
        "triggers": triggers,
        "summary": summary,
        "artifactRef": artifact_ref,
        "cooldownUntil": cooldown_str,
        "createdAt": created_at,
        "updatedAt": updated_at,
    }


def _parse_and_normalize_store(raw_bytes: bytes) -> tuple[dict[str, Any], list[str]]:
    diagnostics: list[str] = []
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _empty_store(), ["invalid-store:pattern-journal:json"]

    if not isinstance(data, dict) or data.get("schemaVersion") != SCHEMA_VERSION or not isinstance(data.get("entries"), list):
        return _empty_store(), ["invalid-store:pattern-journal:schema"]

    raw_entries = data["entries"]
    entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    if len(raw_entries) > MAX_ENTRIES:
        diagnostics.append("truncated:pattern-journal")
    for item in raw_entries[:MAX_ENTRIES]:
        norm = _normalize_entry(item)
        if norm is None:
            diagnostics.append("invalid-entry:pattern-journal")
            continue
        if norm["id"] in seen_ids:
            continue
        seen_ids.add(norm["id"])
        entries.append(norm)
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, diagnostics


def _read_store_checked(path: Path) -> tuple[dict[str, Any], list[str], bool]:
    try:
        _check_no_symlink_components(path)
    except StoreError as exc:
        return _empty_store(), [f"{exc.code}:pattern-journal"], True

    if not path.exists():
        return _empty_store(), [], False

    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(str(path), flags)
    except OSError as exc:
        return _empty_store(), [f"unreadable:pattern-journal:{type(exc).__name__}"], True

    try:
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode):
                return _empty_store(), ["invalid-store:pattern-journal:not-regular-file"], True
            if st.st_size > MAX_STORE_BYTES:
                return _empty_store(), ["oversized:pattern-journal"], True
            raw = handle.read(MAX_STORE_BYTES + 1)
    except OSError:
        return _empty_store(), ["unreadable:pattern-journal"], True

    if len(raw) > MAX_STORE_BYTES:
        return _empty_store(), ["oversized:pattern-journal"], True
    store, diagnostics = _parse_and_normalize_store(raw)
    return store, diagnostics, True


def load_journal() -> tuple[dict[str, Any], list[str]]:
    """Read-only loader for hooks and CLI: never creates directories, never writes files."""
    target = store_path()
    store, diagnostics, _exists = _read_store_checked(target)
    return store, diagnostics


def is_dismiss_active(entry: dict[str, Any], now=None) -> bool:
    """True while a `dismissed` pattern entry cooldown is active (None means permanent)."""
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
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".journal-", suffix=".tmp", dir=str(target.parent))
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


def _apply_record(
    store: dict[str, Any],
    eid: str,
    signal: str,
    triggers: list[str],
    summary: str,
    level: str | None,
    now_str: str,
) -> tuple[dict[str, Any], str]:
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            cur.update({
                "signal": signal,
                "level": level if level is not None else cur.get("level"),
                "status": "candidate",
                "triggers": triggers,
                "summary": summary,
                "cooldownUntil": None,
                "updatedAt": now_str,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "updated"
    if len(entries) >= MAX_ENTRIES:
        raise StoreError("capacity-reached", f"store reached limit of {MAX_ENTRIES} entries")
    entries.append({
        "id": eid,
        "signal": signal,
        "level": level,
        "status": "candidate",
        "triggers": triggers,
        "summary": summary,
        "artifactRef": "",
        "cooldownUntil": None,
        "createdAt": now_str,
        "updatedAt": now_str,
    })
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "created"


def _apply_mark_distilled(
    store: dict[str, Any],
    eid: str,
    level: str,
    artifact_ref: str,
    now_str: str,
) -> tuple[dict[str, Any], str]:
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            cur.update({
                "level": level,
                "status": "distilled",
                "artifactRef": artifact_ref,
                "cooldownUntil": None,
                "updatedAt": now_str,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "distilled"
    raise StoreError("not-found", f"journal entry not found: {eid}")


def _apply_dismiss(store: dict[str, Any], eid: str, days: int, now) -> tuple[dict[str, Any], str]:
    now_str = format_utc(now)
    until_str = None if days == 0 else format_utc(now + timedelta(days=days))
    entries = [dict(e) for e in store["entries"]]
    for idx, cur in enumerate(entries):
        if cur["id"] == eid:
            cur.update({
                "status": "dismissed",
                "cooldownUntil": until_str,
                "updatedAt": now_str,
            })
            entries[idx] = cur
            return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "dismissed"
    raise StoreError("not-found", f"journal entry not found: {eid}")


def _apply_remove(store: dict[str, Any], eid: str) -> tuple[dict[str, Any], str]:
    entries = [e for e in store["entries"] if e["id"] != eid]
    if len(entries) == len(store["entries"]):
        raise StoreError("not-found", f"journal entry not found: {eid}")
    return {"schemaVersion": SCHEMA_VERSION, "entries": entries}, "removed"


def plan_distillation(
    level: str | None,
    *,
    entry: dict[str, Any] | None = None,
    project: str | Path = ".",
    host: str = "claude",
    summary: str = "",
) -> dict[str, Any]:
    """Build read-only 4+1 distillation plan and skeleton (never writes to disk)."""
    recorded_level = entry.get("level") if isinstance(entry, dict) else None
    title_id = entry["id"] if isinstance(entry, dict) and entry.get("id") else "pattern-topic"
    eff_summary = sanitize_text(summary or (entry.get("summary", "") if isinstance(entry, dict) else ""), limit=MAX_SUMMARY_CHARS)
    kb_state = sibling_plugins.probe_plugin_state_readonly(project, host, "kb")

    if level is None:
        return {
            "mode": "guide",
            "host": host,
            "kbPluginState": kb_state,
            "recordedLevel": recorded_level,
            "written": False,
            "userPromptRequired": True,
            "levels": {
                "kb": "环境约束、参数坑点、架构结论或排错经验（已启用 kb 时转交 `kb:save`）",
                "sop": "有明确前置条件、顺序步骤与核验点的固定操作流（SOP 文档）",
                "skill": "含条件判断、避坑边界与触发语境的跨任务工作流（遵循渐进式披露的 `SKILL.md`）",
                "script": "无需临场发挥的确定性重复命令组合（轻量本地 CLI/脚本）",
                "mcp-proposal": "需要独立进程、长连接或团队级封装（仅出立项摘要草稿，不直接建工程代码）",
            },
            "nextHint": "由模型结合问题归因与稳定度选定级别后，带 `--level <level>` 重新调用 `plan` 获取对应草稿。",
        }

    eff_level = level

    if eff_level == "kb":
        if kb_state == "enabled":
            return {
                "mode": "plan",
                "level": "kb",
                "host": host,
                "kbPluginState": "enabled",
                "delegateTo": "kb:save",
                "payload": {
                    "topic": title_id,
                    "summary": eff_summary or "提炼本次踩坑经验、适用前提与避坑结论。",
                },
                "written": False,
                "userPromptRequired": True,
                "note": "本机已启用 `kb` 插件，请直接转交 `kb:save` 预览并写入知识库（不自建第二套知识库）。",
            }
        md_draft = (
            f"# {title_id}\n\n"
            f"- 现象与场景：{eff_summary or '待补充'}\n"
            "- 根因与边界：待补充\n"
            "- 验证与避坑做法：待补充\n"
        )
        hint = (
            "本机已安装 `kb` 插件但当前处于禁用状态，建议先启用以联动 `kb:save`；以下为预览用 Markdown 知识草稿。"
            if kb_state == "disabled"
            else "本机未安装 `kb` 插件，可按需安装 `kb` 后用 `kb:save` 管理，或经确认后采用以下 Markdown 草稿。"
        )
        return {
            "mode": "plan",
            "level": "kb",
            "host": host,
            "kbPluginState": kb_state,
            "delegateTo": None,
            "note": hint,
            "markdownDraft": md_draft,
            "written": False,
            "userPromptRequired": True,
        }

    community_hint = "开源参考优先：落盘前先核对官方插件目录与 GitHub 开源现成实现，避免重复造轮子。"
    if eff_level == "sop":
        skeleton = (
            f"# SOP: {title_id}\n\n"
            f"## 适用背景\n{eff_summary or '待补充'}\n\n"
            "## 前置条件\n- [ ] 条件 1\n\n"
            "## 执行步骤\n1. 步骤 1\n2. 步骤 2\n\n"
            "## 完成核验\n- 验证命令与预期结果\n"
        )
        return {
            "mode": "plan",
            "level": "sop",
            "host": host,
            "communityFirstHint": community_hint,
            "skeleton": skeleton,
            "written": False,
            "userPromptRequired": True,
        }

    if eff_level == "skill":
        desc_scalar = json.dumps(eff_summary or "Trigger when repeating this workflow across tasks.", ensure_ascii=False)
        skeleton = (
            f"---\nname: {title_id}\n"
            f"description: {desc_scalar}\n"
            "---\n\n"
            f"# {title_id}\n\n"
            "## 何时触发与边界\n- 触发语境与明确不做什么\n\n"
            "## 最小执行流程（渐进式披露，按需读附录）\n1. 先核对现有 CLI / Skill\n2. 执行关键校验与停点\n"
        )
        return {
            "mode": "plan",
            "level": "skill",
            "host": host,
            "communityFirstHint": community_hint,
            "progressiveDisclosure": True,
            "skeleton": skeleton,
            "written": False,
            "userPromptRequired": True,
        }

    if eff_level == "script":
        skeleton = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            f"# Deterministic script skeleton for {title_id}\n"
            f"# Purpose: {eff_summary or 'replace repeated manual command sequence'}\n"
        )
        return {
            "mode": "plan",
            "level": "script",
            "host": host,
            "communityFirstHint": community_hint,
            "skeleton": skeleton,
            "written": False,
            "userPromptRequired": True,
        }

    # mcp-proposal (draft only, never generate full MCP/plugin project code)
    proposal_draft = (
        f"# MCP / Plugin 立项摘要卡：{title_id}\n\n"
        f"- 核心痛点与背景：{eff_summary or '待补充'}\n"
        "- 为何现有 CLI / Skill 不足：需要独立进程、长连接状态或团队共享契约\n"
        "- 建议最小接口边界（1–3 个动作）与安全权限范围：待审查\n"
        "- 开源参考先核对：官方市场与 GitHub 同类 MCP\n"
    )
    return {
        "mode": "plan",
        "level": "mcp-proposal",
        "host": host,
        "codeGenerationAllowed": False,
        "communityFirstHint": community_hint,
        "proposalDraft": proposal_draft,
        "written": False,
        "userPromptRequired": True,
    }


def _format_list_text(payload: dict[str, Any]) -> str:
    entries = payload["entries"]
    lines = [
        f"spec-guard pattern-journal（共 {len(entries)} 条）",
        f"  账本路径：{payload['path']}",
    ]
    if payload["diagnostics"]:
        lines.append(f"  诊断：{', '.join(payload['diagnostics'])}")
    if not entries:
        lines.append("  （当前没有任何本机沉淀候选）")
        return "\n".join(lines)
    for item in entries:
        extra = ""
        if item["status"] == "dismissed":
            state = "冷却中" if item["cooldownActive"] else "冷却已过期"
            until = item["cooldownUntil"] or "永久"
            extra = f" [{state}: {until}]"
        lvl = item["level"] or "unplanned"
        lines.append(f"  - [{item['status']}/{lvl}] {item['id']} ({item['signal']}): {item['summary']}{extra}")
    return "\n".join(lines)


def _format_mutation_text(payload: dict[str, Any]) -> str:
    mode = "已写入" if payload["written"] else "预览（未写入，确认后追加 --confirm）"
    lines = [
        f"pattern-journal {payload['action']}：{mode}",
        f"  账本路径：{payload['path']}",
    ]
    entry = payload.get("entry")
    if isinstance(entry, dict):
        lines.append(
            f"  条目：{entry['id']} [{entry['status']}] signal={entry['signal']} level={entry.get('level') or 'unset'}"
        )
    if payload.get("learnedToolsSync"):
        lt_sync = payload["learnedToolsSync"]
        lines.append(
            f"  联动学习档案：{lt_sync['operation']} {lt_sync['entry']['id']} "
            f"({lt_sync['entry']['kind']}:{lt_sync['entry']['tool']})"
        )
    if payload["action"] == "reset":
        lines.append(f"  将清空条目数：{payload.get('removedCount', 0)}")
    return "\n".join(lines)


def _format_plan_text(payload: dict[str, Any]) -> str:
    if payload["mode"] == "guide":
        lines = [f"4+1 沉淀选型引导（宿主：{payload['host']}，kb={payload['kbPluginState']}）："]
        for lvl, desc in payload["levels"].items():
            lines.append(f"  - {lvl}: {desc}")
        lines.append(f"  提示：{payload['nextHint']}")
        return "\n".join(lines)
    lines = [f"4+1 沉淀方案预览（级别：{payload['level']}，宿主：{payload['host']}，未写盘）："]
    if payload.get("delegateTo"):
        lines.append(f"  建议转交：{payload['delegateTo']} -> {json.dumps(payload['payload'], ensure_ascii=False)}")
    if payload.get("communityFirstHint"):
        lines.append(f"  {payload['communityFirstHint']}")
    if payload.get("note"):
        lines.append(f"  说明：{payload['note']}")
    for key in ("markdownDraft", "skeleton", "proposalDraft"):
        if payload.get(key):
            lines.append(payload[key].rstrip())
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Manage spec-guard local pattern-journal store (V3)", allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List local pattern-journal entries (read-only)", allow_abbrev=False)
    p_list.add_argument("--status", default="all", choices=("all", "candidate", "distilled", "dismissed"))
    p_list.add_argument("--json", action="store_true", dest="as_json")

    p_rec = sub.add_parser("record", help="Preview or confirm adding/updating a distillation candidate", allow_abbrev=False)
    p_rec.add_argument("--id", required=True)
    p_rec.add_argument("--signal", required=True)
    p_rec.add_argument("--summary", required=True)
    p_rec.add_argument("--trigger", action="append", default=[], required=True)
    p_rec.add_argument("--level", default=None)
    p_rec.add_argument("--confirm", action="store_true")
    p_rec.add_argument("--json", action="store_true", dest="as_json")

    p_plan = sub.add_parser("plan", help="Read-only 4+1 distillation guidance and skeleton preview", allow_abbrev=False)
    p_plan.add_argument("--id", default=None)
    p_plan.add_argument("--level", default=None)
    p_plan.add_argument("--summary", default="")
    p_plan.add_argument("--host", default="auto", choices=("auto", "claude", "codex", "agy"))
    p_plan.add_argument("--project", default=".")
    p_plan.add_argument("--json", action="store_true", dest="as_json")

    p_dist = sub.add_parser("mark-distilled", help="Preview or confirm marking an entry distilled (optionally sync learned-tools)", allow_abbrev=False)
    p_dist.add_argument("--id", required=True)
    p_dist.add_argument("--level", required=True)
    p_dist.add_argument("--artifact", default="")
    p_dist.add_argument("--register-tool", action="store_true")
    p_dist.add_argument("--tool-id", default="")
    p_dist.add_argument("--domain", default="")
    p_dist.add_argument("--kind", default="")
    p_dist.add_argument("--tool", default="")
    p_dist.add_argument("--trigger", action="append", default=[])
    p_dist.add_argument("--note", default="")
    p_dist.add_argument("--confirm", action="store_true")
    p_dist.add_argument("--json", action="store_true", dest="as_json")

    p_dismiss = sub.add_parser("dismiss", help="Preview or confirm dismissing a journal entry with cooldown", allow_abbrev=False)
    p_dismiss.add_argument("--id", required=True)
    p_dismiss.add_argument("--days", type=int, default=DEFAULT_DISMISS_DAYS)
    p_dismiss.add_argument("--confirm", action="store_true")
    p_dismiss.add_argument("--json", action="store_true", dest="as_json")

    p_remove = sub.add_parser("remove", help="Preview or confirm removing one entry by id", allow_abbrev=False)
    p_remove.add_argument("--id", required=True)
    p_remove.add_argument("--confirm", action="store_true")
    p_remove.add_argument("--json", action="store_true", dest="as_json")

    p_reset = sub.add_parser("reset", help="Preview or confirm clearing all pattern-journal entries", allow_abbrev=False)
    p_reset.add_argument("--confirm", action="store_true")
    p_reset.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args(argv)
    target = store_path()

    try:
        if args.command == "list":
            store, diags = load_journal()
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

        if args.command == "plan":
            host = _resolve_cli_host(args.host)
            level = _validate_level(args.level)
            entry = None
            if args.id:
                eid = _validate_id(args.id, "id")
                store, _diags = load_journal()
                entry = next((e for e in store["entries"] if e["id"] == eid), None)
                if entry is None:
                    raise StoreError("not-found", f"journal entry not found: {eid}")
            payload = plan_distillation(level, entry=entry, project=args.project, host=host, summary=args.summary)
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_plan_text(payload))
            return 0

        if args.command == "mark-distilled":
            eid = _validate_id(args.id, "id")
            level = _validate_level(args.level)
            assert level is not None
            artifact_ref = sanitize_text(args.artifact, limit=MAX_ARTIFACT_CHARS)

            if args.register_tool:
                if not args.domain or not args.kind or not args.tool:
                    raise StoreError("missing-tool-fields", "--register-tool requires --domain, --kind, and --tool")
                tool_id = _validate_id(args.tool_id or eid, "tool-id")

            _reject_inside_git_repo(target)
            pre_store = _load_strict_for_write(target)
            cur_entry = next((e for e in pre_store["entries"] if e["id"] == eid), None)
            if cur_entry is None:
                raise StoreError("not-found", f"journal entry not found: {eid}")

            tool_sync_payload: dict[str, Any] | None = None
            if args.register_tool:
                lt_triggers = args.trigger if args.trigger else list(cur_entry["triggers"])
                lt_note = sanitize_text(args.note or cur_entry["summary"])
                lt_entry, lt_op = learned_tools.upsert_adopted_locked(
                    tool_id,
                    args.domain,
                    args.kind,
                    args.tool,
                    lt_triggers,
                    lt_note,
                    preserve_usage=True,
                    confirm=False,
                )
                tool_sync_payload = {"operation": lt_op, "entry": lt_entry}

            next_preview, op_preview = _apply_mark_distilled(pre_store, eid, level, artifact_ref, format_utc(utc_now()))
            _serialize_and_validate(next_preview)

            if not args.confirm:
                entry = next(e for e in next_preview["entries"] if e["id"] == eid)
                payload = {
                    "schemaVersion": SCHEMA_VERSION,
                    "path": str(target),
                    "written": False,
                    "action": "mark-distilled",
                    "operation": op_preview,
                    "entry": entry,
                }
                if tool_sync_payload is not None:
                    payload["learnedToolsSync"] = tool_sync_payload
                print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
                return 0

            with _locked_store_dir(target):
                cur_store = _load_strict_for_write(target)
                cur_entry = next((e for e in cur_store["entries"] if e["id"] == eid), None)
                if cur_entry is None:
                    raise StoreError("not-found", f"journal entry not found: {eid}")
                next_store, op = _apply_mark_distilled(cur_store, eid, level, artifact_ref, format_utc(utc_now()))
                _serialize_and_validate(next_store)

                # Step 1 when --register-tool: hold journal lock while updating learned-tools (strict lock order).
                if args.register_tool:
                    lt_triggers = args.trigger if args.trigger else list(cur_entry["triggers"])
                    lt_note = sanitize_text(args.note or cur_entry["summary"])
                    lt_entry, lt_op = learned_tools.upsert_adopted_locked(
                        tool_id,
                        args.domain,
                        args.kind,
                        args.tool,
                        lt_triggers,
                        lt_note,
                        preserve_usage=True,
                        confirm=True,
                    )
                    tool_sync_payload = {"operation": lt_op, "entry": lt_entry}

                # Step 2: persist journal.json (report explicit partial state on failure for idempotent retry).
                try:
                    _atomic_write_store(target, next_store)
                except (StoreError, OSError) as exc:
                    err_code = exc.code if isinstance(exc, StoreError) else "journal-write-failed"
                    err_exit = exc.exit_code if isinstance(exc, StoreError) else 2
                    err_payload = {
                        "error": err_code,
                        "detail": str(exc),
                        "learnedToolsUpdated": bool(args.register_tool),
                        "journalUpdated": False,
                    }
                    if args.register_tool:
                        err_payload["toolId"] = tool_id
                    if args.as_json:
                        print(json.dumps(err_payload, ensure_ascii=False))
                    else:
                        print(f"{err_code}: {exc} (learnedToolsUpdated={err_payload['learnedToolsUpdated']}, journalUpdated=False)", file=sys.stderr)
                    return err_exit

            entry = next(e for e in next_store["entries"] if e["id"] == eid)
            payload = {
                "schemaVersion": SCHEMA_VERSION,
                "path": str(target),
                "written": True,
                "action": "mark-distilled",
                "operation": op,
                "entry": entry,
            }
            if tool_sync_payload is not None:
                payload["learnedToolsSync"] = tool_sync_payload
            print(json.dumps(payload, ensure_ascii=False, indent=2) if args.as_json else _format_mutation_text(payload))
            return 0

        if args.command == "record":
            eid = _validate_id(args.id, "id")
            signal = _validate_signal(args.signal)
            triggers = _validate_triggers(args.trigger)
            summary = sanitize_text(args.summary, limit=MAX_SUMMARY_CHARS)
            if not summary:
                raise StoreError("missing-summary", "--summary must be non-empty")
            level = _validate_level(args.level)

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                updated, op = _apply_record(cur, eid, signal, triggers, summary, level, format_utc(utc_now()))
                entry = next(e for e in updated["entries"] if e["id"] == eid)
                return updated, {"action": "record", "operation": op, "entry": entry}

        elif args.command == "dismiss":
            eid = _validate_id(args.id, "id")
            if args.days < 0 or args.days > MAX_DISMISS_DAYS:
                raise StoreError("invalid-days", f"--days must be between 0 and {MAX_DISMISS_DAYS}")

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                updated, op = _apply_dismiss(cur, eid, args.days, utc_now())
                entry = next(e for e in updated["entries"] if e["id"] == eid)
                return updated, {"action": "dismiss", "operation": op, "entry": entry}

        elif args.command == "remove":
            eid = _validate_id(args.id, "id")

            def mutate(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
                removed_entry = next((e for e in cur["entries"] if e["id"] == eid), None)
                updated, op = _apply_remove(cur, eid)
                return updated, {"action": "remove", "operation": op, "entry": removed_entry}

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
