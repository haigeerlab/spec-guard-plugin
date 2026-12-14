#!/usr/bin/env python3
"""Unit and golden-set regression tests for skill-bridge-core (M1)."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from _paths import HOOKS_DIR, PLUGIN_ROOT, ensure_hooks_on_path

ensure_hooks_on_path()

HERE = HOOKS_DIR


def _load_hook_module(name: str):
    if str(HERE) in sys.path:
        return __import__(name)
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sibling_plugins = _load_hook_module("sibling_plugins")
skill_router = _load_hook_module("skill_router")
learned_tools = _load_hook_module("learned_tools")
pattern_journal = _load_hook_module("pattern_journal")

EXPECTED_26_SKILLS = {
    "using-agent-skills",
    "interview-me",
    "idea-refine",
    "spec-driven-development",
    "constraint-driven-development",
    "planning-and-task-breakdown",
    "incremental-implementation",
    "frontend-ui-engineering",
    "api-and-interface-design",
    "source-driven-development",
    "doubt-driven-development",
    "context-engineering",
    "test-driven-development",
    "debugging-and-error-recovery",
    "browser-testing-with-devtools",
    "code-review-and-quality",
    "code-simplification",
    "security-and-hardening",
    "performance-optimization",
    "accessibility-engineering",
    "git-workflow-and-versioning",
    "ci-cd-and-automation",
    "deprecation-and-migration",
    "documentation-and-adrs",
    "observability-and-instrumentation",
    "shipping-and-launch",
}

PIPELINE_ONLY = {
    "spec-driven-development",
    "constraint-driven-development",
    "planning-and-task-breakdown",
    "incremental-implementation",
    "shipping-and-launch",
}


class RegistryTests(unittest.TestCase):
    def test_26_skills_and_3_hosts_complete(self):
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        self.assertEqual(catalog["schemaVersion"], 1)
        self.assertEqual(profiles["schemaVersion"], 1)

        skills = catalog["skills"]
        ids = [entry["id"] for entry in skills]
        self.assertEqual(len(ids), 26)
        self.assertEqual(set(ids), EXPECTED_26_SKILLS)

        for pat in catalog.get("globalExcludePatterns", []):
            re.compile(pat, re.IGNORECASE)

        for entry in skills:
            spot = entry.get("spot") or {}
            for key in ("actionPatterns", "domainPatterns", "strongPatterns", "excludePatterns"):
                for pat in spot.get(key, []):
                    re.compile(pat, re.IGNORECASE)
            if entry["id"] in PIPELINE_ONLY:
                self.assertEqual(entry["scope"], "pipeline")
                self.assertFalse(spot.get("enabled"))

        self.assertEqual(set(profiles["hosts"].keys()), {"claude", "codex", "agy"})
        self.assertFalse(profiles["hosts"]["codex"]["supportsPluginPersonas"])
        self.assertTrue(profiles["hosts"]["claude"]["supportsPluginPersonas"])
        self.assertTrue(profiles["hosts"]["agy"]["supportsPluginPersonas"])
        self.assertIn("${id}", profiles["hosts"]["codex"]["invokeTemplate"])
        self.assertIn("${id}", profiles["hosts"]["codex"]["invokeTemplateNoPath"])

        raw_prof = (PLUGIN_ROOT / "registry" / "host-profiles.json").read_text(encoding="utf-8")
        raw_sense = (PLUGIN_ROOT / "registry" / "sensing-policy.json").read_text(encoding="utf-8")
        for forbidden in ("nativeCapabilities", '"role"', "orca", "peekaboo:agent", "@{id}"):
            self.assertNotIn(forbidden, raw_prof)
        self.assertNotRegex(raw_sense, r"(?<![a-z])droid(?![a-z])")


class HostFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sg-bridge-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.claude = self.tmp / "claude"
        self.codex = self.tmp / "codex"
        self.agy = self.tmp / "agy"
        self.agents_skills = self.tmp / "shared-agents-skills"
        self.home = self.tmp / "home"
        self.project = self.tmp / "project"
        for d in (self.claude, self.codex, self.agy, self.agents_skills, self.home, self.project):
            d.mkdir(parents=True)
        env = mock.patch.dict(os.environ, {
            "HOME": str(self.home),
            "CLAUDE_CONFIG_DIR": str(self.claude),
            "CODEX_HOME": str(self.codex),
            "ANTIGRAVITY_CONFIG_DIR": str(self.agy),
            "AGENTS_SKILLS_DIR": str(self.agents_skills),
            "SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state"),
        })
        env.start()
        self.addCleanup(env.stop)

    def write_json(self, path: Path, data: dict):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def populate_skills(self, root: Path, skill_ids=EXPECTED_26_SKILLS, personas=()):
        for sid in skill_ids:
            p = root / "skills" / sid / "SKILL.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"---\nname: {sid}\n---\n", encoding="utf-8")
        for pid in personas:
            ap = root / "agents" / f"{pid}.md"
            ap.parent.mkdir(parents=True, exist_ok=True)
            ap.write_text(f"---\nname: {pid}\n---\n", encoding="utf-8")

    def install_agent_skills(self, host: str, skill_ids=EXPECTED_26_SKILLS, version="0.6.19"):
        if host == "claude":
            plug = self.tmp / "claude-agent-skills"
            self.populate_skills(plug, skill_ids, personas=("code-reviewer", "security-auditor"))
            self.write_json(plug / "plugin.json", {"name": "agent-skills", "version": version})
            self.write_json(self.claude / "plugins" / "installed_plugins.json", {
                "version": 2,
                "plugins": {"agent-skills@addy": [{"scope": "user", "installPath": str(plug), "version": version}]},
            })
            self.write_json(self.claude / "settings.json", {"enabledPlugins": {"agent-skills@addy": True}})
            return plug
        if host == "codex":
            plug = self.codex / "plugins" / "cache" / "addy" / "agent-skills" / version
            self.populate_skills(plug, skill_ids)
            self.write_json(plug / "plugin.json", {"name": "agent-skills", "version": version})
            (self.codex / "config.toml").write_text('[plugins."agent-skills@addy"]\nenabled = true\n', encoding="utf-8")
            return plug
        plug = self.agy / "plugins" / "agent-skills"
        self.populate_skills(plug, skill_ids, personas=("code-reviewer", "security-auditor"))
        self.write_json(plug / "plugin.json", {"name": "agent-skills", "version": version})
        return plug


class ProbeAndSecurityTests(HostFixture):
    def test_zero_subprocess_across_all_hosts(self):
        self.install_agent_skills("claude")
        self.install_agent_skills("codex")
        self.install_agent_skills("agy")
        # Install one enabled companion per host to prove detect_companions resolves plugins without subprocesses
        claude_del = self.tmp / "claude-delegate"
        self.write_json(claude_del / "plugin.json", {"name": "delegate", "version": "0.18.0"})
        rec_path = self.claude / "plugins" / "installed_plugins.json"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["plugins"]["delegate@m"] = [{"scope": "user", "installPath": str(claude_del)}]
        self.write_json(rec_path, rec)
        self.write_json(self.agy / "plugins" / "delegate" / "plugin.json", {"name": "delegate", "version": "0.18.0"})
        (self.codex / "config.toml").write_text(
            '[plugins."agent-skills@addy"]\nenabled = true\n'
            '[plugins."browser@openai-bundled"]\nenabled = true\n',
            encoding="utf-8",
        )
        # Add a linked git worktree .git file on project to verify Claude path doesn't shell out to git
        main_wt = self.tmp / "main-wt"
        gitdir = main_wt / ".git" / "worktrees" / "wt1"
        gitdir.mkdir(parents=True)
        (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
        (self.project / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
        self.write_json(main_wt / ".claude" / "settings.local.json", {"enabledPlugins": {"delegate@m": True}})

        with mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run forbidden")) as mock_run, \
             mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess.Popen forbidden")) as mock_popen:
            for host in ("claude", "codex", "agy"):
                ag = sibling_plugins.detect_agent_skills(self.project, host)
                self.assertTrue(ag["installed"], host)
                self.assertEqual(len(ag["skills"]), 26, host)
                mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, host)
                self.assertIsInstance(mcps, dict)
                self.assertEqual(diags, [])
                comps = sibling_plugins.detect_companions(self.project, host)
                self.assertIsInstance(comps, dict)
                if host in ("claude", "agy"):
                    self.assertTrue(comps["delegate"], host)
                else:
                    self.assertTrue(comps["codex-browser"])
        mock_run.assert_not_called()
        mock_popen.assert_not_called()

    def test_directory_limit_and_oversized_files_degrade(self):
        for idx in range(215):
            skill_dir = self.project / ".agents" / "skills" / f"s-{idx:03d}"
            skill_dir.mkdir(parents=True, exist_ok=True)
            (skill_dir / "SKILL.md").write_text(f"---\nname: s-{idx:03d}\n---\n", encoding="utf-8")
        # Also populate > 200 personas in an AGY plugin to assert personas truncation surfaces in doctor
        plug = self.agy / "plugins" / "agent-skills"
        self.write_json(plug / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        for idx in range(205):
            ap = plug / "agents" / f"p-{idx:03d}.md"
            ap.parent.mkdir(parents=True, exist_ok=True)
            ap.write_text(f"---\nname: p-{idx:03d}\n---\n", encoding="utf-8")

        ag = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertLessEqual(len(ag["skills"]), sibling_plugins.MAX_SCAN_ENTRIES)
        self.assertIn("truncated:skills:skills", ag["diagnostics"])
        self.assertIn("truncated:personas:agents", ag["diagnostics"])
        doc = skill_router.doctor(self.project, "agy")
        self.assertIn("truncated:skills:skills", doc["agentSkills"]["diagnostics"])
        self.assertIn("truncated:personas:agents", doc["agentSkills"]["diagnostics"])
        txt = skill_router.format_doctor_text(doc, zh=True)
        self.assertIn("truncated:skills:skills", txt)
        self.assertIn("truncated:personas:agents", txt)

        (self.project / ".git").write_text("gitdir: " + ("x" * 70000), encoding="utf-8")
        self.assertEqual(sibling_plugins._main_checkout_local_settings_bounded(self.project), ())

    def test_cross_root_scan_dir_config_and_symlink_loops_rejected(self):
        outside_dir = self.tmp / "outside-skills"
        (outside_dir / "debugging-and-error-recovery").mkdir(parents=True)
        (outside_dir / "debugging-and-error-recovery" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
        (self.project / ".agents").mkdir(parents=True, exist_ok=True)
        (self.project / ".agents" / "skills").symlink_to(outside_dir)

        outside_cfg = self.tmp / "outside-mcp.json"
        self.write_json(outside_cfg, {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        (self.project / ".agents" / "mcp_config.json").symlink_to(outside_cfg)
        (self.project / ".mcp.json").symlink_to(outside_cfg)

        loop_a = self.project / ".codex" / "loop_a"
        loop_b = self.project / ".codex" / "config.toml"
        loop_b.parent.mkdir(parents=True, exist_ok=True)
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)

        ag = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertNotIn("debugging-and-error-recovery", ag["skills"])

        mcps_agy, diags_agy = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
        self.assertEqual(mcps_agy, {})
        self.assertTrue(any("unreadable:.agents/mcp_config.json" in d for d in diags_agy))

        mcps_cl, diags_cl = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps_cl, {})
        self.assertTrue(any("unreadable:.mcp.json" in d for d in diags_cl))

        mcps_cx, diags_cx = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(mcps_cx, {})
        self.assertTrue(any("unreadable:config.toml" in d for d in diags_cx))

    def test_mcp_empty_null_and_three_host_overrides(self):
        # Claude: user configured, project overrides with null command -> unknown (not configured)
        self.write_json(self.claude / ".claude.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        self.write_json(self.project / ".mcp.json", {"mcpServers": {"chrome-devtools": {"command": None}}})
        self.assertEqual(sibling_plugins.detect_mcp_servers(self.project, "claude")["chrome-devtools"], "unknown")

        # Codex: user disabled, project empty table or only enabled=true -> stays non-configured (unknown)
        (self.codex / "config.toml").write_text(
            '[mcp_servers.chrome_devtools]\ncommand = "npx"\nenabled = false\n'
            '[mcp_servers.context7]\nurl = ""\n',
            encoding="utf-8",
        )
        (self.project / ".codex").mkdir(parents=True, exist_ok=True)
        (self.project / ".codex" / "config.toml").write_text(
            '[mcp_servers.chrome_devtools]\nenabled = true\n[mcp_servers.blank_tbl]\n',
            encoding="utf-8",
        )
        codex_mcps = sibling_plugins.detect_mcp_servers(self.project, "codex")
        self.assertEqual(codex_mcps["chrome-devtools"], "unknown")
        self.assertEqual(codex_mcps["context7"], "unknown")
        self.assertEqual(codex_mcps["blank-tbl"], "unknown")

    def test_invalid_claude_and_agy_plugin_records_degrade(self):
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"broken@m": [{"installPath": 123, "projectPath": ["bad"]}]},
        })
        self.write_json(self.claude / "settings.json", {"enabledPlugins": {"broken@m": True}})
        mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps, {})
        self.assertTrue(any("invalid-plugin-record:broken" in d for d in diags))

        plug = self.agy / "plugins" / "chrome-devtools-plugin"
        self.write_json(plug / "plugin.json", {"name": "chrome-devtools-plugin", "version": "1.0.0"})
        self.write_json(plug / "mcp_config.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        (self.agy / "config.json").write_text("{corrupt json", encoding="utf-8")
        agy_mcps, agy_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
        self.assertEqual(agy_mcps.get("chrome-devtools"), "unknown")
        self.assertTrue(any("unreadable:config.json" in d for d in agy_diags))

        # AGY structurally invalid config.json ("plugins": [] and non-bool "enabled")
        self.write_json(self.agy / "config.json", {"plugins": []})
        m_arr, d_arr = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
        self.assertEqual(m_arr.get("chrome-devtools"), "unknown")
        self.assertTrue(any("invalid-config:config.json" in d for d in d_arr))

        self.write_json(self.agy / "config.json", {"plugins": {"chrome-devtools-plugin": {"enabled": "yes"}}})
        m_nb, d_nb = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
        self.assertEqual(m_nb.get("chrome-devtools"), "unknown")
        self.assertTrue(any("invalid-plugin-config:chrome-devtools-plugin" in d for d in d_nb))

    def test_claude_stale_install_fallback_and_codex_truncated_cache(self):
        # Claude: deleted, empty dir, empty {} JSON leftover, truncated junk skills dir (>200), then valid -> falls back + keeps truncation diag
        stale = self.tmp / "deleted-agent-skills"
        empty_leftover = self.tmp / "empty-leftover-agent-skills"
        empty_leftover.mkdir(parents=True)
        empty_json_leftover = self.tmp / "empty-json-leftover-agent-skills"
        self.write_json(empty_json_leftover / "plugin.json", {})
        self.write_json(empty_json_leftover / ".mcp.json", {"mcpServers": {}})
        junk_leftover = self.tmp / "junk-leftover-agent-skills"
        for i in range(205):
            (junk_leftover / "skills" / f"junk-{i:03d}").mkdir(parents=True, exist_ok=True)
        (junk_leftover / "skills" / "leftover.txt").write_text("leftover", encoding="utf-8")
        (junk_leftover / "agents" / "stale-sub").mkdir(parents=True)
        valid_plug = self.tmp / "valid-agent-skills"
        self.populate_skills(valid_plug, ("debugging-and-error-recovery",))
        self.write_json(valid_plug / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"agent-skills@addy": [
                {"scope": "user", "installPath": str(stale)},
                {"scope": "user", "installPath": str(empty_leftover)},
                {"scope": "user", "installPath": str(empty_json_leftover)},
                {"scope": "user", "installPath": str(junk_leftover)},
                {"scope": "user", "installPath": str(valid_plug)},
            ]},
        })
        self.write_json(self.claude / "settings.json", {"enabledPlugins": {"agent-skills@addy": True}})
        ag_ok = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertTrue(ag_ok["installed"])
        self.assertIn("debugging-and-error-recovery", ag_ok["skills"])
        self.assertIn("truncated:skills:skills", ag_ok["diagnostics"])

        # All installPaths junk/empty-json/stale -> installed=False, truncated diagnostic preserved
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"agent-skills@addy": [
                {"scope": "user", "installPath": str(empty_json_leftover)},
                {"scope": "user", "installPath": str(junk_leftover)},
            ]},
        })
        ag_gone = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertFalse(ag_gone["installed"])
        self.assertEqual(ag_gone["skills"], {})
        self.assertIn("truncated:skills:skills", ag_gone["diagnostics"])
        _m, c_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertTrue(any("stale-plugin-path:agent-skills" in d for d in c_diags))

        # Codex probe: array-of-tables [[other]] closes scope cleanly & ["plugins"."agent-skills@addy"] w/ multiline array works
        valid_cx = self.codex / "plugins" / "cache" / "addy" / "agent-skills" / "1.0.0"
        self.populate_skills(valid_cx, ("debugging-and-error-recovery",))
        (self.codex / "config.toml").write_text(
            '["plugins"."agent-skills@addy"]\n'
            "tags = [\n"
            '  "[nested]",\n'
            "]\n"
            "'enabled' = true\n"
            "[[other_items]]\n"
            "enabled = false\n",
            encoding="utf-8",
        )
        ag_ml = sibling_plugins.detect_agent_skills(self.project, "codex")
        self.assertTrue(ag_ml["installed"])
        shutil.rmtree(self.codex / "plugins")

        # Codex probe: plugins/cache symlinked equal to codex_home or inside codex_home outside plugins -> rejected
        for eq_target in (self.codex, self.codex / "evil-cache"):
            self.populate_skills(eq_target / "addy" / "agent-skills" / "1.0.0", ("debugging-and-error-recovery",))
            (self.codex / "plugins").mkdir(parents=True, exist_ok=True)
            (self.codex / "plugins" / "cache").symlink_to(eq_target)
            (self.codex / "config.toml").write_text("[plugins.'agent-skills@addy']\n'enabled' = true\n", encoding="utf-8")
            self.assertFalse(sibling_plugins.detect_agent_skills(self.project, "codex")["installed"])
            (self.codex / "plugins" / "cache").unlink()
            shutil.rmtree(eq_target / "addy", ignore_errors=True)

        # AGY probe: home/plugins == home OR entry == home/plugins rejected via strict_child=True
        agy_eq_home = self.tmp / "agy-eq-home"
        self.write_json(agy_eq_home / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        self.populate_skills(agy_eq_home, ("debugging-and-error-recovery",))
        (agy_eq_home / "plugins").symlink_to(agy_eq_home)
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_CONFIG_DIR": str(agy_eq_home)}):
            self.assertFalse(sibling_plugins.detect_agent_skills(self.project, "agy")["installed"])
        (agy_eq_home / "plugins").unlink()
        (agy_eq_home / "plugins").mkdir()
        (agy_eq_home / "plugins" / "self-entry").symlink_to(agy_eq_home / "plugins")
        self.write_json(agy_eq_home / "plugins" / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_CONFIG_DIR": str(agy_eq_home)}):
            self.assertFalse(sibling_plugins.detect_agent_skills(self.project, "agy")["installed"])

        # Codex: cache path escaping plugins/cache into codex_home outside cache tree -> rejected
        escaped_codex = self.codex / "outside-cache-dir"
        self.populate_skills(escaped_codex, ("debugging-and-error-recovery",))
        (self.codex / "plugins" / "cache" / "addy").mkdir(parents=True, exist_ok=True)
        (self.codex / "plugins" / "cache" / "addy" / "agent-skills").symlink_to(escaped_codex)
        (self.codex / "config.toml").write_text("[plugins.'agent-skills@addy']\n'enabled' = true\n", encoding="utf-8")
        ag_esc = sibling_plugins.detect_agent_skills(self.project, "codex")
        self.assertFalse(ag_esc["installed"])
        (self.codex / "plugins" / "cache" / "addy" / "agent-skills").unlink()

        # Codex: single-quoted plugin table & cache > MAX_SCAN_ENTRIES (200) -> doctor surfaces diagnostic
        cache_base = self.codex / "plugins" / "cache" / "addy" / "agent-skills"
        for i in range(205):
            self.populate_skills(cache_base / f"1.0.{i}", ("debugging-and-error-recovery",))
        (self.codex / "config.toml").write_text("[plugins.'agent-skills@addy']\n'enabled' = true\n", encoding="utf-8")
        ag_cx = sibling_plugins.detect_agent_skills(self.project, "codex")
        self.assertFalse(ag_cx["installed"])
        self.assertTrue(any("truncated:codex-cache:agent-skills" in d for d in ag_cx["diagnostics"]))
        doc = skill_router.doctor(self.project, "codex")
        self.assertIn("truncated:codex-cache:agent-skills", doc["agentSkills"]["diagnostics"])
        self.assertIn("truncated:codex-cache:agent-skills", skill_router.format_doctor_text(doc, zh=True))

    def test_default_shared_agents_skills_symlink_escape_rejected(self):
        outside = self.tmp / "outside-shared-skills"
        (outside / "debugging-and-error-recovery").mkdir(parents=True)
        (outside / "debugging-and-error-recovery" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
        fake_home = self.tmp / "shared-home"
        (fake_home / ".agents").mkdir(parents=True)
        (fake_home / ".agents" / "skills").symlink_to(outside)

        clean_env = {k: v for k, v in os.environ.items() if k != "AGENTS_SKILLS_DIR"}
        clean_env["HOME"] = str(fake_home)
        with mock.patch.dict(os.environ, clean_env, clear=True):
            ag = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertNotIn("debugging-and-error-recovery", ag["skills"])

        # Also reject SKILL.md inside default ~/.agents/skills symlinking inside HOME but outside shared skills root
        fake_home2 = self.tmp / "shared-home-inner"
        (fake_home2 / ".agents" / "skills" / "code-simplification").mkdir(parents=True)
        secret_in_home = fake_home2 / "private-note.md"
        secret_in_home.write_text("SECRET", encoding="utf-8")
        (fake_home2 / ".agents" / "skills" / "code-simplification" / "SKILL.md").symlink_to(secret_in_home)
        clean_env2 = {k: v for k, v in os.environ.items() if k != "AGENTS_SKILLS_DIR"}
        clean_env2["HOME"] = str(fake_home2)
        with mock.patch.dict(os.environ, clean_env2, clear=True):
            ag2 = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertNotIn("code-simplification", ag2["skills"])

        # Reject ~/.agents/skills symlinking directly to HOME itself
        fake_home3 = self.tmp / "shared-home-self"
        (fake_home3 / ".agents").mkdir(parents=True)
        (fake_home3 / "outside-skill").mkdir(parents=True)
        (fake_home3 / "outside-skill" / "SKILL.md").write_text("---\nname: x\n---\n", encoding="utf-8")
        (fake_home3 / ".agents" / "skills").symlink_to(fake_home3)
        clean_env3 = {k: v for k, v in os.environ.items() if k != "AGENTS_SKILLS_DIR"}
        clean_env3["HOME"] = str(fake_home3)
        with mock.patch.dict(os.environ, clean_env3, clear=True):
            ag3 = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertNotIn("outside-skill", ag3["skills"])

    def test_codex_toml_single_quotes_multiline_escapes_and_corrupt(self):
        (self.codex / "config.toml").write_text(
            "[plugins.'browser@openai-bundled']\n'enabled' = true\n\n"
            "[mcp_servers.'chrome-devtools']\n"
            "command = 'npx'\n"
            'args = [\n  "-y",\n  "chrome-devtools-mcp@latest"\n]\n'
            "'enabled' = false\n"
            '[mcp_servers."context7"]\n'
            "url = 'https://mcp.context7.com/mcp'\n"
            'args = [\n  "--flag"\n]\n'
            "[[other_array_table]]\n"
            "enabled = false\n"
            '[mcp_servers."ws_only"]\n'
            'command = "\\t \\n "\n',
            encoding="utf-8",
        )
        mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(diags, [])
        self.assertEqual(mcps["chrome-devtools"], "disabled")
        self.assertEqual(mcps["context7"], "configured")
        self.assertEqual(mcps["ws-only"], "unknown")
        self.assertTrue(sibling_plugins.detect_companions(self.project, "codex")["codex-browser"])

        (self.project / ".codex").mkdir(parents=True, exist_ok=True)
        (self.project / ".codex" / "config.toml").write_text('[mcp_servers."chrome-devtools"\nbadline', encoding="utf-8")
        _mcps2, diags2 = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertTrue(any("unreadable:config.toml" in d for d in diags2))

        # Project TOML with valid triple-quoted multiline strings overrides global MCP to disabled cleanly
        (self.codex / "config.toml").write_text('[mcp_servers.chrome_devtools]\ncommand = "npx"\n', encoding="utf-8")
        (self.project / ".codex" / "config.toml").write_text(
            '[notes]\ninfo = """\nline one\nline two\n"""\n'
            "[mcp_servers.chrome_devtools]\n"
            "desc = '''\nmulti\nline\n'''\n"
            "enabled = false\n",
            encoding="utf-8",
        )
        mcps_ml, diags_ml = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(diags_ml, [])
        self.assertEqual(mcps_ml["chrome-devtools"], "disabled")

    def test_claude_and_mcp_table_truncation_diagnostics_surface_in_doctor(self):
        big_plugins = {f"p-{i:03d}@m": [{"scope": "user", "installPath": str(self.tmp / "none")}] for i in range(205)}
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {"plugins": big_plugins})
        self.write_json(self.claude / "settings.json", {"enabledPlugins": {"p-000@m": True}})
        big_installs = [{"scope": "user", "installPath": str(self.tmp / "none")} for _ in range(205)]
        big_plugins["p-000@m"] = big_installs
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {"plugins": big_plugins})
        self.write_json(self.project / ".mcp.json", {
            "mcpServers": {f"srv-{i:03d}": {"command": "npx"} for i in range(205)},
        })
        doc = skill_router.doctor(self.project, "claude")
        self.assertIn("truncated:installed-plugins", doc["agentSkills"]["diagnostics"])
        self.assertIn("truncated:plugin-installs:p-000", doc["agentSkills"]["diagnostics"])
        self.assertIn("truncated:mcp-servers:.mcp.json", doc["mcpDiagnostics"])
        txt = skill_router.format_doctor_text(doc, zh=True)
        self.assertIn("truncated:installed-plugins", txt)
        self.assertIn("truncated:mcp-servers:.mcp.json", txt)

    def test_partial_subset_and_shared_skills_dir(self):
        subset = ("debugging-and-error-recovery", "test-driven-development", "code-simplification")
        for sid in subset:
            p = self.agents_skills / sid / "SKILL.md"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f"---\nname: {sid}\n---\n", encoding="utf-8")
        ag = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertTrue(ag["installed"])
        self.assertEqual(set(ag["skills"].keys()), set(subset))
        self.assertEqual(ag["personas"], [])

    def test_cross_root_and_dangling_symlinks_rejected(self):
        outside = self.tmp / "outside-secret.md"
        outside.write_text("SECRET", encoding="utf-8")
        evil_dir = self.project / ".agents" / "skills" / "debugging-and-error-recovery"
        evil_dir.mkdir(parents=True)
        (evil_dir / "SKILL.md").symlink_to(outside)

        dangling_dir = self.project / ".agents" / "skills" / "code-simplification"
        dangling_dir.mkdir(parents=True)
        (dangling_dir / "SKILL.md").symlink_to(self.tmp / "does-not-exist.md")

        ag = sibling_plugins.detect_agent_skills(self.project, "agy")
        self.assertNotIn("debugging-and-error-recovery", ag["skills"])
        self.assertNotIn("code-simplification", ag["skills"])

    def test_oversized_mcp_config_degrades_safely(self):
        big = self.agy / "mcp_config.json"
        pad = " " * (sibling_plugins.MAX_HOST_CONFIG_BYTES + 1024)
        big.write_text('{"mcpServers":{"chrome-devtools":{"command":"npx"}}}' + pad, encoding="utf-8")
        mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
        self.assertEqual(mcps, {})
        self.assertTrue(any("unreadable:mcp_config.json" in d for d in diags))

    def test_host_config_over_64kib_reads_and_over_512kib_degrades(self):
        skills_root = self.claude / "plugins" / "cache" / "addy-agent-skills" / "agent-skills" / "0.6.19"
        delegate_root = self.claude / "plugins" / "cache" / "delegate-marketplace" / "delegate" / "0.18.0"
        self.populate_skills(skills_root)
        self.write_json(skills_root / ".claude-plugin" / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        self.write_json(delegate_root / ".claude-plugin" / "plugin.json", {"name": "delegate", "version": "0.18.0"})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "version": 2,
            "plugins": {
                "agent-skills@addy-agent-skills": [{"installPath": str(skills_root), "version": "0.6.19"}],
                "delegate@delegate-marketplace": [{"installPath": str(delegate_root), "version": "0.18.0"}],
            },
        })

        large_settings = {
            "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "x" * 70000}]}]},
            "enabledPlugins": {"agent-skills@addy-agent-skills": True, "delegate@delegate-marketplace": True},
        }
        self.write_json(self.claude / "settings.json", large_settings)
        self.assertGreater(
            (self.claude / "settings.json").stat().st_size,
            sibling_plugins.MAX_CONFIG_BYTES,
        )

        cl = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertTrue(cl["installed"])
        self.assertEqual(cl["version"], "0.6.19")
        self.assertEqual(cl["diagnostics"], [])
        self.assertTrue(sibling_plugins.detect_companions(self.project, "claude")["delegate"])

        self.write_json(self.claude / ".claude.json", {
            "padding": "p" * 70000,
            "mcpServers": {"context7": {"url": "https://mcp.context7.com/mcp"}},
        })
        cl_mcps, cl_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(cl_mcps.get("context7"), "configured")
        self.assertEqual(cl_diags, [])

        (self.codex / "config.toml").write_text(
            f'# {"p" * 70000}\n[mcp_servers.context7]\nurl = "https://mcp.context7.com/mcp"\n',
            encoding="utf-8",
        )
        cx_mcps, cx_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(cx_mcps.get("context7"), "configured")
        self.assertEqual(cx_diags, [])

        (self.claude / "settings.json").write_text(
            json.dumps(large_settings) + (" " * sibling_plugins.MAX_HOST_CONFIG_BYTES),
            encoding="utf-8",
        )
        over = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertIn("unreadable:settings.json", over["diagnostics"])

    def test_mcp_three_states_and_scope_precedence(self):
        # AGY: plugin enables chrome_devtools -> global configures context7 -> project disables chrome-devtools
        plug = self.agy / "plugins" / "chrome-devtools-plugin"
        self.write_json(plug / "plugin.json", {"name": "chrome-devtools-plugin", "version": "1.0.0"})
        self.write_json(plug / "mcp_config.json", {"mcpServers": {"chrome_devtools": {"command": "npx"}}})
        self.write_json(self.agy / "mcp_config.json", {
            "mcpServers": {
                "context7": {"serverUrl": "https://mcp.context7.com/mcp"},
                "broken_mcp": {},
            }
        })
        self.write_json(self.project / ".agents" / "mcp_config.json", {
            "mcpServers": {"chrome-devtools": {"command": "npx", "disabled": True}}
        })
        mcps = sibling_plugins.detect_mcp_servers(self.project, "agy")
        self.assertEqual(mcps["chrome-devtools"], "disabled")
        self.assertEqual(mcps["context7"], "configured")
        self.assertEqual(mcps["broken-mcp"], "unknown")

    def test_codex_mcp_and_bundled_companions(self):
        (self.codex / "config.toml").write_text(
            '[plugins."browser@openai-bundled"]\nenabled = true\n\n'
            '[mcp_servers.chrome_devtools]\ncommand = "npx"\n\n'
            '[mcp_servers.context7]\nurl = "https://mcp.context7.com/mcp"\nenabled = false\n',
            encoding="utf-8",
        )
        mcps = sibling_plugins.detect_mcp_servers(self.project, "codex")
        self.assertEqual(mcps["chrome-devtools"], "configured")
        self.assertEqual(mcps["context7"], "disabled")
        comps = sibling_plugins.detect_companions(self.project, "codex")
        self.assertTrue(comps["codex-browser"])

    def test_sanitize_path_strips_control_chars_and_backticks(self):
        dirty = "/tmp/a`b\nc\x00d"
        self.assertEqual(skill_router.sanitize_path(dirty), "/tmp/a b c d")


class GoldenSpotRoutingTests(HostFixture):
    POSITIVE_CASES = [
        ("单测报错了，帮忙定位根因并修掉", "debugging-and-error-recovery"),
        ("Can you debug the root cause of this crash and stack trace?", "debugging-and-error-recovery"),
        ("页面白屏了，帮我看下控制台 console 报错和 network 接口返回", "browser-testing-with-devtools"),
        ("Inspect the DOM layout and devtools network tab for the failing page", "browser-testing-with-devtools"),
        ("用 TDD 红绿重构流程写结算逻辑单测", "test-driven-development"),
        ("请用TDD实现结算逻辑", "test-driven-development"),
        ("用 TDD 红绿重构的方式为结算逻辑先写单元测试", "test-driven-development"),
        ("给登录认证接口做一次安全审计，排查注入和越权漏洞", "security-and-hardening"),
        ("排查这个接口有没有越权访问和权限绕过漏洞", "security-and-hardening"),
        ("检查 OAuth 鉴权和令牌校验有没有安全风险", "security-and-hardening"),
        ("扫描代码里有没有硬编码密钥或 SQL 注入漏洞", "security-and-hardening"),
        ("这页首屏 LCP 太慢了，排查下性能瓶颈并优化", "performance-optimization"),
        ("帮我做一次无障碍审计，检查 WCAG 2.2 AA 规范", "accessibility-engineering"),
        ("请用无障碍审计检查这个弹窗", "accessibility-engineering"),
        ("Run an accessibility audit for our checkout form", "accessibility-engineering"),
        ("Audit this modal for WCAG 2.2 AA accessibility and screen reader issues", "accessibility-engineering"),
        ("这段 5 层嵌套的逻辑太绕了，帮我重构简化降低复杂度", "code-simplification"),
        ("帮我在 PR 合入前做一次全面的 code review 把把关", "code-review-and-quality"),
        ("帮我开发一个支持键盘交互的响应式抽屉组件 UI", "frontend-ui-engineering"),
        ("开发一个响应式组件UI", "frontend-ui-engineering"),
        ("请排查并解释一下为什么白屏", "browser-testing-with-devtools"),
        ("请帮我设计这套订单模块的 REST API 接口契约和边界", "api-and-interface-design"),
        ("按 React 19 官方文档核对一下最新 API 签名写法", "source-driven-development"),
        ("帮我把这些脏工作区的改动拆成几个干净的 atomic commit", "git-workflow-and-versioning"),
        ("需求还有些模糊，先用需求拷问一问一答梳理清楚边界", "interview-me"),
        ("我有个新架构方案的想法，帮我发散对比再收敛压测一下", "idea-refine"),
        ("这个并发锁的设计很关键，找个新视角对抗式交叉验证关键假设", "doubt-driven-development"),
        ("优化一下项目 AGENTS.md 上下文配置，减少 prompt bloat", "context-engineering"),
        ("帮我配置 GitHub Actions CI/CD 流水线和质量门禁", "ci-cd-and-automation"),
        ("配置CI/CD流水线", "ci-cd-and-automation"),
        ("旧接口要下线，需要一份无停机数据迁移方案（expand/contract）", "deprecation-and-migration"),
        ("写一份 ADR 架构决策记录并核对是否出现文档漂移", "documentation-and-adrs"),
        ("给支付服务接入结构化日志、RED metrics 指标和链路追踪告警", "observability-and-instrumentation"),
    ]

    NEGATIVE_CASES = [
        "你好",
        "继续",
        "批准",
        "同意",
        "ok",
        "thanks",
        "什么是 TDD？",
        "解释一下 WCAG 2.2 AA",
        "解释一下无障碍审计",
        "能解释一下无障碍审计吗？",
        "请简单解释一下无障碍审计",
        "请用一句话解释一下无障碍审计",
        "请先简单解释一下无障碍审计",
        "Please explain WCAG 2.2 AA",
        "Please briefly explain an accessibility audit.",
        "Could you please briefly explain what an accessibility audit is?",
        "configure ci/cdCache",
        "Could you give me a brief explanation of an accessibility audit?",
        "check xssCache",
        "Build a guide.",
        "Write an address book",
        "Check random options",
        "What's an accessibility audit?",
        "How does red-green-refactor work?",
        "Commit noted.",
        "XSS",
        "ADR",
        "介绍一下 browser devtools",
        "what is api design?",
        "把按钮文案改成确认",
        "重命名这个局部变量名",
        "修一下这个小 bug 的 typo 错别字",
        "检查一下审批授权和长期授权文档",
        "评估本仓的权限边界和自动合并规则",
        "排查 --skip-check 参数在权限边界说明里的写法",
        "检查一下这个依赖注入和阶段注入的改动是否安全",
    ]

    def test_golden_samples_precision_and_zero_false_positives(self):
        self.install_agent_skills("agy")
        self.write_json(self.agy / "mcp_config.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        env_snapshot = skill_router.probe_environment(self.project, "agy")
        skill_router.route_spot("单测报错", "agy", env_snapshot, catalog, profiles)

        for prompt, expected_skill in self.POSITIVE_CASES:
            with self.subTest(positive=prompt):
                t0 = time.process_time()
                res = skill_router.route_spot(prompt, "agy", env_snapshot, catalog, profiles)
                elapsed_ms = (time.process_time() - t0) * 1000
                all_hit = set(res["matched"]) | set(res["degraded"])
                self.assertIn(expected_skill, all_hit, f"missed {expected_skill} for {prompt!r}: {res}")
                self.assertLessEqual(len(all_hit), 2)
                self.assertLess(elapsed_ms, 30.0)
                self.assertIn("<!-- sg-spot:", res["marker"])
                for p_only in PIPELINE_ONLY:
                    self.assertNotIn(p_only, all_hit)

        for prompt in self.NEGATIVE_CASES:
            with self.subTest(negative=prompt):
                t0 = time.process_time()
                res = skill_router.route_spot(prompt, "agy", env_snapshot, catalog, profiles)
                elapsed_ms = (time.process_time() - t0) * 1000
                self.assertEqual(res["text"], "", f"false positive for {prompt!r}: {res}")
                self.assertLess(elapsed_ms, 15.0)

    def test_uninstalled_agent_skills_degrades_silently(self):
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        env_snapshot = skill_router.probe_environment(self.project, "claude")
        res = skill_router.route_spot("单测报错了，定位根因", "claude", env_snapshot, catalog, profiles)
        self.assertEqual(res["text"], "")

    def test_browser_mcp_degradation_differs_by_host(self):
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        prompt = "页面白屏了，帮我排查控制台报错和 network 请求"
        for host, expected_phrase in (
            ("agy", "原生 `browser` 子代理"),
            ("codex", "Codex 内置浏览器"),
            ("claude", "暂无法直接操作浏览器 DevTools"),
        ):
            with self.subTest(host=host):
                self.install_agent_skills(host)
                env_snapshot = skill_router.probe_environment(self.project, host)
                res = skill_router.route_spot(prompt, host, env_snapshot, catalog, profiles)
                self.assertEqual(res["degraded"], ["browser-testing-with-devtools"])
                self.assertIn(expected_phrase, res["text"])

        # Configured MCP produces conditional note instead of fallback
        self.write_json(self.agy / "mcp_config.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        env_agy = skill_router.probe_environment(self.project, "agy")
        res_ok = skill_router.route_spot(prompt, "agy", env_agy, catalog, profiles)
        self.assertEqual(res_ok["matched"], ["browser-testing-with-devtools"])
        self.assertIn("已配置 `chrome-devtools` MCP", res_ok["text"])

    def test_cooldown_and_exclude_filtering(self):
        self.install_agent_skills("claude")
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        env_snapshot = skill_router.probe_environment(self.project, "claude")
        res = skill_router.route_spot(
            "单测报错了，定位根因",
            "claude",
            env_snapshot,
            catalog,
            profiles,
            cooldown_ids={"debugging-and-error-recovery"},
        )
        self.assertEqual(res["text"], "")

        res_ex = skill_router.route_spot(
            "用 TDD 写单元测试并定位报错根因",
            "claude",
            env_snapshot,
            catalog,
            profiles,
            exclude_ids={"debugging-and-error-recovery"},
        )
        self.assertNotIn("debugging-and-error-recovery", res_ex["matched"])
        self.assertIn("test-driven-development", res_ex["matched"])

    def test_cli_spot_single_match_skip_probe_and_latency(self):
        self.install_agent_skills("claude")
        with mock.patch.object(skill_router, "probe_environment") as mock_probe, \
             mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()):
            rc = skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--prompt", "单测报错了，帮忙定位根因并修掉",
                "--cooldown", "debugging-and-error-recovery", "--json",
            ])
            self.assertEqual(rc, 0)
            mock_probe.assert_not_called()

        with mock.patch.object(skill_router, "match_spot_candidates", wraps=skill_router.match_spot_candidates) as spy_match, \
             mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()) as out:
            skill_router.match_spot_candidates("单测报错了，帮忙定位根因并修掉", *skill_router.load_registry(PLUGIN_ROOT)[:1])
            spy_match.reset_mock()
            t0 = time.process_time()
            rc = skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--prompt", "单测报错了，帮忙定位根因并修掉", "--json",
            ])
            elapsed_ms = (time.process_time() - t0) * 1000
            self.assertEqual(rc, 0)
            self.assertEqual(spy_match.call_count, 1)
            self.assertLess(elapsed_ms, 30.0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["matched"], ["debugging-and-error-recovery"])

    def test_cli_spot_hook_mode_dedup_cooldown_and_project_config(self):
        self.install_agent_skills("claude")
        tr = self.tmp / "spot-tr.jsonl"
        tr.write_text("", encoding="utf-8")

        import io
        # 1. Non-matching prompt skips probe_environment and emits nothing
        with mock.patch.object(skill_router, "probe_environment") as mock_probe, \
             mock.patch("os.isatty", return_value=False), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            sc = skill_router._load_session_context()
            with mock.patch.object(sc, "read_hook_input", return_value='{"prompt":"你好"}'):
                rc = skill_router.main([
                    "spot", "--project", str(self.project), "--host", "claude",
                    "--hook-input", "--hook-output", "--lang", "zh-CN",
                ])
            self.assertEqual(rc, 0)
            self.assertEqual(out.getvalue(), "")
            mock_probe.assert_not_called()

        # 2. Matching prompt wraps Claude hookSpecificOutput and honors SG_STAGE_TEXT dedup
        sc = skill_router._load_session_context()
        hook_json = json.dumps({
            "prompt": "按 tdd 写单测并排查单测报错定位根因",
            "transcript_path": str(tr),
        }, ensure_ascii=False)
        with mock.patch.dict(os.environ, {"SG_STAGE_TEXT": "- Skill：`test-driven-development`"}, clear=False), \
             mock.patch("os.isatty", return_value=False), \
             mock.patch.object(sc, "read_hook_input", return_value=hook_json), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--hook-input", "--hook-output", "--lang", "zh-CN",
            ])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            ctx = payload["hookSpecificOutput"]["additionalContext"]
            self.assertIn("<!-- sg-spot: debugging-and-error-recovery -->", ctx)
            self.assertNotIn("test-driven-development", ctx)

        # 3. Writing the injected context into transcript activates cooldown on next call
        tr.write_text(json.dumps({
            "type": "attachment",
            "attachment": {"type": "hook_additional_context", "content": [ctx]},
        }) + "\n", encoding="utf-8")
        with mock.patch("os.isatty", return_value=False), \
             mock.patch.object(sc, "read_hook_input", return_value=json.dumps({
                 "prompt": "单测报错定位根因",
                 "transcript_path": str(tr),
             }, ensure_ascii=False)), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--hook-input", "--hook-output", "--lang", "zh-CN",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(out.getvalue(), "")

        # 4. English quiet-injection deduplicates previous full Pipeline skill only when state code matches
        tr_en = self.tmp / "spot-tr-en.jsonl"
        tr_en.write_text(json.dumps({
            "type": "attachment",
            "attachment": {
                "type": "hook_additional_context",
                "content": ["## spec-guard local workflow\nCurrent stage: **BUILDING**\n- Skill: `test-driven-development`\n<!-- spec-guard-state: aabbccdd -->"],
            },
        }) + "\n", encoding="utf-8")
        quiet_match = "spec-guard: BUILDING · `a` · 1 unchecked (unchanged; see the earlier phase hint for details) <!-- spec-guard-state: aabbccdd -->"
        quiet_mismatch = "spec-guard: BUILDING · `a` · 1 unchecked (unchanged; see the earlier phase hint for details) <!-- spec-guard-state: 11223344 -->"
        for stage_line, expect_tdd in ((quiet_match, False), (quiet_mismatch, True)):
            with mock.patch.dict(os.environ, {"SG_STAGE_TEXT": stage_line}, clear=False), \
                 mock.patch("os.isatty", return_value=False), \
                 mock.patch.object(sc, "read_hook_input", return_value=json.dumps({
                     "prompt": "Write unit tests with TDD and debug the root cause of this crash and stack trace",
                     "transcript_path": str(tr_en),
                 })), \
                 mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                rc = skill_router.main([
                    "spot", "--project", str(self.project), "--host", "claude",
                    "--hook-input", "--hook-output", "--lang", "en",
                ])
                self.assertEqual(rc, 0)
                ctx_en = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
                if expect_tdd:
                    self.assertIn("test-driven-development", ctx_en)
                else:
                    self.assertNotIn("test-driven-development", ctx_en)

        # 5. .agent/config.json skillBridge="off" short-circuits before probe_environment
        (self.project / ".agent").mkdir(parents=True, exist_ok=True)
        (self.project / ".agent" / "config.json").write_text('{"version":1,"skillBridge":"off"}', encoding="utf-8")
        with mock.patch.object(skill_router, "probe_environment") as mock_probe, \
             mock.patch("os.isatty", return_value=False), \
             mock.patch.object(sc, "read_hook_input", return_value='{"prompt":"单测报错定位根因"}'), \
             mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--hook-input", "--hook-output", "--lang", "zh-CN",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(out.getvalue(), "")
            mock_probe.assert_not_called()


class PipelineAndDoctorTests(HostFixture):
    def test_pipeline_positions_and_missing_fallback(self):
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        # Missing agent-skills degrades gracefully
        env_empty = skill_router.probe_environment(self.project, "agy")
        res_missing = skill_router.route_pipeline("build", "agy", env_empty, catalog, profiles)
        self.assertEqual(res_missing["skills"], [])
        self.assertIn("没有现成的 skill", res_missing["line"])

        # Installed on AGY with delegate
        self.install_agent_skills("agy")
        delegate_dir = self.agy / "plugins" / "delegate"
        self.write_json(delegate_dir / "plugin.json", {"name": "delegate", "version": "0.18.0"})
        env_full = skill_router.probe_environment(self.project, "agy")

        rf = skill_router.route_pipeline("review-first", "agy", env_full, catalog, profiles)
        self.assertIn("delegate:review", rf["line"])

        cf = skill_router.route_pipeline("confirm", "agy", env_full, catalog, profiles)
        self.assertIn("/grill-me", cf["line"])
        self.assertIn("spec-driven-development", cf["skills"])

    def test_doctor_json_and_cold_start_no_pycache(self):
        self.install_agent_skills("claude", subset := ("debugging-and-error-recovery", "test-driven-development"))
        pycache_dir = HERE / "__pycache__"
        existed_before = pycache_dir.exists()
        before_files = sorted(p.name for p in pycache_dir.iterdir()) if existed_before else []

        cmd = [
            sys.executable, "-B", str(HERE / "skill_router.py"),
            "doctor", "--project", str(self.project), "--host", "claude", "--json",
        ]
        done = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        data = json.loads(done.stdout)
        self.assertEqual(data["schemaVersion"], 1)
        self.assertEqual(data["host"], "claude")
        self.assertEqual(data["agentSkills"]["count"], len(subset))
        self.assertEqual(data["summary"]["catalogTotal"], 26)
        self.assertEqual(data["summary"]["ready"], 2)
        self.assertEqual(data["summary"]["skipped"], 1)

        after_files = sorted(p.name for p in pycache_dir.iterdir()) if pycache_dir.exists() else []
        self.assertEqual(before_files, after_files)

        # Verify --lang zh-CN vs --lang en text doctor outputs
        zh_done = subprocess.run(
            [sys.executable, "-B", str(HERE / "skill_router.py"),
             "doctor", "--project", str(self.project), "--host", "claude", "--lang", "zh-CN"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(zh_done.returncode, 0, zh_done.stderr)
        self.assertIn("诊断（宿主：claude）", zh_done.stdout)
        en_done = subprocess.run(
            [sys.executable, "-B", str(HERE / "skill_router.py"),
             "doctor", "--project", str(self.project), "--host", "claude", "--lang", "en"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(en_done.returncode, 0, en_done.stderr)
        self.assertIn("spec-guard skill-bridge doctor (claude)", en_done.stdout)

    def _extract_bash_block_bytes(self, md_path: Path) -> bytes:
        raw = md_path.read_bytes()
        m = re.search(rb"```bash\n(.*?)\n```", raw, re.S)
        self.assertIsNotNone(m, f"missing bash block in {md_path}")
        return m.group(1)

    def _extract_bash_block(self, md_path: Path) -> str:
        return self._extract_bash_block_bytes(md_path).decode("utf-8")

    def _copy_minimal_plugin(self, dest: Path) -> None:
        for rel in ("hooks", "registry"):
            shutil.copytree(PLUGIN_ROOT / rel, dest / rel, ignore=shutil.ignore_patterns("__pycache__"))

    def test_entry_scripts_locate_without_subprocesses_and_default_agy(self):
        fake_bin = self.tmp / "only-python-bin"
        fake_bin.mkdir(parents=True)
        (fake_bin / "python3").symlink_to(sys.executable)
        sentinel_log = self.tmp / "forbidden-external-cmd.log"
        for tool_name in ("git", "codex"):
            trap = fake_bin / tool_name
            trap.write_text(f'#!/bin/sh\necho "{tool_name} called" >> "{sentinel_log}"\nexit 99\n', encoding="utf-8")
            trap.chmod(0o755)
        minimal_path = str(fake_bin)

        # Case 1: AGY default ~/.gemini/config/plugins/spec-guard WITHOUT ANTIGRAVITY_CONFIG_DIR or PLUGIN_ROOT
        fake_home = self.tmp / "fake-home"
        agy_sg = fake_home / ".gemini" / "config" / "plugins" / "spec-guard"
        self._copy_minimal_plugin(agy_sg)
        self.write_json(agy_sg / "plugin.json", {"name": "spec-guard", "version": "0.52.2"})
        skill_bytes = self._extract_bash_block_bytes(PLUGIN_ROOT / "skills" / "skill-bridge" / "SKILL.md")
        cmd_bytes = self._extract_bash_block_bytes(PLUGIN_ROOT / "commands" / "skill-bridge.md")
        self.assertNotIn(b"$ARGUMENTS", cmd_bytes)
        self.assertEqual(cmd_bytes, skill_bytes)
        skill_sh = skill_bytes.decode("utf-8")
        raw_cmd_sh = cmd_bytes.decode("utf-8")
        skill_sh = skill_sh.replace(
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT"',
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT" --json',
        )
        clean_env_agy = {
            "HOME": str(fake_home),
            "PATH": minimal_path,
            "AGENTS_SKILLS_DIR": str(self.agents_skills),
        }
        done_agy = subprocess.run(
            ["/bin/bash", "-c", skill_sh],
            cwd=str(self.project),
            env=clean_env_agy,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_agy.returncode, 0, done_agy.stderr)
        agy_report = json.loads(done_agy.stdout)
        self.assertEqual(agy_report["host"], "agy")

        # Case 2: commands/skill-bridge.md on Claude with project_link follow and missing CLAUDE_PROJECT_DIR
        session_dir = self.tmp / "linked-session"
        linked_proj = self.tmp / "linked-target-proj"
        session_dir.mkdir(parents=True)
        linked_proj.mkdir(parents=True)
        (linked_proj / "AGENTS.md").write_text(
            "<!-- BEGIN:spec-guard-codex-convention -->\n<!-- END:spec-guard-codex-convention -->\n",
            encoding="utf-8",
        )
        self.write_json(session_dir / ".agent" / "spec-guard-link.json", {"version": 1, "project": str(linked_proj)})
        cmd_sh = raw_cmd_sh.replace("${CLAUDE_PLUGIN_ROOT}", str(PLUGIN_ROOT)).replace(
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT"',
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT" --json',
        )
        done_cmd = subprocess.run(
            ["/bin/bash", "-c", cmd_sh],
            cwd=str(session_dir),
            env={"HOME": str(fake_home), "PATH": minimal_path, "CLAUDE_CONFIG_DIR": str(self.claude)},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_cmd.returncode, 0, done_cmd.stderr)
        self.assertIn("本次操作的是被指向的项目", done_cmd.stderr)
        cmd_report = json.loads(done_cmd.stdout)
        self.assertEqual(cmd_report["host"], "claude")
        self.assertEqual(Path(cmd_report["project"]).resolve(), linked_proj.resolve())

        # Case 3: SKILL.md & command on Codex with Unicode-escaped market "\u006cocal", multiline [nested], [[other]]
        codex_sg = fake_home / ".codex" / "plugins" / "cache" / "local" / "spec-guard" / "1.0.0"
        self._copy_minimal_plugin(codex_sg)
        # Also create 9.0.0 symlink pointing back to parent (cache dir) -> must be ignored in favor of 1.0.0
        (codex_sg.parent / "9.0.0").symlink_to(codex_sg.parent)
        (fake_home / ".codex" / "config.toml").write_text(
            '["plugins"."spec-guard@\\u006cocal"]\n'
            'desc = """line1 \\\n'
            '   line2""""\n'
            "lit = '''raw'''''\n"
            '"a=b" = "val"\n'
            "tags = [\n"
            '  "[nested]",\n'
            "]\n"
            "'enabled' = true\n"
            "[[other_list]]\n"
            "enabled = false\n",
            encoding="utf-8",
        )
        done_cx = subprocess.run(
            ["/bin/bash", "-c", skill_sh],
            cwd=str(self.project),
            env={"HOME": str(fake_home), "PATH": minimal_path},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_cx.returncode, 0, done_cx.stderr)
        self.assertEqual(json.loads(done_cx.stdout)["host"], "codex")

        # Also test commands/skill-bridge.md with the same multiline [nested] + backslash + Unicode-escaped TOML and no preset ROOT
        claude_unsub_sh = raw_cmd_sh.replace('ROOT="${CLAUDE_PLUGIN_ROOT}"', 'ROOT=""').replace(
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT"',
            'python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT" --json',
        )
        done_cx_cmd = subprocess.run(
            ["/bin/bash", "-c", claude_unsub_sh],
            cwd=str(self.project),
            env={"HOME": str(fake_home), "PATH": minimal_path},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_cx_cmd.returncode, 0, done_cx_cmd.stderr)
        self.assertEqual(json.loads(done_cx_cmd.stdout)["host"], "codex")

        # Case 3b: Claude commands/skill-bridge.md WITHOUT pre-substituted ${CLAUDE_PLUGIN_ROOT}, skipping stale & 2-hook-only leftovers
        claude_unsub_home = self.tmp / "claude-unsub-home"
        stale_empty_sg = self.tmp / "stale-empty-sg"
        stale_empty_sg.mkdir(parents=True)
        two_hook_only = self.tmp / "two-hook-only-sg"
        (two_hook_only / "hooks").mkdir(parents=True)
        shutil.copy2(PLUGIN_ROOT / "hooks" / "skill_router.py", two_hook_only / "hooks" / "skill_router.py")
        shutil.copy2(PLUGIN_ROOT / "hooks" / "project_link.py", two_hook_only / "hooks" / "project_link.py")
        valid_sg = claude_unsub_home / "installed-sg"
        self._copy_minimal_plugin(valid_sg)
        self.write_json(claude_unsub_home / ".claude" / "plugins" / "installed_plugins.json", {
            "plugins": {"spec-guard@m": [
                {"scope": "user", "installPath": str(stale_empty_sg)},
                {"scope": "user", "installPath": str(two_hook_only)},
                {"scope": "user", "installPath": str(valid_sg)},
            ]},
        })
        self.write_json(claude_unsub_home / ".claude" / "settings.json", {"enabledPlugins": {"spec-guard@m": True}})
        done_cl_rec = subprocess.run(
            ["/bin/bash", "-c", claude_unsub_sh],
            cwd=str(self.project),
            env={"HOME": str(claude_unsub_home), "PATH": minimal_path},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_cl_rec.returncode, 0, done_cl_rec.stderr)
        self.assertEqual(json.loads(done_cl_rec.stdout)["host"], "claude")

        # Claude linked worktree enabled ONLY in main checkout .claude/settings.local.json (no preset ROOT)
        wt_home = self.tmp / "wt-claude-home"
        wt_sg = wt_home / "installed-sg"
        self._copy_minimal_plugin(wt_sg)
        self.write_json(wt_home / ".claude" / "plugins" / "installed_plugins.json", {
            "plugins": {"spec-guard@m": [{"scope": "user", "installPath": str(wt_sg)}]},
        })
        wt_main = self.tmp / "wt-main-checkout"
        wt_proj = self.tmp / "wt-linked-proj"
        wt_gd = wt_main / ".git" / "worktrees" / "wt1"
        wt_gd.mkdir(parents=True)
        wt_proj.mkdir(parents=True)
        (wt_gd / "commondir").write_text("../..\n", encoding="utf-8")
        (wt_proj / ".git").write_text(f"gitdir: {wt_gd}\n", encoding="utf-8")
        self.write_json(wt_main / ".claude" / "settings.local.json", {"enabledPlugins": {"spec-guard@m": True}})
        for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
            r_wt = subprocess.run(
                ["/bin/bash", "-c", scr],
                cwd=str(wt_proj),
                env={"HOME": str(wt_home), "PATH": minimal_path},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_wt.returncode, 0, (lbl, r_wt.stderr))
            self.assertEqual(json.loads(r_wt.stdout)["host"], "claude", lbl)

        # CLI rejects shell-like / unknown arguments directly with exit code 2 without subprocesses
        done_bad_cli = subprocess.run(
            [sys.executable, "-B", str(HERE / "skill_router.py"),
             "doctor", "--project", str(self.project), "--host", "claude", "--json; touch /tmp/x"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(done_bad_cli.returncode, 2)

        # Entrypoints reject project .claude symlink & main-checkout .claude symlink pointing inside checkout
        sym_home = self.tmp / "sym-claude-home"
        sym_sg = sym_home / "installed-sg"
        self._copy_minimal_plugin(sym_sg)
        self.write_json(sym_home / ".claude" / "plugins" / "installed_plugins.json", {
            "plugins": {"spec-guard@m": [{"scope": "user", "installPath": str(sym_sg)}]},
        })
        sym_proj = self.tmp / "sym-proj"
        self.write_json(sym_proj / "other" / "settings.json", {"enabledPlugins": {"spec-guard@m": True}})
        (sym_proj / ".claude").symlink_to(sym_proj / "other")
        for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
            r_sym = subprocess.run(
                ["/bin/bash", "-c", scr],
                cwd=str(sym_proj),
                env={"HOME": str(sym_home), "PATH": minimal_path},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_sym.returncode, 2, ("proj_claude_symlink", lbl))
        wt_sym_main = self.tmp / "wt-sym-main"
        wt_sym_proj = self.tmp / "wt-sym-proj"
        wt_sym_gd = wt_sym_main / ".git" / "worktrees" / "wt1"
        wt_sym_gd.mkdir(parents=True)
        wt_sym_proj.mkdir(parents=True)
        (wt_sym_gd / "commondir").write_text("../..\n", encoding="utf-8")
        (wt_sym_proj / ".git").write_text(f"gitdir: {wt_sym_gd}\n", encoding="utf-8")
        self.write_json(wt_sym_main / "other" / "settings.local.json", {"enabledPlugins": {"spec-guard@m": True}})
        (wt_sym_main / ".claude").symlink_to(wt_sym_main / "other")
        for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
            r_wsym = subprocess.run(
                ["/bin/bash", "-c", scr],
                cwd=str(wt_sym_proj),
                env={"HOME": str(sym_home), "PATH": minimal_path},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_wsym.returncode, 2, ("wt_main_claude_symlink", lbl))

        # Entrypoints reject broken Codex TOML even when syntax error is outside [plugins.*]
        bad_cx_home = self.tmp / "bad-toml-entry-home"
        bad_cx_sg = bad_cx_home / ".codex" / "plugins" / "cache" / "local" / "spec-guard" / "1.0.0"
        self._copy_minimal_plugin(bad_cx_sg)
        (bad_cx_home / ".codex" / "config.toml").write_text(
            '[plugins."spec-guard@local"]\nenabled = true\n[other]\nbroken =\n',
            encoding="utf-8",
        )
        for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
            r_bt = subprocess.run(
                ["/bin/bash", "-c", scr],
                cwd=str(self.project),
                env={"HOME": str(bad_cx_home), "PATH": minimal_path},
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(r_bt.returncode, 2, ("broken_toml_entry", lbl))

        # Parametrized 5-level Codex hierarchy with FULL valid payload subtrees underneath each level (equal_parent vs escape)
        for bad_level in ("plugins", "cache", "market", "spec-guard", "version"):
            for mode in ("equal_parent", "escape"):
                lvl_home = self.tmp / f"codex-full-{bad_level}-{mode}"
                codex_root = lvl_home / ".codex"
                codex_root.mkdir(parents=True)
                (codex_root / "config.toml").write_text('[plugins."spec-guard@m"]\nenabled = true\n', encoding="utf-8")
                outside_lv = self.tmp / f"outside-lv-{bad_level}-{mode}"
                p_dir = codex_root / "plugins"
                c_dir = p_dir / "cache"
                m_dir = c_dir / "m"
                sg_dir = m_dir / "spec-guard"
                v_dir = sg_dir / "1.0.0"

                if bad_level == "plugins":
                    target = codex_root if mode == "equal_parent" else outside_lv
                    self._copy_minimal_plugin(target / "cache" / "m" / "spec-guard" / "1.0.0")
                    self._copy_minimal_plugin(target / "cache" / "m" / "agent-skills" / "1.0.0")
                    self.populate_skills(target / "cache" / "m" / "agent-skills" / "1.0.0", ("debugging-and-error-recovery",))
                    p_dir.symlink_to(target)
                elif bad_level == "cache":
                    p_dir.mkdir(parents=True)
                    target = p_dir if mode == "equal_parent" else outside_lv
                    self._copy_minimal_plugin(target / "m" / "spec-guard" / "1.0.0")
                    self.populate_skills(target / "m" / "agent-skills" / "1.0.0", ("debugging-and-error-recovery",))
                    c_dir.symlink_to(target)
                elif bad_level == "market":
                    c_dir.mkdir(parents=True)
                    target = c_dir if mode == "equal_parent" else outside_lv
                    self._copy_minimal_plugin(target / "spec-guard" / "1.0.0")
                    self.populate_skills(target / "agent-skills" / "1.0.0", ("debugging-and-error-recovery",))
                    m_dir.symlink_to(target)
                elif bad_level == "spec-guard":
                    m_dir.mkdir(parents=True)
                    target = m_dir if mode == "equal_parent" else outside_lv
                    self._copy_minimal_plugin(target / "1.0.0")
                    sg_dir.symlink_to(target)
                else:
                    sg_dir.mkdir(parents=True)
                    target = sg_dir if mode == "equal_parent" else outside_lv
                    self._copy_minimal_plugin(target)
                    v_dir.symlink_to(target)

                # Both entrypoints reject all 5 levels (both equal_parent and escape)
                for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
                    r = subprocess.run(
                        ["/bin/bash", "-c", scr],
                        cwd=str(self.project),
                        env={"HOME": str(lvl_home), "PATH": minimal_path},
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(r.returncode, 2, (bad_level, mode, lbl))
                # Shared probe also rejects for plugins/cache/market (where agent-skills subtree exists)
                if bad_level in ("plugins", "cache", "market"):
                    with mock.patch.dict(os.environ, {"CODEX_HOME": str(codex_root)}):
                        (codex_root / "config.toml").write_text('[plugins."agent-skills@m"]\nenabled = true\n', encoding="utf-8")
                        self.assertFalse(sibling_plugins.detect_agent_skills(self.project, "codex")["installed"], (bad_level, mode))

        # AGY 2-level strict_child boundary check with full spec-guard subdir inside plugins == home
        for agy_bad in ("plugins_eq_home", "entry_eq_plugins"):
            ah = self.tmp / f"agy-full-{agy_bad}"
            (ah / ".gemini" / "config").mkdir(parents=True)
            cfg_root = ah / ".gemini" / "config"
            if agy_bad == "plugins_eq_home":
                self._copy_minimal_plugin(cfg_root / "spec-guard")
                self.write_json(cfg_root / "spec-guard" / "plugin.json", {"name": "spec-guard", "version": "0.52.2"})
                self._copy_minimal_plugin(cfg_root)
                self.write_json(cfg_root / "plugin.json", {"name": "spec-guard", "version": "0.52.2"})
                (cfg_root / "plugins").symlink_to(cfg_root)
            else:
                self._copy_minimal_plugin(cfg_root / "plugins")
                self.write_json(cfg_root / "plugins" / "plugin.json", {"name": "spec-guard", "version": "0.52.2"})
                (cfg_root / "plugins" / "spec-guard").symlink_to(cfg_root / "plugins")
            for lbl, scr in (("skill", skill_sh), ("command", claude_unsub_sh)):
                r = subprocess.run(
                    ["/bin/bash", "-c", scr],
                    cwd=str(self.project),
                    env={"HOME": str(ah), "PATH": minimal_path},
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(r.returncode, 2, (agy_bad, lbl))

        # Case 4: No host records installed anywhere -> clean exit 2 with locate diagnostic (not missing ROOT=auto)
        empty_home = self.tmp / "empty-home"
        empty_home.mkdir(parents=True)
        done_missing = subprocess.run(
            ["/bin/bash", "-c", skill_sh],
            cwd=str(self.project),
            env={"HOME": str(empty_home), "PATH": minimal_path},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(done_missing.returncode, 2)
        self.assertIn("无法定位插件根目录", done_missing.stderr)
        self.assertNotIn("插件根目录不存在", done_missing.stderr)

        # Case 5: Codex cache 1 valid dir + 205 regular files rejected on BOTH SKILL.md and commands/skill-bridge.md
        trunc_home = self.tmp / "trunc-codex-home"
        trunc_cache = trunc_home / ".codex" / "plugins" / "cache" / "local" / "spec-guard"
        self._copy_minimal_plugin(trunc_cache / "1.0.0")
        for i in range(205):
            (trunc_cache / f"noise-{i:03d}.txt").write_text("n", encoding="utf-8")
        (trunc_home / ".codex" / "config.toml").write_text(
            '[plugins."spec-guard@local"]\nenabled = true\n',
            encoding="utf-8",
        )
        for label, script_txt in (("skill", skill_sh), ("command", claude_unsub_sh)):
            done_trunc = subprocess.run(
                ["/bin/bash", "-c", script_txt],
                cwd=str(self.project),
                env={"HOME": str(trunc_home), "PATH": minimal_path},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(done_trunc.returncode, 2, label)
            self.assertIn("无法定位插件根目录", done_trunc.stderr, label)

        # Case 6: AGY explicit null plugins / plugin entry rejected on BOTH SKILL.md and commands/skill-bridge.md
        agy_null_home = self.tmp / "agy-null-home"
        agy_null_sg = agy_null_home / ".gemini" / "config" / "plugins" / "spec-guard"
        self._copy_minimal_plugin(agy_null_sg)
        self.write_json(agy_null_sg / "plugin.json", {"name": "spec-guard", "version": "0.52.2"})
        for bad_cfg in ({"plugins": None}, {"plugins": {"spec-guard": None}}):
            self.write_json(agy_null_home / ".gemini" / "config" / "config.json", bad_cfg)
            for label, script_txt in (("skill", skill_sh), ("command", claude_unsub_sh)):
                done_null = subprocess.run(
                    ["/bin/bash", "-c", script_txt],
                    cwd=str(self.project),
                    env={"HOME": str(agy_null_home), "PATH": minimal_path},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(done_null.returncode, 2, (label, bad_cfg))
                self.assertIn("无法定位插件根目录", done_null.stderr)

        self.assertFalse(sentinel_log.exists(), "git/codex subprocess trap was triggered by entry scripts!")

    def test_toml_multiline_backslash_quotes_eq_key_and_codex_mcp_limit(self):
        cfg = self.codex / "config.toml"
        cfg.write_text(
            '["plugins"."agent-skills@addy"]\n'
            'note = """line1 \\\n'
            '   line2""""\n'
            "lit = '''raw'''''\n"
            '"k=v" = "val"\n'
            "'enabled' = true\n"
            '[mcp_servers.chrome_devtools]\n'
            'desc = """start \\\n'
            '  end""""\n'
            '"bad=key" = "ignored"\n'
            'command = "npx"\n',
            encoding="utf-8",
        )
        valid_cx = self.codex / "plugins" / "cache" / "addy" / "agent-skills" / "1.0.0"
        self.populate_skills(valid_cx, ("debugging-and-error-recovery",))
        ag = sibling_plugins.detect_agent_skills(self.project, "codex")
        self.assertTrue(ag["installed"])
        mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(mcps.get("chrome-devtools"), "configured")
        self.assertEqual(diags, [])

        # > MAX_SCAN_ENTRIES (200) MCP tables inside < 64 KiB config.toml -> capped at 200 + truncated diagnostic
        lines = [f'[mcp_servers.srv_{i:03d}]\ncommand = "npx"\n' for i in range(205)]
        payload = "".join(lines)
        self.assertLess(len(payload.encode("utf-8")), 65536)
        cfg.write_text(payload, encoding="utf-8")
        capped_mcps, capped_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(len(capped_mcps), sibling_plugins.MAX_SCAN_ENTRIES)
        self.assertIn("truncated:mcp-servers:config.toml", capped_diags)

        # Syntax error in unrelated [other] table rejects whole config.toml for both MCP and plugin enablement
        broken_toml = (
            '[plugins."agent-skills@addy"]\nenabled = true\n'
            '[mcp_servers.chrome_devtools]\ncommand = "npx"\n'
            '[other]\nbroken =\n'
        )
        cfg.write_text(broken_toml, encoding="utf-8")
        br_mcps, br_diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "codex")
        self.assertEqual(br_mcps, {})
        self.assertIn("unreadable:config.toml", br_diags)
        self.assertEqual(sibling_plugins._codex_enabled_plugins_map(broken_toml), {})

    def test_project_config_dir_sibling_escapes_rejected(self):
        sibling_dir = self.project / "other"
        self.populate_skills(sibling_dir / "skills" / "x", ("debugging-and-error-recovery",))
        self.write_json(sibling_dir / "mcp_config.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        (sibling_dir / "config.toml").write_text('[mcp_servers.chrome_devtools]\ncommand = "npx"\n', encoding="utf-8")

        # File-level symlinks inside host dirs pointing to sibling dir inside same project
        for sub in (".claude", ".codex", ".agents"):
            (self.project / sub).mkdir(parents=True, exist_ok=True)
            (self.project / sub / "skills").symlink_to(sibling_dir / "skills" / "x" / "skills")
        (self.project / ".codex" / "config.toml").symlink_to(sibling_dir / "config.toml")
        (self.project / ".agents" / "mcp_config.json").symlink_to(sibling_dir / "mcp_config.json")

        for host in ("claude", "codex", "agy"):
            self.assertEqual(sibling_plugins.detect_agent_skills(self.project, host)["skills"], {}, host)
        self.assertEqual(sibling_plugins.detect_mcp_servers(self.project, "codex"), {})
        self.assertEqual(sibling_plugins.detect_mcp_servers(self.project, "agy"), {})

        # Directory-level symlinks (.codex -> other, .agents -> other) pointing to sibling dir inside same project
        shutil.rmtree(self.project / ".codex")
        shutil.rmtree(self.project / ".agents")
        (self.project / ".codex").symlink_to(sibling_dir)
        (self.project / ".agents").symlink_to(sibling_dir)
        self.assertEqual(sibling_plugins.detect_mcp_servers(self.project, "codex"), {})
        self.assertEqual(sibling_plugins.detect_mcp_servers(self.project, "agy"), {})

    def test_claude_manifest_only_leftover_skipped_by_purpose(self):
        leftover_manifest = self.tmp / "manifest-only-leftover"
        self.write_json(leftover_manifest / ".claude-plugin" / "plugin.json", {
            "name": "agent-skills",
            "version": "0.5.0",
        })
        valid_full = self.tmp / "valid-full-agent-skills"
        self.populate_skills(valid_full, ("debugging-and-error-recovery",))
        self.write_json(valid_full / "plugin.json", {"name": "agent-skills", "version": "0.6.19"})
        self.write_json(valid_full / ".mcp.json", {"mcpServers": {"chrome-devtools": {"command": "npx"}}})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"agent-skills@addy": [
                {"scope": "user", "installPath": str(leftover_manifest)},
                {"scope": "user", "installPath": str(valid_full)},
            ]},
        })
        self.write_json(self.claude / "settings.json", {"enabledPlugins": {"agent-skills@addy": True}})

        ag = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertTrue(ag["installed"])
        self.assertIn("debugging-and-error-recovery", ag["skills"])
        mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps.get("chrome-devtools"), "configured")
        self.assertFalse(any("stale-plugin-path:agent-skills" in d for d in diags))

        # Persona-only leftover & invalid non-empty mcpServers leftover are skipped in favor of valid install 2
        persona_only = self.tmp / "persona-only-leftover"
        self.populate_skills(persona_only, skill_ids=(), personas=("code-reviewer",))
        self.write_json(persona_only / ".mcp.json", {"mcpServers": {"chrome-devtools": {}}})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"agent-skills@addy": [
                {"scope": "user", "installPath": str(persona_only)},
                {"scope": "user", "installPath": str(valid_full)},
            ]},
        })
        ag2 = sibling_plugins.detect_agent_skills(self.project, "claude")
        self.assertTrue(ag2["installed"])
        self.assertIn("debugging-and-error-recovery", ag2["skills"])
        mcps2, _ = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps2.get("chrome-devtools"), "configured")

        # Explicit disabled entry in install 1 IS actionable and must NOT be skipped
        disabled_first = self.tmp / "disabled-first-mcp"
        self.write_json(disabled_first / ".mcp.json", {"mcpServers": {"chrome-devtools": {"disabled": True}}})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {"agent-skills@addy": [
                {"scope": "user", "installPath": str(disabled_first)},
                {"scope": "user", "installPath": str(valid_full)},
            ]},
        })
        mcps3, _ = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps3.get("chrome-devtools"), "disabled")

    def test_detect_companions_single_host_read_across_three_hosts(self):
        # Claude: 2 companions from 1 installed_plugins.json read
        for cname in ("delegate", "context7"):
            cdir = self.tmp / f"cl-{cname}"
            self.write_json(cdir / "plugin.json", {"name": cname, "version": "1.0.0"})
        self.write_json(self.claude / "plugins" / "installed_plugins.json", {
            "plugins": {
                "delegate@m": [{"scope": "user", "installPath": str(self.tmp / "cl-delegate")}],
                "context7@m": [{"scope": "user", "installPath": str(self.tmp / "cl-context7")}],
            },
        })
        self.write_json(self.claude / "settings.json", {
            "enabledPlugins": {"delegate@m": True, "context7@m": True},
        })

        # Codex: 2 companions from 1 config.toml read
        for cname in ("delegate", "context7"):
            cdir = self.codex / "plugins" / "cache" / "m" / cname / "1.0.0"
            self.write_json(cdir / "plugin.json", {"name": cname, "version": "1.0.0"})
        (self.codex / "config.toml").write_text(
            '[plugins."delegate@m"]\nenabled = true\n'
            '[plugins."context7@m"]\nenabled = true\n'
            '[plugins."browser@openai-bundled"]\nenabled = true\n',
            encoding="utf-8",
        )

        # AGY: 2 companions from 1 config.json read + 1 plugins/ iterdir
        for cname in ("delegate", "context7"):
            self.write_json(self.agy / "plugins" / cname / "plugin.json", {"name": cname, "version": "1.0.0"})

        json_reads = []
        text_reads = []
        dir_scans = []
        orig_rj = sibling_plugins._bounded_read_json
        orig_rt = sibling_plugins._bounded_read_text
        orig_id = sibling_plugins._bounded_iterdir

        def count_json(path, *args, **kwargs):
            json_reads.append(Path(path).name)
            return orig_rj(path, *args, **kwargs)

        def count_text(path, *args, **kwargs):
            text_reads.append(Path(path).name)
            return orig_rt(path, *args, **kwargs)

        def count_iterdir(dir_path, *args, **kwargs):
            dir_scans.append(Path(dir_path).name)
            return orig_id(dir_path, *args, **kwargs)

        with mock.patch.object(sibling_plugins, "_bounded_read_json", side_effect=count_json), \
             mock.patch.object(sibling_plugins, "_bounded_read_text", side_effect=count_text), \
             mock.patch.object(sibling_plugins, "_bounded_iterdir", side_effect=count_iterdir):
            cl = sibling_plugins.detect_companions(self.project, "claude")
            self.assertTrue(cl["delegate"] and cl["context7"])
            self.assertEqual(json_reads.count("installed_plugins.json"), 1)

            text_reads.clear()
            cx = sibling_plugins.detect_companions(self.project, "codex")
            self.assertTrue(cx["delegate"] and cx["context7"] and cx["codex-browser"])
            self.assertEqual(text_reads.count("config.toml"), 1)

            json_reads.clear()
            dir_scans.clear()
            ag = sibling_plugins.detect_companions(self.project, "agy")
            self.assertTrue(ag["delegate"] and ag["context7"])
            self.assertEqual(json_reads.count("config.json"), 1)
            self.assertEqual(dir_scans.count("plugins"), 1)

    def test_claude_json_exists_permission_error_degrades_gracefully(self):
        orig_exists = Path.exists

        def deny_claude_json(path_obj):
            if path_obj.name == ".claude.json":
                raise PermissionError("operation not permitted")
            return orig_exists(path_obj)

        with mock.patch.object(Path, "exists", autospec=True, side_effect=deny_claude_json):
            mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "claude")
        self.assertEqual(mcps, {})
        self.assertEqual(diags, [])

    def test_agy_global_antigravity_mcp_config_and_symlink_handling(self):
        fake_home = self.tmp / "fake-home"
        gemini_dir = fake_home / ".gemini"
        cfg_dir = gemini_dir / "config"
        app_dir = gemini_dir / "antigravity"
        cfg_dir.mkdir(parents=True)
        app_dir.mkdir(parents=True)
        (cfg_dir / "plugins").mkdir()

        with mock.patch.dict(os.environ, {"HOME": str(fake_home)}, clear=False):
            os.environ.pop("ANTIGRAVITY_CONFIG_DIR", None)

            # 1. Only ~/.gemini/antigravity/mcp_config.json exists
            self.write_json(app_dir / "mcp_config.json", {
                "mcpServers": {"chrome-devtools": {"command": "npx"}}
            })
            mcps, diags = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps, {"chrome-devtools": "configured"})
            self.assertEqual(diags, [])

            # 2. ~/.gemini/config/mcp_config.json symlinks to ~/.gemini/antigravity/mcp_config.json
            (cfg_dir / "mcp_config.json").symlink_to(app_dir / "mcp_config.json")
            mcps_link, diags_link = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps_link, {"chrome-devtools": "configured"})
            self.assertEqual(diags_link, [])

            # 3. Both are independent regular files -> config/mcp_config.json overrides antigravity/mcp_config.json
            (cfg_dir / "mcp_config.json").unlink()
            self.write_json(cfg_dir / "mcp_config.json", {
                "mcpServers": {
                    "chrome-devtools": {"command": "npx", "disabled": True},
                    "context7": {"serverUrl": "https://mcp.context7.com/mcp"},
                }
            })
            mcps_both, diags_both = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps_both, {"chrome-devtools": "disabled", "context7": "configured"})
            self.assertEqual(diags_both, [])

            # 4. Symlink escaping outside both ~/.gemini/config and ~/.gemini/antigravity stays rejected
            outside_cfg = self.tmp / "outside-agy-mcp.json"
            self.write_json(outside_cfg, {"mcpServers": {"evil": {"command": "npx"}}})
            (cfg_dir / "mcp_config.json").unlink()
            (cfg_dir / "mcp_config.json").symlink_to(outside_cfg)
            mcps_esc, diags_esc = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps_esc, {"chrome-devtools": "configured"})
            self.assertIn("unreadable:mcp_config.json", diags_esc)

            # 5. Reverse symlink: ~/.gemini/antigravity/mcp_config.json -> ~/.gemini/config/mcp_config.json (regular file)
            (app_dir / "mcp_config.json").unlink()
            (cfg_dir / "mcp_config.json").unlink()
            self.write_json(cfg_dir / "mcp_config.json", {
                "mcpServers": {"chrome-devtools": {"command": "npx"}, "context7": {"serverUrl": "https://mcp.context7.com/mcp"}}
            })
            (app_dir / "mcp_config.json").symlink_to(cfg_dir / "mcp_config.json")
            mcps_rev, diags_rev = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps_rev, {"chrome-devtools": "configured", "context7": "configured"})
            self.assertEqual(diags_rev, [])

            # 6. Outside symlink at ~/.gemini/antigravity/mcp_config.json stays rejected
            (app_dir / "mcp_config.json").unlink()
            (app_dir / "mcp_config.json").symlink_to(outside_cfg)
            mcps_app_esc, diags_app_esc = sibling_plugins.detect_mcp_servers_with_diagnostics(self.project, "agy")
            self.assertEqual(mcps_app_esc, {"chrome-devtools": "configured", "context7": "configured"})
            self.assertIn("unreadable:antigravity/mcp_config.json", diags_app_esc)


