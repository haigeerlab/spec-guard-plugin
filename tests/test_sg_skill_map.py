"""sg-skill-map (autopilot module 7): the phase hint names the skills at each fixed gate of a flow v2 module, the
todo keeps a Skill log that /map --json parses for the hub's report, and the final gate reminds an empty log.
No network; every project is a temporary directory."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from _paths import HOOKS_DIR, ensure_hooks_on_path

ensure_hooks_on_path()

HERE = HOOKS_DIR
sys.path.insert(0, str(HERE))

import module_stage  # noqa: E402
import test_flow_v2 as tfv  # noqa: E402
from module_stage import DOC_SECTIONS  # noqa: E402

ALL_SKILLS = (
    "spec-driven-development",
    "interview-me",
    "idea-refine",
    "constraint-driven-development",
    "api-and-interface-design",
    "source-driven-development",
    "documentation-and-adrs",
    "planning-and-task-breakdown",
    "security-and-hardening",
    "doubt-driven-development",
    "deprecation-and-migration",
    "incremental-implementation",
    "test-driven-development",
    "frontend-ui-engineering",
    "shipping-and-launch",
    "browser-testing-with-devtools",
    "performance-optimization",
    "git-workflow-and-versioning",
    "ci-cd-and-automation",
)

OVERALL = "<!-- spec-guard: overall-design spec/overall/x.md -->"
FINAL = "- [ ] 最终验收（gate）：推送、开 PR、验收并同时问合并\n"


def design(interface="不涉及", impact="- 新增 `src/a/new.py`"):
    fill = {"影响面": impact, "接口和数据改动": interface}
    return "# 技术方案：a\n\n" + "".join("## %s\n\n%s\n\n" % (n, fill.get(n, "不涉及")) for n in DOC_SECTIONS["design"]["zh"])


class Stages(unittest.TestCase):
    """Builds module `a` at each position the skill map knows."""

    def setUp(self):
        self.project = tfv.Project().__enter__()
        self.addCleanup(self.project.__exit__, None, None, None)
        self._home_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._home_tmp.cleanup)
        self.home_root = Path(self._home_tmp.name)
        self.claude_dir = self.home_root / "claude"
        self.codex_dir = self.home_root / "codex"
        self.agy_dir = self.home_root / "agy"
        self.shared_dir = self.home_root / "shared"
        for d in (self.claude_dir, self.codex_dir, self.agy_dir, self.shared_dir):
            d.mkdir(parents=True)
        self.install_host_plugins(mcp_configured=True)
        env = mock.patch.dict(os.environ, {
            "SPEC_GUARD_HOST": "claude",
            "CLAUDE_CONFIG_DIR": str(self.claude_dir),
            "CODEX_HOME": str(self.codex_dir),
            "ANTIGRAVITY_CONFIG_DIR": str(self.agy_dir),
            "AGENTS_SKILLS_DIR": str(self.shared_dir),
        })
        env.start()
        self.addCleanup(env.stop)

    def install_host_plugins(self, install_skills=True, install_delegate=True, mcp_configured=True):
        installed = {"version": 2, "plugins": {}}
        enabled = {}
        if install_skills:
            ag_root = self.home_root / "agent-skills"
            for sid in ALL_SKILLS:
                sfile = ag_root / "skills" / sid / "SKILL.md"
                sfile.parent.mkdir(parents=True, exist_ok=True)
                sfile.write_text(f"---\nname: {sid}\n---\n", encoding="utf-8")
            (ag_root / "plugin.json").write_text(json.dumps({"name": "agent-skills", "version": "0.6.19"}), encoding="utf-8")
            installed["plugins"]["agent-skills@addy"] = [{"scope": "user", "installPath": str(ag_root)}]
            enabled["agent-skills@addy"] = True
        if install_delegate:
            dg_root = self.home_root / "delegate"
            dg_root.mkdir(parents=True, exist_ok=True)
            (dg_root / "plugin.json").write_text(json.dumps({"name": "delegate", "version": "0.18.0"}), encoding="utf-8")
            installed["plugins"]["delegate@m"] = [{"scope": "user", "installPath": str(dg_root)}]
            enabled["delegate@m"] = True
        (self.claude_dir / "plugins").mkdir(parents=True, exist_ok=True)
        (self.claude_dir / "plugins" / "installed_plugins.json").write_text(json.dumps(installed), encoding="utf-8")
        (self.claude_dir / "settings.json").write_text(json.dumps({"enabledPlugins": enabled}), encoding="utf-8")
        mcp_payload = {"mcpServers": {"chrome-devtools": {"command": "npx"}}} if mcp_configured else {}
        (self.claude_dir / ".claude.json").write_text(json.dumps(mcp_payload), encoding="utf-8")

    def at(self, position):
        p = self.project
        if position == "review-first":
            tfv.pending_spec(p, reviewed=False)
        elif position == "confirm":
            tfv.pending_spec(p)
        elif position == "overall":
            tfv.approved_spec(p, extra=OVERALL + "\n")
        elif position == "design-write":
            tfv.approved_spec(p)
        elif position == "design-wait":
            tfv.approved_spec(p)
            p.write("tasks/a/design.md", design(interface="- 新字段 `x`"))
        elif position == "none":
            tfv.approved_spec(p)
            p.write(".agent/config.json", json.dumps({"version": 1, "takeover": "design"}))
            p.write("tasks/a/design.md", design())
        elif position in ("build", "final"):
            tfv.approved_spec(p)
            p.write(".agent/config.json", json.dumps({"version": 1, "takeover": "design"}))
            p.write("tasks/a/design.md", design())
            p.write("tasks/a/regression.md", "# r\n")
            p.write("tasks/a/plan.md", "# p\n")
            p.write("tasks/a/todo.md", ("- [ ] Task 1：t\n" if position == "build" else "- [x] Task 1：t\n") + FINAL)
        return module_stage.module_state(p.root, "a")["stage"]

    def position(self, stage):
        return module_stage.skill_position(self.project.root, "a", stage)

    def hint(self, zh=True):
        route = json.loads((self.project.root / ".agent" / "config.json").read_text(encoding="utf-8")) \
            if (self.project.root / ".agent" / "config.json").exists() else {"version": 1}
        route.pop("version", None)
        route.pop("artifactLanguage", None)
        return tfv.hint(self.project, zh=zh, route=route)


class Position(Stages):
    """R1: one position at a time, in order; none for an old module or a stage without a fixed gate."""

    def test_positions(self):
        for setup, expected in (("review-first", "review-first"), ("confirm", "confirm"), ("overall", "overall"),
                                ("design-write", "design"), ("design-wait", "design"), ("none", None),
                                ("build", "build"), ("final", "final")):
            with self.subTest(setup=setup):
                self.setUp()
                stage = self.at(setup)
                self.assertEqual(self.position(stage), expected, stage)

    def test_old_module(self):
        self.project.write("spec/a.md", "# a\n")
        self.assertIsNone(self.position("NEEDS_PLAN"))


class SkillLine(Stages):
    """R2: exactly one Skill line where there is a position, naming its skills and when to record them."""

    def test_lines(self):
        for setup, names, record in (
                ("review-first", ("`delegate:review`",), "写 todo 时补进"),
                ("confirm", ("interview-me", "idea-refine", "spec-driven-development"), "写 todo 时补进"),
                ("overall", ("source-driven-development", "api-and-interface-design"), "写 todo 时补进"),
                ("design-write", ("security-and-hardening", "deprecation-and-migration"), "写 todo 时补进"),
                ("build", ("incremental-implementation", "test-driven-development", "先按需调对应 skill"), "记进 todo"),
                ("final", ("browser-testing-with-devtools", "git-workflow-and-versioning"), "记进 todo")):
            with self.subTest(setup=setup):
                self.setUp()
                self.at(setup)
                text = self.hint()
                lines = [line for line in text.splitlines() if line.startswith("- Skill：")]
                self.assertEqual(len(lines), 1, text)
                self.assertNotIn("artifact-diagramming", lines[0])
                for name in names:
                    self.assertIn(name, lines[0])
                self.assertIn(record, lines[0])
                if setup == "final":
                    self.assertNotIn("incremental-implementation", lines[0])

    def test_missing_agent_skills_and_missing_mcp_degrade_gracefully(self):
        self.install_host_plugins(install_skills=False, install_delegate=False, mcp_configured=False)
        self.at("review-first")
        rf_text = self.hint()
        self.assertIn("开宿主全新子会话审", rf_text)

        self.at("build")
        build_text = self.hint()
        self.assertIn("未检测到已安装的 `agent-skills`", build_text)
        self.assertIn("没有现成的 skill，按常规做法来", build_text)

        self.install_host_plugins(install_skills=True, install_delegate=True, mcp_configured=False)
        self.at("final")
        final_text = self.hint()
        self.assertIn("chrome-devtools", final_text)
        self.assertIn("browser-testing-with-devtools", final_text)

    def test_english(self):
        self.at("build")
        self.assertEqual(sum(1 for line in self.hint(zh=False).splitlines() if line.startswith("- Skill: ")), 1)

    def test_no_line(self):
        self.at("none")
        self.assertNotIn("- Skill：", self.hint())
        self.setUp()
        self.project.write("spec/a.md", "# a\n")
        self.assertNotIn("- Skill", self.hint())


class RoleView(Stages):
    """R3: a module checkout gets its module's Skill line; review-first -> confirm changes its facts."""

    def facts(self):
        cmd = module_stage.commands(None, True)
        by_id = {"a": module_stage.module_state(self.project.root, "a")}
        return (module_stage.role_view(self.project.root, "module", "a", by_id, cmd, "", True)[0],
                module_stage._role_facts(self.project.root, "module", "a", by_id, cmd, True))

    def test_role(self):
        self.at("review-first")
        lines, first = self.facts()
        self.assertTrue(any(line.startswith("- Skill：") and "delegate:review" in line for line in lines))
        self.setUp()
        self.at("confirm")
        lines, second = self.facts()
        self.assertTrue(any(line.startswith("- Skill：") and "interview-me" in line for line in lines))
        self.assertNotEqual(first, second)
        self.assertEqual(first[-2], "review-first")
        self.assertEqual(second[-2], "confirm")

    def test_role_done_with_requirement_wait_tracks_skill_line(self):
        self.at("review-first")
        self.project.write("tasks/a/design.md", design())
        self.project.write("tasks/a/regression.md", "# r\n")
        self.project.write("tasks/a/plan.md", "# p\n")
        self.project.write("tasks/a/todo.md", "- [x] Task 1：t\n")
        cmd = module_stage.commands("claude", True)
        by_id = {"a": module_stage.module_state(self.project.root, "a")}
        self.assertEqual(by_id["a"]["stage"], "DONE")
        facts_with = module_stage._role_facts(self.project.root, "module", "a", by_id, cmd, True, host="claude")
        self.install_host_plugins(install_skills=False, install_delegate=False, mcp_configured=False)
        facts_without = module_stage._role_facts(self.project.root, "module", "a", by_id, cmd, True, host="claude")
        self.assertNotEqual(facts_with, facts_without)


