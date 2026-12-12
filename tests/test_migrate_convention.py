#!/usr/bin/env python3
"""Tests for `migrate_convention.py` (legacy CLAUDE.md/AGENTS.md -> pure `.agent/config.json`)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from _paths import HOOKS_DIR, ensure_hooks_on_path

ensure_hooks_on_path()

HERE = HOOKS_DIR
TEMPLATES = HERE.parent / "templates"
SCRIPT = str(HERE / "migrate_convention.py")
BLOCK_TOOL = HERE / "managed-block.py"


def _deps():
    here = str(HERE)
    if here not in sys.path:
        sys.path.insert(0, here)
    import migrate_convention
    import project_config
    import project_link
    return migrate_convention, project_config, project_link


CLAUDE_BEGIN = "<!-- BEGIN:agent-skills-convention -->"
CLAUDE_END = "<!-- END:agent-skills-convention -->"
CODEX_BEGIN = "<!-- BEGIN:spec-guard-codex-convention -->"
CODEX_END = "<!-- END:spec-guard-codex-convention -->"
LOCAL_BEGIN = "<!-- BEGIN:spec-guard-local -->"
LOCAL_END = "<!-- END:spec-guard-local -->"


def _compose_block(template_name: str, begin: str, end: str, local_lines: list[str] | None = None,
                   hand_lines: list[str] | None = None, retired_rule: str | None = None) -> str:
    body = (TEMPLATES / template_name).read_text(encoding="utf-8").splitlines()
    if retired_rule:
        rule_lines = [l for l in (TEMPLATES / retired_rule).read_text(encoding="utf-8").splitlines()
                      if not l.startswith("<!-- spec-guard: retired")]
        body = body + [""] + rule_lines
    if hand_lines:
        body = list(hand_lines) + [""] + body
    if local_lines:
        body = body + ["", LOCAL_BEGIN, *local_lines, LOCAL_END]
    return "\n".join([begin, "", *body, "", end]) + "\n"


def _run_migrate(project: Path, *args: str) -> tuple[int, str, str]:
    done = subprocess.run(
        [sys.executable, "-B", SCRIPT, "--project", str(project), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )
    return done.returncode, done.stdout, done.stderr


class MigrateConventionTest(unittest.TestCase):
    def _seed_spec_and_tasks(self, root: Path) -> dict[Path, bytes]:
        (root / "spec" / "overall").mkdir(parents=True, exist_ok=True)
        (root / "tasks" / "alpha").mkdir(parents=True, exist_ok=True)
        (root / ".agent").mkdir(parents=True, exist_ok=True)
        files = {
            root / "spec" / "CAPABILITY-MAP.md": b"# Capability Map\n\n| Module id | Responsibility | Depends on |\n|---|---|---|\n| alpha | core | \xe2\x80\x94 |\n\nBuild order: alpha\n",
            root / "spec" / "alpha.md": b"# Spec: alpha\n\n<!-- spec-guard: review approved -->\n",
            root / "tasks" / "alpha" / "plan.md": b"# Plan\n",
            root / "tasks" / "alpha" / "todo.md": b"- [x] task 1\n",
            root / ".agent" / "state.json": b'{"activeModule":"alpha"}\n',
        }
        for path, raw in files.items():
            path.write_bytes(raw)
        return files

    def test_preview_default_and_dry_run_never_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = self._seed_spec_and_tasks(root)
            claude_md = root / "CLAUDE.md"
            claude_orig = "# Project Notes\n\n" + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            claude_md.write_text(claude_orig, encoding="utf-8")

            for flag_set in ((), ("--dry-run",)):
                code, out, err = _run_migrate(root, *flag_set)
                self.assertEqual(code, 0, out + err)
                self.assertIn("dry-run", out)
                self.assertEqual(claude_md.read_text(encoding="utf-8"), claude_orig)
                self.assertFalse((root / ".agent" / "config.json").exists())
                for path, raw in artifacts.items():
                    self.assertEqual(path.read_bytes(), raw)

            code, _out, err = _run_migrate(root, "--dry-run", "--confirm")
            self.assertEqual(code, 2, err)

    def test_both_sides_preserved_local_section_and_retired_keys_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = self._seed_spec_and_tasks(root)
            (root / ".agent" / "config.json").write_text(
                json.dumps({
                    "version": 1,
                    "artifactLanguage": "zh-CN",
                    "moduleConcurrency": "off",
                    "autonomyTier": "standard",
                    "moduleAutonomy": {"alpha": "relaxed"},
                    "customFutureKey": {"keep": True},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "CLAUDE.md").write_text(
                "# Claude Header\n\n"
                + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END,
                                 local_lines=["- 项目保留规则 A", "- 项目保留规则 B"],
                                 retired_rule="claude-dispatch-rule.md")
                + "\n## Tail Section\nkeep tail\n",
                encoding="utf-8",
            )
            (root / "AGENTS.md").write_text(
                "# Agents Header\n\n"
                + _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END,
                                 local_lines=["- Codex 本地保留行"])
                + "\nFooter text\n",
                encoding="utf-8",
            )

            _, project_config, _ = _deps()
            code, out, err = _run_migrate(root, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            report = json.loads(out)
            self.assertEqual(report["status"], "migrated")
            self.assertEqual(report["preservedLocalLines"], 3)
            self.assertEqual(report["config"]["addedWorkflow"], "strict")
            self.assertEqual(sorted(report["config"]["removedRetiredKeys"]), ["autonomyTier", "moduleAutonomy"])

            self.assertEqual(
                (root / "CLAUDE.md").read_text(encoding="utf-8"),
                "# Claude Header\n\n- 项目保留规则 A\n- 项目保留规则 B\n\n## Tail Section\nkeep tail\n",
            )
            self.assertEqual(
                (root / "AGENTS.md").read_text(encoding="utf-8"),
                "# Agents Header\n\n- Codex 本地保留行\n\nFooter text\n",
            )
            _, project_config, project_link = _deps()
            cfg = json.loads((root / ".agent" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg["workflow"], "strict")
            self.assertEqual(cfg["artifactLanguage"], "zh-CN")
            self.assertEqual(cfg["moduleConcurrency"], "off")
            self.assertEqual(cfg["customFutureKey"], {"keep": True})
            self.assertNotIn("autonomyTier", cfg)
            self.assertNotIn("moduleAutonomy", cfg)
            self.assertTrue(project_link.enabled(root))

            for path, raw in artifacts.items():
                self.assertEqual(path.read_bytes(), raw)

            # Second run is cleanly idempotent
            code2, out2, _ = _run_migrate(root, "--confirm", "--json")
            self.assertEqual(code2, 0, out2)
            self.assertEqual(json.loads(out2)["status"], "already-migrated")

    def test_hand_edited_lines_fail_atomically_across_both_files_until_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifacts = self._seed_spec_and_tasks(root)
            claude_orig = _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            agents_orig = _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END,
                                         hand_lines=["- 一条未放入本地段的手写规则"])
            (root / "CLAUDE.md").write_text(claude_orig, encoding="utf-8")
            (root / "AGENTS.md").write_text(agents_orig, encoding="utf-8")

            # Preview succeeds with warning metadata and zero changes
            code, out, err = _run_migrate(root, "--dry-run", "--json")
            self.assertEqual(code, 0, out + err)
            preview = json.loads(out)
            self.assertFalse(preview["canApply"])
            self.assertEqual(preview["blocks"][1]["needsAcceptRemovals"], ["- 一条未放入本地段的手写规则"])

            # Confirm without --accept-removals refuses BOTH CLAUDE.md and AGENTS.md atomically
            code, out, err = _run_migrate(root, "--confirm")
            self.assertEqual(code, 1, out + err)
            self.assertNotIn("✅", out)
            self.assertNotIn("已移除", out)
            self.assertNotIn("已更新", out)
            self.assertIn("未改动任何文件", out)
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), claude_orig)
            self.assertFalse(os.path.lexists(root / ".agent" / "config.json"))
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), agents_orig)
            self.assertFalse((root / ".agent" / "config.json").exists())

            # With --accept-removals --confirm succeeds cleanly
            _, project_config, _ = _deps()
            code, out, err = _run_migrate(root, "--confirm", "--accept-removals")
            self.assertEqual(code, 0, out + err)
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), "")
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), "")
            self.assertEqual(project_config.load(root)[0].get("workflow"), "strict")
            for path, raw in artifacts.items():
                self.assertEqual(path.read_bytes(), raw)

    def test_preserves_lite_workflow_and_skips_thin_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_spec_and_tasks(root)
            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "workflow": "lite"}), encoding="utf-8"
            )
            thin = "<!-- BEGIN:spec-guard -->\n\npointer\n\n<!-- END:spec-guard -->\n"
            (root / "AGENTS.md").write_text(
                thin + "\n" + _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END),
                encoding="utf-8",
            )
            _, project_config, _ = _deps()
            code, out, err = _run_migrate(root, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            rep = json.loads(out)
            self.assertEqual(rep["config"]["preservedWorkflow"], "lite")
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), thin + "\n")
            self.assertEqual(project_config.load(root)[0]["workflow"], "lite")

    def test_broken_config_refused_atomically_without_touching_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text("{not-json", encoding="utf-8")
            agents_orig = _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END)
            (root / "AGENTS.md").write_text(agents_orig, encoding="utf-8")

            code, out, err = _run_migrate(root, "--confirm")
            self.assertEqual(code, 2, out + err)
            self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), agents_orig)
            self.assertEqual((root / ".agent" / "config.json").read_bytes(), b"{not-json")

    def test_symlink_targets_and_agent_dir_refused_without_writing_outside(self):
        migrate_convention, _pc, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / "outside"
            outside.mkdir()
            ext_md = outside / "ext.md"
            ext_md_bytes = _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END).encode("utf-8")
            ext_md.write_bytes(ext_md_bytes)
            ext_cfg = outside / "ext_cfg.json"
            ext_cfg.write_bytes(b'{"version": 1, "autonomyTier": "standard"}\n')

            # Case 1: symlink AGENTS.md
            root1 = Path(tmp) / "r1"
            root1.mkdir()
            (root1 / "AGENTS.md").symlink_to(ext_md)
            with self.assertRaises(migrate_convention.MigrationError) as ctx1:
                migrate_convention.run_migration(root1, confirm=True, accept_removals=False)
            self.assertEqual(ctx1.exception.code, "symlink-target")
            self.assertEqual(ext_md.read_bytes(), ext_md_bytes)
            self.assertEqual(os.readlink(root1 / "AGENTS.md"), str(ext_md))
            self.assertFalse((root1 / ".agent").exists())

            # Case 2: symlink .agent/config.json
            root2 = Path(tmp) / "r2"
            (root2 / ".agent").mkdir(parents=True)
            (root2 / "AGENTS.md").write_bytes(ext_md_bytes)
            (root2 / ".agent" / "config.json").symlink_to(ext_cfg)
            with self.assertRaises(migrate_convention.MigrationError) as ctx2:
                migrate_convention.run_migration(root2, confirm=True, accept_removals=False)
            self.assertEqual(ctx2.exception.code, "config-symlink")
            self.assertEqual(os.readlink(root2 / ".agent" / "config.json"), str(ext_cfg))
            self.assertEqual(ext_cfg.read_bytes(), b'{"version": 1, "autonomyTier": "standard"}\n')
            self.assertEqual((root2 / "AGENTS.md").read_bytes(), ext_md_bytes)

            # Case 3: symlink .agent directory
            root3 = Path(tmp) / "r3"
            root3.mkdir()
            (root3 / "AGENTS.md").write_bytes(ext_md_bytes)
            ext_dir = outside / "agent_dir"
            ext_dir.mkdir()
            (ext_dir / "config.json").write_bytes(b'{"version": 1}\n')
            (root3 / ".agent").symlink_to(ext_dir)
            with self.assertRaises(migrate_convention.MigrationError) as ctx3:
                migrate_convention.run_migration(root3, confirm=True, accept_removals=False)
            self.assertEqual(ctx3.exception.code, "agent-dir-unsafe")
            self.assertEqual(os.readlink(root3 / ".agent"), str(ext_dir))
            self.assertEqual(sorted(p.name for p in ext_dir.iterdir()), ["config.json"])
            self.assertEqual((ext_dir / "config.json").read_bytes(), b'{"version": 1}\n')
            self.assertEqual((root3 / "AGENTS.md").read_bytes(), ext_md_bytes)

    def test_real_legacy_repo_shapes_anonymized(self):
        """Regression fixtures matching anonymized real-world legacy repository layouts."""
        _, _, project_link = _deps()
        # Shape A: AGENTS.md legacy block + `.agent/config.json` with moduleConcurrency=off (no workflow)
        with tempfile.TemporaryDirectory() as tmp_a:
            root_a = Path(tmp_a)
            self._seed_spec_and_tasks(root_a)
            (root_a / ".agent" / "config.json").write_text(
                '{\n  "version": 1,\n  "moduleConcurrency": "off"\n}\n',
                encoding="utf-8",
            )
            (root_a / "AGENTS.md").write_text(
                "# repo-a — 项目上下文\n\n正文保持不变。\n\n"
                + _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END),
                encoding="utf-8",
            )
            code, out, err = _run_migrate(root_a, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            self.assertEqual((root_a / "AGENTS.md").read_text(encoding="utf-8"), "# repo-a — 项目上下文\n\n正文保持不变。\n\n")
            cfg_a = json.loads((root_a / ".agent" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg_a, {"version": 1, "moduleConcurrency": "off", "workflow": "strict"})
            self.assertTrue(project_link.enabled(root_a))

        # Shape B: AGENTS.md legacy block + NO .agent/config.json at all
        with tempfile.TemporaryDirectory() as tmp_b:
            root_b = Path(tmp_b)
            self._seed_spec_and_tasks(root_b)
            (root_b / "AGENTS.md").write_text(
                _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END)
                + "\n## 项目规则\n保留项目规则。\n",
                encoding="utf-8",
            )
            code, out, err = _run_migrate(root_b, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            self.assertEqual((root_b / "AGENTS.md").read_text(encoding="utf-8"), "\n## 项目规则\n保留项目规则。\n")
            cfg_b = json.loads((root_b / ".agent" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(cfg_b, {"version": 1, "workflow": "strict"})
            self.assertTrue(project_link.enabled(root_b))

    def test_partial_write_failure_rolls_back_all_modified_files(self):
        migrate_convention, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_orig = "# C\n\n" + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            agents_orig = "# A\n\n" + _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END)
            (root / "CLAUDE.md").write_text(claude_orig, encoding="utf-8")
            (root / "AGENTS.md").write_text(agents_orig, encoding="utf-8")
            (root / "CLAUDE.md").chmod(0o644)

            def tree_snapshot(base: Path) -> dict[str, tuple[str, bytes | None]]:
                snap: dict[str, tuple[str, bytes | None]] = {}
                for p in sorted(base.rglob("*")):
                    rel = str(p.relative_to(base))
                    snap[rel] = ("dir", None) if p.is_dir() else ("file", p.read_bytes())
                return snap

            before_tree = tree_snapshot(root)
            fault_injected = False
            orig_write = project_config._write_atomic_checked

            def failing_write(path, *args, **kwargs):
                nonlocal fault_injected
                if Path(path).name == "config.json":
                    self.assertEqual((root / "CLAUDE.md").read_bytes(), b"# C\n\n")
                    self.assertEqual((root / "AGENTS.md").read_bytes(), b"# A\n\n")
                    fault_injected = True
                    raise OSError("disk-full-simulated")
                return orig_write(path, *args, **kwargs)

            project_config._write_atomic_checked = failing_write
            try:
                with self.assertRaises(migrate_convention.MigrationError) as ctx:
                    migrate_convention.run_migration(root, confirm=True, accept_removals=False)
                self.assertTrue(fault_injected)
                self.assertEqual(ctx.exception.code, "config-write-failed")
            finally:
                project_config._write_atomic_checked = orig_write

            self.assertEqual(tree_snapshot(root), before_tree)
            self.assertEqual((root / "CLAUDE.md").stat().st_mode & 0o777, 0o644)

    def test_concurrent_config_edit_aborts_and_rolls_back_markdown(self):
        migrate_convention, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_orig = "# C\n\n" + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            (root / "CLAUDE.md").write_text(claude_orig, encoding="utf-8")
            (root / ".agent").mkdir()
            old_cfg = '{"version": 1, "autonomyTier": "standard"}\n'
            new_cfg = '{"version": 1, "artifactLanguage": "zh-CN"}\n'
            (root / ".agent" / "config.json").write_text(old_cfg, encoding="utf-8")

            orig_write = project_config._write_atomic_checked

            def racy_write(path, *args, **kwargs):
                res = orig_write(path, *args, **kwargs)
                if Path(path).name == "CLAUDE.md":
                    (root / ".agent" / "config.json").write_text(new_cfg, encoding="utf-8")
                return res

            project_config._write_atomic_checked = racy_write
            try:
                with self.assertRaises(migrate_convention.MigrationError) as ctx:
                    migrate_convention.run_migration(root, confirm=True, accept_removals=False)
                self.assertEqual(ctx.exception.code, "concurrent-modification")
            finally:
                project_config._write_atomic_checked = orig_write

            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), claude_orig)
            self.assertEqual((root / ".agent" / "config.json").read_text(encoding="utf-8"), new_cfg)

    def test_zero_byte_markdown_output_rolls_back_cleanly_and_detects_concurrent_recreate(self):
        migrate_convention, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_only_block = _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            (root / "CLAUDE.md").write_text(claude_only_block, encoding="utf-8")
            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text('{"version": 1}\n', encoding="utf-8")

            orig_write = project_config._write_atomic_checked

            def fail_cfg(path, *args, **kwargs):
                if Path(path).name == "config.json":
                    self.assertEqual((root / "CLAUDE.md").read_bytes(), b"")
                    raise OSError("disk-full")
                return orig_write(path, *args, **kwargs)

            project_config._write_atomic_checked = fail_cfg
            try:
                with self.assertRaises(migrate_convention.MigrationError) as ctx:
                    migrate_convention.run_migration(root, confirm=True, accept_removals=False)
                self.assertNotIn("rollback incomplete", ctx.exception.message)
            finally:
                project_config._write_atomic_checked = orig_write
            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), claude_only_block)

            def recreate_empty_then_fail(path, *args, **kwargs):
                if Path(path).name == "config.json":
                    # 先创建同目录新文件再原子 replace，防止 Linux ext4/tmpfs 立即复用刚 unlink 的 inode
                    recreated = root / ".CLAUDE.md.recreated"
                    recreated.write_bytes(b"")
                    recreated.replace(root / "CLAUDE.md")
                    raise OSError("disk-full")
                return orig_write(path, *args, **kwargs)

            project_config._write_atomic_checked = recreate_empty_then_fail
            try:
                with self.assertRaises(migrate_convention.MigrationError) as ctx:
                    migrate_convention.run_migration(root, confirm=True, accept_removals=False)
                self.assertIn("rollback incomplete", ctx.exception.message)
                self.assertIn("CLAUDE.md", ctx.exception.message)
            finally:
                project_config._write_atomic_checked = orig_write
            self.assertEqual((root / "CLAUDE.md").read_bytes(), b"")

    def test_rollback_helper_rejects_missing_snapshot(self):
        _mc, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cfg.json"
            p.write_bytes(b'{"version":1,"workflow":"off"}\n')
            st = p.stat()
            ok, reason = project_config.rollback_file_checked(
                p, True, None, None, b'{"version":1,"workflow":"off"}\n', (st.st_dev, st.st_ino)
            )
            self.assertFalse(ok)
            self.assertIn("missing", reason)
            ok2, reason2 = project_config.rollback_file_checked(
                p, True, b'{"version":1}\n', None, None, None
            )
            self.assertFalse(ok2)
            self.assertIn("missing", reason2)

            state_p = Path(tmp) / "state.json"
            def _race_create(_encoded, _id):
                state_p.write_bytes(b'{"activeModule":"other"}\n')
            with self.assertRaises(FileExistsError):
                project_config._write_atomic_checked(
                    state_p, b'{"activeModule":""}\n', expected_existed=False, mode=0o644, before_replace=_race_create
                )
            self.assertEqual(state_p.read_bytes(), b'{"activeModule":"other"}\n')

            # Pre-commit journal: landed vs never-landed vs concurrent-edit
            j_file = Path(tmp) / "journaled.txt"
            j_file.write_bytes(b"orig\n")
            j_st = j_file.stat()
            ok_noop, _ = project_config.rollback_journal_entry(
                j_file, True, b"orig\n", (j_st.st_dev, j_st.st_ino), 0o644, b"after\n", (0, 0)
            )
            self.assertTrue(ok_noop)
            self.assertEqual(j_file.read_bytes(), b"orig\n")

            # atomic_move_no_overwrite & rollback_move_checked
            mv_dir = Path(tmp) / "mvdir"
            mv_dir.mkdir()
            src_s = mv_dir / "state.json"
            dst_s = mv_dir / "state.json.disabled"
            src_s.write_bytes(b'{"activeModule":"alpha"}\n')
            dst_s.write_bytes(b'{"activeModule":"old"}\n')
            s_st = src_s.stat()
            ok_mv, _ = project_config.atomic_move_no_overwrite(
                src_s, dst_s, b'{"activeModule":"alpha"}\n', (s_st.st_dev, s_st.st_ino), root=mv_dir.parent
            )
            self.assertFalse(ok_mv)
            self.assertEqual(src_s.read_bytes(), b'{"activeModule":"alpha"}\n')
            self.assertEqual(dst_s.read_bytes(), b'{"activeModule":"old"}\n')

            # Half-completed move: both src and dst point to the same inode & bytes
            half_dir = Path(tmp) / "halfmv"
            half_dir.mkdir()
            h_src = half_dir / "state.json"
            h_dst = half_dir / "state.json.disabled"
            h_payload = b'{"activeModule":"alpha"}\n'
            h_src.write_bytes(h_payload)
            os.link(h_src, h_dst)
            h_st = h_src.stat()
            ok_half, reason_half = project_config.rollback_move_checked(
                h_src, h_dst, h_payload, (h_st.st_dev, h_st.st_ino), root=half_dir.parent
            )
            self.assertTrue(ok_half, reason_half)
            self.assertEqual(h_src.read_bytes(), h_payload)
            self.assertFalse(os.path.lexists(h_dst))

    def test_preserves_crlf_and_surrounding_blank_lines_byte_for_byte(self):
        migrate_convention, _pc, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before_bytes = (
                b"# Header\r\n\r\n"
                + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END, local_lines=["", "local rule", ""]).replace("\n", "\r\n").encode("utf-8")
                + b"\r\n# Footer\r\n"
            )
            (root / "CLAUDE.md").write_bytes(before_bytes)
            code, out, err = _run_migrate(root, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            expected = b"# Header\r\n\r\n\r\nlocal rule\r\n\r\n\r\n# Footer\r\n"
            self.assertEqual((root / "CLAUDE.md").read_bytes(), expected)

    def test_unrelated_workflow_config_concurrent_delete_aborts_and_rolls_back(self):
        migrate_convention, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            claude_orig = "# C\n\n" + _compose_block("claude-block-local.md", CLAUDE_BEGIN, CLAUDE_END)
            (root / "CLAUDE.md").write_text(claude_orig, encoding="utf-8")
            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text('{"version": 1, "workflow": "strict"}\n', encoding="utf-8")

            orig_write = project_config._write_atomic_checked

            def delete_cfg_after_md(path, *args, **kwargs):
                res = orig_write(path, *args, **kwargs)
                if Path(path).name == "CLAUDE.md":
                    (root / ".agent" / "config.json").unlink()
                return res

            project_config._write_atomic_checked = delete_cfg_after_md
            try:
                with self.assertRaises(migrate_convention.MigrationError) as ctx:
                    migrate_convention.run_migration(root, confirm=True, accept_removals=False)
                self.assertEqual(ctx.exception.code, "concurrent-modification")
            finally:
                project_config._write_atomic_checked = orig_write

            self.assertEqual((root / "CLAUDE.md").read_text(encoding="utf-8"), claude_orig)
            self.assertFalse(os.path.lexists(root / ".agent" / "config.json"))

    def test_unrelated_empty_directory_is_nothing_to_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, project_config, _ = _deps()
            code, out, err = _run_migrate(root, "--confirm", "--json")
            self.assertEqual(code, 0, out + err)
            self.assertEqual(json.loads(out)["status"], "nothing-to-migrate")
            self.assertFalse((root / ".agent").exists())

    def test_cli_relative_project_path_from_parent(self):
        _, project_config, _ = _deps()
        script = str(HOOKS_DIR / "migrate_convention.py")
        with tempfile.TemporaryDirectory() as parent:
            repo = Path(parent) / "repo"
            self._seed_spec_and_tasks(repo)
            (repo / "AGENTS.md").write_text(
                "# Repo\n\n" + _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END),
                encoding="utf-8",
            )
            done = subprocess.run(
                [sys.executable, "-B", script, "--project", "repo", "--confirm", "--json"],
                cwd=parent,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertFalse((repo / "repo").exists())
            self.assertFalse((Path(parent) / ".agent").exists())
            self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), "# Repo\n\n")
            self.assertEqual(project_config.load(repo)[0].get("workflow"), "strict")

    def test_config_overflow_rejected_before_any_writes(self):
        migrate_convention, project_config, _pl = _deps()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._seed_spec_and_tasks(root)
            agents_orig = _compose_block("codex-block-local.md", CODEX_BEGIN, CODEX_END)
            (root / "AGENTS.md").write_text(agents_orig, encoding="utf-8")
            compact = json.dumps({"version": 1, "note": "x" * 65500}, separators=(",", ":")) + "\n"
            self.assertLessEqual(len(compact.encode("utf-8")), project_config.MAX_BYTES)
            (root / ".agent" / "config.json").write_text(compact, encoding="utf-8")

            for args in (("--dry-run", "--json"), ("--confirm", "--json")):
                code, out, err = _run_migrate(root, *args)
                self.assertEqual(code, 2, out + err)
                self.assertIn("config-too-large", out + err)
                self.assertEqual((root / "AGENTS.md").read_text(encoding="utf-8"), agents_orig)
                self.assertEqual((root / ".agent" / "config.json").read_text(encoding="utf-8"), compact)


if __name__ == "__main__":
    unittest.main()
