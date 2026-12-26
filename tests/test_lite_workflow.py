#!/usr/bin/env python3
"""Tests for `workflow: lite` non-blocking stage flow and `lite_cli.py` multi-workspace checks."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from _paths import HOOKS_DIR, ensure_hooks_on_path

ensure_hooks_on_path()

HERE = HOOKS_DIR
sys.path.insert(0, str(HERE))

import lite_cli  # noqa: E402
import module_stage  # noqa: E402
import project_config  # noqa: E402


MAP_TEXT = (
    "# Capability Map\n\n"
    "### M1 核心基线\n\n"
    "| Module id | Responsibility | Depends on |\n"
    "|---|---|---|\n"
    "| alpha | core feature | — |\n\n"
    "Build order: alpha\n"
)


PASS_MAP = (
    "| Module id | Responsibility | Depends on | Status |\n|---|---|---|---|\n"
    "| alpha | x | — | PASS |\n| beta | y | alpha | PASS |\n\nBuild order: alpha → beta\n"
)


def _setup_project(root: Path, workflow: str) -> None:
    (root / ".agent").mkdir(parents=True, exist_ok=True)
    (root / ".agent" / "config.json").write_text(
        json.dumps({"version": 1, "artifactLanguage": "zh-CN", "workflow": workflow}),
        encoding="utf-8",
    )
    (root / ".agent" / "state.json").write_text(
        json.dumps({"activeModule": "alpha"}),
        encoding="utf-8",
    )
    (root / "spec").mkdir(parents=True, exist_ok=True)
    (root / "spec" / "CAPABILITY-MAP.md").write_text(MAP_TEXT, encoding="utf-8")
    (root / "spec" / "alpha.md").write_text(
        "# Spec: alpha\n\n<!-- spec-guard: flow v2 tier=normal -->\n\n## 目标\nBuild alpha.\n\n- S1 支持查询与状态汇报\n",
        encoding="utf-8",
    )
    task_dir = root / "tasks" / "alpha"
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "plan.md").write_text("# Plan\n", encoding="utf-8")
    (task_dir / "todo.md").write_text("- [x] 建表与契约\n- [ ] 补单测\n", encoding="utf-8")


class LiteWorkflowTest(unittest.TestCase):
    def test_pass_or_no_live_tasks_does_not_restart_planning(self):
        import os

        for workflow in ("strict", "lite"):
            with self.subTest(workflow=workflow), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / ".agent").mkdir()
                (root / ".agent/config.json").write_text(
                    json.dumps({"version": 1, "workflow": workflow, "artifactLanguage": "zh-CN"}), encoding="utf-8")
                (root / "spec").mkdir()
                path = root / "spec/CAPABILITY-MAP.md"

                def hint(host="codex"):
                    out = subprocess.check_output(
                        ["/bin/bash", str(HERE / "phase-guard.sh")], stdin=subprocess.DEVNULL, text=True,
                        env={**os.environ, "CLAUDE_PROJECT_DIR": tmp, "SPEC_GUARD_HOST": host})
                    return json.loads(out)["hookSpecificOutput"]["additionalContext"]

                path.write_text(PASS_MAP, encoding="utf-8")
                for host in ("codex", "agy", "claude"):
                    text = hint(host)
                    self.assertIn("2 个模块均已标记 PASS", text)
                    self.assertNotIn("MAP_ONLY", text)
                    self.assertNotIn("停点规则", text)
                (root / "spec/alpha.md").touch()
                self.assertIn("2 个模块均已标记 PASS", hint())
                self.assertFalse((root / "tasks").exists())
                self.assertFalse((root / ".agent/state.json").exists())
                path.write_text(MAP_TEXT, encoding="utf-8")
                neutral = hint()
                self.assertIn("未定位到活跃任务", neutral)
                self.assertNotIn("NEEDS_PLAN", neutral)
                key = neutral.split("<!-- spec-guard-state: ")[1][:8]
                brief = module_stage.describe(root, "codex", state_extra="", last_state=key)
                self.assertTrue(brief.startswith("spec-guard: "), brief)
                (root / ".agent/state.json").write_text('{"activeModule":"alpha"}', encoding="utf-8")
                self.assertIn("NEEDS_PLAN", hint())
                (root / "spec/alpha.md").unlink()
                path.write_text("# broken", encoding="utf-8")
                self.assertIn("MAP_INVALID", hint())

    def test_open_work_takes_priority_over_pass_or_missing_historical_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "spec").mkdir()
            path = root / "spec/CAPABILITY-MAP.md"
            path.write_text(PASS_MAP, encoding="utf-8")
            tasks = root / "tasks/beta"
            tasks.mkdir(parents=True)
            (tasks / "todo.md").write_text("- [ ] pending\n", encoding="utf-8")
            text = lite_cli.hook_summary(root)[0]
            self.assertIn("Current module: `beta`", text)
            self.assertIn("PASS", text)
            self.assertIn("unchecked", text)
            (root / "spec/beta.md").touch()
            (tasks / "plan.md").touch()
            text = module_stage.describe(root)
            self.assertIn("BUILDING", text)
            self.assertIn("PASS", text)
            path.write_text(path.read_text(encoding="utf-8").replace("PASS", "PENDING"), encoding="utf-8")
            self.assertIn("BUILDING", module_stage.describe(root))

    def test_mixed_status_skips_the_passed_module_without_rewriting_the_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "spec").mkdir()
            path = root / "spec/CAPABILITY-MAP.md"
            mixed = PASS_MAP.replace("alpha | PASS", "alpha | PENDING")
            path.write_text(mixed, encoding="utf-8")
            text = module_stage.describe(root)
            self.assertIn("Current module: `beta`", text)
            self.assertIn("NEEDS_SPEC", text)
            self.assertNotIn("marked PASS", text)
            self.assertEqual(path.read_text(encoding="utf-8"), mixed)

    def test_completed_pointer_resumes_pending_module_instead_of_passed_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_project(root, "strict")
            (root / "tasks/alpha/todo.md").write_text("- [x] done\n", encoding="utf-8")
            (root / "spec/CAPABILITY-MAP.md").write_text(
                PASS_MAP.split("\n\n")[0] + "\n| gamma | z | beta | PENDING |\n\nBuild order: alpha → beta → gamma\n",
                encoding="utf-8")
            text = module_stage.describe(root)
            self.assertIn("MODULE_DONE", text)
            self.assertIn("下一个未完成的模块是 `gamma`", text)
            (root / ".agent/state.json").unlink()
            plan_mode = module_stage.describe(root, plan_mode=True)
            self.assertIn("只读 Plan Mode", plan_mode)
            self.assertNotIn("停点规则", plan_mode)

    def test_last_pending_task_done_does_not_restart_passed_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_project(root, "strict")
            (root / "tasks/alpha/todo.md").write_text("- [x] done\n", encoding="utf-8")
            (root / "spec/CAPABILITY-MAP.md").write_text(
                PASS_MAP.replace("— | PASS", "— | PENDING"), encoding="utf-8")
            for active in ("alpha", None, "beta"):
                with self.subTest(active=active):
                    (root / ".agent/state.json").write_text(
                        json.dumps({"activeModule": active} if active else {}), encoding="utf-8")
                    text = module_stage.describe(root)
                    if active == "beta":
                        self.assertIn("**NEEDS_SPEC**", text)
                    else:
                        self.assertIn("**DONE**", text)
                        self.assertIn("Status 同步提醒", text)
                        self.assertNotIn("每个模块都有 Plan", text)

    def test_project_config_supports_strict_and_lite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            values, problems = project_config.load(root)
            self.assertEqual((values, problems), ({}, []))
            summary = {row["key"]: row for row in project_config.summary(root)}
            self.assertEqual((summary["workflow"]["value"], summary["workflow"]["source"]), ("strict", "default"))

            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "workflow": "lite"}), encoding="utf-8"
            )
            values, problems = project_config.load(root)
            self.assertEqual((values.get("workflow"), problems), ("lite", []))

            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "workflow": "off"}), encoding="utf-8"
            )
            values, problems = project_config.load(root)
            self.assertEqual((values.get("workflow"), problems), ("off", []))
            st_off = lite_cli.project_status(root)
            self.assertEqual(st_off["workflow"], "off")

            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "workflow": "unknown-mode"}), encoding="utf-8"
            )
            values, problems = project_config.load(root)
            self.assertEqual(problems, ["workflow-invalid"])
            self.assertNotIn("workflow", values)

    def test_lite_workflow_never_blocks_mid_stage_while_strict_keeps_stops(self):
        with tempfile.TemporaryDirectory() as strict_tmp, tempfile.TemporaryDirectory() as lite_tmp:
            s_root = Path(strict_tmp)
            l_root = Path(lite_tmp)
            _setup_project(s_root, "strict")
            _setup_project(l_root, "lite")
            for r in (s_root, l_root):
                (r / "tasks" / "alpha" / "todo.md").write_text(
                    "- [x] 建表与契约\n- [ ] 检查点 1（gate）：中途确认\n- [ ] 补单测\n- [ ] 最终验收（gate）\n",
                    encoding="utf-8",
                )

            s_info = {}
            s_text = module_stage._describe_body(s_root, "agy", s_info)
            l_info = {}
            l_text = module_stage._describe_body(l_root, "agy", l_info)

            self.assertEqual(s_info["facts"][2], "mid-gate")
            self.assertIn("停点规则（中途 gate）：", s_text)

            self.assertIsNone(l_info["facts"][2])
            self.assertIn("workflow=lite", l_text)
            self.assertIn("极简实现护栏：", l_text)
            self.assertIn("workflow=lite", module_stage.describe(l_root, "agy"))
            self.assertIn("极简实现护栏：", module_stage.describe(l_root, "agy"))
            self.assertNotIn("停点规则", l_text)
            self.assertIn("todo.md", l_text)

    def test_lite_cli_edge_cases_and_injection_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Empty non-git directory
            st_empty = lite_cli.project_status(root)
            self.assertEqual((st_empty["workflow"], st_empty["mapStatus"], st_empty["activeModule"]), ("strict", "absent", None))
            dc_empty = lite_cli.delivery_check(root)
            self.assertTrue(any("not-a-git-repo" in w for w in dc_empty["warnings"]))

            # Non-existent project path
            missing = root / "does-not-exist"
            self.assertEqual(lite_cli.main(["status", "--project", str(missing)]), 0)
            dc_missing = lite_cli.delivery_check(missing)
            self.assertTrue(any("not-a-git-repo" in w for w in dc_missing["warnings"]))

            # Corrupt config.json & non-dict state.json & traversal activeModule
            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text("{broken json", encoding="utf-8")
            for bad_state in ("[]", '"text"', "123", json.dumps({"activeModule": "../escape"})):
                (root / ".agent" / "state.json").write_text(bad_state, encoding="utf-8")
                st_bad = lite_cli.project_status(root)
                self.assertEqual(st_bad["workflow"], "strict")
                self.assertTrue(st_bad["configProblems"])
                self.assertIsNone(st_bad["activeModule"])

            # Invalid --module argument cannot traverse paths
            dc_bad_mod = lite_cli.delivery_check(root, module="../secret")
            self.assertIsNone(dc_bad_mod["module"])
            self.assertTrue(any("无效模块名" in w for w in dc_bad_mod["warnings"]))

            # Dangerous --base option flag is blocked before calling git diff
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            injected_target = root / "pwned.txt"
            dc_bad_base = lite_cli.delivery_check(root, base=f"--output={injected_target}")
            self.assertFalse(injected_target.exists())
            self.assertTrue(any("invalid-base" in w for w in dc_bad_base["warnings"]))

            # Invalid capability map exits with status 1
            (root / "spec").mkdir()
            (root / "spec" / "CAPABILITY-MAP.md").write_text("# Broken\nno table here\n", encoding="utf-8")
            self.assertEqual(lite_cli.main(["status", "--project", str(root)]), 1)

    def test_delivery_invalid_map_reports_unknown_totals_and_keeps_local_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _setup_project(root, "lite")
            (root / ".harness").mkdir()
            (root / ".harness" / "manifest.json").write_text('{"gates": {}}', encoding="utf-8")
            (root / "docs").mkdir()
            (root / "docs" / "TEST-PLAN.md").write_text("# Plan", encoding="utf-8")
            path = root / "spec" / "CAPABILITY-MAP.md"
            path.write_text(MAP_TEXT.replace(" | — |", " |"), encoding="utf-8")
            cmd = [sys.executable, "-B", str(HERE / "lite_cli.py"), "delivery-check",
                   "--project", tmp, "--scope", "final"]
            for content in (path.read_bytes(), b"\xff\xfe"):
                with self.subTest(content=content):
                    path.write_bytes(content)
                    error = lite_cli.project_status(root)["mapError"]
                    dc = json.loads(subprocess.check_output(cmd + ["--json"], text=True))
                    self.assertIn("能力图", dc["warnings"][0])
                    self.assertIn(error, dc["warnings"][0])
                    self.assertIsNone(dc["todo"]["open"])
                    self.assertIsNone(dc["todo"]["done"])
                    self.assertTrue(dc["harness"]["valid"])
                    self.assertTrue(dc["testPlan"]["readable"])
                    plain = subprocess.check_output(cmd, text=True)
                    self.assertIn(dc["warnings"][0], plain)
                    self.assertNotIn("todo open: 0", plain)
                    local = lite_cli.delivery_check(root, module="alpha")
                    self.assertIn("能力图", local["warnings"][0])
                    self.assertEqual(local["todo"]["open"], 1)
                    self.assertIn("S1 支持查询与状态汇报", local["acceptanceCriteria"])
                    partial = lite_cli.delivery_check(root, scope="milestone")
                    self.assertIsNone(partial["todo"]["open"])
                    self.assertEqual(partial["todo"]["openItems"], ["补单测"])
                    absent = lite_cli.delivery_check(root, module="missing")
                    self.assertIsNone(absent["todo"]["open"])

            path.unlink()
            missing = lite_cli.delivery_check(root, scope="final")
            self.assertEqual(missing["todo"]["open"], 0)
            self.assertFalse(any("能力图" in w for w in missing["warnings"]))
            path.mkdir()
            self.assertEqual(lite_cli.project_status(root)["mapStatus"], "invalid")
            self.assertIsNone(lite_cli.delivery_check(root, scope="final")["todo"]["open"])

    def test_lite_cli_status_and_delivery_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Tester"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.invalid"], check=True)
            _setup_project(root, "lite")
            (root / "package.json").write_text('{"name":"demo"}\n', encoding="utf-8")
            (root / "src" / "pages").mkdir(parents=True)
            (root / "src" / "pages" / "Home.tsx").write_text("export default 1;\n", encoding="utf-8")
            (root / "src" / "api").mkdir(parents=True)
            (root / "src" / "api" / "user.ts").write_text("export const x = 1;\n", encoding="utf-8")
            (root / "src" / "stores").mkdir(parents=True)
            (root / "src" / "stores" / "app.ts").write_text("export const s = {};\n", encoding="utf-8")

            st = lite_cli.project_status(root)
            self.assertEqual(st["workflow"], "lite")
            self.assertEqual(st["activeModule"], "alpha")
            self.assertEqual(st["milestones"], ["M1 核心基线"])
            self.assertEqual(st["modules"][0]["todo"]["done"], 1)
            self.assertEqual(st["modules"][0]["todo"]["open"], 1)

            dc = lite_cli.delivery_check(root)
            self.assertEqual(dc["module"], "alpha")
            self.assertIn("package.json", dc["layers"]["依赖与配置"])
            self.assertIn("src/api/user.ts", dc["layers"]["接口与契约"])
            self.assertIn("src/stores/app.ts", dc["layers"]["状态与核心逻辑"])
            self.assertIn("src/pages/Home.tsx", dc["layers"]["视图与页面"])
            self.assertIn("S1 支持查询与状态汇报", dc["acceptanceCriteria"])
            self.assertTrue(any("未勾选 todo" in w for w in dc["warnings"]))

    def test_phase_guard_map_only_lite_vs_strict(self):
        hook = str(HERE / "phase-guard.sh")
        with tempfile.TemporaryDirectory() as strict_tmp, tempfile.TemporaryDirectory() as lite_tmp:
            for root_str, wf in ((strict_tmp, "strict"), (lite_tmp, "lite")):
                root = Path(root_str)
                (root / ".agent").mkdir()
                (root / ".agent" / "config.json").write_text(
                    json.dumps({"version": 1, "artifactLanguage": "en", "workflow": wf}),
                    encoding="utf-8",
                )
                (root / "spec").mkdir()
                (root / "spec" / "CAPABILITY-MAP.md").write_text(MAP_TEXT, encoding="utf-8")

            import os
            base_env = {k: v for k, v in os.environ.items() if k not in ("PLUGIN_ROOT", "SPEC_GUARD_HOST")}
            strict_out = subprocess.run(
                ["/bin/bash", hook],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                env={**base_env, "CLAUDE_PROJECT_DIR": strict_tmp},
            )
            lite_out = subprocess.run(
                ["/bin/bash", hook],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                env={**base_env, "CLAUDE_PROJECT_DIR": lite_tmp},
            )
            self.assertEqual(strict_out.returncode, 0)
            self.assertEqual(lite_out.returncode, 0)
            strict_ctx = json.loads(strict_out.stdout)["hookSpecificOutput"]["additionalContext"]
            lite_ctx = json.loads(lite_out.stdout)["hookSpecificOutput"]["additionalContext"]
            self.assertIn("MAP_ONLY", strict_ctx)
            self.assertIn("Stop rules (Spec review):", strict_ctx)
            self.assertIn("MAP_ONLY", lite_ctx)
            self.assertIn("workflow=lite: proceed without review stop", lite_ctx)
            self.assertNotIn("Stop rules (Spec review):", lite_ctx)

    def test_lite_without_capability_map_is_silent_and_hook_summary(self):
        import io
        import os
        import re
        from contextlib import redirect_stdout

        hook = str(HERE / "phase-guard.sh")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agent").mkdir()
            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "artifactLanguage": "zh-CN", "workflow": "lite"}),
                encoding="utf-8",
            )
            base_env = {k: v for k, v in os.environ.items() if k not in ("PLUGIN_ROOT", "SPEC_GUARD_HOST")}
            silent = subprocess.run(
                ["/bin/bash", hook],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=30,
                env={**base_env, "CLAUDE_PROJECT_DIR": str(root)},
            )
            self.assertEqual(silent.returncode, 0)
            self.assertEqual(silent.stdout.strip(), "")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = lite_cli.main(["hook-summary", "--project", str(root), "--host", "agy"])
            self.assertEqual(rc, 0)
            self.assertEqual(buf.getvalue(), "")

            (root / "spec").mkdir()
            (root / "spec" / "CAPABILITY-MAP.md").write_text(MAP_TEXT, encoding="utf-8")
            map_text, is_brief = lite_cli.hook_summary(root, host="agy", state_extra="loc:main")
            self.assertFalse(is_brief)
            self.assertIn("MAP_ONLY", map_text)
            self.assertIn("workflow=lite", map_text)
            m = re.search(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->", map_text)
            self.assertIsNotNone(m)

            brief_map, is_brief_2 = lite_cli.hook_summary(
                root, host="agy", state_extra="loc:main", last_state=m.group(1)
            )
            self.assertTrue(is_brief_2)
            self.assertTrue(brief_map.startswith("spec-guard: MAP_ONLY"))

            plan_map, _ = lite_cli.hook_summary(root, host="agy", state_extra="loc:main", plan_mode=True)
            self.assertIn("只读 Plan Mode", plan_map)

            _setup_project(root, "lite")
            build_text, build_brief = lite_cli.hook_summary(root, host="agy", state_extra="loc:main")
            self.assertFalse(build_brief)
            self.assertIn("BUILDING", build_text)
            m2 = re.search(r"<!-- spec-guard-state: ([0-9a-f]{8}) -->", build_text)
            self.assertIsNotNone(m2)
            brief_build, build_brief_2 = lite_cli.hook_summary(
                root, host="agy", state_extra="loc:main", last_state=m2.group(1)
            )
            self.assertTrue(build_brief_2)
            self.assertTrue(brief_build.startswith("spec-guard: BUILDING"))

    def test_milestone_closeout_status_drift_and_delivery_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "Tester"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.invalid"], check=True)
            (root / ".agent").mkdir(parents=True)
            (root / ".agent" / "config.json").write_text(
                json.dumps({"version": 1, "artifactLanguage": "zh-CN", "workflow": "lite"}),
                encoding="utf-8",
            )
            (root / ".agent" / "state.json").write_text(
                json.dumps({"activeModule": "alpha"}),
                encoding="utf-8",
            )
            (root / "spec").mkdir()
            (root / "spec" / "CAPABILITY-MAP.md").write_text(
                "# Capability Map\n\n## Goal\n\nDemo.\n\n"
                "| Module id | Responsibility | Depends on | Milestone | Status |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| alpha | Core | — | M1 | PENDING |\n"
                "| beta | Extra | alpha | M2 | PENDING |\n\n"
                "Build order: alpha → beta\n",
                encoding="utf-8",
            )
            for mod in ("alpha", "beta"):
                (root / "spec" / f"{mod}.md").write_text(f"# {mod}\n\n- S1 {mod} criterion\n", encoding="utf-8")
                tdir = root / "tasks" / mod
                tdir.mkdir(parents=True)
                (tdir / "plan.md").write_text("# Plan\n", encoding="utf-8")
            (root / "tasks" / "alpha" / "todo.md").write_text("- [x] done\n", encoding="utf-8")
            (root / "tasks" / "beta" / "todo.md").write_text("- [ ] pending\n", encoding="utf-8")
            (root / ".harness").mkdir()
            (root / ".harness" / "manifest.json").write_text(
                json.dumps({"gates": {"unit": {"status": "enabled"}, "e2e": {"status": "deferred", "stage": "final"}}}),
                encoding="utf-8",
            )
            (root / "docs").mkdir()
            (root / "docs" / "TEST-PLAN.md").write_text(
                "# TEST-PLAN\n\n"
                "| 编号 | 模块 | 测试引用 | 状态 |\n"
                "| --- | --- | --- | --- |\n"
                "| `FN-01` | `alpha` | `tests/a.py` | `PASS` |\n"
                "| `SC-01` | `beta` | `-` | `PENDING` |\n"
                "| `SC-02` | `beta` | `-` | `FAIL` |\n",
                encoding="utf-8",
            )

            info = {}
            hint_text = module_stage._describe_body(root, "agy", info)
            self.assertIn("里程碑收口提醒（`M1`）", hint_text)
            self.assertIn("arch-harness check --stage milestone", hint_text)
            self.assertIn("能力图 Status 同步提醒", hint_text)

            dc_ms = lite_cli.delivery_check(root, scope="milestone")
            self.assertEqual(dc_ms["scope"], "milestone")
            self.assertEqual(dc_ms["scopedModules"], ["alpha"])
            self.assertEqual(dc_ms["harness"]["deferredGates"], ["e2e"])
            self.assertEqual(dc_ms["testPlan"]["pending"], 1)
            self.assertEqual(dc_ms["testPlan"]["fail"], 1)
            self.assertTrue(any("Status 未同步为 PASS" in w for w in dc_ms["warnings"]))
            self.assertTrue(any("arch-harness check --stage milestone" in w for w in dc_ms["warnings"]))

            dc_fin = lite_cli.delivery_check(root, scope="final")
            self.assertEqual(dc_fin["scopedModules"], ["alpha", "beta"])
            self.assertEqual(dc_fin["todo"]["open"], 1)
            self.assertTrue(any("arch-harness check --stage final" in w for w in dc_fin["warnings"]))

            # Close beta too -> DONE emits MS-Final hint
            (root / "tasks" / "beta" / "todo.md").write_text("- [x] done\n", encoding="utf-8")
            done_text = module_stage._describe_body(root, "agy", {})
            self.assertIn("全软件终验（MS-Final）", done_text)
            self.assertIn("arch-harness check --stage final", done_text)


if __name__ == "__main__":
    unittest.main()