LOG = """- [ ] Task 1：t

## Skill 使用记录

- 实现：incremental-implementation、test-driven-development
- 审查：delegate:review
- 画图：没有现成的 skill，按常规做法来。
- Diagram: No existing skill, done the usual way
- 混合：a，b,c；d;e、a
- 没有冒号
- ：x
- 空：
```
- 代码块：x
```
  - 缩进：x

## 证据

- 证据里的一行：不算
"""


class SkillLog(Stages):
    """R4: the Skill log is parsed by the first colon, the no-existing-skill phrase first, five separators."""

    def log(self):
        return module_stage.skill_log(self.project.root, "a")

    def test_parse(self):
        self.at("build")
        self.project.write("tasks/a/todo.md", LOG)
        self.assertEqual(self.log(), [
            {"place": "实现", "skills": ["incremental-implementation", "test-driven-development"], "none": False},
            {"place": "审查", "skills": ["delegate:review"], "none": False},
            {"place": "画图", "skills": [], "none": True},
            {"place": "Diagram", "skills": [], "none": True},
            {"place": "混合", "skills": ["a", "b", "c", "d", "e"], "none": False}])

    def test_english_heading_missing_section_and_old_module(self):
        self.at("build")
        self.project.write("tasks/a/todo.md", "- [ ] t\n\n## Skill log\n\n- Build: incremental-implementation\n"
                                              "- Review: delegate:review\n")
        self.assertEqual(self.log(), [{"place": "Build", "skills": ["incremental-implementation"], "none": False},
                                      {"place": "Review", "skills": ["delegate:review"], "none": False}])
        self.project.write("tasks/a/todo.md", "- [ ] t\n")
        self.assertEqual(self.log(), [])
        self.setUp()
        self.project.write("spec/a.md", "# a\n")
        self.assertIsNone(self.log())

    def test_in_the_map(self):
        self.at("build")
        self.project.write("tasks/a/todo.md", LOG)
        from map_view import build
        row = next(m for m in build(self.project.root)["modules"] if m["id"] == "a")
        self.assertEqual(row["skillLog"], self.log())