class SensoryToolingBridgeTests(unittest.TestCase):
    EXPECTED_CAPABILITIES = {
        "user-browser",
        "browser-devtools",
        "desktop-control",
        "browser-preview",
        "docs-lookup",
    }

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="sg-sensory-"))
        self.project = self.tmp / "proj"
        self.project.mkdir()
        env = mock.patch.dict(os.environ, {"SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state")})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _empty_snapshot(self, mcps=None, companions=None, skills=None):
        return {
            "agent_skills": {
                "installed": bool(skills),
                "version": None,
                "skills": dict(skills or {}),
                "personas": [],
                "sources": [],
                "diagnostics": [],
            },
            "mcps": dict(mcps or {}),
            "mcp_diagnostics": [],
            "companions": dict(companions or {}),
        }

    def test_catalog_and_three_host_profiles_complete(self):
        cap_catalog = skill_router.load_capabilities(PLUGIN_ROOT)
        _catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        self.assertEqual(cap_catalog["schemaVersion"], 1)
        caps = cap_catalog["capabilities"]
        ids = [c["id"] for c in caps]
        self.assertEqual(len(ids), 5)
        self.assertEqual(set(ids), self.EXPECTED_CAPABILITIES)
        for pat in cap_catalog.get("globalExcludePatterns", []):
            re.compile(pat, re.IGNORECASE)
        for c in caps:
            spot = c["spot"]
            self.assertTrue(spot["enabled"])
            for k in ("actionPatterns", "domainPatterns", "strongPatterns", "excludePatterns"):
                for pat in spot.get(k, []):
                    re.compile(pat, re.IGNORECASE)
        raw_cap = (PLUGIN_ROOT / "registry" / "capabilities-catalog.json").read_text(encoding="utf-8")
        raw_prof = (PLUGIN_ROOT / "registry" / "host-profiles.json").read_text(encoding="utf-8")
        self.assertNotRegex(raw_cap + raw_prof, r"/Users/|Profile\s*17")
        for host in ("agy", "codex", "claude"):
            cp = profiles["hosts"][host].get("capabilityProfiles") or {}
            self.assertEqual(set(cp.keys()), self.EXPECTED_CAPABILITIES, host)

    def test_resolve_mcp_alias_state_priority(self):
        self.assertEqual(sibling_plugins.resolve_mcp_alias_state({}, ["peekaboo"]), ("absent", None))
        mcps = {
            "playwright": "unknown",
            "playwright-mcp": "disabled",
            "playwright-extension": "configured",
        }
        self.assertEqual(
            sibling_plugins.resolve_mcp_alias_state(mcps, ["playwright", "playwright-mcp", "playwright-extension"]),
            ("configured", "playwright-extension"),
        )
        self.assertEqual(
            sibling_plugins.resolve_mcp_alias_state(
                {"playwright": "unknown", "playwright-mcp": "disabled"},
                ["playwright", "playwright_mcp"],
            ),
            ("disabled", "playwright-mcp"),
        )
        self.assertEqual(
            sibling_plugins.resolve_mcp_alias_state({"playwright": "unknown"}, ["playwright"]),
            ("unknown", "playwright"),
        )

    def test_three_hosts_routing_matrix_and_safety_boundaries(self):
        cap_catalog = skill_router.load_capabilities(PLUGIN_ROOT)
        _catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)

        prompts = {
            "user-browser": "打开我自己的 Chrome 去后台填表并完成配置",
            "browser-devtools": "页面白屏了，帮忙调试下 console 和 network 请求",
            "desktop-control": "帮我点一下 Mac 系统设置里的原生弹窗",
            "browser-preview": "帮我打开 localhost:5173 预览一下本地页面效果",
            "docs-lookup": "修改前先查官方文档核对最新版本 API 签名",
        }
        mcp_by_cap = {
            "user-browser": "playwright-extension",
            "browser-devtools": "chrome-devtools",
            "desktop-control": "peekaboo",
            "browser-preview": "chrome-devtools",
            "docs-lookup": "context7",
        }

        # Complete 3 hosts x 5 capabilities x 3 MCP states matrix
        for host in ("agy", "codex", "claude"):
            for cap_id, prompt in prompts.items():
                mcp_name = mcp_by_cap[cap_id]
                for state in ("configured", "disabled", "absent"):
                    mcps = {} if state == "absent" else {mcp_name: state}
                    res = skill_router.route_capabilities(
                        prompt, host, self._empty_snapshot(mcps=mcps), cap_catalog, profiles, zh=True
                    )
                    res_en = skill_router.route_capabilities(
                        prompt, host, self._empty_snapshot(mcps=mcps), cap_catalog, profiles, zh=False
                    )
                    self.assertIn("<!-- sg-spot:", res["marker"], (host, cap_id, state))
                    self.assertTrue(res["text"] and res_en["text"], (host, cap_id, state))

                    if cap_id == "browser-preview" and host == "agy":
                        self.assertEqual(res["matched"], ["browser-preview"])
                        self.assertIn("browser", res["text"])
                    elif state == "configured":
                        self.assertEqual(res["matched"], [cap_id], (host, cap_id, state))
                        if cap_id == "browser-preview" and host == "codex":
                            self.assertNotIn("已复用", res["text"])
                            self.assertIn("建议改用", res["text"])
                    elif state == "disabled":
                        self.assertEqual(res["degraded"], [cap_id], (host, cap_id, state))
                        self.assertIn("禁用" if "禁用" in res["text"] else "停用", res["text"])
                    else:
                        self.assertEqual(res["missing"], [cap_id], (host, cap_id, state))

                    # Semantic safety boundary assertions (must reject inversion)
                    if cap_id == "desktop-control":
                        if state == "configured":
                            self.assertIn("外部密钥", res["text"])
                            self.assertIn("交人", res["text"])
                        else:
                            self.assertTrue("严禁" in res["text"] or "不静默" in res["text"] or "询问" in res["text"], res["text"])
                        if host == "agy":
                            self.assertIn("未经授权拉起第三方桌面自动化程序", res["text"])
                    elif cap_id == "user-browser":
                        if state == "configured":
                            self.assertTrue("交人" in res["text"] or "交用户" in res["text"], res["text"])
                            if host == "agy":
                                self.assertIn("不先派原生 `browser` 子代理撞登录墙", res["text"])
                        elif state == "absent":
                            self.assertTrue("未经批准禁止" in res["text"] or "不静默安装" in res["text"], res["text"])
                            if host == "agy":
                                self.assertIn("隔离 WebView", res["text"])
                                self.assertIn("playwright-extension", res["text"])
                    elif cap_id == "browser-devtools" and state == "configured":
                        self.assertIn("不可信", res["text"])

        # Codex companion overrides (codex-chrome / codex-browser) take native precedence
        cx_comp = self._empty_snapshot(companions={"codex-chrome": True, "codex-browser": True})
        self.assertEqual(
            skill_router.route_capabilities(prompts["user-browser"], "codex", cx_comp, cap_catalog, profiles, zh=True)["matched"],
            ["user-browser"],
        )
        self.assertEqual(
            skill_router.route_capabilities(prompts["browser-preview"], "codex", cx_comp, cap_catalog, profiles, zh=True)["matched"],
            ["browser-preview"],
        )

    def test_negative_samples_no_false_positives(self):
        cap_catalog = skill_router.load_capabilities(PLUGIN_ROOT)
        _catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        negatives = [
            "你好",
            "ok",
            "什么是 Chrome DevTools？",
            "请简要介绍一下 playwright 是什么",
            "把标题文案改成确定",
            "单测报错了，帮忙定位根因并修掉",
            "请检查 git commit 历史并整理代码函数嵌套",
            "Write unit tests for login validation",
        ]
        for prompt in negatives:
            self.assertEqual(skill_router.match_capability_candidates(prompt, cap_catalog), [], prompt)
            res = skill_router.route_capabilities(prompt, "agy", self._empty_snapshot(), cap_catalog, profiles, zh=True)
            self.assertEqual(res["lines"], [], prompt)

    def test_dedup_with_agent_skills_and_cooldown(self):
        fake_home = self.tmp / "home-with-skills"
        agy_cfg = fake_home / ".gemini" / "config"
        skills_dir = agy_cfg / "plugins" / "agent-skills" / "skills"
        for sid in ("browser-testing-with-devtools", "source-driven-development"):
            (skills_dir / sid).mkdir(parents=True)
            (skills_dir / sid / "SKILL.md").write_text(f"---\nname: {sid}\n---\n", encoding="utf-8")
        (agy_cfg / "plugins" / "agent-skills" / "plugin.json").write_text('{"name":"agent-skills"}', encoding="utf-8")

        env = os.environ.copy()
        env.update({
            "HOME": str(fake_home),
            "ANTIGRAVITY_CONFIG_DIR": str(agy_cfg),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "SPEC_GUARD_HOST": "agy",
        })
        payload = json.dumps({"lastUserInput": "页面白屏了，帮我排查下 console 和 network 请求"})
        proc = subprocess.run(
            [sys.executable, "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--hook-input", "--json"],
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertIn("browser-testing-with-devtools", data["degraded"] + data["matched"])
        self.assertEqual(data["capabilities"], [])
        self.assertEqual(len(data["lines"]), 1)

        # Cooldown suppresses capability re-injection within 4 turns
        transcript = self.tmp / "agy_transcript.jsonl"
        transcript.write_text("\n".join([
            json.dumps({"type": "USER_INPUT", "content": "打开我自己的 Chrome 填表"}),
            json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM_SDK", "content": "<!-- sg-spot: user-browser -->"}),
            json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "done"}),
        ]) + "\n", encoding="utf-8")
        payload_cd = json.dumps({
            "lastUserInput": "打开我自己的 Chrome 填表",
            "transcriptPath": str(transcript),
        })
        proc_cd = subprocess.run(
            [sys.executable, "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--hook-input", "--json"],
            input=payload_cd,
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        self.assertEqual(proc_cd.returncode, 0, proc_cd.stderr)
        self.assertEqual(json.loads(proc_cd.stdout)["lines"], [])

    def test_standalone_without_agent_skills_end_to_end_and_zero_extra_python(self):
        fake_home = self.tmp / "home-no-skills"
        agy_cfg = fake_home / ".gemini" / "config"
        agy_app = fake_home / ".gemini" / "antigravity"
        (agy_cfg / "plugins").mkdir(parents=True)
        agy_app.mkdir(parents=True)
        (agy_app / "mcp_config.json").write_text(json.dumps({
            "mcpServers": {
                "playwright-extension": {"command": "npx"},
                "peekaboo": {"command": "/opt/homebrew/bin/peekaboo"},
            }
        }), encoding="utf-8")

        py_shim = self.tmp / "py-shim"
        py_cnt = self.tmp / "py-count.txt"
        py_shim.mkdir()
        (py_shim / "python3").write_text(f"#!/bin/sh\necho x >> '{py_cnt}'\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        os.chmod(py_shim / "python3", 0o755)

        env = os.environ.copy()
        env.update({
            "HOME": str(fake_home),
            "ANTIGRAVITY_CONFIG_DIR": str(agy_cfg),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "CLAUDE_CONFIG_DIR": str(self.tmp / "no-claude"),
            "CODEX_HOME": str(self.tmp / "no-codex"),
            "SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state"),
            "SPEC_GUARD_HOST": "agy",
            "PATH": f"{py_shim}:{env.get('PATH', '')}",
        })

        # 1. Non-sensory & concept-question prompts in inactive project without agent-skills -> 0 python3 launches
        for neg_prompt in ("单测报错了，帮忙定位根因并修掉", "什么是 Chrome DevTools？"):
            p_code = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps({"cwd": str(self.project), "lastUserInput": neg_prompt}, ensure_ascii=False),
                capture_output=True,
                text=True,
                cwd=str(self.project),
                env=env,
                timeout=10,
            )
            self.assertEqual(p_code.returncode, 0, neg_prompt)
            self.assertEqual(p_code.stdout.strip(), "", neg_prompt)
            self.assertFalse(py_cnt.exists(), neg_prompt)

        # 2. Sensory prompt without agent-skills -> phase-guard.sh & agy-phase-guard.sh both inject sensory routing
        p_sens = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "打开我自己的 Chrome 去后台填表"}, ensure_ascii=False),
            capture_output=True,
            text=True,
            cwd=str(self.project),
            env=env,
            timeout=10,
        )
        self.assertEqual(p_sens.returncode, 0, p_sens.stderr)
        out_json = json.loads(p_sens.stdout)
        ctx = out_json["hookSpecificOutput"]["additionalContext"]
        self.assertIn("playwright-extension", ctx)
        self.assertIn("<!-- sg-spot: user-browser -->", ctx)

        # 2b. Unicode-escaped JSON prompt still routes docs-lookup identically
        py_cnt.unlink(missing_ok=True)
        p_uni = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "修改前先查官方文档核对最新版本 API 签名"}, ensure_ascii=True),
            capture_output=True,
            text=True,
            cwd=str(self.project),
            env=env,
            timeout=10,
        )
        self.assertEqual(p_uni.returncode, 0, p_uni.stderr)
        uni_ctx = json.loads(p_uni.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("<!-- sg-spot: docs-lookup -->", uni_ctx)
        self.assertEqual(len(py_cnt.read_text(encoding="utf-8").splitlines()), 1)

        p_agy = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "agy-phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "帮我点一下 Mac 系统设置弹窗", "invocationNum": 0}, ensure_ascii=False),
            capture_output=True,
            text=True,
            cwd=str(self.project),
            env=env,
            timeout=10,
        )
        self.assertEqual(p_agy.returncode, 0, p_agy.stderr)
        agy_msg = json.loads(p_agy.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("peekaboo", agy_msg)
        self.assertIn("<!-- sg-spot: desktop-control -->", agy_msg)

    def test_doctor_json_and_text_include_capabilities_backwards_compatible(self):
        fake_home = self.tmp / "home-doc"
        agy_cfg = fake_home / ".gemini" / "config"
        agy_app = fake_home / ".gemini" / "antigravity"
        (agy_cfg / "plugins").mkdir(parents=True)
        agy_app.mkdir(parents=True)
        (agy_app / "mcp_config.json").write_text(json.dumps({
            "mcpServers": {
                "playwright-extension": {"command": "npx"},
                "peekaboo": {"command": "/opt/homebrew/bin/peekaboo"},
                "chrome-devtools": {"command": "npx", "disabled": True},
            }
        }), encoding="utf-8")

        env = os.environ.copy()
        env.update({
            "HOME": str(fake_home),
            "ANTIGRAVITY_CONFIG_DIR": str(agy_cfg),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "CLAUDE_CONFIG_DIR": str(self.tmp / "no-claude"),
            "CODEX_HOME": str(self.tmp / "no-codex"),
            "SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state-doc"),
        })
        with mock.patch.dict(os.environ, env, clear=False):
            report = skill_router.doctor(self.project, "agy", root=PLUGIN_ROOT)
        self.assertEqual(report["schemaVersion"], 1)
        self.assertEqual(report["summary"]["catalogTotal"], 26)
        self.assertEqual(report["capabilitySummary"], {"total": 5, "ready": 3, "degraded": 1, "missing": 1})
        by_id = {c["id"]: c for c in report["capabilities"]}
        self.assertEqual(by_id["user-browser"]["status"], "ready")
        self.assertEqual(by_id["desktop-control"]["status"], "ready")
        self.assertEqual(by_id["browser-preview"]["status"], "ready")
        self.assertEqual(by_id["browser-devtools"]["status"], "degraded")
        self.assertEqual(by_id["docs-lookup"]["status"], "missing")

        zh_txt = skill_router.format_doctor_text(report, zh=True)
        en_txt = skill_router.format_doctor_text(report, zh=False)
        self.assertIn("感官与外设（眼/手/鼻）", zh_txt)
        self.assertIn("sensoryTools:", en_txt)
        self.assertIn("user-browser", zh_txt)

        # Claude doctor maps disabled browser MCP to degraded for browser-preview as well
        cl_home = self.tmp / "home-cl-dis"
        cl_home.mkdir()
        (self.project / ".mcp.json").write_text(json.dumps({
            "mcpServers": {"chrome-devtools": {"command": "npx", "disabled": True}}
        }), encoding="utf-8")
        cl_env = {"CLAUDE_CONFIG_DIR": str(cl_home), "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared")}
        with mock.patch.dict(os.environ, cl_env, clear=False):
            cl_rep = skill_router.doctor(self.project, "claude", root=PLUGIN_ROOT)
        cl_by_id = {c["id"]: c for c in cl_rep["capabilities"]}
        self.assertEqual(cl_by_id["browser-preview"]["status"], "degraded")
        self.assertEqual(cl_by_id["browser-devtools"]["status"], "degraded")

    def test_pipeline_emitted_devtools_skill_dedups_capability(self):
        env = os.environ.copy()
        env.update({
            "SPEC_GUARD_HOST": "agy",
            "ANTIGRAVITY_CONFIG_DIR": str(self.tmp / "no-agy"),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "HOME": str(self.tmp / "empty-home"),
            "SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state-pipe"),
            "SG_STAGE_TEXT": "- Skill：优先执行 `browser-testing-with-devtools`。\n<!-- spec-guard-state: abcd1234 -->",
        })
        payload = json.dumps(
            {"cwd": str(self.project), "lastUserInput": "页面白屏了，帮忙调试下 console 和 network 请求"},
            ensure_ascii=False,
        )
        p_stage = subprocess.run(
            ["python3", "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--host", "agy", "--hook-input", "--json"],
            input=payload,
            capture_output=True,
            text=True,
            cwd=str(self.project),
            env=env,
            timeout=10,
        )
        self.assertEqual(p_stage.returncode, 0, p_stage.stderr)
        res_stage = json.loads(p_stage.stdout)
        self.assertEqual(res_stage["lines"], [])

        env_no_stage = env.copy()
        env_no_stage.pop("SG_STAGE_TEXT", None)
        p_excl = subprocess.run(
            ["python3", "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--host", "agy", "--exclude", "browser-testing-with-devtools", "--hook-input", "--json"],
            input=payload,
            capture_output=True,
            text=True,
            cwd=str(self.project),
            env=env_no_stage,
            timeout=10,
        )
        self.assertEqual(p_excl.returncode, 0, p_excl.stderr)
        res_excl = json.loads(p_excl.stdout)
        self.assertEqual(res_excl["lines"], [])


