#!/usr/bin/env python3
"""Read the hosts' own plugin records to see whether a sibling plugin is installed and enabled.

Reads local files only: no subprocess, no network, writes nothing.  `claude_plugin_root` is shared with
`agent_relay_probe.py`, which reports read failures as `unknown`; `delegate_enabled` runs inside the phase
hint on every prompt (delegate-review-hint), so it answers False whenever it cannot tell.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

TIMEOUT_SECONDS = 10
MAX_CONFIG_BYTES = 65536
MAX_HOST_CONFIG_BYTES = 524288
MAX_SCAN_ENTRIES = 200


class RecordError(Exception):
    """A plugin record exists but cannot be read."""


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        raise RecordError(f"cannot read {path}: {exc}") from exc


def main_checkout_local_settings(project):
    """Claude Code keeps a linked git worktree's local settings in its main checkout."""
    try:
        done = subprocess.run(["git", "-C", str(project), "rev-parse", "--path-format=absolute",
                               "--git-common-dir", "--git-dir"], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ()
    lines = done.stdout.splitlines()
    if done.returncode != 0 or len(lines) != 2 or lines[0] == lines[1]:
        return ()
    return (Path(lines[0]).parent / ".claude" / "settings.local.json",)


def main_checkout_local_settings_from_files(project):
    """The same answer as `main_checkout_local_settings`, read from the worktree's `.git` file without git."""
    try:
        text = (project / ".git").read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ()  # a main checkout (`.git` is a directory) or not a repository
    if not text.startswith("gitdir:"):
        return ()
    gitdir = (project / text[len("gitdir:"):].strip()).resolve()
    try:
        common = (gitdir / (gitdir / "commondir").read_text(encoding="utf-8").strip()).resolve()
    except (OSError, UnicodeError):
        return ()
    return (common.parent / ".claude" / "settings.local.json",) if common != gitdir else ()


def claude_plugin_root(project, plugin, local_settings=main_checkout_local_settings):
    """Plugin root of an enabled `plugin` for this project in Claude Code, or None; RecordError when unreadable."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    record = read_json(home / "plugins" / "installed_plugins.json")
    if record is None:
        return None
    if not isinstance(record, dict) or not isinstance(record.get("plugins"), dict):
        raise RecordError("installed_plugins.json has no plugins table")
    enabled = {}
    for settings in (home / "settings.json", project / ".claude" / "settings.json",
                     *local_settings(project), project / ".claude" / "settings.local.json"):
        data = read_json(settings)
        if isinstance(data, dict) and isinstance(data.get("enabledPlugins"), dict):
            enabled.update(data["enabledPlugins"])
    for key, installs in record["plugins"].items():
        if key.split("@", 1)[0] != plugin or enabled.get(key) is not True:
            continue
        for install in installs if isinstance(installs, list) else []:
            if not isinstance(install, dict) or not install.get("installPath"):
                continue
            scoped = install.get("projectPath")
            if scoped and Path(scoped).resolve() != project.resolve():
                continue
            return Path(install["installPath"])
    return None


_TABLE = re.compile(r'^\s*\[\s*plugins\.\s*"([^"@]+)@([^"]+)"\s*\]\s*(?:#.*)?$')
_ENABLED_TRUE = re.compile(r"^\s*enabled\s*=\s*true\s*(?:#.*)?$")


def codex_plugin_cache(plugin):
    """Codex's cache directory for an enabled `plugin` (`plugins/cache/<market>/<plugin>`), or None; never raises."""
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        lines = (home / "config.toml").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    market = None
    for line in lines:
        if line.lstrip().startswith("["):
            match = _TABLE.match(line)
            market = match.group(2) if match and match.group(1) == plugin else None
        elif market and _ENABLED_TRUE.match(line):
            cache = home / "plugins" / "cache" / market / plugin
            return cache if cache.is_dir() else None
    return None


def codex_plugin_enabled(plugin):
    """True only when Codex's config enables `plugin` and its cached copy exists; never raises."""
    return codex_plugin_cache(plugin) is not None


def _agy_manifest(plugin_dir):
    for rel in (".antigravity-plugin/plugin.json", "plugin.json"):
        candidate = plugin_dir / rel
        if candidate.is_file():
            return read_json(candidate)
    return None


def _agy_disabled(plugin_dir, plugin, config):
    plugins_cfg = config.get("plugins") if isinstance(config, dict) else None
    if isinstance(plugins_cfg, dict):
        for key in (plugin_dir.name, plugin):
            entry = plugins_cfg.get(key)
            if isinstance(entry, dict) and isinstance(entry.get("enabled"), bool):
                return not entry["enabled"]
    return None


def agy_plugin_root(plugin):
    """Plugin root of an enabled `plugin` in Antigravity, or None; RecordError when unreadable."""
    home = Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR") or Path.home() / ".gemini" / "config")
    plugins_dir = home / "plugins"
    if not plugins_dir.is_dir():
        return None
    config = read_json(home / "config.json")
    if config is not None and not isinstance(config, dict):
        raise RecordError("config.json is not a JSON object")
    candidates = []
    direct = plugins_dir / plugin
    if direct.is_dir():
        candidates.append(direct)
    try:
        for entry in sorted(plugins_dir.iterdir(), key=lambda p: p.name):
            if entry.is_dir() and entry != direct:
                candidates.append(entry)
    except OSError as exc:
        raise RecordError(f"cannot list {plugins_dir}: {exc}") from exc
    for candidate in candidates:
        manifest = _agy_manifest(candidate)
        if manifest is None:
            continue
        if not isinstance(manifest, dict):
            raise RecordError(f"{candidate} plugin.json is not a JSON object")
        declared_name = manifest.get("name") or candidate.name
        if declared_name != plugin:
            continue
        disabled_override = _agy_disabled(candidate, plugin, config)
        if disabled_override is True:
            continue
        if disabled_override is None and manifest.get("disabled") is True:
            continue
        return candidate
    return None


def delegate_enabled(project, host):
    """Whether delegate is installed and enabled for this host; False when it cannot tell."""
    try:
        if host == "codex":
            return codex_plugin_enabled("delegate")
        if host == "agy":
            return agy_plugin_root("delegate") is not None
        # The phase hint runs every prompt, so the main checkout is found from files, not by running git.
        return claude_plugin_root(Path(project), "delegate", main_checkout_local_settings_from_files) is not None
    except Exception:  # noqa: BLE001 -- a hint is optional; any failure means no hint
        return False


# delegate-interface-check: delegate publishes interface.json in its plugin root; read it only when a hint is due.
DELEGATE_DEFAULTS = {"review": "/delegate:review", "doctor": "/delegate:doctor"}
_DELEGATE_COMMAND = re.compile(r"/delegate:[a-z][a-z-]*")
_INTERFACE = re.compile(r"(\d+)\.(\d+)")


def _semver_key(name):
    parts = []
    for part in name.lstrip("vV").split("."):
        if not part.isascii() or not part.isdigit():
            return None
        parts.append(int(part))
    return tuple(parts) if parts else None


def _plugin_root(project, host, plugin):
    """(enabled, plugin root or None) for `claude`, `codex`, or `agy`; never starts a subprocess."""
    if host == "codex":
        cache = codex_plugin_cache(plugin)
        if cache is None:
            return False, None
        versions = [path for path in cache.iterdir() if path.is_dir()]
        if not versions:
            return False, None
        if len(versions) == 1:
            return True, versions[0]
        parsed = []
        for path in versions:
            key = _semver_key(path.name)
            if key is not None:
                parsed.append((key, path))
        if len(parsed) != len(versions):
            return False, None
        return True, max(parsed, key=lambda item: (item[0], item[1].name))[1]
    if host == "agy":
        root = agy_plugin_root(plugin)
        return root is not None, root
    root = claude_plugin_root(Path(project), plugin, main_checkout_local_settings_from_files)
    return root is not None, root


def _delegate_root(project, host):
    """(enabled, plugin root or None).  Codex: highest SemVer directory in the cache; conservative if unparseable."""
    return _plugin_root(project, host, "delegate")


def delegate_review_entry(project, host):
    """Commands for the external-review hint, or None when no hint is due.

    None: delegate not installed or enabled, or its interface major version is outside >=1.0,<2.0.  A missing or
    unreadable interface.json keeps the defaults: neither means delegate is not installed.  Only command names
    matching `/delegate:<lowercase-and-hyphens>` are taken from the file.
    """
    try:
        enabled, root = _delegate_root(project, host)
    except Exception:  # noqa: BLE001 -- a hint is optional; any failure means no hint
        return None
    if not enabled:
        return None
    default = dict(DELEGATE_DEFAULTS, source="default")
    try:
        declared = json.loads((root / "interface.json").read_text(encoding="utf-8")) if root else None
    except (OSError, ValueError, UnicodeError):
        return default
    version = _INTERFACE.fullmatch(str(declared.get("interface", ""))) if isinstance(declared, dict) else None
    if version is None:
        return default
    if int(version.group(1)) != 1:
        return None
    entry = dict(default, source="interface")
    for key in DELEGATE_DEFAULTS:
        section = declared.get(key)
        command = section.get("command") if isinstance(section, dict) else None
        if isinstance(command, str) and _DELEGATE_COMMAND.fullmatch(command):
            entry[key] = command
    return entry


def _resolve_dir_within_root(
    candidate: Path,
    boundary_root: Path,
    strict_child: bool = False,
    no_symlink: bool = False,
) -> Path | None:
    """Resolve `candidate` as a directory inside (or strictly under) resolved `boundary_root`."""
    try:
        if no_symlink and candidate.is_symlink():
            return None
        root_real = boundary_root.resolve(strict=True)
        target_real = candidate.resolve(strict=True)
        if os.path.commonpath([str(root_real), str(target_real)]) != str(root_real):
            return None
        if strict_child and target_real == root_real:
            return None
        if not target_real.is_dir():
            return None
        return target_real
    except (OSError, RuntimeError, ValueError):
        return None


def _within_root(candidate: Path, root: Path) -> Path | None:
    """Resolve `candidate` and confirm it stays within resolved `root` and is a regular file."""
    try:
        root_real = root.resolve(strict=True)
        target_real = candidate.resolve(strict=True)
        if os.path.commonpath([str(root_real), str(target_real)]) != str(root_real):
            return None
        if not stat.S_ISREG(target_real.stat().st_mode):
            return None
        return target_real
    except (OSError, RuntimeError, ValueError):
        return None


def _within_allowed_roots(candidate: Path, allowed_root: Path | tuple[Path, ...]) -> Path | None:
    """Resolve `candidate` and confirm it stays within at least one allowed root and is a regular file."""
    roots = allowed_root if isinstance(allowed_root, tuple) else (allowed_root,)
    for root in roots:
        resolved = _within_root(candidate, root)
        if resolved is not None:
            return resolved
    return None


def _bounded_read_text(
    path: Path,
    max_bytes: int = MAX_CONFIG_BYTES,
    allowed_root: Path | tuple[Path, ...] | None = None,
) -> tuple[str | None, str]:
    """Read UTF-8 text from a verified regular file up to `max_bytes`. Returns (text, state)."""
    if allowed_root is not None:
        target = _within_allowed_roots(path, allowed_root)
        if target is None:
            return (None, "invalid" if os.path.lexists(path) else "absent")
    else:
        try:
            target = path.resolve(strict=True)
        except FileNotFoundError:
            return (None, "invalid" if os.path.lexists(path) else "absent")
        except (OSError, RuntimeError, ValueError):
            return None, "invalid"
    try:
        fd = os.open(str(target), os.O_RDONLY)
    except FileNotFoundError:
        return (None, "invalid" if os.path.lexists(path) else "absent")
    except OSError:
        return None, "invalid"
    try:
        with os.fdopen(fd, "rb") as handle:
            st = os.fstat(handle.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
                return None, "invalid"
            raw = handle.read(max_bytes + 1)
    except OSError:
        return None, "invalid"
    if len(raw) > max_bytes:
        return None, "invalid"
    try:
        return raw.decode("utf-8"), "ok"
    except UnicodeDecodeError:
        return None, "invalid"


def _bounded_read_json(
    path: Path,
    max_bytes: int = MAX_CONFIG_BYTES,
    allowed_root: Path | tuple[Path, ...] | None = None,
) -> tuple[dict | None, str]:
    text, state = _bounded_read_text(path, max_bytes=max_bytes, allowed_root=allowed_root)
    if state == "absent":
        return None, "absent"
    if text is None:
        return None, "invalid"
    try:
        data = json.loads(text)
    except ValueError:
        return None, "invalid"
    return (data, "ok") if isinstance(data, dict) else (None, "invalid")


def _bounded_iterdir(dir_path: Path, limit: int = MAX_SCAN_ENTRIES) -> tuple[list[Path], bool]:
    """Enumerate up to `limit` directory entries without sorting huge directories upfront."""
    collected: list[Path] = []
    truncated = False
    try:
        with os.scandir(str(dir_path)) as iterator:
            for entry in iterator:
                if len(collected) >= limit:
                    truncated = True
                    break
                collected.append(Path(entry.path))
    except OSError:
        return [], False
    collected.sort(key=lambda item: item.name)
    return collected, truncated


def _shared_agents_skills_dir() -> Path:
    override = os.environ.get("AGENTS_SKILLS_DIR")
    if override:
        return Path(override)
    return (Path.home() / ".gemini").parent / ".agents" / "skills"


def _shared_agents_skills_target() -> tuple[Path, Path, bool]:
    override = os.environ.get("AGENTS_SKILLS_DIR")
    if override:
        explicit = Path(override)
        return explicit, explicit, False
    home_dir = (Path.home() / ".gemini").parent
    return home_dir / ".agents" / "skills", home_dir, True


def _claude_home_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def _codex_home_dir() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def _agy_home_dir() -> Path:
    return Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR") or Path.home() / ".gemini" / "config")


def _agy_antigravity_dir(agy_home: Path) -> Path | None:
    """Sibling Antigravity app-data dir (`~/.gemini/antigravity`) when using `~/.gemini/config`."""
    if not os.environ.get("ANTIGRAVITY_CONFIG_DIR"):
        return agy_home.parent / "antigravity"
    if agy_home.name == "config" and agy_home.parent.name == ".gemini":
        return agy_home.parent / "antigravity"
    return None


def _main_checkout_local_settings_bounded(project: Path) -> tuple[Path, ...]:
    """Bounded read of a linked git worktree's `.git` file and `commondir` without spawning git."""
    text, state = _bounded_read_text(project / ".git", allowed_root=project)
    if state != "ok" or text is None or not text.startswith("gitdir:"):
        return ()
    gitdir_raw = text[len("gitdir:"):].strip()
    if not gitdir_raw or "\x00" in gitdir_raw:
        return ()
    try:
        gitdir = (project / gitdir_raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return ()
    common_text, c_state = _bounded_read_text(gitdir / "commondir", allowed_root=gitdir)
    if c_state != "ok" or common_text is None:
        return ()
    common_raw = common_text.strip()
    if not common_raw or "\x00" in common_raw:
        return ()
    try:
        common = (gitdir / common_raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return ()
    return (common.parent / ".claude" / "settings.local.json",) if common != gitdir else ()


def _valid_str_path(value: object) -> str | None:
    if isinstance(value, str) and value.strip() and "\x00" not in value:
        return value
    return None


def _resolve_trusted_project(project: Path) -> Path | None:
    try:
        return project.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None


def _has_claude_manifest(plugin_dir: Path) -> bool:
    for rel in ("plugin.json", ".claude-plugin/plugin.json"):
        data, state = _bounded_read_json(plugin_dir / rel, allowed_root=plugin_dir)
        if state == "ok" and isinstance(data, dict):
            if _nonempty_str(data.get("name")) or _nonempty_str(data.get("version")):
                return True
    return False


def _has_claude_mcp_servers(plugin_dir: Path, require_actionable: bool = False) -> bool:
    mcp_data, mcp_state = _bounded_read_json(plugin_dir / ".mcp.json", allowed_root=plugin_dir)
    if mcp_state != "ok" or not isinstance(mcp_data, dict):
        return False
    srv = mcp_data.get("mcpServers")
    if not isinstance(srv, dict) or not srv:
        return False
    if not require_actionable:
        return True
    for name, cfg in list(srv.items())[:MAX_SCAN_ENTRIES]:
        if not isinstance(name, str) or not name.strip() or not isinstance(cfg, dict):
            continue
        if cfg.get("disabled") is True or cfg.get("enabled") is False:
            return True
        if any(_nonempty_str(cfg.get(k)) for k in ("command", "url", "serverUrl")):
            return True
    return False


def _has_claude_skills(
    plugin_dir: Path,
    diagnostics: list[str] | None = None,
) -> bool:
    skills_dir = _resolve_dir_within_root(plugin_dir / "skills", plugin_dir, strict_child=True)
    if skills_dir is None:
        return False
    entries, truncated = _bounded_iterdir(skills_dir)
    if truncated and diagnostics is not None:
        diagnostics.append(f"truncated:skills:{skills_dir.name}")
    for entry in entries:
        if entry.name.startswith("."):
            continue
        entry_dir = _resolve_dir_within_root(entry, skills_dir, strict_child=True)
        if entry_dir is not None and _within_root(entry_dir / "SKILL.md", skills_dir) is not None:
            return True
    return False


def _has_claude_personas(
    plugin_dir: Path,
    diagnostics: list[str] | None = None,
) -> bool:
    agents_dir = _resolve_dir_within_root(plugin_dir / "agents", plugin_dir, strict_child=True)
    if agents_dir is None:
        return False
    entries, truncated = _bounded_iterdir(agents_dir)
    if truncated and diagnostics is not None:
        diagnostics.append(f"truncated:personas:{agents_dir.name}")
    for entry in entries:
        if entry.suffix == ".md" and _within_root(entry, agents_dir) is not None:
            return True
    return False


def _looks_like_claude_plugin_dir(
    plugin_dir: Path,
    diagnostics: list[str] | None = None,
) -> bool:
    return (
        _has_claude_manifest(plugin_dir)
        or _has_claude_mcp_servers(plugin_dir)
        or _has_claude_skills(plugin_dir, diagnostics=diagnostics)
        or _has_claude_personas(plugin_dir, diagnostics=diagnostics)
    )


def _iter_enabled_claude_plugins(
    project: Path,
    diagnostics: list[str] | None = None,
    purpose: str = "any",
) -> list[tuple[str, Path]]:
    """Bounded, type-safe lookup of enabled Claude plugin roots matching `project`."""
    home = _claude_home_dir()
    record, r_state = _bounded_read_json(
        home / "plugins" / "installed_plugins.json", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=home
    )
    if r_state == "absent":
        return []
    if r_state != "ok" or not isinstance(record, dict) or not isinstance(record.get("plugins"), dict):
        if diagnostics is not None:
            diagnostics.append("unreadable:installed_plugins.json")
        return []
    enabled: dict[str, object] = {}
    proj_real = _resolve_trusted_project(project)
    settings_candidates: list[tuple[Path, Path]] = [(home / "settings.json", home)]
    proj_claude = _resolve_dir_within_root(project / ".claude", project, strict_child=True, no_symlink=True)
    if proj_claude is not None:
        settings_candidates.append((proj_claude / "settings.json", proj_claude))
    for main_settings in _main_checkout_local_settings_bounded(project):
        main_claude = _resolve_dir_within_root(
            main_settings.parent, main_settings.parent.parent, strict_child=True, no_symlink=True
        )
        if main_claude is not None:
            settings_candidates.append((main_claude / main_settings.name, main_claude))
    if proj_claude is not None:
        settings_candidates.append((proj_claude / "settings.local.json", proj_claude))

    for settings_path, boundary in settings_candidates:
        data, s_state = _bounded_read_json(settings_path, max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=boundary)
        if s_state == "ok" and isinstance(data, dict) and isinstance(data.get("enabledPlugins"), dict):
            enabled.update(data["enabledPlugins"])
        elif s_state == "invalid" and diagnostics is not None:
            diagnostics.append(f"unreadable:{settings_path.name}")

    results: list[tuple[str, Path]] = []
    plugins_table = record["plugins"]
    if len(plugins_table) > MAX_SCAN_ENTRIES and diagnostics is not None:
        diagnostics.append("truncated:installed-plugins")
    for key, installs in list(plugins_table.items())[:MAX_SCAN_ENTRIES]:
        if not isinstance(key, str) or enabled.get(key) is not True or not isinstance(installs, list):
            continue
        plugin_name = key.split("@", 1)[0]
        if len(installs) > MAX_SCAN_ENTRIES and diagnostics is not None:
            diagnostics.append(f"truncated:plugin-installs:{plugin_name}")
        for install in installs[:MAX_SCAN_ENTRIES]:
            if not isinstance(install, dict):
                if diagnostics is not None:
                    diagnostics.append(f"invalid-plugin-record:{plugin_name}")
                continue
            install_raw = _valid_str_path(install.get("installPath"))
            if install_raw is None:
                if diagnostics is not None:
                    diagnostics.append(f"invalid-plugin-record:{plugin_name}")
                continue
            scoped_raw = install.get("projectPath")
            if scoped_raw is not None:
                scoped_valid = _valid_str_path(scoped_raw)
                if scoped_valid is None:
                    if diagnostics is not None:
                        diagnostics.append(f"invalid-plugin-record:{plugin_name}")
                    continue
                try:
                    if proj_real is None or Path(scoped_valid).resolve(strict=True) != proj_real:
                        continue
                except (OSError, RuntimeError, ValueError):
                    continue
            install_dir = _resolve_dir_within_root(Path(install_raw), Path(install_raw))
            if install_dir is None:
                if diagnostics is not None:
                    diagnostics.append(f"stale-plugin-path:{plugin_name}")
                continue
            if purpose == "skills":
                if not _has_claude_skills(install_dir, diagnostics=diagnostics):
                    if not (
                        _has_claude_manifest(install_dir)
                        or _has_claude_mcp_servers(install_dir)
                        or _has_claude_personas(install_dir, diagnostics=diagnostics)
                    ):
                        if diagnostics is not None:
                            diagnostics.append(f"stale-plugin-path:{plugin_name}")
                    continue
            elif purpose == "mcp":
                if not _has_claude_mcp_servers(install_dir, require_actionable=True):
                    if not (
                        _has_claude_manifest(install_dir)
                        or _has_claude_mcp_servers(install_dir)
                        or _has_claude_skills(install_dir, diagnostics=diagnostics)
                        or _has_claude_personas(install_dir, diagnostics=diagnostics)
                    ):
                        if diagnostics is not None:
                            diagnostics.append(f"stale-plugin-path:{plugin_name}")
                    continue
            elif not _looks_like_claude_plugin_dir(install_dir, diagnostics=diagnostics):
                if diagnostics is not None:
                    diagnostics.append(f"stale-plugin-path:{plugin_name}")
                continue
            results.append((plugin_name, install_dir))
            break
    return results


def _validate_toml_assignment(clean: str) -> tuple[str, list[str], str]:
    k_raw, v_raw = _split_toml_key_value(clean)
    k_parts = _split_toml_dotted_keys(k_raw.strip())
    v_strip = v_raw.strip()
    if not v_strip:
        raise ValueError("empty TOML value")
    if v_strip.startswith(('"""', "'''", '"', "'")):
        if _parse_toml_string_or_bool(v_strip) is None:
            raise ValueError("invalid TOML string value")
    return k_raw, k_parts, v_strip


def _codex_plugins_states(text: str) -> dict[tuple[str, str], bool]:
    """Parse `[plugins."<name>@<market>"]` enabled booleans using bounded TOML syntax."""
    states: dict[tuple[str, str], bool] = {}
    current_plugin: str | None = None
    current_market: str | None = None
    try:
        for clean in _iter_toml_statements(text):
            if clean.startswith("[["):
                if not clean.endswith("]]") or not _split_toml_dotted_keys(clean[2:-2].strip()):
                    return {}
                current_plugin = None
                current_market = None
                continue
            if clean.startswith("["):
                if not clean.endswith("]"):
                    return {}
                keys = _split_toml_dotted_keys(clean[1:-1].strip())
                if len(keys) == 2 and keys[0] == "plugins" and "@" in keys[1]:
                    current_plugin, current_market = keys[1].split("@", 1)
                else:
                    current_plugin = None
                    current_market = None
                continue
            _k_raw, k_parts, v_strip = _validate_toml_assignment(clean)
            if current_plugin and current_market:
                if len(k_parts) == 1 and k_parts[0].lower() == "enabled":
                    val = _parse_toml_string_or_bool(v_strip)
                    if isinstance(val, bool):
                        states[(current_plugin, current_market)] = val
    except ValueError:
        return {}
    return states


def _codex_enabled_plugins_map(text: str) -> dict[str, list[str]]:
    """Parse enabled `[plugins."<name>@<market>"]` or single-quoted equivalents using TOML syntax."""
    result: dict[str, list[str]] = {}
    for (plugin_name, market_name), is_enabled in _codex_plugins_states(text).items():
        if is_enabled:
            result.setdefault(plugin_name, []).append(market_name)
    return result


def _resolve_codex_cached_plugin(
    cache_root: Path | None,
    plugin: str,
    markets: list[str],
    diagnostics: list[str] | None = None,
) -> Path | None:
    if cache_root is None:
        return None
    for market in markets:
        market_dir = _resolve_dir_within_root(cache_root / market, cache_root, strict_child=True)
        if market_dir is None:
            continue
        cache = _resolve_dir_within_root(market_dir / plugin, market_dir, strict_child=True)
        if cache is None:
            continue
        entries, truncated = _bounded_iterdir(cache)
        if truncated:
            if diagnostics is not None:
                diagnostics.append(f"truncated:codex-cache:{plugin}")
            return None
        versions = [
            path for path in entries
            if path.is_dir() and _resolve_dir_within_root(path, cache, strict_child=True) is not None
        ]
        if not versions:
            continue
        if len(versions) == 1:
            return versions[0]
        parsed: list[tuple[tuple[int, ...], Path]] = []
        for path in versions:
            key = _semver_key(path.name)
            if key is not None:
                parsed.append((key, path))
        if len(parsed) != len(versions):
            return None
        return max(parsed, key=lambda item: (item[0], item[1].name))[1]
    return None


def _bounded_codex_plugin_root(
    plugin: str,
    diagnostics: list[str] | None = None,
) -> tuple[bool, Path | None]:
    """Bounded, subprocess-free lookup of enabled Codex plugin root."""
    codex_home = _codex_home_dir()
    text, state = _bounded_read_text(codex_home / "config.toml", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=codex_home)
    if state != "ok" or text is None:
        return False, None
    plugins_dir = _resolve_dir_within_root(codex_home / "plugins", codex_home, strict_child=True)
    cache_root = _resolve_dir_within_root(plugins_dir / "cache", plugins_dir, strict_child=True) if plugins_dir else None
    if cache_root is None:
        return False, None
    markets = _codex_enabled_plugins_map(text).get(plugin, [])
    resolved = _resolve_codex_cached_plugin(cache_root, plugin, markets, diagnostics=diagnostics)
    return (resolved is not None), resolved


def _agy_plugin_config_unknown(entry: Path, plugin: str, config: object) -> bool:
    if not isinstance(config, dict) or "plugins" not in config:
        return False
    plugins_cfg = config.get("plugins")
    if not isinstance(plugins_cfg, dict):
        return True
    for key in (entry.name, plugin):
        if key in plugins_cfg:
            item = plugins_cfg[key]
            if not isinstance(item, dict):
                return True
            if "enabled" in item and not isinstance(item["enabled"], bool):
                return True
    return False


def _probe_agy_plugins(diagnostics: list[str] | None = None) -> list[tuple[str, Path, bool]]:
    """Return [(declared_name, plugin_root, enablement_unknown)] using bounded reads only."""
    home = _agy_home_dir()
    plugins_dir = _resolve_dir_within_root(home / "plugins", home, strict_child=True)
    if plugins_dir is None:
        return []
    config, c_state = _bounded_read_json(home / "config.json", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=home)
    config_unknown = c_state == "invalid"
    if config_unknown:
        config = {}
        if diagnostics is not None:
            diagnostics.append("unreadable:config.json")
    elif c_state == "ok" and isinstance(config, dict) and "plugins" in config and not isinstance(config.get("plugins"), dict):
        config_unknown = True
        if diagnostics is not None:
            diagnostics.append("invalid-config:config.json")
    entries, truncated = _bounded_iterdir(plugins_dir)
    if truncated and diagnostics is not None:
        diagnostics.append("truncated:agy-plugins")
    found: list[tuple[str, Path, bool]] = []
    for entry in entries:
        resolved_entry = _resolve_dir_within_root(entry, plugins_dir, strict_child=True)
        if resolved_entry is None:
            continue
        manifest: dict | None = None
        for rel in (".antigravity-plugin/plugin.json", "plugin.json"):
            m_data, m_state = _bounded_read_json(resolved_entry / rel, allowed_root=resolved_entry)
            if m_state == "ok":
                manifest = m_data
                break
            if m_state == "invalid" and diagnostics is not None:
                diagnostics.append(f"unreadable:{resolved_entry.name}/{rel}")
        if manifest is None:
            continue
        raw_name = manifest.get("name")
        declared_name = raw_name if isinstance(raw_name, str) and raw_name.strip() else resolved_entry.name
        entry_unknown = _agy_plugin_config_unknown(resolved_entry, declared_name, config)
        if entry_unknown and not config_unknown and diagnostics is not None:
            diagnostics.append(f"invalid-plugin-config:{declared_name}")
        disabled_override = _agy_disabled(resolved_entry, declared_name, config)
        if disabled_override is True:
            continue
        if disabled_override is None and manifest.get("disabled") is True:
            continue
        enable_unknown = entry_unknown or (config_unknown and disabled_override is None)
        found.append((declared_name, resolved_entry, enable_unknown))
    return found


def _probe_plugin_root(
    project: Path,
    host: str,
    plugin: str,
    diagnostics: list[str] | None = None,
    purpose: str = "any",
) -> tuple[bool, Path | None]:
    """Bounded, subprocess-free `(enabled, plugin_root)` used by M1 probes across all 3 hosts."""
    if host == "codex":
        return _bounded_codex_plugin_root(plugin, diagnostics=diagnostics)
    if host == "agy":
        for declared_name, root, enable_unknown in _probe_agy_plugins(diagnostics=diagnostics):
            if declared_name == plugin and not enable_unknown:
                return True, root
        return False, None
    for plugin_name, root in _iter_enabled_claude_plugins(project, diagnostics=diagnostics, purpose=purpose):
        if plugin_name == plugin:
            return True, root
    return False, None


def _plugin_version(plugin_root: Path) -> str | None:
    for rel in ("plugin.json", ".claude-plugin/plugin.json", ".codex-plugin/plugin.json",
                ".antigravity-plugin/plugin.json"):
        data, state = _bounded_read_json(plugin_root / rel, allowed_root=plugin_root)
        if state == "ok" and isinstance(data, dict):
            ver = data.get("version")
            if isinstance(ver, str) and ver.strip():
                return ver.strip()
    return None


def _scan_skills_dir(
    skills_dir: Path,
    boundary_root: Path,
    discovered: dict[str, str],
    sources: list[str],
    strict_child: bool = False,
    diagnostics: list[str] | None = None,
) -> None:
    safe_dir = _resolve_dir_within_root(skills_dir, boundary_root, strict_child=strict_child)
    if safe_dir is None:
        return
    entries, truncated = _bounded_iterdir(safe_dir)
    if truncated and diagnostics is not None:
        diagnostics.append(f"truncated:skills:{safe_dir.name}")
    added = False
    for entry in entries:
        if entry.name.startswith("."):
            continue
        entry_dir = _resolve_dir_within_root(entry, safe_dir, strict_child=True)
        if entry_dir is None:
            continue
        skill_id = entry.name
        if skill_id in discovered:
            continue
        resolved = _within_root(entry_dir / "SKILL.md", safe_dir)
        if resolved is not None:
            discovered[skill_id] = str(resolved)
            added = True
    if added:
        sources.append(str(safe_dir))


def _scan_personas_dir(
    agents_dir: Path,
    boundary_root: Path,
    diagnostics: list[str] | None = None,
) -> list[str]:
    safe_dir = _resolve_dir_within_root(agents_dir, boundary_root, strict_child=True)
    if safe_dir is None:
        return []
    entries, truncated = _bounded_iterdir(safe_dir)
    if truncated and diagnostics is not None:
        diagnostics.append(f"truncated:personas:{safe_dir.name}")
    personas: list[str] = []
    for entry in entries:
        if entry.suffix == ".md" and _within_root(entry, safe_dir) is not None:
            personas.append(entry.stem)
    return personas


def detect_agent_skills(project, host) -> dict:
    """Detect installed `agent-skills` and per-skill SKILL.md paths without launching subprocesses."""
    empty = {"installed": False, "version": None, "skills": {}, "personas": [], "sources": [], "diagnostics": []}
    if host not in ("claude", "codex", "agy"):
        return empty
    proj = Path(project)
    skills: dict[str, str] = {}
    sources: list[str] = []
    personas: list[str] = []
    diagnostics: list[str] = []
    version: str | None = None
    plugin_root: Path | None = None

    try:
        enabled, root = _probe_plugin_root(proj, host, "agent-skills", diagnostics=diagnostics, purpose="skills")
        if enabled and root is not None:
            plugin_root = root
    except (OSError, RuntimeError, ValueError):
        plugin_root = None

    scan_targets: list[tuple[Path, Path, bool]] = []
    if plugin_root is not None:
        version = _plugin_version(plugin_root)
        scan_targets.append((plugin_root / "skills", plugin_root, True))
        if host in ("claude", "agy"):
            personas = _scan_personas_dir(plugin_root / "agents", plugin_root, diagnostics=diagnostics)

    shared_skills, shared_boundary, shared_strict = _shared_agents_skills_target()
    proj_agents = _resolve_dir_within_root(proj / ".agents", proj, strict_child=True, no_symlink=True)
    if host == "claude":
        claude_home = _claude_home_dir()
        scan_targets.extend([
            (claude_home / "skills", claude_home, True),
            (shared_skills, shared_boundary, shared_strict),
        ])
        proj_claude = _resolve_dir_within_root(proj / ".claude", proj, strict_child=True, no_symlink=True)
        if proj_claude is not None:
            scan_targets.append((proj_claude / "skills", proj_claude, True))
        if proj_agents is not None:
            scan_targets.append((proj_agents / "skills", proj_agents, True))
    elif host == "codex":
        codex_home = _codex_home_dir()
        scan_targets.extend([
            (codex_home / "skills", codex_home, True),
            (shared_skills, shared_boundary, shared_strict),
        ])
        proj_codex = _resolve_dir_within_root(proj / ".codex", proj, strict_child=True, no_symlink=True)
        if proj_codex is not None:
            scan_targets.append((proj_codex / "skills", proj_codex, True))
        if proj_agents is not None:
            scan_targets.append((proj_agents / "skills", proj_agents, True))
    else:
        scan_targets.append((shared_skills, shared_boundary, shared_strict))
        if proj_agents is not None:
            scan_targets.append((proj_agents / "skills", proj_agents, True))

    for scan_dir, boundary_root, strict_child in scan_targets:
        _scan_skills_dir(
            scan_dir,
            boundary_root,
            skills,
            sources,
            strict_child=strict_child,
            diagnostics=diagnostics,
        )

    return {
        "installed": bool(skills),
        "version": version,
        "skills": skills,
        "personas": personas,
        "sources": sources,
        "diagnostics": list(dict.fromkeys(diagnostics)),
    }


def _norm_mcp_name(name: str) -> str:
    return name.strip().lower().replace("_", "-")


def _nonempty_str(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _merge_mcp_json_servers(
    data: dict,
    servers: dict[str, str],
    diagnostics: list[str],
    source: str,
    force_unknown: bool = False,
) -> None:
    raw = data.get("mcpServers")
    if raw is None:
        return
    if not isinstance(raw, dict):
        diagnostics.append(f"invalid-mcp-table:{source}")
        return
    if len(raw) > MAX_SCAN_ENTRIES:
        diagnostics.append(f"truncated:mcp-servers:{source}")
    for name, cfg in list(raw.items())[:MAX_SCAN_ENTRIES]:
        if not isinstance(name, str) or not name.strip():
            continue
        key = _norm_mcp_name(name)
        if not isinstance(cfg, dict):
            servers[key] = "unknown"
            continue
        if cfg.get("disabled") is True or cfg.get("enabled") is False:
            servers[key] = "disabled"
        elif force_unknown:
            if servers.get(key) not in ("configured", "disabled"):
                servers[key] = "unknown"
        elif any(_nonempty_str(cfg.get(k)) for k in ("command", "url", "serverUrl")):
            servers[key] = "configured"
        else:
            servers[key] = "unknown"


_TOML_SIMPLE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def _decode_toml_basic_string(raw: str, *, multiline: bool = False) -> str:
    out: list[str] = []
    idx = 0
    length = len(raw)
    while idx < length:
        ch = raw[idx]
        if ch != "\\":
            out.append(ch)
            idx += 1
            continue
        idx += 1
        if idx >= length:
            raise ValueError("unterminated escape")
        esc = raw[idx]
        if multiline and esc in (" ", "\t", "\r", "\n"):
            j = idx
            while j < length and raw[j] in (" ", "\t"):
                j += 1
            if j < length and raw[j] == "\r" and j + 1 < length and raw[j + 1] == "\n":
                j += 2
            elif j < length and raw[j] == "\n":
                j += 1
            else:
                raise ValueError(f"invalid TOML escape \\{esc}")
            while j < length and raw[j] in (" ", "\t", "\r", "\n"):
                j += 1
            idx = j
        elif esc in _TOML_SIMPLE_ESCAPES:
            out.append(_TOML_SIMPLE_ESCAPES[esc])
            idx += 1
        elif esc == "u" and idx + 5 <= length:
            out.append(chr(int(raw[idx + 1:idx + 5], 16)))
            idx += 5
        elif esc == "U" and idx + 9 <= length:
            out.append(chr(int(raw[idx + 1:idx + 9], 16)))
            idx += 9
        else:
            raise ValueError(f"invalid TOML escape \\{esc}")
    return "".join(out)


def _split_toml_key_value(clean: str) -> tuple[str, str]:
    in_double = False
    in_single = False
    escaped = False
    for idx, ch in enumerate(clean):
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == "=":
                return clean[:idx], clean[idx + 1:]
    raise ValueError("expected key = value in TOML table")


def _strip_toml_comment(line: str) -> str:
    in_double = False
    in_single = False
    escaped = False
    for idx, ch in enumerate(line):
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == "#":
                return line[:idx]
    if in_double or in_single:
        raise ValueError("unterminated TOML string")
    return line


def _split_toml_dotted_keys(expr: str) -> list[str]:
    parts: list[str] = []
    idx = 0
    length = len(expr)
    while idx < length:
        while idx < length and expr[idx].isspace():
            idx += 1
        if idx >= length:
            raise ValueError("trailing dot in TOML header")
        ch = expr[idx]
        if ch in ('"', "'"):
            quote = ch
            idx += 1
            start = idx
            escaped = False
            while idx < length:
                c = expr[idx]
                if quote == '"' and escaped:
                    escaped = False
                elif quote == '"' and c == "\\":
                    escaped = True
                elif c == quote:
                    break
                idx += 1
            else:
                raise ValueError("unterminated TOML key string")
            raw_seg = expr[start:idx]
            idx += 1
            parts.append(_decode_toml_basic_string(raw_seg) if quote == '"' else raw_seg)
        else:
            start = idx
            while idx < length and (expr[idx].isalnum() or expr[idx] in "_-"):
                idx += 1
            seg = expr[start:idx]
            if not seg:
                raise ValueError("invalid TOML bare key")
            parts.append(seg)
        while idx < length and expr[idx].isspace():
            idx += 1
        if idx < length:
            if expr[idx] != ".":
                raise ValueError("unexpected token in TOML header")
            idx += 1
            if idx >= length:
                raise ValueError("trailing dot in TOML header")
    return parts


def _iter_toml_statements(text: str) -> list[str]:
    """Split TOML text into logical statements respecting comments, multiline strings, and RHS brackets."""
    stmts: list[str] = []
    buf: list[str] = []
    idx = 0
    length = len(text)
    in_double = False
    in_single = False
    ml_basic = False
    ml_literal = False
    escaped = False
    seen_eq = False
    bracket_depth = 0
    in_comment = False

    while idx < length:
        ch = text[idx]
        if in_comment:
            if ch == "\n":
                in_comment = False
                if bracket_depth == 0:
                    stmt = "".join(buf).strip()
                    if stmt:
                        stmts.append(stmt)
                    buf = []
                    seen_eq = False
                else:
                    buf.append(" ")
            idx += 1
            continue
        if ml_basic:
            if escaped:
                escaped = False
                buf.append(ch)
                idx += 1
                continue
            if ch == "\\":
                escaped = True
                buf.append(ch)
                idx += 1
                continue
            if text.startswith('"""', idx):
                run = 3
                while idx + run < length and text[idx + run] == '"':
                    run += 1
                if run > 5:
                    raise ValueError("too many closing quotes in TOML multiline string")
                buf.append('"' * run)
                idx += run
                ml_basic = False
                continue
            buf.append(ch)
            idx += 1
            continue
        if ml_literal:
            if text.startswith("'''", idx):
                run = 3
                while idx + run < length and text[idx + run] == "'":
                    run += 1
                if run > 5:
                    raise ValueError("too many closing quotes in TOML multiline string")
                buf.append("'" * run)
                idx += run
                ml_literal = False
                continue
            buf.append(ch)
            idx += 1
            continue
        if in_double:
            if ch == "\n":
                raise ValueError("unterminated TOML string")
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            buf.append(ch)
            idx += 1
            continue
        if in_single:
            if ch == "\n":
                raise ValueError("unterminated TOML string")
            if ch == "'":
                in_single = False
            buf.append(ch)
            idx += 1
            continue

        if text.startswith('"""', idx):
            ml_basic = True
            buf.append('"""')
            idx += 3
            continue
        if text.startswith("'''", idx):
            ml_literal = True
            buf.append("'''")
            idx += 3
            continue
        if ch == '"':
            in_double = True
            buf.append(ch)
            idx += 1
            continue
        if ch == "'":
            in_single = True
            buf.append(ch)
            idx += 1
            continue
        if ch == "#":
            in_comment = True
            idx += 1
            continue
        if ch == "=" and not seen_eq and bracket_depth == 0:
            seen_eq = True
            buf.append(ch)
            idx += 1
            continue
        if seen_eq:
            if ch in "[{":
                bracket_depth += 1
            elif ch in "]}":
                bracket_depth -= 1
                if bracket_depth < 0:
                    raise ValueError("unbalanced closing bracket in TOML")
        if ch == "\n" and bracket_depth == 0:
            stmt = "".join(buf).strip()
            if stmt:
                stmts.append(stmt)
            buf = []
            seen_eq = False
            idx += 1
            continue
        buf.append(" " if ch == "\n" else ch)
        idx += 1

    if in_double or in_single or ml_basic or ml_literal or bracket_depth != 0:
        raise ValueError("unterminated TOML construct")
    tail = "".join(buf).strip()
    if tail:
        stmts.append(tail)
    return stmts


def _parse_toml_string_or_bool(rhs: str) -> str | bool | None:
    s = rhs.strip()
    if not s:
        raise ValueError("empty TOML value")
    if len(s) >= 6 and s.startswith('"""') and s.endswith('"""'):
        inner = s[3:-3]
        if inner.startswith("\r\n"):
            inner = inner[2:]
        elif inner.startswith("\n"):
            inner = inner[1:]
        return _decode_toml_basic_string(inner, multiline=True)
    if len(s) >= 6 and s.startswith("'''") and s.endswith("'''"):
        inner = s[3:-3]
        if inner.startswith("\r\n"):
            inner = inner[2:]
        elif inner.startswith("\n"):
            inner = inner[1:]
        return inner
    if s[0] == '"' and len(s) >= 2 and s[-1] == '"':
        return _decode_toml_basic_string(s[1:-1])
    if s[0] == "'" and len(s) >= 2 and s[-1] == "'":
        return s[1:-1]
    if s == "true":
        return True
    if s == "false":
        return False
    return None


def _parse_codex_toml_mcps(
    path: Path,
    servers: dict[str, str],
    diagnostics: list[str],
    allowed_root: Path | None = None,
) -> None:
    text, state = _bounded_read_text(path, max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=allowed_root)
    if state == "absent":
        return
    if text is None:
        diagnostics.append(f"unreadable:{path.name}")
        return
    current: str | None = None
    table_flags: dict[str, list[bool]] = {}
    truncated_mcps = False
    try:
        for clean in _iter_toml_statements(text):
            if clean.startswith("[["):
                if not clean.endswith("]]") or not _split_toml_dotted_keys(clean[2:-2].strip()):
                    raise ValueError("unterminated TOML array table header")
                current = None
                continue
            if clean.startswith("["):
                if not clean.endswith("]"):
                    raise ValueError("unterminated TOML header")
                keys = _split_toml_dotted_keys(clean[1:-1].strip())
                if len(keys) == 2 and keys[0] == "mcp_servers":
                    candidate = _norm_mcp_name(keys[1])
                    if candidate and candidate not in table_flags:
                        if len(table_flags) >= MAX_SCAN_ENTRIES:
                            if not truncated_mcps:
                                diagnostics.append(f"truncated:mcp-servers:{path.name}")
                                truncated_mcps = True
                            current = None
                            continue
                        table_flags[candidate] = [False, False]  # [disabled, has_valid_connection]
                    current = candidate or None
                else:
                    current = None
                continue
            k_raw, k_parts, v_strip = _validate_toml_assignment(clean)
            if current is None:
                continue
            key = k_parts[0].lower() if len(k_parts) == 1 else k_raw.strip().lower()
            if v_strip.startswith(("[", "{")):
                continue
            parsed = _parse_toml_string_or_bool(v_strip)
            if key == "enabled" and parsed is False:
                table_flags[current][0] = True
            elif key == "disabled" and parsed is True:
                table_flags[current][0] = True
            elif key in ("command", "url", "http_url"):
                if isinstance(parsed, str) and bool(parsed.strip()):
                    table_flags[current][1] = True
    except ValueError:
        diagnostics.append(f"unreadable:{path.name}")
        return
    for name, (is_disabled, has_conn) in table_flags.items():
        if is_disabled:
            servers[name] = "disabled"
        elif has_conn:
            servers[name] = "configured"
        else:
            servers[name] = "unknown"


def detect_mcp_servers_with_diagnostics(project, host) -> tuple[dict[str, str], list[str]]:
    """Read local host & project MCP configs without subprocesses. Returns ({norm_name: state}, diagnostics)."""
    servers: dict[str, str] = {}
    diagnostics: list[str] = []
    if host not in ("claude", "codex", "agy"):
        return servers, diagnostics
    proj = Path(project)

    if host == "claude":
        for _plugin_name, p_root in _iter_enabled_claude_plugins(proj, diagnostics, purpose="mcp"):
            data, st = _bounded_read_json(p_root / ".mcp.json", allowed_root=p_root)
            if st == "ok" and data is not None:
                _merge_mcp_json_servers(data, servers, diagnostics, p_root.name)
            elif st == "invalid":
                diagnostics.append(f"unreadable:{p_root.name}/.mcp.json")
        claude_home = _claude_home_dir()
        claude_json = claude_home / ".claude.json"
        try:
            has_claude_json = claude_json.exists()
        except OSError:
            has_claude_json = False
        if not has_claude_json and not os.environ.get("CLAUDE_CONFIG_DIR"):
            claude_json = claude_home.parent / ".claude.json"
        data, st = _bounded_read_json(claude_json, max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=claude_json.parent)
        if st == "ok" and data is not None:
            _merge_mcp_json_servers(data, servers, diagnostics, "claude.json")
            projects_map = data.get("projects")
            if isinstance(projects_map, dict):
                proj_real = _resolve_trusted_project(proj)
                proj_key = str(proj_real) if proj_real is not None else str(proj)
                proj_cfg = projects_map.get(proj_key) or projects_map.get(str(proj))
                if isinstance(proj_cfg, dict):
                    _merge_mcp_json_servers(proj_cfg, servers, diagnostics, "claude.json:project")
        elif st == "invalid":
            diagnostics.append("unreadable:claude.json")
        p_data, p_st = _bounded_read_json(proj / ".mcp.json", allowed_root=proj)
        if p_st == "ok" and p_data is not None:
            _merge_mcp_json_servers(p_data, servers, diagnostics, ".mcp.json")
        elif p_st == "invalid":
            diagnostics.append("unreadable:.mcp.json")
        return servers, diagnostics

    if host == "codex":
        codex_home = _codex_home_dir()
        _parse_codex_toml_mcps(codex_home / "config.toml", servers, diagnostics, allowed_root=codex_home)
        codex_proj = _resolve_dir_within_root(proj / ".codex", proj, strict_child=True, no_symlink=True)
        if codex_proj is not None:
            _parse_codex_toml_mcps(codex_proj / "config.toml", servers, diagnostics, allowed_root=codex_proj)
        return servers, diagnostics

    # AGY: plugin -> user global -> project
    for _declared_name, p_root, enable_unknown in _probe_agy_plugins(diagnostics):
        data, st = _bounded_read_json(p_root / "mcp_config.json", allowed_root=p_root)
        if st == "ok" and data is not None:
            _merge_mcp_json_servers(data, servers, diagnostics, p_root.name, force_unknown=enable_unknown)
        elif st == "invalid":
            diagnostics.append(f"unreadable:{p_root.name}/mcp_config.json")
    agy_home = _agy_home_dir()
    agy_app_dir = _agy_antigravity_dir(agy_home)
    allowed_cfg_roots: Path | tuple[Path, ...] = (agy_home, agy_app_dir) if agy_app_dir is not None else agy_home
    global_candidates: list[tuple[Path, Path | tuple[Path, ...], str]] = []
    if agy_app_dir is not None:
        global_candidates.append((agy_app_dir / "mcp_config.json", allowed_cfg_roots, "antigravity/mcp_config.json"))
    global_candidates.append((agy_home / "mcp_config.json", allowed_cfg_roots, "mcp_config.json"))
    seen_real: set[Path] = set()
    for cfg_path, cfg_roots, diag_label in global_candidates:
        resolved = _within_allowed_roots(cfg_path, cfg_roots)
        if resolved is not None:
            if resolved in seen_real:
                continue
            seen_real.add(resolved)
        u_data, u_st = _bounded_read_json(cfg_path, max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=cfg_roots)
        if u_st == "ok" and u_data is not None:
            _merge_mcp_json_servers(u_data, servers, diagnostics, diag_label)
        elif u_st == "invalid":
            diagnostics.append(f"unreadable:{diag_label}")
    agents_proj = _resolve_dir_within_root(proj / ".agents", proj, strict_child=True, no_symlink=True)
    if agents_proj is not None:
        p_data, p_st = _bounded_read_json(agents_proj / "mcp_config.json", allowed_root=agents_proj)
        if p_st == "ok" and p_data is not None:
            _merge_mcp_json_servers(p_data, servers, diagnostics, ".agents/mcp_config.json")
        elif p_st == "invalid":
            diagnostics.append("unreadable:.agents/mcp_config.json")
    return servers, diagnostics


def detect_mcp_servers(project, host) -> dict[str, str]:
    """Return {normalized_mcp_name: 'configured' | 'disabled' | 'unknown'}."""
    return detect_mcp_servers_with_diagnostics(project, host)[0]


_MCP_STATE_PRIORITY = {"configured": 3, "disabled": 2, "unknown": 1}


def resolve_mcp_alias_state(
    mcps: dict[str, str] | None,
    aliases: list[str] | tuple[str, ...],
) -> tuple[str, str | None]:
    """Resolve the strongest state across alias names (`configured > disabled > unknown > absent`)."""
    if not isinstance(mcps, dict) or not aliases:
        return "absent", None
    best_rank = 0
    best_state = "absent"
    best_name: str | None = None
    for raw_alias in aliases:
        if not isinstance(raw_alias, str) or not raw_alias.strip():
            continue
        norm = _norm_mcp_name(raw_alias)
        state = mcps.get(norm)
        rank = _MCP_STATE_PRIORITY.get(state or "", 0)
        if rank > best_rank:
            best_rank = rank
            best_state = str(state)
            best_name = norm
    return best_state, best_name


def _codex_table_enabled(plugin_names: tuple[str, ...]) -> dict[str, bool]:
    """Check Codex config.toml [plugins."<name>@..."] enabled = true without requiring cache dir."""
    result = {name: False for name in plugin_names}
    codex_home = _codex_home_dir()
    text, state = _bounded_read_text(codex_home / "config.toml", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=codex_home)
    if state != "ok" or text is None:
        return result
    enabled_map = _codex_enabled_plugins_map(text)
    for name in plugin_names:
        result[name] = bool(enabled_map.get(name))
    return result


def detect_companions(project, host) -> dict[str, bool]:
    """Detect enabled sibling/companion plugins across Claude Code, Codex, and AGY in a single host read."""
    companions = {
        "delegate": False,
        "modern-web-guidance-plugin": False,
        "chrome-devtools-plugin": False,
        "context7": False,
        "kb": False,
        "codex-browser": False,
        "codex-chrome": False,
        "codex-code-review": False,
    }
    if host not in ("claude", "codex", "agy"):
        return companions
    proj = Path(project)
    names = ("delegate", "modern-web-guidance-plugin", "chrome-devtools-plugin", "context7", "kb")
    try:
        if host == "claude":
            enabled_set = {plugin_name for plugin_name, _root in _iter_enabled_claude_plugins(proj)}
            for name in names:
                companions[name] = name in enabled_set
            if not companions["modern-web-guidance-plugin"]:
                companions["modern-web-guidance-plugin"] = "modern-web-guidance" in enabled_set
            return companions

        if host == "agy":
            enabled_set = {
                declared_name
                for declared_name, _root, enable_unknown in _probe_agy_plugins()
                if not enable_unknown
            }
            for name in names:
                companions[name] = name in enabled_set
            if not companions["modern-web-guidance-plugin"]:
                companions["modern-web-guidance-plugin"] = "modern-web-guidance" in enabled_set
            return companions

        codex_home = _codex_home_dir()
        text, state = _bounded_read_text(codex_home / "config.toml", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=codex_home)
        if state != "ok" or text is None:
            return companions
        enabled_map = _codex_enabled_plugins_map(text)
        plugins_dir = _resolve_dir_within_root(codex_home / "plugins", codex_home, strict_child=True)
        cache_root = _resolve_dir_within_root(plugins_dir / "cache", plugins_dir, strict_child=True) if plugins_dir else None
        for name in names:
            markets = enabled_map.get(name, [])
            if markets:
                companions[name] = _resolve_codex_cached_plugin(cache_root, name, markets) is not None
        if not companions["modern-web-guidance-plugin"]:
            markets = enabled_map.get("modern-web-guidance", [])
            if markets:
                companions["modern-web-guidance-plugin"] = (
                    _resolve_codex_cached_plugin(cache_root, "modern-web-guidance", markets) is not None
                )
        companions["codex-browser"] = bool(enabled_map.get("browser"))
        companions["codex-chrome"] = bool(enabled_map.get("chrome"))
        companions["codex-code-review"] = bool(enabled_map.get("code-review"))
    except (OSError, RuntimeError, ValueError):
        return companions
    return companions


def is_plugin_enabled_readonly(project, host: str, plugin: str) -> bool:
    """Zero-subprocess read-only check whether `plugin` is installed and enabled on `host`."""
    if not isinstance(plugin, str) or not plugin.strip() or host not in ("claude", "codex", "agy"):
        return False
    target = plugin.strip()
    try:
        if host == "claude":
            return any(name == target for name, _root in _iter_enabled_claude_plugins(Path(project)))
        if host == "agy":
            return any(
                declared_name == target and not enable_unknown
                for declared_name, _root, enable_unknown in _probe_agy_plugins()
            )
        enabled, _root = _bounded_codex_plugin_root(target)
        return enabled
    except (OSError, RuntimeError, ValueError):
        return False


def _claude_plugin_installed_disabled(proj: Path, target: str) -> bool:
    home = _claude_home_dir()
    record, r_state = _bounded_read_json(
        home / "plugins" / "installed_plugins.json", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=home
    )
    if r_state == "ok" and isinstance(record, dict) and isinstance(record.get("plugins"), dict):
        proj_real = _resolve_trusted_project(proj)
        for key, installs in list(record["plugins"].items())[:MAX_SCAN_ENTRIES]:
            if not isinstance(key, str) or key.split("@", 1)[0] != target or not isinstance(installs, list):
                continue
            for install in installs[:MAX_SCAN_ENTRIES]:
                if not isinstance(install, dict):
                    continue
                scoped_raw = install.get("projectPath")
                if scoped_raw is not None:
                    scoped_valid = _valid_str_path(scoped_raw)
                    if scoped_valid is None or proj_real is None:
                        continue
                    try:
                        if Path(scoped_valid).resolve(strict=True) != proj_real:
                            continue
                    except (OSError, RuntimeError, ValueError):
                        continue
                return True
    settings_candidates: list[tuple[Path, Path]] = [(home / "settings.json", home)]
    proj_claude = _resolve_dir_within_root(proj / ".claude", proj, strict_child=True, no_symlink=True)
    if proj_claude is not None:
        settings_candidates.append((proj_claude / "settings.json", proj_claude))
        settings_candidates.append((proj_claude / "settings.local.json", proj_claude))
    for settings_path, boundary in settings_candidates:
        data, s_state = _bounded_read_json(settings_path, max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=boundary)
        if s_state == "ok" and isinstance(data, dict) and isinstance(data.get("enabledPlugins"), dict):
            for key, val in data["enabledPlugins"].items():
                if isinstance(key, str) and key.split("@", 1)[0] == target and val is False:
                    return True
    return False


def _codex_plugin_installed_disabled(target: str) -> bool:
    codex_home = _codex_home_dir()
    text, state = _bounded_read_text(codex_home / "config.toml", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=codex_home)
    if state == "ok" and text is not None:
        for (plugin_name, _market), is_enabled in _codex_plugins_states(text).items():
            if plugin_name == target and not is_enabled:
                return True
    plugins_dir = _resolve_dir_within_root(codex_home / "plugins", codex_home, strict_child=True)
    cache_root = _resolve_dir_within_root(plugins_dir / "cache", plugins_dir, strict_child=True) if plugins_dir else None
    if cache_root is None:
        return False
    markets, _trunc = _bounded_iterdir(cache_root)
    for m_dir in markets:
        resolved_m = _resolve_dir_within_root(m_dir, cache_root, strict_child=True)
        if resolved_m is not None and _resolve_dir_within_root(resolved_m / target, resolved_m, strict_child=True) is not None:
            return True
    return False


def _agy_plugin_installed_disabled(target: str) -> bool:
    home = _agy_home_dir()
    plugins_dir = _resolve_dir_within_root(home / "plugins", home, strict_child=True)
    if plugins_dir is None:
        return False
    config, c_state = _bounded_read_json(home / "config.json", max_bytes=MAX_HOST_CONFIG_BYTES, allowed_root=home)
    if c_state != "ok" or not isinstance(config, dict):
        config = {}
    entries, _trunc = _bounded_iterdir(plugins_dir)
    for entry in entries:
        resolved_entry = _resolve_dir_within_root(entry, plugins_dir, strict_child=True)
        if resolved_entry is None:
            continue
        manifest: dict | None = None
        for rel in (".antigravity-plugin/plugin.json", "plugin.json"):
            m_data, m_state = _bounded_read_json(resolved_entry / rel, allowed_root=resolved_entry)
            if m_state == "ok" and isinstance(m_data, dict):
                manifest = m_data
                break
        if manifest is None:
            continue
        raw_name = manifest.get("name")
        declared_name = raw_name if isinstance(raw_name, str) and raw_name.strip() else resolved_entry.name
        if declared_name != target:
            continue
        disabled_override = _agy_disabled(resolved_entry, declared_name, config)
        if disabled_override is True or (disabled_override is None and manifest.get("disabled") is True):
            return True
    return False


def probe_plugin_state_readonly(project, host: str, plugin: str) -> str:
    """Zero-subprocess read-only probe returning `'enabled'`, `'disabled'`, or `'absent'`."""
    if not isinstance(plugin, str) or not plugin.strip() or host not in ("claude", "codex", "agy"):
        return "absent"
    target = plugin.strip()
    if is_plugin_enabled_readonly(project, host, target):
        return "enabled"
    proj = Path(project)
    try:
        if host == "claude":
            return "disabled" if _claude_plugin_installed_disabled(proj, target) else "absent"
        if host == "codex":
            return "disabled" if _codex_plugin_installed_disabled(target) else "absent"
        return "disabled" if _agy_plugin_installed_disabled(target) else "absent"
    except (OSError, RuntimeError, ValueError):
        return "absent"
