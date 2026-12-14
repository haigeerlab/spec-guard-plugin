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
import shutil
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
    import pattern_journal
except ImportError:
    _PJ_SPEC = importlib.util.spec_from_file_location(
        "pattern_journal",
        Path(__file__).resolve().with_name("pattern_journal.py"),
    )
    if _PJ_SPEC is None or _PJ_SPEC.loader is None:
        raise
    pattern_journal = importlib.util.module_from_spec(_PJ_SPEC)
    _PJ_SPEC.loader.exec_module(pattern_journal)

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


def load_sensing_policy(root: Path | None = None) -> dict[str, Any]:
    """Load `sensing-policy.json`, returning an empty fallback when absent or unreadable."""
    path = plugin_root(root) / "registry" / "sensing-policy.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("domains"), list):
            return data
    except (OSError, ValueError):
        pass
    return {
        "schemaVersion": 1,
        "globalExcludePatterns": [],
        "excludePatterns": [],
        "actionPatterns": [],
        "genericDomainPatterns": [],
        "strongPatterns": [],
        "domains": [],
    }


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


@functools.lru_cache(maxsize=512)
def _trigger_regex(trigger: str) -> re.Pattern[str]:
    prefix = r"(?<![A-Za-z0-9_])" if trigger and trigger[0].isascii() and (trigger[0].isalnum() or trigger[0] == "_") else ""
    suffix = r"(?![A-Za-z0-9_])" if trigger and trigger[-1].isascii() and (trigger[-1].isalnum() or trigger[-1] == "_") else ""
    return re.compile(f"{prefix}{re.escape(trigger)}{suffix}", re.IGNORECASE)