class TodoProgress(Stages):
    """R5: the Skill log section does not change the todo's progress, stage or next gate."""

    def test_unchanged(self):
        self.at("build")
        before = (module_stage.module_state(self.project.root, "a"), module_stage.next_gate(self.project.root, "a"))
        path = self.project.root / "tasks" / "a" / "todo.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n## Skill 使用记录\n\n- 实现：tdd\n", encoding="utf-8")
        after = (module_stage.module_state(self.project.root, "a"), module_stage.next_gate(self.project.root, "a"))
        self.assertEqual(before, after)


class Reminder(Stages):
    """R6: an empty Skill log at the final gate is reminded (warning only, in the state code); a done module too."""

    def code(self):
        self.hint()
        return module_stage.describe(self.project.root, state_extra="x").rsplit("spec-guard-state: ", 1)[1][:8]

    def test_final_gate(self):
        self.at("final")
        text = self.hint()
        self.assertEqual(text.count("- Skill 使用记录：还没有记录"), 1)
        problems = module_stage.skill_log_problems(self.project.root, "a")
        self.assertEqual([level for level, _m in problems], ["warn"])
        empty = self.code()
        path = self.project.root / "tasks" / "a" / "todo.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n## Skill 使用记录\n\n- 实现：tdd\n", encoding="utf-8")
        self.assertNotIn("- Skill 使用记录：还没有记录", self.hint())
        self.assertEqual(module_stage.skill_log_problems(self.project.root, "a"), [])
        self.assertNotEqual(self.code(), empty)

    def test_not_at_the_gate(self):
        self.at("build")
        self.assertNotIn("- Skill 使用记录：还没有记录", self.hint())
        self.assertEqual(module_stage.skill_log_problems(self.project.root, "a"), [])

    def test_done_all_ticked(self):
        self.at("final")
        self.project.write("tasks/a/todo.md", "- [x] Task 1：t\n" + FINAL.replace("[ ]", "[x]"))
        self.assertEqual(module_stage.module_state(self.project.root, "a")["stage"], "DONE")
        self.assertEqual([level for level, _m in module_stage.skill_log_problems(self.project.root, "a")], ["warn"])

    def test_skill_line_change_refreshes_state_code(self):
        self.at("build")
        code_installed = self.code()
        self.install_host_plugins(install_skills=False, install_delegate=False, mcp_configured=False)
        code_missing = self.code()
        self.assertNotEqual(code_installed, code_missing)