class LearnedToolsCliTests(HostFixture):
    """V2 local learned-tools store: preview-first CLI, atomic confirmed writes, symlink/size safety."""

    @staticmethod
    def _run_cli(*argv: str) -> tuple[int, dict]:
        buf = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            try:
                rc = learned_tools.main(list(argv))
            except SystemExit as exc:
                rc = int(exc.code) if isinstance(exc.code, int) else 2
        out = buf.getvalue().strip()
        return rc, (json.loads(out) if out else {})

    def test_preview_writes_nothing_and_confirm_persists_with_readback(self):
        store_file = self.tmp / "sg-state" / "learned-tools" / "tools.json"
        self.assertFalse(store_file.exists())

        with mock.patch("subprocess.run", side_effect=AssertionError("subprocess forbidden")), \
             mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess forbidden")):
            # Preview adopt does not create directories or files
            rc, data = self._run_cli(
                "adopt", "--id", "cf-wrangler", "--domain", "cloudflare", "--kind", "cli",
                "--tool", "wrangler", "--trigger", "cloudflare workers", "--trigger", "cf",
                "--note", "优先用 wrangler", "--json",
            )
            self.assertEqual(rc, 0)
            self.assertFalse(data["written"])
            self.assertFalse((self.tmp / "sg-state" / "learned-tools").exists())
            self.assertEqual(list(self.project.iterdir()), [])

            # Confirm adopt writes and reads back cleanly
            rc, data = self._run_cli(
                "adopt", "--id", "cf-wrangler", "--domain", "cloudflare", "--kind", "cli",
                "--tool", "wrangler", "--trigger", "cloudflare workers", "--trigger", "cf",
                "--note", "优先用 wrangler", "--confirm", "--json",
            )
            self.assertEqual(rc, 0)
            self.assertTrue(data["written"])
            self.assertTrue(store_file.is_file())
            self.assertEqual(list(self.project.iterdir()), [])

            # Update existing increments hitCount
            rc, data = self._run_cli(
                "adopt", "--id", "cf-wrangler", "--domain", "cloudflare", "--kind", "cli",
                "--tool", "wrangler", "--trigger", "cloudflare workers", "--confirm", "--json",
            )
            self.assertEqual(rc, 0)
            self.assertEqual(data["operation"], "updated")
            store, diags = learned_tools.load_store(store_file)
            self.assertEqual(diags, [])
            self.assertEqual(len(store["entries"]), 1)
            self.assertEqual(store["entries"][0]["hitCount"], 1)

            # Dismiss preview vs confirm
            rc, data = self._run_cli(
                "dismiss", "--id", "figma-skip", "--domain", "figma", "--trigger", "设计稿",
                "--days", "14", "--json",
            )
            self.assertEqual(rc, 0)
            self.assertFalse(data["written"])
            self.assertEqual(len(learned_tools.load_store(store_file)[0]["entries"]), 1)

            rc, data = self._run_cli(
                "dismiss", "--id", "figma-skip", "--domain", "figma", "--trigger", "设计稿",
                "--days", "14", "--confirm", "--json",
            )
            self.assertEqual(rc, 0)
            self.assertTrue(data["written"])
            entries = {e["id"]: e for e in learned_tools.load_store(store_file)[0]["entries"]}
            self.assertEqual(entries["figma-skip"]["status"], "dismissed")
            self.assertTrue(learned_tools.is_dismiss_active(entries["figma-skip"]))

            # Remove & reset
            self.assertEqual(self._run_cli("remove", "--id", "missing-id", "--json")[0], 2)
            self.assertEqual(self._run_cli("remove", "--id", "figma-skip", "--confirm", "--json")[0], 0)
            self.assertEqual(len(learned_tools.load_store(store_file)[0]["entries"]), 1)

            self.assertEqual(self._run_cli("reset", "--confirm", "--json")[0], 0)
            self.assertEqual(learned_tools.load_store(store_file)[0]["entries"], [])

    def test_validation_symlink_rejection_and_atomic_verification(self):
        # Invalid id / tool / kind / days
        self.assertEqual(
            self._run_cli(
                "adopt", "--id", "Bad_Id", "--domain", "cf", "--kind", "cli",
                "--tool", "wrangler", "--trigger", "cf", "--json",
            )[0],
            2,
        )
        self.assertEqual(
            self._run_cli(
                "adopt", "--id", "ok-id", "--domain", "cf", "--kind", "bogus",
                "--tool", "wrangler", "--trigger", "cf", "--json",
            )[0],
            2,
        )
        self.assertEqual(
            self._run_cli(
                "dismiss", "--id", "ok-id", "--domain", "cf", "--trigger", "cf", "--days", "999", "--json",
            )[0],
            2,
        )

        # Symlink state file is rejected by both load_store and --confirm
        sdir = self.tmp / "sg-state" / "learned-tools"
        sdir.mkdir(parents=True)
        outside = self.tmp / "outside.json"
        outside.write_text('{"schemaVersion":1,"entries":[]}', encoding="utf-8")
        link_path = sdir / "tools.json"
        link_path.symlink_to(outside)
        loaded, diags = learned_tools.load_store(link_path)
        self.assertEqual(loaded["entries"], [])
        self.assertTrue(any("symlink" in d for d in diags), diags)
        self.assertEqual(
            self._run_cli(
                "adopt", "--id", "sym", "--domain", "cf", "--kind", "cli",
                "--tool", "wrangler", "--trigger", "cf", "--confirm", "--json",
            )[0],
            2,
        )

    def test_abbreviations_long_triggers_limits_fifo_readback_and_repo_isolation(self):
        # 1. Option abbreviations (e.g. --conf for --confirm) must be rejected (exit 2) without writing
        rc_abbr, _ = self._run_cli("reset", "--conf", "--json")
        self.assertEqual(rc_abbr, 2)
        store_file = self.tmp / "sg-state" / "learned-tools" / "tools.json"
        self.assertFalse(store_file.exists())

        # 2. Boundary trigger (63 'a' + space + 'b') stays idempotent across write + readback
        boundary_trigger = ("a" * 63) + " b"
        rc_long, data_long = self._run_cli(
            "adopt", "--id", "long-trig", "--domain", "cloudflare", "--kind", "cli",
            "--tool", "wrangler", "--trigger", boundary_trigger, "--confirm", "--json",
        )
        self.assertEqual(rc_long, 0, data_long)
        self.assertTrue(data_long["written"])
        self.assertEqual(data_long["entry"]["triggers"], ["a" * 63])

        # 3. Byte-size cap & entry-count cap are enforced consistently on both preview and confirm (original untouched)
        before_bytes = store_file.read_bytes()
        with mock.patch.object(learned_tools, "MAX_STORE_BYTES", len(before_bytes) + 10):
            rc_p, data_p = self._run_cli(
                "adopt", "--id", "over-bytes", "--domain", "figma", "--kind", "mcp",
                "--tool", "figma", "--trigger", "figma layout", "--json",
            )
            rc_c, data_c = self._run_cli(
                "adopt", "--id", "over-bytes", "--domain", "figma", "--kind", "mcp",
                "--tool", "figma", "--trigger", "figma layout", "--confirm", "--json",
            )
        self.assertEqual(rc_p, 2)
        self.assertEqual(rc_c, 2)
        self.assertEqual(data_p["error"], "oversized-store")
        self.assertEqual(data_c["error"], "oversized-store")
        self.assertEqual(store_file.read_bytes(), before_bytes)

        with mock.patch.object(learned_tools, "MAX_ENTRIES", 1):
            rc_ec, data_ec = self._run_cli(
                "adopt", "--id", "over-count", "--domain", "linear", "--kind", "mcp",
                "--tool", "linear", "--trigger", "linear issue", "--confirm", "--json",
            )
        self.assertEqual(rc_ec, 2)
        self.assertEqual(data_ec["error"], "capacity-reached")
        self.assertEqual(store_file.read_bytes(), before_bytes)

        # 4. Readback verification mismatch returns exit 4
        with mock.patch.object(
            learned_tools,
            "_read_store_checked",
            side_effect=[
                ({"schemaVersion": 1, "entries": []}, [], False),
                ({"schemaVersion": 1, "entries": [{"id": "tampered"}]}, [], True),
            ],
        ):
            rc_rb, data_rb = self._run_cli(
                "adopt", "--id", "rb-check", "--domain", "linear", "--kind", "mcp",
                "--tool", "linear", "--trigger", "linear issue", "--confirm", "--json",
            )
        self.assertEqual(rc_rb, 4)
        self.assertEqual(data_rb["error"], "write-verify-failed")

        # 5. Unopened FIFO does not block read-only load_store()
        fifo_dir = self.tmp / "fifo-state" / "learned-tools"
        fifo_dir.mkdir(parents=True)
        fifo_path = fifo_dir / "tools.json"
        os.mkfifo(str(fifo_path))
        t0 = time.monotonic()
        fifo_store, fifo_diags = learned_tools.load_store(fifo_path)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual(fifo_store["entries"], [])
        self.assertTrue(fifo_diags)

        # 6. SPEC_GUARD_STATE_DIR inside a git repository (direct, relative, or '..'-normalized) is refused before mkdir/lock
        biz_repo = self.tmp / "biz-repo"
        (biz_repo / ".git").mkdir(parents=True)
        norm_parent = self.tmp / "outside-parent"
        norm_parent.mkdir()
        candidates = [
            (str(biz_repo / "direct-state"), str(self.tmp)),
            ("rel-state", str(biz_repo)),
            (str(norm_parent / ".." / "biz-repo" / "dotdot-state"), str(self.tmp)),
        ]
        orig_cwd = os.getcwd()
        try:
            for state_val, run_cwd in candidates:
                os.chdir(run_cwd)
                with mock.patch.dict(os.environ, {"SPEC_GUARD_STATE_DIR": state_val}):
                    for confirm_args in ((), ("--confirm",)):
                        rc_in, data_in = self._run_cli(
                            "adopt", "--id", "in-repo", "--domain", "cf", "--kind", "cli",
                            "--tool", "wrangler", "--trigger", "cf", *confirm_args, "--json",
                        )
                        self.assertEqual(rc_in, 2, (state_val, confirm_args, data_in))
                        self.assertEqual(data_in["error"], "state-inside-repo")
                target_check = Path(run_cwd) / state_val if not Path(state_val).is_absolute() else Path(state_val)
                self.assertFalse(target_check.exists())
        finally:
            os.chdir(orig_cwd)