def match_learned_tools(
    prompt: str,
    store: dict[str, Any],
    now: Any = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Match local `learned-tools` entries against `prompt` with ASCII word-boundary protection."""
    if not isinstance(prompt, str) or not prompt.strip():
        return [], []
    text = prompt.strip()
    adopted: list[dict[str, Any]] = []
    active_dismissed: list[dict[str, Any]] = []
    for entry in (store.get("entries") or []):
        if not isinstance(entry, dict):
            continue
        triggers = entry.get("triggers") or []
        if not any(isinstance(t, str) and t and _trigger_regex(t).search(text) is not None for t in triggers):
            continue
        status = entry.get("status")
        if status == "adopted":
            adopted.append(entry)
        elif status == "dismissed" and learned_tools.is_dismiss_active(entry, now=now):
            active_dismissed.append(entry)
    adopted.sort(key=lambda e: (-int(e.get("hitCount", 0)), str(e.get("id", ""))))
    return adopted, active_dismissed


def _check_learned_readiness(
    entry: dict[str, Any],
    project: str | Path,
    host: str,
    env_snapshot: dict[str, Any],
) -> str:
    kind = entry.get("kind")
    tool = str(entry.get("tool") or "")
    mcps = env_snapshot.get("mcps") or {}
    companions = env_snapshot.get("companions") or {}
    installed_skills = (env_snapshot.get("agent_skills") or {}).get("skills") or {}
    if kind == "cli":
        return "ready" if (tool and shutil.which(tool)) else "missing"
    if kind == "mcp":
        state, _name = sibling_plugins.resolve_mcp_alias_state(mcps, [tool])
        if state == "configured":
            return "ready"
        if state == "disabled":
            return "disabled"
        return "missing"
    if kind == "plugin":
        if companions.get(tool) is True or sibling_plugins.is_plugin_enabled_readonly(project, host, tool):
            return "ready"
        return "missing"
    if kind == "skill":
        return "ready" if tool in installed_skills else "unknown"
    return "unknown"


def match_sensing_intent(
    prompt: str,
    policy: dict[str, Any],
    global_exclude_patterns: list[str] | None = None,
) -> dict[str, Any] | None:
    """Model-forward lightweight domain/tool sensing matcher."""
    if not isinstance(prompt, str):
        return None
    text = prompt.strip()
    if not text:
        return None
    excludes = list(policy.get("globalExcludePatterns") or []) or list(global_exclude_patterns or [])
    if _any_match(_compile_list(excludes), text):
        return None
    if _any_match(_compile_list(policy.get("excludePatterns") or []), text):
        return None

    actions = _compile_list(policy.get("actionPatterns") or [])
    action_spans = _find_spans(actions, text)
    strong_hit = _any_match(_compile_list(policy.get("strongPatterns") or []), text)

    for domain_entry in (policy.get("domains") or []):
        if not isinstance(domain_entry, dict) or not domain_entry.get("id"):
            continue
        dom_compiled = _compile_list(domain_entry.get("patterns") or [])
        dom_spans = _find_spans(dom_compiled, text)
        if not dom_spans:
            continue
        if strong_hit or (action_spans and _has_disjoint_pair(action_spans, dom_spans)):
            return {"domain": str(domain_entry["id"]), "entry": domain_entry}

    if strong_hit:
        return {"domain": "general", "entry": None}
    return None


def route_sensing(
    prompt: str,
    project: str | Path,
    host: str,
    env_snapshot: dict[str, Any],
    policy: dict[str, Any],
    profiles: dict[str, Any],
    learned_store: dict[str, Any],
    cooldown_ids: tuple[str, ...] | list[str] | set[str] = (),
    exclude_ids: tuple[str, ...] | list[str] | set[str] = (),
    global_exclude_patterns: list[str] | None = None,
    allow_discover: bool = True,
    max_items: int = 1,
    zh: bool = True,
    now: Any = None,
) -> dict[str, Any]:
    """Route V2 learned-tool fast hits and 3-step anti-bloat domain sensing with dismissal suppression."""
    empty = {"id": "", "mode": "", "domain": "", "readiness": "", "suppressed": False, "lines": [], "marker": "", "text": ""}
    if max_items <= 0 or not isinstance(prompt, str) or not prompt.strip():
        return empty

    text = prompt.strip()
    excludes = list(policy.get("globalExcludePatterns") or []) or list(global_exclude_patterns or [])
    if _any_match(_compile_list(excludes), text):
        return empty
    if _any_match(_compile_list(policy.get("excludePatterns") or []), text):
        return empty

    host_profile = (profiles.get("hosts") or {}).get(host)
    if not isinstance(host_profile, dict):
        return empty
    sensing_profile = host_profile.get("sensingProfile")
    if not isinstance(sensing_profile, dict):
        return empty

    adopted_matches, active_dismissed_matches = match_learned_tools(text, learned_store, now=now)
    intent = match_sensing_intent(text, policy, global_exclude_patterns=global_exclude_patterns)

    suppressed_ids = {str(e.get("id") or "") for e in active_dismissed_matches}
    suppressed_domains = {str(e.get("domain") or "") for e in active_dismissed_matches}
    if intent:
        for entry in (learned_store.get("entries") or []):
            if (
                isinstance(entry, dict)
                and entry.get("domain") == intent["domain"]
                and learned_tools.is_dismiss_active(entry, now=now)
            ):
                suppressed_domains.add(str(entry.get("domain") or ""))
                suppressed_ids.add(str(entry.get("id") or ""))

    blocked = set(cooldown_ids) | set(exclude_ids)
    suffix = "Zh" if zh else "En"
    scope_note = (
        "（单点按需调度，不开启 Spec/Plan 重链路）"
        if zh else
        "(Spot skill bridge only; do not start a Spec/Plan workflow.)"
    )

    for entry in adopted_matches:
        eid = str(entry["id"])
        dom = str(entry["domain"])
        if eid in suppressed_ids or dom in suppressed_domains:
            continue
        marker_id = f"learned-{eid}"
        if marker_id in blocked:
            continue
        readiness = _check_learned_readiness(entry, project, host, env_snapshot)
        tpl_key = "learnedReady" if readiness == "ready" else "learnedMissing"
        tpl = sensing_profile.get(f"{tpl_key}{suffix}") or ""
        if not tpl:
            continue
        raw_note = sanitize_path(entry.get("note", ""))
        note_part = (f"（{raw_note}）" if zh else f" ({raw_note})") if raw_note else ""
        msg = tpl.format(
            domain=sanitize_path(dom),
            kind=sanitize_path(str(entry.get("kind", ""))),
            tool=sanitize_path(str(entry.get("tool", ""))),
            note=note_part,
        )
        prefix = f"- 领域记忆（`{marker_id}`）：" if zh else f"- Learned tool (`{marker_id}`): "
        line = f"{prefix}{msg}"
        marker = f"<!-- sg-spot: {marker_id} -->"
        return {
            "id": marker_id,
            "mode": "learned",
            "domain": dom,
            "readiness": readiness,
            "suppressed": False,
            "lines": [line],
            "marker": marker,
            "text": f"{line}\n{scope_note}\n{marker}",
        }

    if not allow_discover or intent is None:
        return empty

    domain = intent["domain"]
    if active_dismissed_matches or domain in suppressed_domains:
        return {**empty, "suppressed": True, "domain": domain}

    marker_id = f"sensing-{domain}"
    if marker_id in blocked:
        return empty

    domain_entry = intent.get("entry") or {}
    cli_hit: str | None = None
    for cli_name in (domain_entry.get("cli") or []):
        if isinstance(cli_name, str) and cli_name and shutil.which(cli_name):
            cli_hit = cli_name
            break

    mcps = env_snapshot.get("mcps") or {}
    mcp_aliases = domain_entry.get("mcpAliases") or []
    mcp_state, matched_mcp = sibling_plugins.resolve_mcp_alias_state(mcps, mcp_aliases)

    if cli_hit:
        tpl = sensing_profile.get(f"cliPresent{suffix}") or ""
        mode = "cli"
        readiness = "ready"
        msg = tpl.format(domain=sanitize_path(domain), cli=sanitize_path(cli_hit)) if tpl else ""
    elif mcp_state == "configured" and matched_mcp:
        tpl = sensing_profile.get(f"mcpConfigured{suffix}") or ""
        mode = "mcp-configured"
        readiness = "ready"
        msg = tpl.format(domain=sanitize_path(domain), mcp=sanitize_path(matched_mcp)) if tpl else ""
    elif mcp_state == "disabled" and matched_mcp:
        tpl = sensing_profile.get(f"mcpDisabled{suffix}") or ""
        mode = "mcp-disabled"
        readiness = "disabled"
        msg = tpl.format(domain=sanitize_path(domain), mcp=sanitize_path(matched_mcp)) if tpl else ""
    else:
        tpl = sensing_profile.get(f"discover{suffix}") or ""
        mode = "discover"
        readiness = "missing"
        msg = tpl.format(domain=sanitize_path(domain)) if tpl else ""

    if not msg:
        return empty
    prefix = f"- 领域感知（`{domain}`）：" if zh else f"- Domain sensing (`{domain}`): "
    line = f"{prefix}{msg}"
    marker = f"<!-- sg-spot: {marker_id} -->"
    return {
        "id": marker_id,
        "mode": mode,
        "domain": domain,
        "readiness": readiness,
        "suppressed": False,
        "lines": [line],
        "marker": marker,
        "text": f"{line}\n{scope_note}\n{marker}",
    }


_DISTILL_SIGNAL_RE = re.compile(
    r"(?:踩了?(?:很多|不少|好几[次个])?坑|踩坑|老出错|老是出错|总反复|第[二三四五两]次|每次都"
    r"|(?:重复|反复).{0,8}(?:试|错|手动|操作|配置)"
    r"|(?:试错|绕弯|折腾).{0,10}(?:才通|好久|半天)"
    r"|(?:沉淀|总结|整理|固化)成.{0,12}(?:kb|知识|sop|skill|脚本|模板|规则)"
    r"|写成\s*(?:sop|skill|脚本)"
    r"|记住这个坑"
    r"|\bdistill\b|\brunbook\b|\bpostmortem\b)",
    re.I,
)


def match_distillation_candidate(
    prompt: str,
    journal_store: dict[str, Any] | None,
    global_exclude_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    now: Any = None,
) -> tuple[dict[str, Any] | None, bool, bool]:
    """Return `(matched_candidate_entry, has_high_value_signal, suppressed_by_dismiss)`."""
    if not isinstance(prompt, str):
        return None, False, False
    text = prompt.strip()
    if not text:
        return None, False, False
    if global_exclude_patterns and _any_match(_compile_list(global_exclude_patterns), text):
        return None, False, False
    if exclude_patterns and _any_match(_compile_list(exclude_patterns), text):
        return None, False, False

    entries = (journal_store or {}).get("entries") or []
    candidate_hit: dict[str, Any] | None = None
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        triggers = entry.get("triggers") or []
        if not any(isinstance(t, str) and t and _trigger_regex(t).search(text) is not None for t in triggers):
            continue
        status = entry.get("status")
        if status == "dismissed" and pattern_journal.is_dismiss_active(entry, now=now):
            return None, False, True
        if status == "candidate" and candidate_hit is None:
            candidate_hit = entry

    high_signal = (candidate_hit is not None) or (_DISTILL_SIGNAL_RE.search(text) is not None)
    return candidate_hit, high_signal, False


def route_distillation(
    prompt: str,
    project: str | Path,
    host: str,
    env_snapshot: dict[str, Any],
    journal_store: dict[str, Any] | None,
    cooldown_ids: list[str] | tuple[str, ...] = (),
    exclude_ids: list[str] | tuple[str, ...] = (),
    global_exclude_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    max_items: int = 1,
    zh: bool = True,
    now: Any = None,
) -> dict[str, Any]:
    """V3 scarce reflection & 4+1 distillation spot hint (read-only)."""
    empty: dict[str, Any] = {
        "id": None,
        "suppressed": False,
        "lines": [],
        "marker": "",
        "text": "",
    }
    if max_items <= 0:
        return empty
    cand_entry, high_signal, suppressed = match_distillation_candidate(
        prompt,
        journal_store,
        global_exclude_patterns=global_exclude_patterns,
        exclude_patterns=exclude_patterns,
        now=now,
    )
    if suppressed:
        return {**empty, "suppressed": True}
    if not high_signal:
        return empty

    marker_id = f"distill-{cand_entry['id']}" if isinstance(cand_entry, dict) else "distill-reflect"
    blocked = set(cooldown_ids) | set(exclude_ids)
    if marker_id in blocked or "distill-reflect" in blocked:
        return empty

    companions = (env_snapshot or {}).get("companions") or {}
    kb_enabled = bool(companions.get("kb")) or (
        sibling_plugins.probe_plugin_state_readonly(project, host, "kb") == "enabled"
    )
    if zh:
        kb_part = "经验/踩坑优先转交 `kb:save`（不建第二套库），" if kb_enabled else "经验/踩坑可出知识草稿（建议按需安装 `kb`），"
        msg = (
            f"{kb_part}固定流程或高频工作流先核对官方/GitHub 开源实现再经 `/spec-guard:distill` "
            "分流预览并确认落盘（`mcp-proposal` 仅出立项草稿）。"
        )
        prefix = f"- 反思与沉淀（`{marker_id}`）："
        scope_note = "（单点按需调度，不开启 Spec/Plan 重链路）"
    else:
        kb_part = "route pitfall/experience knowledge via `kb:save` (no duplicate KB), " if kb_enabled else "draft markdown knowledge notes (consider installing `kb`), "
        msg = (
            f"{kb_part}check official/GitHub open-source options first, then preview 4+1 distillation "
            "via `/spec-guard:distill` before writing (`mcp-proposal` drafts proposals only)."
        )
        prefix = f"- Reflection & distillation (`{marker_id}`): "
        scope_note = "(Spot skill bridge only; do not start a Spec/Plan workflow.)"

    line = f"{prefix}{msg}"
    marker = f"<!-- sg-spot: {marker_id} -->"
    return {
        "id": marker_id,
        "suppressed": False,
        "lines": [line],
        "marker": marker,
        "text": f"{line}\n{scope_note}\n{marker}",
    }


_AUTOPILOT_DISABLED_RE = re.compile(r"(?mi)^enabled\s*:\s*false\b")


def _has_active_autopilot(project: str | Path) -> bool:
    """Read-only check whether `.github/autopilot.yml` or `.gitlab/autopilot.yml` is present and not disabled."""
    try:
        root = Path(project)
    except Exception:
        return False
    for dname in (".github", ".gitlab"):
        d = root / dname
        p = d / "autopilot.yml"
        try:
            if d.is_symlink() or not d.is_dir():
                continue
            if p.is_symlink() or not p.is_file():
                continue
            with p.open("r", encoding="utf-8", errors="ignore") as f:
                content = f.read(8192)
        except OSError:
            continue
        return _AUTOPILOT_DISABLED_RE.search(content) is None
    return False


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
        extras: list[str] = []
        if isinstance(ov.get("persona"), str) and host_profile.get("supportsPluginPersonas"):
            extras.append(f"搭档 `{ov['persona']}`" if zh else f"with `{ov['persona']}`")
        if zh and isinstance(ov.get("note"), str) and ov["note"].strip():
            extras.append(ov["note"].strip())
        if extras:
            sep = "；" if zh else "; "
            rendered.append(f"{skill_id}（{sep.join(extras)}）" if zh else f"{skill_id} ({sep.join(extras)})")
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

    lt_store, lt_diags = learned_tools.load_store()
    lt_now = learned_tools.utc_now()
    sensing_policy = load_sensing_policy(root)
    lt_audit = learned_tools.audit_store(lt_store, project, host, env_snapshot, policy=sensing_policy, now=lt_now)
    lt_rows: list[dict[str, Any]] = []
    lt_adopted = 0
    lt_dismissed = 0
    lt_active_dismissed = 0
    for item in lt_store.get("entries", []):
        status = item.get("status", "")
        cd_active = learned_tools.is_dismiss_active(item, now=lt_now)
        if status == "adopted":
            lt_adopted += 1
            item_readiness = _check_learned_readiness(item, project, host, env_snapshot)
        else:
            lt_dismissed += 1
            item_readiness = "dismissed"
            if cd_active:
                lt_active_dismissed += 1
        lt_rows.append({
            "id": item["id"],
            "domain": item["domain"],
            "status": status,
            "kind": item["kind"],
            "tool": item["tool"],
            "readiness": item_readiness,
            "cooldownActive": cd_active,
            "cooldownUntil": item.get("cooldownUntil"),
            "lastUsedAt": item.get("lastUsedAt"),
            "hitCount": item.get("hitCount", 0),
        })

    pj_store, pj_diags = pattern_journal.load_journal()
    pj_entries = pj_store.get("entries", [])
    pj_counts = {"candidate": 0, "distilled": 0, "dismissed": 0, "activeDismissed": 0}
    for p_item in pj_entries:
        p_st = p_item.get("status", "")
        if p_st in pj_counts:
            pj_counts[p_st] += 1
        if p_st == "dismissed" and pattern_journal.is_dismiss_active(p_item, now=lt_now):
            pj_counts["activeDismissed"] += 1
    kb_plugin_state = sibling_plugins.probe_plugin_state_readonly(project, host, "kb")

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
        "learnedTools": {
            "path": sanitize_path(str(learned_tools.store_path())),
            "total": len(lt_rows),
            "adopted": lt_adopted,
            "dismissed": lt_dismissed,
            "activeDismissed": lt_active_dismissed,
            "diagnostics": lt_diags,
            "health": lt_audit["summary"],
            "healthItems": lt_audit["items"],
            "entries": lt_rows,
        },
        "patternJournal": {
            "path": sanitize_path(str(pattern_journal.store_path())),
            "total": len(pj_entries),
            **pj_counts,
            "kbPluginState": kb_plugin_state,
            "diagnostics": pj_diags,
        },
        "skills": skill_rows,
        "capabilities": cap_rows,
    }


def format_doctor_text(report: dict[str, Any], zh: bool = True) -> str:
    ag = report["agentSkills"]
    sm = report["summary"]
    cap_sm = report.get("capabilitySummary") or {}
    caps = report.get("capabilities") or []
    lt = report.get("learnedTools") or {}
    pj = report.get("patternJournal") or {}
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
        if lt:
            lt_health = lt.get("health") or {}
            lines.append(
                f"  本机学习档案：总计={lt.get('total', 0)} 已采纳={lt.get('adopted', 0)} "
                f"冷却拒绝={lt.get('activeDismissed', 0)}/{lt.get('dismissed', 0)} "
                f"健康={lt_health.get('healthy', 0)} 缺失={lt_health.get('missingTool', 0)} "
                f"过期={lt_health.get('stale', 0)} 重叠={lt_health.get('overlap', 0)}"
            )
            for entry in lt.get("entries") or []:
                lines.append(
                    f"    - [{entry['status']}/{entry['readiness']}] {entry['id']} ({entry['domain']}): "
                    f"{entry['kind']}:{entry['tool']}"
                )
        if pj:
            lines.append(
                f"  沉淀轨迹账本：总计={pj.get('total', 0)} 候选={pj.get('candidate', 0)} "
                f"已沉淀={pj.get('distilled', 0)} kb插件={pj.get('kbPluginState', 'absent')}"
            )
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
    if lt:
        lt_health = lt.get("health") or {}
        lines.append(
            f"  learnedTools: total={lt.get('total', 0)} adopted={lt.get('adopted', 0)} "
            f"dismissed={lt.get('activeDismissed', 0)}/{lt.get('dismissed', 0)} "
            f"healthy={lt_health.get('healthy', 0)} missingTool={lt_health.get('missingTool', 0)} "
            f"stale={lt_health.get('stale', 0)} overlap={lt_health.get('overlap', 0)}"
        )
        for entry in lt.get("entries") or []:
            lines.append(
                f"    - [{entry['status']}/{entry['readiness']}] {entry['id']} ({entry['domain']}): "
                f"{entry['kind']}:{entry['tool']}"
            )
    if pj:
        lines.append(
            f"  patternJournal: total={pj.get('total', 0)} candidate={pj.get('candidate', 0)} "
            f"distilled={pj.get('distilled', 0)} kb={pj.get('kbPluginState', 'absent')}"
        )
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
        empty_spot = {"matched": [], "degraded": [], "capabilities": [], "sensing": [], "distillation": [], "lines": [], "marker": "", "text": ""}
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
        sensing_policy = load_sensing_policy()
        learned_store, _lt_diags = learned_tools.load_store()
        journal_store, _pj_diags = pattern_journal.load_journal()
        global_excludes = catalog.get("globalExcludePatterns", [])
        raw_candidates = match_spot_candidates(prompt, catalog)
        raw_cap_candidates = match_capability_candidates(prompt, cap_catalog, global_exclude_patterns=global_excludes)
        raw_adopted, _raw_dismissed = match_learned_tools(prompt, learned_store)
        raw_sensing = match_sensing_intent(prompt, sensing_policy, global_exclude_patterns=global_excludes)
        raw_pj_entry, raw_pj_signal, _pj_suppressed = match_distillation_candidate(
            prompt,
            journal_store,
            global_exclude_patterns=global_excludes,
            exclude_patterns=sensing_policy.get("excludePatterns"),
        )
        exclude = {s.strip() for s in args.exclude.split(",") if s.strip()}
        stage_text = os.environ.get("SG_STAGE_TEXT", "")
        if stage_text:
            exclude |= _extract_pipeline_skill_ids(stage_text, catalog)
        candidates = [c for c in raw_candidates if c["id"] not in exclude]
        cap_candidates = [c for c in raw_cap_candidates if c["id"] not in exclude]
        has_raw_sensing = bool(raw_adopted) or (raw_sensing is not None)
        has_raw_distill = (raw_pj_entry is not None) or raw_pj_signal
        if not candidates and not cap_candidates and not has_raw_sensing and not has_raw_distill:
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
        if not candidates and not cap_candidates and not has_raw_sensing and not has_raw_distill:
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
        sensing_budget = min(1, max(0, 2 - len(result["lines"]) - len(cap_res["lines"])))
        sensing_res = route_sensing(
            prompt,
            args.project,
            host,
            env_snapshot,
            sensing_policy,
            profiles,
            learned_store,
            cooldown_ids=cooldown,
            exclude_ids=sorted(exclude),
            global_exclude_patterns=global_excludes,
            allow_discover=not bool(cap_res["lines"]),
            max_items=sensing_budget,
            zh=zh,
        )
        sensing_ids = [sensing_res["id"]] if sensing_res["lines"] and sensing_res["id"] else []
        distill_budget = min(1, max(0, 2 - len(result["lines"]) - len(cap_res["lines"]) - len(sensing_res["lines"])))
        has_autopilot = _has_active_autopilot(args.project)
        allow_distill = (
            (distill_budget > 0)
            and (not cap_res["lines"])
            and (not sensing_res["lines"])
            and (not (has_autopilot and raw_pj_entry is None))
        )
        distill_res = route_distillation(
            prompt,
            args.project,
            host,
            env_snapshot,
            journal_store,
            cooldown_ids=cooldown,
            exclude_ids=sorted(exclude),
            global_exclude_patterns=global_excludes,
            exclude_patterns=sensing_policy.get("excludePatterns"),
            max_items=distill_budget if allow_distill else 0,
            zh=zh,
        )
        distill_ids = [distill_res["id"]] if distill_res["lines"] and distill_res["id"] else []

        if cap_res["lines"] or sensing_res["lines"] or distill_res["lines"]:
            merged_lines = (
                list(result["lines"])
                + list(cap_res["lines"])
                + list(sensing_res["lines"])
                + list(distill_res["lines"])
            )
            merged_ids = list(dict.fromkeys(matched_skill_ids + cap_ids + sensing_ids + distill_ids))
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
                "sensing": sensing_ids,
                "distillation": distill_ids,
                "lines": merged_lines,
                "marker": merged_marker,
                "text": "\n".join(merged_lines) + f"\n{scope_note}\n{merged_marker}",
            }
        else:
            result = {**result, "capabilities": [], "sensing": [], "distillation": []}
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
