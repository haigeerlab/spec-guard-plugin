#!/usr/bin/env python3
"""Pure-function dual-track skill router and diagnostics for spec-guard.

Reads only declarative registry JSON files and local host probes (`sibling_plugins.py`).
Never writes files, never invokes subprocesses, and never calls external APIs.
"""
from __future__ import annotations

import argparse
import functools
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

try:
    import sibling_plugins
except ImportError:
    _SP_SPEC = importlib.util.spec_from_file_location(
        "sibling_plugins",
        Path(__file__).resolve().with_name("sibling_plugins.py"),
    )
    if _SP_SPEC is None or _SP_SPEC.loader is None:
        raise
    sibling_plugins = importlib.util.module_from_spec(_SP_SPEC)
    _SP_SPEC.loader.exec_module(sibling_plugins)

HERE = Path(__file__).resolve().parent

VALID_HOSTS = ("claude", "codex", "agy")
VALID_BRIDGE_MODES = ("auto", "pipeline-only", "off")
VALID_POSITIONS = ("review-first", "confirm", "overall", "design", "build", "final")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f`]+")
_PIPELINE_SKILL_LINE = re.compile(r"^- Skill[：:]\s*(.+)$")


def _load_session_context():
    try:
        import session_context
        return session_context
    except ImportError:
        spec = importlib.util.spec_from_file_location(
            "session_context",
            Path(__file__).resolve().with_name("session_context.py"),
        )
        if spec is None or spec.loader is None:
            raise
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod


def _read_project_bridge_settings(project: str | Path) -> tuple[str, str | None]:
    """Read effective `(skillBridge, artifactLanguage)` cleanly with env override and safe defaults."""
    env_mode = os.environ.get("SPEC_GUARD_SKILL_BRIDGE", "").strip().lower()
    proj = Path(project)
    mode = "auto"
    artifact_lang: str | None = None
    cfg_dir = sibling_plugins._resolve_dir_within_root(proj / ".agent", proj, strict_child=True, no_symlink=True)
    if cfg_dir is not None:
        data, state = sibling_plugins._bounded_read_json(cfg_dir / "config.json", allowed_root=cfg_dir)
        if state == "ok" and isinstance(data, dict) and type(data.get("version")) is int and data.get("version") == 1:
            raw_bridge = data.get("skillBridge")
            if isinstance(raw_bridge, str) and raw_bridge in VALID_BRIDGE_MODES:
                mode = raw_bridge
            raw_lang = data.get("artifactLanguage")
            if isinstance(raw_lang, str) and raw_lang.strip():
                artifact_lang = raw_lang.strip()
    if env_mode in VALID_BRIDGE_MODES:
        mode = env_mode
    return mode, artifact_lang


def _extract_pipeline_skill_ids(stage_text: str, catalog: dict[str, Any]) -> set[str]:
    """Extract catalog skill ids mentioned on `- Skill:` lines of a Pipeline stage hint."""
    if not isinstance(stage_text, str) or not stage_text.strip():
        return set()
    skill_lines = [
        m.group(1)
        for line in stage_text.splitlines()
        for m in (_PIPELINE_SKILL_LINE.match(line.strip()),)
        if m is not None
    ]
    if not skill_lines:
        return set()
    combined = "\n".join(skill_lines)
    matched: set[str] = set()
    for entry in catalog.get("skills", []):
        if not isinstance(entry, dict):
            continue
        sid = entry.get("id")
        if not isinstance(sid, str) or not sid:
            continue
        if re.search(rf"(?<![a-z0-9-]){re.escape(sid)}(?![a-z0-9-])", combined):
            matched.add(sid)
    return matched


def _resolve_hook_host(explicit_host: str, hook_data: dict[str, Any] | None, transcript_path: str | None = None) -> str:
    if explicit_host in VALID_HOSTS:
        return explicit_host
    env_host = os.environ.get("SPEC_GUARD_HOST", "").strip().lower()
    if env_host in VALID_HOSTS:
        return env_host
    if isinstance(hook_data, dict):
        if "turn_id" in hook_data:
            return "codex"
        if any(k in hook_data for k in ("invocationNum", "lastUserInput", "workspacePaths")):
            return "agy"
    if transcript_path:
        try:
            sc = _load_session_context()
            first = sc._first_record(transcript_path)
            if isinstance(first, dict) and first.get("type") == "session_meta":
                return "codex"
        except Exception:
            pass
    return resolve_host(explicit_host)


def plugin_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    return HERE.parent


def sanitize_path(value: str) -> str:
    """Strip control characters, line breaks, and backticks from rendered paths."""
    cleaned = _CONTROL_CHARS.sub(" ", str(value or ""))
    return " ".join(cleaned.split())


def load_registry(root: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    base = plugin_root(root) / "registry"
    catalog = json.loads((base / "skills-catalog.json").read_text(encoding="utf-8"))
    profiles = json.loads((base / "host-profiles.json").read_text(encoding="utf-8"))
    return catalog, profiles


def load_capabilities(root: Path | None = None) -> dict[str, Any]:
    """Load `capabilities-catalog.json`, returning an empty fallback when absent or unreadable."""
    path = plugin_root(root) / "registry" / "capabilities-catalog.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("capabilities"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"schemaVersion": 1, "globalExcludePatterns": [], "capabilities": []}


@functools.lru_cache(maxsize=1024)
def _compile_one(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE)


def _compile_list(patterns: list[str]) -> list[re.Pattern[str]]:
    return [_compile_one(pat) for pat in patterns if isinstance(pat, str) and pat]


def _any_match(compiled: list[re.Pattern[str]], text: str) -> bool:
    return any(regex.search(text) is not None for regex in compiled)


def _find_spans(compiled: list[re.Pattern[str]], text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    for regex in compiled:
        for match in regex.finditer(text):
            spans.append((match.start(), match.end()))
    return spans


def _has_disjoint_pair(
    left: list[tuple[int, int]],
    right: list[tuple[int, int]],
) -> bool:
    for ls, le in left:
        for rs, re_ in right:
            if le <= rs or re_ <= ls:
                return True
    return False


def _match_spot_entries(
    prompt: str,
    entries: list[Any],
    global_exclude_patterns: list[str],
    allowed_scopes: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    """Shared lexical dual-signal matcher for skills and sensory capabilities."""
    if not isinstance(prompt, str):
        return []
    text = prompt.strip()
    if not text:
        return []
    if _any_match(_compile_list(global_exclude_patterns), text):
        return []

    matches: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if allowed_scopes is not None and entry.get("scope") not in allowed_scopes:
            continue
        spot = entry.get("spot")
        if not isinstance(spot, dict) or spot.get("enabled") is not True:
            continue
        if _any_match(_compile_list(spot.get("excludePatterns", [])), text):
            continue
        actions = _compile_list(spot.get("actionPatterns", []))
        domains = _compile_list(spot.get("domainPatterns", []))
        strongs = _compile_list(spot.get("strongPatterns", []))

        action_spans = _find_spans(actions, text)
        domain_spans = _find_spans(domains, text) if action_spans else []
        dual_hit = bool(action_spans and domain_spans and _has_disjoint_pair(action_spans, domain_spans))
        strong_hit = _any_match(strongs, text)
        if not strong_hit and not dual_hit:
            continue

        priority = int(spot.get("priority", 50))
        score = priority + (5 if strong_hit else 0) + (2 if dual_hit else 0)
        matches.append({
            "id": entry["id"],
            "score": score,
            "priority": priority,
            "entry": entry,
        })

    matches.sort(key=lambda item: (-item["score"], -item["priority"], item["id"]))
    return matches


def match_spot_candidates(prompt: str, catalog: dict[str, Any]) -> list[dict[str, Any]]:
    """Fast in-memory lexical matcher for Spot skills. Returns [] on misses or exclusions."""
    return _match_spot_entries(
        prompt,
        catalog.get("skills", []),
        catalog.get("globalExcludePatterns", []),
        allowed_scopes=("spot", "both"),
    )


def match_capability_candidates(
    prompt: str,
    cap_catalog: dict[str, Any],
    global_exclude_patterns: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Fast in-memory lexical matcher for sensory tooling capabilities."""
    excludes = cap_catalog.get("globalExcludePatterns") or list(global_exclude_patterns or [])
    return _match_spot_entries(prompt, cap_catalog.get("capabilities", []), excludes)


def _host_from_path(raw_path: str | Path | None) -> str | None:
    if not raw_path:
        return None
    parts = Path(raw_path).parts
    if ".codex" in parts:
        return "codex"
    if ".gemini" in parts:
        return "agy"
    if ".claude" in parts:
        return "claude"
    return None


def resolve_host(explicit_host: str | None = None) -> str:
    if explicit_host in VALID_HOSTS:
        return str(explicit_host)
    env_host = os.environ.get("SPEC_GUARD_HOST", "").strip().lower()
    if env_host in VALID_HOSTS:
        return env_host
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_HOME"):
        return "codex"
    if (
        os.environ.get("ANTIGRAVITY_CONFIG_DIR")
        or os.environ.get("ANTIGRAVITY_AGENT")
        or os.environ.get("AGY_ACCOUNT")
    ):
        return "agy"
    if os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "claude"
    for candidate in (
        os.environ.get("PLUGIN_ROOT"),
        os.environ.get("CLAUDE_PLUGIN_ROOT"),
        Path(__file__).resolve(),
    ):
        inferred = _host_from_path(candidate)
        if inferred is not None:
            return inferred
    return "claude"


def probe_environment(project: str | Path, host: str) -> dict[str, Any]:
    """Read-only probe snapshot of agent-skills, MCP configs, and companion plugins."""
    agent_skills = sibling_plugins.detect_agent_skills(project, host)
    mcps, mcp_diagnostics = sibling_plugins.detect_mcp_servers_with_diagnostics(project, host)
    companions = sibling_plugins.detect_companions(project, host)
    return {
        "agent_skills": agent_skills,
        "mcps": mcps,
        "mcp_diagnostics": mcp_diagnostics,
        "companions": companions,
    }


def _missing_required_mcps(entry: dict[str, Any], mcps: dict[str, str]) -> list[str]:
    reqs = entry.get("requires") or {}
    required = reqs.get("requiredMcp") or []
    return [name for name in required if mcps.get(name) != "configured"]


def _format_spot_line(
    entry: dict[str, Any],
    skill_path: str,
    host_profile: dict[str, Any],
    env_snapshot: dict[str, Any],
) -> tuple[str, bool]:
    skill_id = entry["id"]
    overrides = (host_profile.get("overrides") or {}).get(skill_id, {})
    mcps = env_snapshot.get("mcps") or {}
    companions = env_snapshot.get("companions") or {}

    missing_req = _missing_required_mcps(entry, mcps)
    degrade_key = entry.get("degradeKey")
    if missing_req and degrade_key:
        fallback = (host_profile.get("degradeMessages") or {}).get(degrade_key)
        if fallback:
            return f"- Skill 降级（`{skill_id}`）：{fallback}", True

    safe_path = sanitize_path(skill_path)
    if safe_path:
        template = host_profile.get("invokeTemplate") or "已匹配单点专业 Skill `{id}`（加载 `{skillPath}`）"
        line = template.format(id=skill_id, skillPath=safe_path)
    else:
        template = host_profile.get("invokeTemplateNoPath") or "已匹配单点专业 Skill `{id}`"
        line = template.format(id=skill_id)

    notes: list[str] = []
    if not missing_req and isinstance(overrides.get("mcpConfiguredNote"), str):
        notes.append(overrides["mcpConfiguredNote"])
    if isinstance(overrides.get("note"), str):
        notes.append(overrides["note"])

    opt_notes = overrides.get("optionalMcpNote")
    if isinstance(opt_notes, dict):
        for mcp_name, note_text in opt_notes.items():
            if mcps.get(mcp_name) == "configured" and isinstance(note_text, str):
                notes.append(note_text)

    comp_notes = overrides.get("companionNote")
    if isinstance(comp_notes, dict):
        for comp_name, note_text in comp_notes.items():
            if companions.get(comp_name) is True and isinstance(note_text, str):
                notes.append(note_text)

    if isinstance(entry.get("stageAxisNote"), str):
        notes.append(entry["stageAxisNote"])

    if notes:
        line = f"{line}；{'；'.join(notes)}"
    return f"- {line}", False


def route_spot(
    prompt: str,
    host: str,
    env_snapshot: dict[str, Any],
    catalog: dict[str, Any],
    profiles: dict[str, Any],
    cooldown_ids: tuple[str, ...] | list[str] | set[str] = (),
    exclude_ids: tuple[str, ...] | list[str] | set[str] = (),
    max_items: int = 2,
    zh: bool = True,
    candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Select up to `max_items` high-confidence Spot skills with host adaptation and cooldown filtering."""
    empty = {"matched": [], "degraded": [], "lines": [], "marker": "", "text": ""}
    if candidates is None:
        candidates = match_spot_candidates(prompt, catalog)
    if not candidates:
        return empty

    agent_skills = env_snapshot.get("agent_skills") or {}
    installed_skills = agent_skills.get("skills") or {}
    if not agent_skills.get("installed") and not installed_skills:
        return empty

    host_profile = (profiles.get("hosts") or {}).get(host)
    if not isinstance(host_profile, dict):
        return empty

    blocked = set(cooldown_ids) | set(exclude_ids)
    selected: list[tuple[dict[str, Any], str]] = []
    for cand in candidates:
        skill_id = cand["id"]
        if skill_id in blocked:
            continue
        if skill_id not in installed_skills:
            continue
        selected.append((cand["entry"], installed_skills[skill_id]))
        if len(selected) >= max_items:
            break

    if not selected:
        return empty

    lines: list[str] = []
    matched: list[str] = []
    degraded: list[str] = []
    emitted_ids: list[str] = []
    for entry, path_str in selected:
        line, is_degraded = _format_spot_line(entry, path_str, host_profile, env_snapshot)
        lines.append(line)
        emitted_ids.append(entry["id"])
        if is_degraded:
            degraded.append(entry["id"])
        else:
            matched.append(entry["id"])

    scope_note = (
        "（单点按需调度，不开启 Spec/Plan 重链路）"
        if zh else
        "(Spot skill bridge only; do not start a Spec/Plan workflow.)"
    )
    marker = f"<!-- sg-spot: {','.join(emitted_ids)} -->"
    body = "\n".join(lines) + f"\n{scope_note}\n{marker}"
    return {
        "matched": matched,
        "degraded": degraded,
        "lines": lines,
        "marker": marker,
        "text": body,
    }


_PREVIEW_MCP_FALLBACK_ALIASES = (
    "playwright-extension",
    "playwright-mcp",
    "playwright",
    "chrome-devtools",
    "chrome-devtools-mcp",
)


def _resolve_capability_state(
    entry: dict[str, Any],
    host: str,
    env_snapshot: dict[str, Any],
) -> tuple[str, str, str, str | None]:
    """Return `(msg_key, readiness_status, provider, detected_mcp)` for one sensory capability."""
    cap_id = entry["id"]
    mcps = env_snapshot.get("mcps") or {}
    companions = env_snapshot.get("companions") or {}
    mcp_cfg = entry.get("mcp") or {}
    aliases = mcp_cfg.get("aliases") or []

    if cap_id == "browser-preview":
        if host == "agy":
            return "native", "ready", "native:browser", None
        if host == "codex" and companions.get("codex-browser"):
            return "native", "ready", "companion:codex-browser", None
        fb_state, fb_name = sibling_plugins.resolve_mcp_alias_state(mcps, _PREVIEW_MCP_FALLBACK_ALIASES)
        if fb_state == "configured" and fb_name:
            return "configured", "ready", f"mcp:{fb_name}", fb_name
        if fb_state == "disabled" and fb_name:
            return "disabled", "degraded", f"mcp:{fb_name}", fb_name
        return "missing", "missing", "none", None

    mcp_state, matched_name = sibling_plugins.resolve_mcp_alias_state(mcps, aliases)
    if mcp_state == "configured" and matched_name:
        return "configured", "ready", f"mcp:{matched_name}", matched_name
    if cap_id == "user-browser" and host == "codex" and companions.get("codex-chrome"):
        return "native", "ready", "companion:codex-chrome", None
    if mcp_state == "disabled" and matched_name:
        return "disabled", "degraded", f"mcp:{matched_name}", matched_name
    return "missing", "missing", "none", None


def _render_capability_message(
    entry: dict[str, Any],
    host_profile: dict[str, Any],
    msg_key: str,
    detected_mcp: str | None,
    zh: bool,
) -> str:
    cap_profiles = (host_profile.get("capabilityProfiles") or {}).get(entry["id"], {})
    suffix = "Zh" if zh else "En"
    template = cap_profiles.get(f"{msg_key}{suffix}") or ""
    if not isinstance(template, str) or not template:
        return ""
    preferred = (entry.get("mcp") or {}).get("preferred") or ""
    mcp_label = sanitize_path(detected_mcp or preferred)
    return template.format(mcp=mcp_label)


def route_capabilities(
    prompt: str,
    host: str,
    env_snapshot: dict[str, Any],
    cap_catalog: dict[str, Any],
    profiles: dict[str, Any],
    cooldown_ids: tuple[str, ...] | list[str] | set[str] = (),
    exclude_ids: tuple[str, ...] | list[str] | set[str] = (),
    matched_skill_ids: tuple[str, ...] | list[str] | set[str] = (),
    max_items: int = 1,
    zh: bool = True,
    candidates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Select up to `max_items` sensory capabilities with host adaptation and deduplication."""
    empty = {"matched": [], "degraded": [], "missing": [], "lines": [], "marker": "", "text": ""}
    if max_items <= 0:
        return empty
    if candidates is None:
        candidates = match_capability_candidates(prompt, cap_catalog)
    if not candidates:
        return empty

    host_profile = (profiles.get("hosts") or {}).get(host)
    if not isinstance(host_profile, dict):
        return empty

    blocked = set(cooldown_ids) | set(exclude_ids)
    superseded_by = set(matched_skill_ids)
    lines: list[str] = []
    matched: list[str] = []
    degraded: list[str] = []
    missing: list[str] = []
    emitted_ids: list[str] = []

    for cand in candidates:
        cap_id = cand["id"]
        entry = cand["entry"]
        if cap_id in blocked:
            continue
        if set(entry.get("supersedesSkills") or []) & superseded_by:
            continue
        msg_key, readiness, _provider, detected_mcp = _resolve_capability_state(entry, host, env_snapshot)
        msg = _render_capability_message(entry, host_profile, msg_key, detected_mcp, zh)
        if not msg:
            continue
        prefix = f"- 感官外设（`{cap_id}`）：" if zh else f"- Sensory tool (`{cap_id}`): "
        lines.append(f"{prefix}{msg}")
        emitted_ids.append(cap_id)
        if readiness == "ready":
            matched.append(cap_id)
        elif readiness == "degraded":
            degraded.append(cap_id)
        else:
            missing.append(cap_id)
        if len(emitted_ids) >= max_items:
            break

    if not emitted_ids:
        return empty
    scope_note = (
        "（单点按需调度，不开启 Spec/Plan 重链路）"
        if zh else
        "(Spot skill bridge only; do not start a Spec/Plan workflow.)"
    )
    marker = f"<!-- sg-spot: {','.join(emitted_ids)} -->"
    body = "\n".join(lines) + f"\n{scope_note}\n{marker}"
    return {
        "matched": matched,
        "degraded": degraded,
        "missing": missing,
        "lines": lines,
        "marker": marker,
        "text": body,
    }


def route_pipeline(
    position: str,
    host: str,
    env_snapshot: dict[str, Any],
    catalog: dict[str, Any],
    profiles: dict[str, Any],
    zh: bool = True,
) -> dict[str, Any]:
    """Compute host- and installation-aware Pipeline stage skill hint."""
    if position not in VALID_POSITIONS:
        return {"position": position, "skills": [], "line": ""}

    companions = env_snapshot.get("companions") or {}
    if position == "review-first":
        has_delegate = bool(companions.get("delegate"))
        if zh:
            msg = (
                "装了 delegate 时用 `delegate:review`"
                if has_delegate else
                "开宿主全新子会话审，不可用时写明没有审查者"
            )
            return {
                "position": position,
                "skills": ["delegate:review"] if has_delegate else [],
                "line": f"- Skill：{msg}；用过的写 todo 时补进「Skill 使用记录」。",
            }
        msg = (
            "with delegate installed use `delegate:review`"
            if has_delegate else
            "use a fresh host subsession to review, or record that no reviewer was available"
        )
        return {
            "position": position,
            "skills": ["delegate:review"] if has_delegate else [],
            "line": f"- Skill: {msg}; write the ones used into the todo's Skill log when you write it.",
        }

    agent_skills = env_snapshot.get("agent_skills") or {}
    installed_skills = agent_skills.get("skills") or {}
    host_profile = (profiles.get("hosts") or {}).get(host, {})
    overrides = host_profile.get("overrides") or {}
    mcps = env_snapshot.get("mcps") or {}

    chosen: list[str] = []
    rendered: list[str] = []
    for entry in catalog.get("skills", []):
        if position not in (entry.get("pipelinePositions") or []):
            continue
        skill_id = entry["id"]
        if skill_id not in installed_skills:
            continue
        if _missing_required_mcps(entry, mcps) and entry.get("degradeKey"):
            fallback = (host_profile.get("degradeMessages") or {}).get(entry["degradeKey"])
            if fallback:
                chosen.append(skill_id)
                rendered.append(f"{skill_id}（{fallback}）" if zh else f"{skill_id} ({fallback})")
                continue
        chosen.append(skill_id)
        ov = overrides.get(skill_id, {})
        if zh and skill_id == "interview-me" and host == "agy":
            rendered.append("interview-me（未主动用 `/grill-me` 且需求信息不全时用）")
        elif isinstance(ov.get("persona"), str) and host_profile.get("supportsPluginPersonas"):
            rendered.append(f"{skill_id}（搭档 `{ov['persona']}`）" if zh else f"{skill_id} (with `{ov['persona']}`)")
        else:
            rendered.append(skill_id)

    later = position in ("confirm", "overall", "design")
    if not rendered:
        if zh:
            tail = "写 todo 时补进「Skill 使用记录」" if later else "记进 todo 的「Skill 使用记录」"
            line = f"- Skill：未检测到已安装的 `agent-skills` 对应项，按常规工程实践推进并{tail}（写「没有现成的 skill，按常规做法来」）。"
        else:
            tail = "write into the todo's Skill log when you write it" if later else "record in the todo's Skill log"
            line = f"- Skill: no matching installed `agent-skills` found; proceed with standard engineering practice and {tail} (\"no existing skill, done the usual way\")."
        return {"position": position, "skills": [], "line": line}

    if zh:
        joined = "、".join(rendered)
        suffix = "用过的写 todo 时补进「Skill 使用记录」" if later else "用过的记进 todo 的「Skill 使用记录」"
        if position == "build":
            extra = "；碰到安全、性能、浏览器验证或文档时先按需调对应 skill，找不到记「没有现成的 skill，按常规做法来」"
        else:
            extra = ""
        return {"position": position, "skills": chosen, "line": f"- Skill：{joined}{extra}；{suffix}。"}

    joined = ", ".join(rendered)
    suffix = "write the ones used into the todo's Skill log when you write it" if later else "record the ones used in the todo's Skill log"
    return {"position": position, "skills": chosen, "line": f"- Skill: {joined}; {suffix}."}


def doctor(project: str | Path, host: str, root: Path | None = None) -> dict[str, Any]:
    """Produce a read-only diagnostic snapshot of skill-bridge readiness for `host`."""
    catalog, profiles = load_registry(root)
    cap_catalog = load_capabilities(root)
    env_snapshot = probe_environment(project, host)
    agent_skills = env_snapshot["agent_skills"]
    installed_skills = agent_skills["skills"]
    mcps = env_snapshot["mcps"]
    host_profile = (profiles.get("hosts") or {}).get(host, {})

    skill_rows: list[dict[str, Any]] = []
    counts = {"ready": 0, "degraded": 0, "missing": 0, "skipped": 0}
    for entry in catalog.get("skills", []):
        skill_id = entry["id"]
        scope = entry.get("scope", "spot")
        if scope == "skip":
            status = "skipped"
        elif skill_id not in installed_skills:
            status = "missing"
        elif _missing_required_mcps(entry, mcps):
            status = "degraded"
        else:
            status = "ready"
        counts[status] += 1
        skill_rows.append({
            "id": skill_id,
            "stage": entry.get("stage"),
            "scope": scope,
            "status": status,
            "path": sanitize_path(installed_skills.get(skill_id, "")),
            "requiredMcp": (entry.get("requires") or {}).get("requiredMcp") or [],
            "optionalMcp": (entry.get("requires") or {}).get("optionalMcp") or [],
        })

    cap_rows: list[dict[str, Any]] = []
    cap_counts = {"ready": 0, "degraded": 0, "missing": 0}
    for entry in cap_catalog.get("capabilities", []):
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        msg_key, readiness, provider, detected_mcp = _resolve_capability_state(entry, host, env_snapshot)
        cap_counts[readiness] += 1
        preferred = (entry.get("mcp") or {}).get("preferred") or ""
        note_zh = _render_capability_message(entry, host_profile, msg_key, detected_mcp, zh=True)
        cap_rows.append({
            "id": entry["id"],
            "organ": entry.get("organ", ""),
            "label": entry.get("labelZh") or entry["id"],
            "status": readiness,
            "provider": provider,
            "detectedMcp": detected_mcp,
            "recommendedMcp": preferred or None,
            "platformNote": entry.get("platformNote"),
            "note": note_zh,
        })

    return {
        "schemaVersion": 1,
        "host": host,
        "project": sanitize_path(str(Path(project))),
        "agentSkills": {
            "installed": bool(agent_skills["installed"]),
            "version": agent_skills["version"],
            "count": len(installed_skills),
            "personas": agent_skills["personas"],
            "supportsPluginPersonas": bool(host_profile.get("supportsPluginPersonas", False)),
            "sources": [sanitize_path(s) for s in agent_skills["sources"]],
            "diagnostics": list(agent_skills.get("diagnostics") or []),
        },
        "mcpServers": mcps,
        "mcpDiagnostics": env_snapshot["mcp_diagnostics"],
        "companions": env_snapshot["companions"],
        "summary": {
            "catalogTotal": len(skill_rows),
            **counts,
        },
        "capabilitySummary": {
            "total": len(cap_rows),
            **cap_counts,
        },
        "skills": skill_rows,
        "capabilities": cap_rows,
    }


def format_doctor_text(report: dict[str, Any], zh: bool = True) -> str:
    ag = report["agentSkills"]
    sm = report["summary"]
    cap_sm = report.get("capabilitySummary") or {}
    caps = report.get("capabilities") or []
    if zh:
        lines = [
            f"spec-guard skill-bridge 诊断（宿主：{report['host']}）",
            f"  项目：{report['project']}",
            f"  agent-skills：{'已安装' if ag['installed'] else '未安装'}"
            + (f" v{ag['version']}" if ag["version"] else "")
            + f"（{ag['count']}/{sm['catalogTotal']} 个技能）",
            f"  角色：{', '.join(ag['personas']) if ag['personas'] else '无'}"
            + ("" if ag["supportsPluginPersonas"] else "（当前宿主不挂载插件 persona）"),
            f"  MCP 配置：{json.dumps(report['mcpServers'], ensure_ascii=False)}",
        ]
        if report["mcpDiagnostics"]:
            lines.append(f"  MCP 诊断：{', '.join(report['mcpDiagnostics'])}")
        if ag.get("diagnostics"):
            lines.append(f"  技能诊断：{', '.join(ag['diagnostics'])}")
        enabled_companions = [k for k, v in report["companions"].items() if v]
        lines.append(f"  搭档插件：{', '.join(enabled_companions) if enabled_companions else '无'}")
        lines.append(
            f"  汇总：就绪={sm['ready']} 降级={sm['degraded']} 缺失={sm['missing']} 跳过={sm['skipped']}"
        )
        if caps:
            lines.append(
                f"  感官与外设（眼/手/鼻）：就绪={cap_sm.get('ready', 0)} "
                f"降级={cap_sm.get('degraded', 0)} 缺失={cap_sm.get('missing', 0)}"
            )
            for cap in caps:
                target = cap.get("provider") if cap.get("status") == "ready" else (cap.get("recommendedMcp") or "none")
                lines.append(f"    - [{cap['status']}] {cap['id']} ({cap['organ']}): {target}")
        return "\n".join(lines)

    lines = [
        f"spec-guard skill-bridge doctor ({report['host']})",
        f"  project: {report['project']}",
        f"  agent-skills: {'installed' if ag['installed'] else 'absent'}"
        + (f" v{ag['version']}" if ag["version"] else "")
        + f" ({ag['count']}/{sm['catalogTotal']} skills)",
        f"  personas: {', '.join(ag['personas']) if ag['personas'] else 'none'}"
        + ("" if ag["supportsPluginPersonas"] else " (host does not mount plugin personas)"),
        f"  mcpServers: {json.dumps(report['mcpServers'], ensure_ascii=False)}",
    ]
    if report["mcpDiagnostics"]:
        lines.append(f"  mcpDiagnostics: {', '.join(report['mcpDiagnostics'])}")
    if ag.get("diagnostics"):
        lines.append(f"  skillDiagnostics: {', '.join(ag['diagnostics'])}")
    enabled_companions = [k for k, v in report["companions"].items() if v]
    lines.append(f"  companions: {', '.join(enabled_companions) if enabled_companions else 'none'}")
    lines.append(
        f"  summary: ready={sm['ready']} degraded={sm['degraded']} missing={sm['missing']} skipped={sm['skipped']}"
    )
    if caps:
        lines.append(
            f"  sensoryTools: ready={cap_sm.get('ready', 0)} "
            f"degraded={cap_sm.get('degraded', 0)} missing={cap_sm.get('missing', 0)}"
        )
        for cap in caps:
            target = cap.get("provider") if cap.get("status") == "ready" else (cap.get("recommendedMcp") or "none")
            lines.append(f"    - [{cap['status']}] {cap['id']} ({cap['organ']}): {target}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="spec-guard skill-bridge router and diagnostics")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("spot", "pipeline", "doctor"):
        p = sub.add_parser(name)
        p.add_argument("--project", default=".")
        p.add_argument("--host", default="auto", choices=("auto", "claude", "codex", "agy"))
        p.add_argument("--lang", default=None)
        p.add_argument("--json", action="store_true", dest="as_json")
        if name == "spot":
            p.add_argument("--prompt", default="")
            p.add_argument("--cooldown", default="")
            p.add_argument("--exclude", default="")
            p.add_argument("--hook-input", action="store_true")
            p.add_argument("--hook-output", action="store_true")
        elif name == "pipeline":
            p.add_argument("--position", required=True, choices=VALID_POSITIONS)

    args = parser.parse_args(argv)

    if args.command == "doctor":
        host = resolve_host(args.host)
        zh = True if args.lang is None else (args.lang == "zh-CN")
        report = doctor(args.project, host)
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.as_json else format_doctor_text(report, zh=zh))
        return 0

    if args.command == "spot":
        empty_spot = {"matched": [], "degraded": [], "lines": [], "marker": "", "text": ""}
        bridge_mode, artifact_lang = _read_project_bridge_settings(args.project)
        if bridge_mode in ("off", "pipeline-only"):
            if args.as_json:
                print(json.dumps(empty_spot, ensure_ascii=False))
            return 0

        hook_data: dict[str, Any] | None = None
        transcript_path: str | None = None
        prompt = args.prompt
        if args.hook_input:
            try:
                sc = _load_session_context()
                raw_input = sc.read_hook_input(sys.stdin.fileno()) if not os.isatty(sys.stdin.fileno()) else ""
                parsed = json.loads(raw_input) if raw_input.strip() else None
                if isinstance(parsed, dict):
                    hook_data = parsed
                    if not prompt:
                        if isinstance(parsed.get("prompt"), str):
                            prompt = parsed["prompt"]
                        elif isinstance(parsed.get("lastUserInput"), str):
                            prompt = parsed["lastUserInput"]
                    tp = parsed.get("transcript_path")
                    if not isinstance(tp, str) or not tp:
                        tp = parsed.get("transcriptPath")
                    if isinstance(tp, str) and tp:
                        transcript_path = tp
            except Exception:
                hook_data = None

        catalog, profiles = load_registry()
        cap_catalog = load_capabilities()
        global_excludes = catalog.get("globalExcludePatterns", [])
        raw_candidates = match_spot_candidates(prompt, catalog)
        raw_cap_candidates = match_capability_candidates(prompt, cap_catalog, global_exclude_patterns=global_excludes)
        exclude = {s.strip() for s in args.exclude.split(",") if s.strip()}
        stage_text = os.environ.get("SG_STAGE_TEXT", "")
        if stage_text:
            exclude |= _extract_pipeline_skill_ids(stage_text, catalog)
        candidates = [c for c in raw_candidates if c["id"] not in exclude]
        cap_candidates = [c for c in raw_cap_candidates if c["id"] not in exclude]
        if not candidates and not cap_candidates:
            if args.as_json:
                print(json.dumps(empty_spot, ensure_ascii=False))
            return 0

        cooldown = [s.strip() for s in args.cooldown.split(",") if s.strip()]
        if transcript_path:
            try:
                sc = _load_session_context()
                tail = sc.tail_lines(transcript_path)
                for sid in sc.spot_cooldown_ids(tail):
                    if sid not in cooldown:
                        cooldown.append(sid)
                if stage_text.startswith("spec-guard: "):
                    state_match = re.search(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->", stage_text)
                    state_code = state_match.group(1) if state_match else None
                    prev_stage = sc.last_full_injection(tail, state_code=state_code)
                    if prev_stage:
                        exclude |= _extract_pipeline_skill_ids(prev_stage, catalog)
            except Exception:
                pass
        blocked = set(cooldown) | exclude
        candidates = [c for c in raw_candidates if c["id"] not in blocked]
        cap_candidates = [c for c in raw_cap_candidates if c["id"] not in blocked]
        if not candidates and not cap_candidates:
            if args.as_json:
                print(json.dumps(empty_spot, ensure_ascii=False))
            return 0

        host = _resolve_hook_host(args.host, hook_data, transcript_path)
        if args.lang is not None:
            zh = args.lang == "zh-CN"
        elif artifact_lang is not None:
            zh = artifact_lang == "zh-CN"
        else:
            zh = True

        env_snapshot = probe_environment(args.project, host)
        result = route_spot(
            prompt,
            host,
            env_snapshot,
            catalog,
            profiles,
            cooldown_ids=cooldown,
            exclude_ids=sorted(exclude),
            zh=zh,
            candidates=candidates,
        )
        matched_skill_ids = list(result["matched"]) + list(result["degraded"])
        superseded_skill_ids = list(dict.fromkeys(matched_skill_ids + sorted(exclude)))
        cap_budget = min(1, max(0, 2 - len(result["lines"])))
        cap_res = route_capabilities(
            prompt,
            host,
            env_snapshot,
            cap_catalog,
            profiles,
            cooldown_ids=cooldown,
            exclude_ids=sorted(exclude),
            matched_skill_ids=superseded_skill_ids,
            max_items=cap_budget,
            zh=zh,
            candidates=cap_candidates,
        )
        cap_ids = list(cap_res["matched"]) + list(cap_res["degraded"]) + list(cap_res["missing"])
        if cap_res["lines"]:
            merged_lines = list(result["lines"]) + list(cap_res["lines"])
            merged_ids = list(dict.fromkeys(matched_skill_ids + cap_ids))
            scope_note = (
                "（单点按需调度，不开启 Spec/Plan 重链路）"
                if zh else
                "(Spot skill bridge only; do not start a Spec/Plan workflow.)"
            )
            merged_marker = f"<!-- sg-spot: {','.join(merged_ids)} -->"
            result = {
                "matched": result["matched"],
                "degraded": result["degraded"],
                "capabilities": cap_ids,
                "lines": merged_lines,
                "marker": merged_marker,
                "text": "\n".join(merged_lines) + f"\n{scope_note}\n{merged_marker}",
            }
        else:
            result = {**result, "capabilities": []}
        if args.as_json:
            print(json.dumps(result, ensure_ascii=False))
        elif args.hook_output:
            if result["text"]:
                if os.environ.get("SPEC_GUARD_AGY_OUTPUT") == "1":
                    print(json.dumps({
                        "injectSteps": [{"systemMessage": {"systemMessage": result["text"]}}],
                    }, ensure_ascii=False))
                else:
                    print(json.dumps({
                        "hookSpecificOutput": {
                            "hookEventName": "UserPromptSubmit",
                            "additionalContext": result["text"],
                        },
                    }, ensure_ascii=False))
        elif result["text"]:
            print(result["text"])
        return 0

    host = resolve_host(args.host)
    zh = True if args.lang is None else (args.lang == "zh-CN")
    catalog, profiles = load_registry()
    env_snapshot = probe_environment(args.project, host)
    result = route_pipeline(args.position, host, env_snapshot, catalog, profiles, zh=zh)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False))
    elif result["line"]:
        print(result["line"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