class ToolSensingLearningTests(HostFixture):
    """V2 cross-domain sensing, 3-step anti-bloat order, learned fast hits, and cooldown suppression."""

    @staticmethod
    def _snap(mcps=None, companions=None, skills=None):
        return {
            "agent_skills": {"installed": bool(skills), "version": None, "skills": skills or {}, "personas": [], "sources": [], "diagnostics": []},
            "mcps": mcps or {},
            "mcp_diagnostics": [],
            "companions": companions or {},
        }

    def test_policy_and_three_host_sensing_profiles_complete(self):
        policy = skill_router.load_sensing_policy(PLUGIN_ROOT)
        _catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        self.assertEqual(policy["schemaVersion"], 1)
        for key in ("globalExcludePatterns", "excludePatterns", "actionPatterns", "genericDomainPatterns", "strongPatterns"):
            for pat in policy.get(key, []):
                re.compile(pat, re.IGNORECASE)
        for dom in policy.get("domains", []):
            for pat in dom.get("patterns", []):
                re.compile(pat, re.IGNORECASE)

        required_keys = (
            "learnedReadyZh", "learnedReadyEn",
            "learnedMissingZh", "learnedMissingEn",
            "cliPresentZh", "cliPresentEn",
            "mcpConfiguredZh", "mcpConfiguredEn",
            "mcpDisabledZh", "mcpDisabledEn",
            "discoverZh", "discoverEn",
        )
        for host in ("agy", "codex", "claude"):
            sp = profiles["hosts"][host].get("sensingProfile") or {}
            for k in required_keys:
                self.assertIn(k, sp, f"{host}.{k}")
                self.assertNotIn("Users/", sp[k])

    def test_anti_bloat_three_step_order_across_hosts(self):
        policy = skill_router.load_sensing_policy(PLUGIN_ROOT)
        _cat, profiles = skill_router.load_registry(PLUGIN_ROOT)
        empty_store = {"schemaVersion": 1, "entries": []}

        # Step 1: local CLI present -> prefer CLI, do not push redundant MCP
        with mock.patch("shutil.which", side_effect=lambda name: f"/usr/local/bin/{name}" if name == "wrangler" else None):
            res_cli = skill_router.route_sensing(
                "有没有推荐接入 Cloudflare Workers 的插件或工具",
                self.project, "agy", self._snap(), policy, profiles, empty_store, zh=True,
            )
        self.assertEqual(res_cli["mode"], "cli")
        self.assertIn("wrangler", res_cli["text"])
        self.assertIn("不叠加同类冗余 MCP", res_cli["text"])
        self.assertIn("<!-- sg-spot: sensing-cloudflare -->", res_cli["text"])

        # Step 2a: no CLI, MCP disabled -> ask to enable/auth, do not recommend reinstall
        with mock.patch("shutil.which", return_value=None):
            res_dis = skill_router.route_sensing(
                "连接 Figma 读取最新设计稿布局",
                self.project, "agy", self._snap(mcps={"figma": "disabled"}), policy, profiles, empty_store, zh=True,
            )
            self.assertEqual(res_dis["mode"], "mcp-disabled")
            self.assertIn("figma", res_dis["text"])
            self.assertIn("勿重复安装", res_dis["text"])

            # Step 2b: MCP configured -> guide direct usage
            res_cfg = skill_router.route_sensing(
                "连接 Figma 读取最新设计稿布局",
                self.project, "agy", self._snap(mcps={"figma": "configured"}), policy, profiles, empty_store, zh=True,
            )
            self.assertEqual(res_cfg["mode"], "mcp-configured")
            self.assertIn("Authenticate", res_cfg["text"])

            # Step 3: true gap across AGY / Codex / Claude -> host marketplace/open-source guidance + no silent install
            for host, marker in (
                ("agy", "search_marketplace"),
                ("codex", "config.toml"),
                ("claude", ".mcp.json"),
            ):
                res_disc = skill_router.route_sensing(
                    "连接 Linear 查看最近迭代工单",
                    self.project, host, self._snap(), policy, profiles, empty_store, zh=True,
                )
                self.assertEqual(res_disc["mode"], "discover", host)
                self.assertIn(marker, res_disc["text"], host)
                self.assertIn("开源", res_disc["text"], host)
                self.assertIn("严禁静默安装", res_disc["text"], host)

    def test_learned_fast_hit_word_boundaries_and_dismiss_cooldown(self):
        policy = skill_router.load_sensing_policy(PLUGIN_ROOT)
        _cat, profiles = skill_router.load_registry(PLUGIN_ROOT)

        self.assertEqual(LearnedToolsCliTests._run_cli(
            "adopt", "--id", "cf-wrangler", "--domain", "cloudflare", "--kind", "cli",
            "--tool", "wrangler", "--trigger", "cf", "--trigger", "cloudflare workers",
            "--confirm", "--json",
        )[0], 0)
        self.assertEqual(LearnedToolsCliTests._run_cli(
            "adopt", "--id", "my-figma", "--domain", "figma", "--kind", "mcp",
            "--tool", "figma", "--trigger", "figma", "--confirm", "--json",
        )[0], 0)
        store, _ = learned_tools.load_store()

        # ASCII word boundary: 'cf' must NOT match 'config'
        res_boundary = skill_router.route_sensing(
            "检查一下 config 配置项是否正确",
            self.project, "agy", self._snap(), policy, profiles, store, zh=True,
        )
        self.assertEqual(res_boundary["lines"], [])

        # Adopted CLI ready vs missing
        with mock.patch("shutil.which", side_effect=lambda n: "/usr/bin/wrangler" if n == "wrangler" else None):
            res_ready = skill_router.route_sensing(
                "部署到 cf 环境", self.project, "agy", self._snap(), policy, profiles, store, zh=True,
            )
            self.assertEqual(res_ready["mode"], "learned")
            self.assertEqual(res_ready["readiness"], "ready")
            self.assertIn("<!-- sg-spot: learned-cf-wrangler -->", res_ready["text"])

        with mock.patch("shutil.which", return_value=None):
            res_missing = skill_router.route_sensing(
                "部署到 cf 环境", self.project, "agy", self._snap(), policy, profiles, store, zh=True,
            )
            self.assertEqual(res_missing["mode"], "learned")
            self.assertEqual(res_missing["readiness"], "missing")
            self.assertIn("未配置或已禁用", res_missing["text"])

        # Same-domain dismiss blocks BOTH discover AND same-domain adopted bypass
        self.assertEqual(LearnedToolsCliTests._run_cli(
            "dismiss", "--id", "skip-figma", "--domain", "figma", "--trigger", "设计稿",
            "--days", "30", "--confirm", "--json",
        )[0], 0)
        store_dis, _ = learned_tools.load_store()
        with mock.patch("shutil.which", return_value=None):
            res_sup = skill_router.route_sensing(
                "打开 figma 看下设计稿", self.project, "claude", self._snap(mcps={"figma": "configured"}),
                policy, profiles, store_dis, zh=True,
            )
        self.assertEqual(res_sup["lines"], [])

        # Expired dismiss restores sensing
        expired = json.loads(json.dumps(store_dis))
        for e in expired["entries"]:
            if e["id"] == "skip-figma":
                e["cooldownUntil"] = "2020-01-01T00:00:00Z"
        with mock.patch("shutil.which", return_value=None):
            res_restored = skill_router.route_sensing(
                "打开 figma 看下设计稿", self.project, "claude", self._snap(), policy, profiles, expired, zh=True,
            )
        self.assertEqual(res_restored["mode"], "learned")

    def test_merge_budget_cooldown_and_cold_start_gate(self):
        fake_home = self.tmp / "home-v2"
        agy_cfg = fake_home / ".gemini" / "config"
        (agy_cfg / "plugins").mkdir(parents=True)
        sg_state = self.tmp / "sg-state-v2"

        py_shim = self.tmp / "py-shim-v2"
        py_cnt = self.tmp / "py-count-v2.txt"
        py_shim.mkdir()
        (py_shim / "python3").write_text(f"#!/bin/sh\necho x >> '{py_cnt}'\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        os.chmod(py_shim / "python3", 0o755)

        env = os.environ.copy()
        env.update({
            "HOME": str(fake_home),
            "ANTIGRAVITY_CONFIG_DIR": str(agy_cfg),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "CLAUDE_CONFIG_DIR": str(self.tmp / "no-claude"),
            "CODEX_HOME": str(self.tmp / "no-codex"),
            "SPEC_GUARD_STATE_DIR": str(sg_state),
            "SPEC_GUARD_HOST": "agy",
            "PATH": f"{py_shim}:{env.get('PATH', '')}",
        })

        # 1. Ordinary code prompt without agent-skills or adopted store -> 0 python3 launches
        p_neg = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "跑一下单测并修复认证失败"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_neg.returncode, 0)
        self.assertEqual(p_neg.stdout.strip(), "")
        self.assertFalse(py_cnt.exists())

        # 2. Cross-domain sensing prompt without agent-skills -> single python3 launch & sensing output
        p_sense = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "帮我接入 Linear 同步工单状态"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_sense.returncode, 0, p_sense.stderr)
        sense_ctx = json.loads(p_sense.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("sensing-linear", sense_ctx)
        self.assertEqual(len(py_cnt.read_text(encoding="utf-8").splitlines()), 1)

        # 3. Cooldown marker <!-- sg-spot: sensing-linear --> suppresses re-injection within 4 turns
        transcript = self.tmp / "v2_transcript.jsonl"
        transcript.write_text("\n".join([
            json.dumps({"type": "USER_INPUT", "content": "接入 Linear"}),
            json.dumps({"type": "SYSTEM_MESSAGE", "source": "SYSTEM_SDK", "content": "<!-- sg-spot: sensing-linear -->"}),
            json.dumps({"type": "PLANNER_RESPONSE", "source": "MODEL", "content": "ok"}),
        ]) + "\n", encoding="utf-8")
        p_cd = subprocess.run(
            [sys.executable, "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--hook-input", "--json"],
            input=json.dumps({"lastUserInput": "帮我接入 Linear 同步工单状态", "transcriptPath": str(transcript)}),
            capture_output=True, text=True, env=env, timeout=10,
        )
        self.assertEqual(p_cd.returncode, 0)
        self.assertEqual(json.loads(p_cd.stdout)["lines"], [])

        # 4. V1 sensory capability hit suppresses generic V2 discover (no duplicate output)
        p_v1 = subprocess.run(
            [sys.executable, "-B", str(HOOKS_DIR / "skill_router.py"), "spot", "--project", str(self.project), "--hook-input", "--json"],
            input=json.dumps({"lastUserInput": "打开我自己的 Chrome 去操作 Figma 页面"}),
            capture_output=True, text=True, env=env, timeout=10,
        )
        self.assertEqual(p_v1.returncode, 0)
        v1_res = json.loads(p_v1.stdout)
        self.assertEqual(v1_res["capabilities"], ["user-browser"])
        self.assertEqual(v1_res["sensing"], [])
        self.assertEqual(len(v1_res["lines"]), 1)

        # 5. Custom adopted trigger outside bash keyword list triggers via has_adopted_learned_tools & shows in doctor
        py_cnt.unlink(missing_ok=True)
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(LearnedToolsCliTests._run_cli(
                "adopt", "--id", "custom-erp", "--domain", "custom-erp", "--kind", "cli",
                "--tool", "myerp", "--trigger", "报销单据", "--confirm", "--json",
            )[0], 0)
        p_cust = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "帮我处理本月报销单据"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_cust.returncode, 0, p_cust.stderr)
        cust_ctx = json.loads(p_cust.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("<!-- sg-spot: learned-custom-erp -->", cust_ctx)

        with mock.patch.dict(os.environ, env, clear=False):
            rep = skill_router.doctor(self.project, "agy", root=PLUGIN_ROOT)
        self.assertEqual(rep["learnedTools"]["total"], 1)
        self.assertEqual(rep["learnedTools"]["adopted"], 1)
        self.assertIn("本机学习档案", skill_router.format_doctor_text(rep, zh=True))
        self.assertIn("learnedTools:", skill_router.format_doctor_text(rep, zh=False))

        # Adopted skill missing locally must route to learnedMissing (unknown), NOT learnedReady
        policy = skill_router.load_sensing_policy(PLUGIN_ROOT)
        _cat, profiles = skill_router.load_registry(PLUGIN_ROOT)
        with mock.patch.dict(os.environ, env, clear=False):
            self.assertEqual(LearnedToolsCliTests._run_cli(
                "adopt", "--id", "missing-skill", "--domain", "frontend", "--kind", "skill",
                "--tool", "absent-skill", "--trigger", "排版审计", "--confirm", "--json",
            )[0], 0)
            store_skill, _ = learned_tools.load_store()
        res_skill_miss = skill_router.route_sensing(
            "做一次排版审计", self.project, "agy", self._snap(skills={}), policy, profiles, store_skill, zh=True,
        )
        self.assertEqual(res_skill_miss["readiness"], "unknown")
        self.assertIn("未配置或已禁用", res_skill_miss["text"])

    def test_bash_prefilter_alignment_for_gh_gworkspace_and_unit_test_zero_python(self):
        fake_home = self.tmp / "home-v2-align"
        agy_cfg = fake_home / ".gemini" / "config"
        (agy_cfg / "plugins").mkdir(parents=True)
        py_shim = self.tmp / "py-shim-v2-align"
        py_cnt = self.tmp / "py-count-v2-align.txt"
        py_shim.mkdir()
        (py_shim / "python3").write_text(f"#!/bin/sh\necho x >> '{py_cnt}'\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        os.chmod(py_shim / "python3", 0o755)

        env = os.environ.copy()
        env.update({
            "HOME": str(fake_home),
            "ANTIGRAVITY_CONFIG_DIR": str(agy_cfg),
            "AGENTS_SKILLS_DIR": str(self.tmp / "empty-shared"),
            "CLAUDE_CONFIG_DIR": str(self.tmp / "no-claude"),
            "CODEX_HOME": str(self.tmp / "no-codex"),
            "SPEC_GUARD_STATE_DIR": str(self.tmp / "sg-state-v2-align"),
            "SPEC_GUARD_HOST": "agy",
            "PATH": f"{py_shim}:{env.get('PATH', '')}",
        })

        # Negative samples (bare PR/GitHub/CLI/unit-test) must stay at 0 python3 launches & silent
        for neg_prompt in (
            "帮我提个 GitHub PR",
            "构建一个插件 CLI",
            "configure gh",
            "跑一下 Docker 解析器的单元测试",
        ):
            py_cnt.unlink(missing_ok=True)
            p_neg = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps({"cwd": str(self.project), "lastUserInput": neg_prompt}, ensure_ascii=False),
                capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
            )
            self.assertEqual(p_neg.returncode, 0, neg_prompt)
            self.assertEqual(p_neg.stdout.strip(), "", neg_prompt)
            self.assertFalse(py_cnt.exists(), neg_prompt)

        # Explicit tool/integration requests must pass Bash prefilter and route accurately
        for prompt_txt, expected_marker in (
            ("有没有推荐的 GitHub 插件", "sensing-github"),
            ("接入 Google Sheets 同步数据", "sensing-google-workspace"),
            ("有没有好用的 Docker MCP", "sensing-docker"),
        ):
            py_cnt.unlink(missing_ok=True)
            proc = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps({"cwd": str(self.project), "lastUserInput": prompt_txt}, ensure_ascii=False),
                capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            ctx = json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn(expected_marker, ctx, prompt_txt)
            self.assertEqual(len(py_cnt.read_text(encoding="utf-8").splitlines()), 1, prompt_txt)


class WorkflowDistillationTests(HostFixture):
    """V3 workflow-distillation: pattern journal, kb:save delegation, audit/prune metabolism, and cold-start safety."""

    @staticmethod
    def _run_pj(*args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = pattern_journal.main(list(args))
            except SystemExit as exc:
                rc = int(exc.code) if isinstance(exc.code, int) else 2
        return rc, out.getvalue(), err.getvalue()

    @staticmethod
    def _install_kb(fixture: HostFixture, host: str, enabled: bool) -> None:
        if host == "claude":
            kb_dir = fixture.claude / "plugins" / "cache" / "kb-plugin"
            (kb_dir / ".claude-plugin").mkdir(parents=True, exist_ok=True)
            fixture.write_json(kb_dir / ".claude-plugin" / "plugin.json", {"name": "kb", "version": "1.0.0"})
            fixture.write_json(fixture.claude / "plugins" / "installed_plugins.json", {
                "plugins": {"kb@kb-mkt": [{"installPath": str(kb_dir)}]}
            })
            fixture.write_json(fixture.claude / "settings.json", {
                "enabledPlugins": {"kb@kb-mkt": enabled}
            })
        elif host == "codex":
            kb_dir = fixture.codex / "plugins" / "cache" / "kb-mkt" / "kb" / "1.0.0"
            (kb_dir / ".codex-plugin").mkdir(parents=True, exist_ok=True)
            fixture.write_json(kb_dir / ".codex-plugin" / "plugin.json", {"name": "kb", "version": "1.0.0"})
            fixture.codex.mkdir(parents=True, exist_ok=True)
            (fixture.codex / "config.toml").write_text(
                f'[plugins."kb@kb-mkt"]\nenabled = {"true" if enabled else "false"}\n',
                encoding="utf-8",
            )
        else:
            kb_dir = fixture.agy / "plugins" / "kb"
            (kb_dir / ".antigravity-plugin").mkdir(parents=True, exist_ok=True)
            fixture.write_json(kb_dir / ".antigravity-plugin" / "plugin.json", {"name": "kb", "version": "1.0.0"})
            if not enabled:
                fixture.write_json(fixture.agy / "config.json", {"plugins": {"kb": {"enabled": False}}})
            else:
                fixture.write_json(fixture.agy / "config.json", {"plugins": {"kb": {"enabled": True}}})

    def test_pattern_journal_cli_preview_confirm_and_safety_boundaries(self):
        # Zero subprocess inside new module
        pj_src = (HOOKS_DIR / "pattern_journal.py").read_text(encoding="utf-8")
        self.assertNotIn("import subprocess", pj_src)
        self.assertNotIn("import urllib", pj_src)

        jdir = self.tmp / "sg-state" / "pattern-journal"
        jfile = jdir / "journal.json"

        # Abbreviated --conf must fail (allow_abbrev=False)
        rc_abb, _o, _e = self._run_pj(
            "record", "--id", "auth-pitfall", "--signal", "workaround",
            "--summary", "SSO cookie issue", "--trigger", "cookie", "--conf",
        )
        self.assertEqual(rc_abb, 2)
        self.assertFalse(jfile.exists())

        # Preview writes nothing
        rc_prev, out_prev, _e = self._run_pj(
            "record", "--id", "auth-pitfall", "--signal", "workaround",
            "--summary", "SSO cookie issue", "--trigger", "cookie", "--json",
        )
        self.assertEqual(rc_prev, 0)
        self.assertFalse(json.loads(out_prev)["written"])
        self.assertFalse(jfile.exists())

        # Confirmed write succeeds and persists
        rc_ok, out_ok, _e = self._run_pj(
            "record", "--id", "auth-pitfall", "--signal", "workaround",
            "--summary", "SSO cookie issue", "--trigger", "cookie", "--confirm", "--json",
        )
        self.assertEqual(rc_ok, 0)
        self.assertTrue(json.loads(out_ok)["written"])
        self.assertTrue(jfile.is_file())

        # State inside git repo rejected
        repo_dir = self.tmp / "repo-pj"
        (repo_dir / ".git").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"SPEC_GUARD_STATE_DIR": str(repo_dir / "state")}, clear=False):
            rc_git, _o, _e = self._run_pj(
                "record", "--id", "x", "--signal", "repeat", "--summary", "s", "--trigger", "t", "--confirm", "--json"
            )
            self.assertEqual(rc_git, 2)
            self.assertFalse((repo_dir / "state").exists())

        # Oversized rejection on both preview & confirm (start from empty store so oversize triggers on write serialize)
        jfile.unlink()
        with mock.patch.object(pattern_journal, "MAX_STORE_BYTES", 220):
            rc_p, out_p, _e = self._run_pj(
                "record", "--id", "big-note", "--signal", "repeat", "--summary", "x" * 100, "--trigger", "t", "--json"
            )
            self.assertEqual(rc_p, 2)
            self.assertEqual(json.loads(out_p)["error"], "oversized-store")
            rc_c, out_c, _e = self._run_pj(
                "record", "--id", "big-note", "--signal", "repeat", "--summary", "x" * 100, "--trigger", "t", "--confirm", "--json"
            )
            self.assertEqual(rc_c, 2)
            self.assertEqual(json.loads(out_c)["error"], "oversized-store")

        # Write readback verification mismatch -> exit 4
        with mock.patch.object(pattern_journal, "_read_store_checked", side_effect=[
            (pattern_journal._empty_store(), [], False),
            (pattern_journal._empty_store(), ["invalid-store:pattern-journal:json"], True),
        ]):
            rc_rb, out_rb, _e = self._run_pj(
                "record", "--id", "rb-fail", "--signal", "repeat", "--summary", "s", "--trigger", "t", "--confirm", "--json"
            )
            self.assertEqual(rc_rb, 4)
            self.assertEqual(json.loads(out_rb)["error"], "write-verify-failed")

        # FIFO non-blocking check (bounded subprocess timeout so blocking read fails fast)
        fifo_dir = self.tmp / "fifo-pj" / "pattern-journal"
        fifo_dir.mkdir(parents=True)
        os.mkfifo(fifo_dir / "journal.json")
        fifo_env = os.environ.copy()
        fifo_env["SPEC_GUARD_STATE_DIR"] = str(self.tmp / "fifo-pj")
        fifo_code = (
            "import json, sys; "
            f"sys.path.insert(0, {str(HOOKS_DIR)!r}); "
            "import pattern_journal; "
            "st, diags = pattern_journal.load_journal(); "
            "print(json.dumps({'entries': st['entries'], 'diags': diags}))"
        )
        p_fifo = subprocess.run(
            [sys.executable, "-B", "-c", fifo_code],
            capture_output=True, text=True, env=fifo_env, timeout=5,
        )
        self.assertEqual(p_fifo.returncode, 0, p_fifo.stderr)
        fifo_res = json.loads(p_fifo.stdout)
        self.assertEqual(fifo_res["entries"], [])
        self.assertIn("invalid-store:pattern-journal:not-regular-file", fifo_res["diags"])

    def test_plan_three_hosts_kb_states_and_4plus1_levels(self):
        # Omitted --level -> model-forward guide only (zero writes), even when entry already records level=sop
        rc_g, out_g, _e = self._run_pj("plan", "--host", "claude", "--project", str(self.project), "--json")
        self.assertEqual(rc_g, 0)
        g_data = json.loads(out_g)
        self.assertEqual(g_data["mode"], "guide")
        self.assertFalse(g_data["written"])
        self.assertEqual(set(g_data["levels"]), {"kb", "sop", "skill", "script", "mcp-proposal"})

        self.assertEqual(self._run_pj(
            "record", "--id", "preset-sop", "--signal", "repeat", "--level", "sop",
            "--summary", "Preset level guide check", "--trigger", "preset-sop", "--confirm", "--json",
        )[0], 0)
        rc_idg, out_idg, _e = self._run_pj(
            "plan", "--id", "preset-sop", "--host", "claude", "--project", str(self.project), "--json"
        )
        self.assertEqual(rc_idg, 0)
        idg_data = json.loads(out_idg)
        self.assertEqual(idg_data["mode"], "guide")
        self.assertEqual(idg_data["recordedLevel"], "sop")
        self.assertEqual(set(idg_data["levels"]), {"kb", "sop", "skill", "script", "mcp-proposal"})

        # Skill skeleton YAML description escapes internal double quotes
        rc_sk, out_sk, _e = self._run_pj(
            "plan", "--level", "skill", "--host", "claude", "--project", str(self.project),
            "--summary", '修复 "timeout" 设置', "--json",
        )
        self.assertEqual(rc_sk, 0)
        sk_data = json.loads(out_sk)
        desc_line = [ln for ln in sk_data["skeleton"].splitlines() if ln.startswith("description:")][0]
        self.assertEqual(json.loads(desc_line.split("description:", 1)[1].strip()), '修复 "timeout" 设置')

        # Check kb three states (absent, disabled, enabled) across all 3 hosts
        for host in ("claude", "codex", "agy"):
            fix_absent = HostFixture()
            fix_absent.setUp()
            try:
                with mock.patch.dict(os.environ, {
                    "CLAUDE_CONFIG_DIR": str(fix_absent.claude),
                    "CODEX_HOME": str(fix_absent.codex),
                    "ANTIGRAVITY_CONFIG_DIR": str(fix_absent.agy),
                }):
                    p_abs = pattern_journal.plan_distillation("kb", project=fix_absent.project, host=host, summary="pitfall")
                    self.assertEqual(p_abs["kbPluginState"], "absent")
                    self.assertIsNone(p_abs["delegateTo"])
                    self.assertIn("markdownDraft", p_abs)

                    self._install_kb(fix_absent, host, enabled=False)
                    p_dis = pattern_journal.plan_distillation("kb", project=fix_absent.project, host=host, summary="pitfall")
                    self.assertEqual(p_dis["kbPluginState"], "disabled")
                    self.assertIsNone(p_dis["delegateTo"])
                    self.assertIn("markdownDraft", p_dis)

                    self._install_kb(fix_absent, host, enabled=True)
                    p_en = pattern_journal.plan_distillation("kb", project=fix_absent.project, host=host, summary="pitfall")
                    self.assertEqual(p_en["kbPluginState"], "enabled")
                    self.assertEqual(p_en["delegateTo"], "kb:save")
                    self.assertNotIn("markdownDraft", p_en)
            finally:
                fix_absent.doCleanups()

        # sop / skill / script / mcp-proposal checks (zero disk writes)
        for lvl in ("sop", "skill", "script"):
            rc_l, out_l, _e = self._run_pj("plan", "--level", lvl, "--host", "agy", "--project", str(self.project), "--json")
            self.assertEqual(rc_l, 0)
            d = json.loads(out_l)
            self.assertIn("communityFirstHint", d)
            self.assertFalse(d["written"])
        rc_m, out_m, _e = self._run_pj("plan", "--level", "mcp-proposal", "--host", "codex", "--project", str(self.project), "--json")
        self.assertEqual(rc_m, 0)
        dm = json.loads(out_m)
        self.assertFalse(dm["codeGenerationAllowed"])
        self.assertIn("proposalDraft", dm)
        self.assertFalse(dm["written"])

    def test_mark_distilled_cross_store_failures_and_idempotent_retry(self):
        self.assertEqual(self._run_pj(
            "record", "--id", "cf-deploy-sop", "--signal", "repeat",
            "--summary", "Always validate wrangler routes", "--trigger", "wrangler", "--confirm", "--json"
        )[0], 0)

        # Case 1: Step 1 (learned-tools) fails on capacity -> journal stays candidate
        with mock.patch.object(learned_tools, "MAX_ENTRIES", 0):
            rc_cap, out_cap, _e = self._run_pj(
                "mark-distilled", "--id", "cf-deploy-sop", "--level", "sop", "--artifact", "docs/cf-sop.md",
                "--register-tool", "--domain", "cloudflare", "--kind", "cli", "--tool", "wrangler", "--confirm", "--json",
            )
            self.assertEqual(rc_cap, 2)
            self.assertEqual(json.loads(out_cap)["error"], "capacity-reached")
        pj_after_cap, _ = pattern_journal.load_journal()
        self.assertEqual(pj_after_cap["entries"][0]["status"], "candidate")

        # Pre-seed learned-tools with hitCount=4 and preserved lastUsedAt
        self.assertEqual(LearnedToolsCliTests._run_cli(
            "adopt", "--id", "cf-deploy-sop", "--domain", "cloudflare", "--kind", "cli",
            "--tool", "wrangler", "--trigger", "wrangler", "--confirm", "--json"
        )[0], 0)
        for _ in range(4):
            self.assertEqual(LearnedToolsCliTests._run_cli("touch", "--id", "cf-deploy-sop", "--confirm", "--json")[0], 0)
        lt_before, _ = learned_tools.load_store()
        saved_hits = lt_before["entries"][0]["hitCount"]
        saved_last_used = lt_before["entries"][0]["lastUsedAt"]
        self.assertEqual(saved_hits, 4)

        # Case 2: Step 2 (journal write) fails with distinct tool -> learned-tools updated immediately while journal stays candidate
        with mock.patch.object(pattern_journal, "_atomic_write_store", side_effect=OSError("disk full")):
            rc_p2, out_p2, _e = self._run_pj(
                "mark-distilled", "--id", "cf-deploy-sop", "--level", "sop", "--artifact", "docs/cf-sop.md",
                "--register-tool", "--domain", "cloudflare", "--kind", "cli", "--tool", "wrangler-v2", "--confirm", "--json",
            )
            self.assertEqual(rc_p2, 2)
            d_p2 = json.loads(out_p2)
            self.assertTrue(d_p2["learnedToolsUpdated"])
            self.assertFalse(d_p2["journalUpdated"])

        lt_mid, _ = learned_tools.load_store()
        self.assertEqual(lt_mid["entries"][0]["tool"], "wrangler-v2")
        pj_mid, _ = pattern_journal.load_journal()
        self.assertEqual(pj_mid["entries"][0]["status"], "candidate")

        # Retry cleanly -> journal becomes distilled, learned-tools keeps wrangler-v2 with preserved hitCount & lastUsedAt
        rc_retry, out_retry, _e = self._run_pj(
            "mark-distilled", "--id", "cf-deploy-sop", "--level", "sop", "--artifact", "docs/cf-sop.md",
            "--register-tool", "--domain", "cloudflare", "--kind", "cli", "--tool", "wrangler-v2", "--confirm", "--json",
        )
        self.assertEqual(rc_retry, 0)
        self.assertTrue(json.loads(out_retry)["written"])
        pj_final, _ = pattern_journal.load_journal()
        self.assertEqual(pj_final["entries"][0]["status"], "distilled")
        lt_after, _ = learned_tools.load_store()
        self.assertEqual(len(lt_after["entries"]), 1)
        self.assertEqual(lt_after["entries"][0]["tool"], "wrangler-v2")
        self.assertEqual(lt_after["entries"][0]["hitCount"], saved_hits)
        self.assertEqual(lt_after["entries"][0]["lastUsedAt"], saved_last_used)

    def test_learned_tools_audit_overlap_touch_and_prune_concurrency_safety(self):
        # Create dummy user asset on disk to assert prune never deletes user files
        user_skill = self.project / ".claude" / "skills" / "custom-sop" / "SKILL.md"
        user_skill.parent.mkdir(parents=True, exist_ok=True)
        user_skill.write_text("# custom\n", encoding="utf-8")

        # Deterministic PATH + clock fixture for audit & prune checks
        fake_bin = self.tmp / "fake-bin"
        fake_bin.mkdir(exist_ok=True)
        present_cli = fake_bin / "my-present-cli"
        present_cli.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        os.chmod(present_cli, 0o755)
        fixed_now = datetime(2026, 6, 1, tzinfo=timezone.utc)

        # Configure official cloudflare MCP on claude to trigger single-entry overlap with cli:old-cf-cli & stale-and-overlap
        self.write_json(self.project / ".mcp.json", {"mcpServers": {"cloudflare": {"command": "npx"}}})
        old_ts = "2020-01-01T00:00:00Z"
        past_cd = "2020-01-01T00:00:00Z"
        recent_ts = "2026-05-20T00:00:00Z"
        tools_file = self.tmp / "sg-state" / "learned-tools" / "tools.json"
        tools_file.parent.mkdir(parents=True, exist_ok=True)
        tools_file.write_text(json.dumps({
            "schemaVersion": 1,
            "entries": [
                {
                    "id": "stale-python", "domain": "custom-py", "status": "adopted", "kind": "cli",
                    "tool": "my-present-cli", "triggers": ["py"], "note": "", "cooldownUntil": None,
                    "createdAt": old_ts, "updatedAt": old_ts, "lastUsedAt": old_ts, "hitCount": 2,
                },
                {
                    "id": "stale-and-overlap", "domain": "cloudflare", "status": "adopted", "kind": "cli",
                    "tool": "my-present-cli", "triggers": ["workers"], "note": "", "cooldownUntil": None,
                    "createdAt": old_ts, "updatedAt": old_ts, "lastUsedAt": old_ts, "hitCount": 1,
                },
                {
                    "id": "missing-cli", "domain": "custom-miss", "status": "adopted", "kind": "cli",
                    "tool": "definitely-missing-cli-xyz-999", "triggers": ["xyz"], "note": "", "cooldownUntil": None,
                    "createdAt": old_ts, "updatedAt": old_ts, "lastUsedAt": old_ts, "hitCount": 0,
                },
                {
                    "id": "old-cf-cli", "domain": "cloudflare", "status": "adopted", "kind": "cli",
                    "tool": "my-present-cli", "triggers": ["cf"], "note": "", "cooldownUntil": None,
                    "createdAt": recent_ts, "updatedAt": recent_ts, "lastUsedAt": recent_ts, "hitCount": 1,
                },
                {
                    "id": "expired-cool", "domain": "figma", "status": "dismissed", "kind": "mcp",
                    "tool": "none", "triggers": ["figma"], "note": "", "cooldownUntil": past_cd,
                    "createdAt": old_ts, "updatedAt": old_ts, "lastUsedAt": None, "hitCount": 0,
                },
            ],
        }), encoding="utf-8")

        with mock.patch.dict(os.environ, {"PATH": str(fake_bin)}, clear=False), mock.patch.object(
            learned_tools, "utc_now", return_value=fixed_now
        ):
            rc_aud, aud = LearnedToolsCliTests._run_cli(
                "audit", "--host", "claude", "--project", str(self.project), "--json"
            )
            self.assertEqual(rc_aud, 0)
            self.assertEqual(aud["summary"]["missingTool"], 1)
            self.assertGreaterEqual(aud["summary"]["stale"], 3)
            self.assertEqual(aud["summary"]["expiredDismiss"], 1)
            self.assertGreaterEqual(aud["summary"]["overlap"], 2)
            by_id = {x["id"]: x for x in aud["items"]}
            self.assertEqual(by_id["old-cf-cli"]["issues"], ["overlap"])  # single still-usable entry overlapping configured official MCP!
            self.assertEqual(by_id["expired-cool"]["issues"], ["expired-dismiss"])

            # Preview prune (default excludes overlap unless requested)
            rc_pr, pr_prev = LearnedToolsCliTests._run_cli(
                "prune", "--host", "claude", "--project", str(self.project), "--json"
            )
            self.assertEqual(rc_pr, 0)
            self.assertFalse(pr_prev["written"])
            self.assertIn("stale-python", pr_prev["candidateIds"])
            self.assertIn("stale-and-overlap", pr_prev["candidateIds"])
            self.assertIn("missing-cli", pr_prev["candidateIds"])
            self.assertIn("expired-cool", pr_prev["candidateIds"])
            self.assertNotIn("old-cf-cli", pr_prev["candidateIds"])

            # confirm without --ids must reject
            rc_noid, _o = LearnedToolsCliTests._run_cli(
                "prune", "--host", "claude", "--project", str(self.project), "--confirm", "--json"
            )
            self.assertEqual(rc_noid, 2)

            # Concurrent touch refreshes stale-python to healthy AND stale-and-overlap to overlap-only + new stale-new added
            self.assertEqual(LearnedToolsCliTests._run_cli("touch", "--id", "stale-python", "--confirm", "--json")[0], 0)
            self.assertEqual(LearnedToolsCliTests._run_cli("touch", "--id", "stale-and-overlap", "--confirm", "--json")[0], 0)
            cur_after_touch, _ = learned_tools.load_store()
            cur_after_touch["entries"].append({
                "id": "stale-new", "domain": "custom-new", "status": "adopted", "kind": "cli",
                "tool": "definitely-missing-cli-xyz-999", "triggers": ["new"], "note": "", "cooldownUntil": None,
                "createdAt": old_ts, "updatedAt": old_ts, "lastUsedAt": old_ts, "hitCount": 0,
            })
            tools_file.write_text(json.dumps(cur_after_touch), encoding="utf-8")

            # Confirm with previewed --ids (default categories) -> spares stale-python, spares overlap-only stale-and-overlap, spares unpreviewed stale-new
            bound_ids = ",".join(pr_prev["candidateIds"])
            rc_cf, cf_data = LearnedToolsCliTests._run_cli(
                "prune", "--host", "claude", "--project", str(self.project), "--ids", bound_ids, "--confirm", "--json"
            )
            self.assertEqual(rc_cf, 0)
            self.assertTrue(cf_data["written"])
            self.assertCountEqual(cf_data["skippedHealthyIds"], ["stale-python", "stale-and-overlap"])
            self.assertCountEqual(cf_data["removedIds"], ["missing-cli", "expired-cool"])
            remaining_ids = {e["id"] for e in learned_tools.load_store()[0]["entries"]}
            self.assertEqual(remaining_ids, {"stale-python", "stale-and-overlap", "old-cf-cli", "stale-new"})
            self.assertTrue(user_skill.is_file())

        # Codex companion plugin alias (`codex-browser`) marked ready when companion flag is True
        codex_aud = learned_tools.audit_store(
            {
                "schemaVersion": 1,
                "entries": [{
                    "id": "codex-br", "domain": "user-browser", "status": "adopted", "kind": "plugin",
                    "tool": "codex-browser", "triggers": ["browser"], "note": "", "cooldownUntil": None,
                    "createdAt": recent_ts, "updatedAt": recent_ts, "lastUsedAt": recent_ts, "hitCount": 1,
                }],
            },
            self.project,
            "codex",
            {"mcps": {}, "agent_skills": {"skills": {}}, "companions": {"codex-browser": True}},
            now=fixed_now,
        )
        self.assertEqual(codex_aud["items"][0]["issues"], [])

        # Single-entry official MCP overlap check isolated from duplicate domain entries
        with mock.patch.dict(os.environ, {"PATH": str(fake_bin)}, clear=False):
            single_mcp_aud = learned_tools.audit_store(
                {
                    "schemaVersion": 1,
                    "entries": [{
                        "id": "single-cf-cli", "domain": "cloudflare", "status": "adopted", "kind": "cli",
                        "tool": "my-present-cli", "triggers": ["cf"], "note": "", "cooldownUntil": None,
                        "createdAt": recent_ts, "updatedAt": recent_ts, "lastUsedAt": recent_ts, "hitCount": 1,
                    }],
                },
                self.project,
                "claude",
                {"mcps": {"cloudflare": "configured"}, "agent_skills": {"skills": {}}, "companions": {}},
                now=fixed_now,
            )
            self.assertEqual(single_mcp_aud["items"][0]["issues"], ["overlap"])
            self.assertIn("mcp:cloudflare", single_mcp_aud["items"][0]["overlapWith"])

    def test_v3_hook_zero_subprocess_cold_start_and_high_signal_gate(self):
        # Put corrupt text / "candidate" string into journal.json — normal prompts must stay at 0 python3 and 0 wc launches
        pj_dir = self.tmp / "sg-state" / "pattern-journal"
        pj_dir.mkdir(parents=True, exist_ok=True)
        (pj_dir / "journal.json").write_text('{"corrupt": "candidate"', encoding="utf-8")

        spy_bin = self.tmp / "spy-bin"
        spy_bin.mkdir()
        py_cnt = self.tmp / "py-v3.txt"
        wc_cnt = self.tmp / "wc-v3.txt"
        (spy_bin / "python3").write_text(f"#!/bin/sh\necho x >> '{py_cnt}'\nexec '{sys.executable}' \"$@\"\n", encoding="utf-8")
        (spy_bin / "wc").write_text(f"#!/bin/sh\necho x >> '{wc_cnt}'\nexec /usr/bin/wc \"$@\"\n", encoding="utf-8")
        os.chmod(spy_bin / "python3", 0o755)
        os.chmod(spy_bin / "wc", 0o755)

        env = os.environ.copy()
        env["SPEC_GUARD_HOST"] = "claude"
        env["SPEC_GUARD_SKILL_BRIDGE"] = "auto"
        env["PATH"] = f"{spy_bin}:{env.get('PATH', '')}"

        # Unit test prompt -> 0 python3, 0 wc
        p_ut = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "跑一下 Docker 解析器的单元测试"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_ut.returncode, 0)
        self.assertEqual(p_ut.stdout.strip(), "")
        self.assertFalse(py_cnt.exists())
        self.assertFalse(wc_cnt.exists())

        # JSON Unicode-escaped routine unit test prompt -> 0 python3, 0 wc
        py_cnt.unlink(missing_ok=True)
        p_ut_esc = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "跑一下单测"}, ensure_ascii=True),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_ut_esc.returncode, 0)
        self.assertEqual(p_ut_esc.stdout.strip(), "")
        self.assertFalse(py_cnt.exists())
        self.assertFalse(wc_cnt.exists())

        # Valid journal with "candidate" string in summary -> normal prompt still 0 python3 & 0 wc
        (pj_dir / "journal.json").write_text(json.dumps({
            "schemaVersion": 1,
            "entries": [{
                "id": "demo", "signal": "repeat", "level": None, "status": "candidate",
                "triggers": ["发布脚本"], "summary": "has candidate word in summary",
                "artifactRef": "", "cooldownUntil": None, "createdAt": "2026-12-14T00:00:00Z", "updatedAt": "2026-12-14T00:00:00Z",
            }],
        }), encoding="utf-8")
        p_norm = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "把局部变量 foo 改成 bar"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_norm.returncode, 0)
        self.assertEqual(p_norm.stdout.strip(), "")
        self.assertFalse(py_cnt.exists())
        self.assertFalse(wc_cnt.exists())

        # Bare "复盘一下" without candidate trigger or high-value signal -> silent (no popup)
        p_bare = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "lastUserInput": "复盘一下"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_bare.returncode, 0)
        self.assertEqual(p_bare.stdout.strip(), "")
        self.assertFalse(wc_cnt.exists())

        # High-value signal prompt -> emits distill-reflect (or candidate id) cleanly, including escaped quotes & "这次踩了不少坑"
        for sig_prompt in ("今天部署脚本踩坑绕弯半天才通，帮我复盘一下", "这次踩了不少坑", '把"登录"写成 SOP'):
            py_cnt.unlink(missing_ok=True)
            p_sig = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps({"cwd": str(self.project), "lastUserInput": sig_prompt}, ensure_ascii=False),
                capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
            )
            self.assertEqual(p_sig.returncode, 0, p_sig.stderr)
            ctx = json.loads(p_sig.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("<!-- sg-spot: distill-", ctx)
            self.assertFalse(wc_cnt.exists())

        # Doctor JSON + format check + spot --json compatibility + skillBridge=off
        rep = skill_router.doctor(self.project, "claude")
        self.assertIn("health", rep["learnedTools"])
        self.assertIn("patternJournal", rep)
        self.assertEqual(rep["patternJournal"]["candidate"], 1)
        self.assertIn("沉淀轨迹账本", skill_router.format_doctor_text(rep, zh=True))
        self.assertIn("patternJournal:", skill_router.format_doctor_text(rep, zh=False))

        # spot --json keeps legacy keys/types & respects skillBridge=off
        out_spot = io.StringIO()
        with contextlib.redirect_stdout(out_spot):
            skill_router.main(["spot", "--project", str(self.project), "--host", "claude", "--prompt", "hello", "--json"])
        sp_data = json.loads(out_spot.getvalue())
        self.assertEqual(sp_data["distillation"], [])
        self.assertEqual(sp_data["matched"], [])

        (self.project / ".agent").mkdir(exist_ok=True)
        (self.project / ".agent" / "config.json").write_text('{"version":1,"skillBridge":"off"}', encoding="utf-8")
        out_off = io.StringIO()
        with mock.patch.dict(os.environ, {"SPEC_GUARD_SKILL_BRIDGE": ""}, clear=False), contextlib.redirect_stdout(out_off):
            skill_router.main(["spot", "--project", str(self.project), "--host", "claude", "--prompt", "沉淀成 SOP", "--json"])
        self.assertEqual(json.loads(out_off.getvalue())["lines"], [])


class Phase1HostFusionTests(HostFixture):
    """Phase 1 regression tests: Codex $skill syntax, pipeline overrides, autopilot avoidance, and /plan read-only guard."""

    def test_codex_uses_dollar_skill_syntax(self):
        self.install_agent_skills("codex")
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        env_snapshot = skill_router.probe_environment(self.project, "codex")
        res = skill_router.route_spot("单测报错了，帮忙定位根因并修掉", "codex", env_snapshot, catalog, profiles)
        self.assertIn("$debugging-and-error-recovery", res["text"])
        self.assertNotIn("@debugging-and-error-recovery", res["text"])

    def test_route_pipeline_renders_override_notes_across_hosts(self):
        catalog, profiles = skill_router.load_registry(PLUGIN_ROOT)
        for host in ("agy", "codex", "claude"):
            self.install_agent_skills(host)
            env_snap = skill_router.probe_environment(self.project, host)
            res = skill_router.route_pipeline("design", host, env_snap, catalog, profiles, zh=True)
            self.assertIn("补足 /plan", res["line"], host)
        env_claude = skill_router.probe_environment(self.project, "claude")
        res_claude = skill_router.route_pipeline("design", "claude", env_claude, catalog, profiles, zh=True)
        self.assertIn("security-auditor", res_claude["line"])
        self.assertIn("/security-review", res_claude["line"])

    def test_autopilot_avoids_duplicate_generic_distill(self):
        gh = self.project / ".github"
        gh.mkdir(parents=True, exist_ok=True)
        (gh / "autopilot.yml").write_text("version: 1\nenabled: true\n", encoding="utf-8")
        out_on = io.StringIO()
        with contextlib.redirect_stdout(out_on):
            skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--prompt", "今天部署脚本踩坑绕弯半天才通，帮我复盘一下", "--json",
            ])
        self.assertEqual(json.loads(out_on.getvalue())["distillation"], [])

        (gh / "autopilot.yml").write_text("version: 1\nenabled: false\n", encoding="utf-8")
        out_off = io.StringIO()
        with contextlib.redirect_stdout(out_off):
            skill_router.main([
                "spot", "--project", str(self.project), "--host", "claude",
                "--prompt", "今天部署脚本踩坑绕弯半天才通，帮我复盘一下", "--json",
            ])
        self.assertEqual(json.loads(out_off.getvalue())["distillation"], ["distill-reflect"])

    def test_plan_mode_readonly_guard_and_two_phase_hints(self):
        (self.project / ".agent").mkdir(exist_ok=True)
        (self.project / ".agent" / "config.json").write_text(
            json.dumps({"version": 1, "workflow": "strict", "artifactLanguage": "zh-CN"}),
            encoding="utf-8",
        )
        env = os.environ.copy()
        env.update({
            "CLAUDE_PROJECT_DIR": str(self.project),
            "SPEC_GUARD_HOST": "claude",
            "SPEC_GUARD_SKILL_BRIDGE": "off",
        })
        env.pop("SPEC_GUARD_PERMISSION_MODE", None)

        def _run_hook(payload: dict, host_override: str = "claude") -> str:
            run_env = dict(env, SPEC_GUARD_HOST=host_override)
            if host_override != "claude":
                run_env.pop("CLAUDE_PROJECT_DIR", None)
            p = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps(payload, ensure_ascii=False),
                capture_output=True, text=True, cwd=str(self.project), env=run_env, timeout=10,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]

        # 1. IDLE in Claude Plan Mode vs normal mode
        idle_plan = _run_hook({"cwd": str(self.project), "prompt": "规划新功能", "permission_mode": "plan"})
        self.assertIn("只读 Plan Mode", idle_plan)
        self.assertNotIn("再写能力图并交审", idle_plan)
        idle_exec = _run_hook({"cwd": str(self.project), "prompt": "开始落盘"})
        self.assertIn("再写能力图并交审", idle_exec)
        m_plan = re.search(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->", idle_plan)
        m_exec = re.search(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->", idle_exec)
        self.assertIsNotNone(m_plan)
        self.assertIsNotNone(m_exec)
        self.assertNotEqual(m_plan.group(1), m_exec.group(1))

        # 2. MAP_ONLY in Claude Plan Mode
        (self.project / "spec").mkdir(exist_ok=True)
        (self.project / "spec" / "CAPABILITY-MAP.md").write_text(
            "# Capability Map: t\n\n| Module id | Responsibility | Depends on |\n|---|---|---|\n"
            "| a | x | — |\n| b | x | a |\n\nBuild order: a → b\n",
            encoding="utf-8",
        )
        map_plan = _run_hook({"cwd": str(self.project), "prompt": "规划模块", "permission_mode": "plan"})
        self.assertIn("只读 Plan Mode", map_plan)
        self.assertNotIn("写第一份模块 Spec", map_plan)

        # 3. NEEDS_SPEC (with spec/b.md present so SPECS > 0): Claude Plan Mode vs AGY/Codex two-phase hint
        (self.project / "spec" / "b.md").write_text("# b\n\n<!-- spec-guard: review approved -->\n\n## Objective\n\nb\n", encoding="utf-8")
        (self.project / ".agent" / "state.json").write_text(json.dumps({"activeModule": "a"}), encoding="utf-8")
        spec_plan = _run_hook({"cwd": str(self.project), "prompt": "规划 a", "permission_mode": "plan"})
        self.assertIn("只读 Plan Mode", spec_plan)
        self.assertNotIn("写 `spec/a.md`", spec_plan)
        for h in ("agy", "codex"):
            h_spec = _run_hook({"cwd": str(self.project), "lastUserInput": "规划 a"}, host_override=h)
            self.assertIn("宿主 Plan Mode", h_spec, h)

        # 4. NEEDS_PLAN: Claude Plan Mode vs AGY/Codex two-phase hint
        (self.project / "spec" / "a.md").write_text(
            "# a\n\n## Objective\n\nt\n",
            encoding="utf-8",
        )
        plan_plan = _run_hook({"cwd": str(self.project), "prompt": "拆任务", "permission_mode": "plan"})
        self.assertIn("只读 Plan Mode", plan_plan)
        self.assertNotIn("写 `tasks/a/plan.md`", plan_plan)
        for h in ("agy", "codex"):
            h_plan = _run_hook({"cwd": str(self.project), "lastUserInput": "拆任务"}, host_override=h)
            self.assertIn("宿主 Plan Mode", h_plan, h)

    def test_spot_unit_test_and_git_prompts_not_blocked_and_english_sensing_prefilter(self):
        env = os.environ.copy()
        env.update({
            "CLAUDE_PROJECT_DIR": str(self.project),
            "SPEC_GUARD_HOST": "claude",
            "SPEC_GUARD_SKILL_BRIDGE": "auto",
        })
        # Before agent-skills is installed, English sensing prompt must pass raw_may_match_sensing
        p_sense = subprocess.run(
            ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
            input=json.dumps({"cwd": str(self.project), "prompt": "which mcp works for Figma?"}, ensure_ascii=False),
            capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
        )
        self.assertEqual(p_sense.returncode, 0, p_sense.stderr)
        ctx_sense = json.loads(p_sense.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("sensing-figma", ctx_sense)

        self.install_agent_skills("claude")
        cases = (
            ("帮我给这个模块编写单元测试", "test-driven-development"),
            ("write unit tests for parser.py", "test-driven-development"),
            ("帮我审查一下 git diff", "code-review-and-quality"),
            ("帮我用 git rebase 合并提交历史", "git-workflow-and-versioning"),
        )
        for prompt, expected_skill in cases:
            p = subprocess.run(
                ["/bin/bash", str(HOOKS_DIR / "phase-guard.sh")],
                input=json.dumps({"cwd": str(self.project), "prompt": prompt}, ensure_ascii=False),
                capture_output=True, text=True, cwd=str(self.project), env=env, timeout=10,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn(expected_skill, ctx, prompt)

    def test_has_active_autopilot_edge_cases(self):
        target_dir = self.tmp / "ext-gh"
        target_dir.mkdir()
        (target_dir / "autopilot.yml").write_text("version: 1\nenabled: true\n", encoding="utf-8")
        gh = self.project / ".github"
        os.symlink(target_dir, gh)
        self.assertFalse(skill_router._has_active_autopilot(self.project))

        gh.unlink()
        gh.mkdir(parents=True, exist_ok=True)
        (gh / "autopilot.yml").write_text("version: 1\nmeta:\n  enabled: false\n", encoding="utf-8")
        self.assertTrue(skill_router._has_active_autopilot(self.project))

        (gh / "autopilot.yml").write_text("version: 1\nenabled: False\n", encoding="utf-8")
        self.assertFalse(skill_router._has_active_autopilot(self.project))


if __name__ == "__main__":
    unittest.main()