class DoneByVerification(unittest.TestCase):
    """R6: DONE by a passing pre-merge verification (merge auto), the final gate still unticked, counts as done."""
    GATE, setUp = tfv.VerificationHintTest.GATE, tfv.VerificationHintTest.setUp
    author, at_gate, put = tfv.VerificationHintTest.author, tfv.VerificationHintTest.at_gate, tfv.VerificationHintTest.put

    def test_done_with_an_open_final_gate(self):
        self.author()
        self.at_gate()
        tfv.hint(self.project, route={"takeover": "merge"})
        self.put("pass")
        self.assertEqual(module_stage.module_state(self.root, "a")["stage"], "DONE")
        self.assertIn("[ ]", (self.root / "tasks" / "a" / "todo.md").read_text(encoding="utf-8"))
        self.assertEqual([level for level, _m in module_stage.skill_log_problems(self.root, "a")], ["warn"])


class Release(unittest.TestCase):
    """R8: interface 1.28 with skillLog described, version 0.101.0 or later (0.102.0 moved on), CHANGELOG covers #530."""
    ROOT = HERE.parent.parent.parent

    def test_interface(self):
        data = json.loads((HERE.parent / "interface.json").read_text(encoding="utf-8"))
        self.assertEqual(data["interface"], "1.29")
        self.assertIn("skillBridge", data)
        field = data["mapView"]["flow"]["fields"]["skillLog"]
        for phrase in ("since 1.28", "first full- or half-width colon", "none true", "delegate:review", "null for an old-flow"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, field)
        self.assertIn("important included, since 1.27", data["takeover"]["notes"])

    def test_versions_and_changelog(self):
        for path in ("plugins/spec-guard/.claude-plugin/plugin.json", "plugins/spec-guard/.codex-plugin/plugin.json"):
            with self.subTest(path=path):
                version = json.loads((self.ROOT / path).read_text(encoding="utf-8"))["version"]
                self.assertGreaterEqual(tuple(int(p) for p in version.split(".")), (0, 101, 0))
        for path in ("README.md", "README.en.md"):
            with self.subTest(path=path):
                self.assertRegex((self.ROOT / path).read_text(encoding="utf-8"), r"--ref v0\.1\d\d\.\d+")
        text = (self.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        entry = text[text.index("## [0.101.0]"):text.index("## [0.100.0]")]
        for phrase in ("sg-skill-map", "skillLog", "1.28", "#530"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, entry)


if __name__ == "__main__":
    unittest.main()
