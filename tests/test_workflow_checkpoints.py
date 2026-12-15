"""Check discoverability of the single checkpoint contract, not model behavior."""
import re
import unittest
from _paths import PLUGIN_ROOT, REPO_ROOT

CONTRACT = "references/workflow-checkpoints.md"
OPS_SKILL = "spec-guard-ops"


class CheckpointContractTests(unittest.TestCase):
    def setUp(self):
        self.plugin = PLUGIN_ROOT
        self.target = self.plugin / CONTRACT

    def live_surfaces(self):
        yield from (self.plugin / "commands").glob("*.md")
        yield from (self.plugin / "skills").glob("*/SKILL.md")
        yield from (self.plugin / "templates").glob("*.md")

    def section(self, title):
        text = self.target.read_text(encoding="utf-8")
        self.assertIn(title, text)
        start = text.index(title)
        end = text.find("\n## ", start + len(title))
        return text[start:] if end < 0 else text[start:end]

    def node_rules(self, title):
        text = (self.plugin / "references" / "node-rules.md").read_text(encoding="utf-8")
        self.assertIn(title, text)
        start = text.index(title)
        end = text.find("\n## ", start + len(title))
        return text[start:] if end < 0 else text[start:end]

    def block_surfaces(self):
        return list((self.plugin / "templates").glob("*-block-local.md")) + [REPO_ROOT / "docs" / "convention-block.md"]

    def test_every_checkpoint_instruction_reaches_the_contract(self):
        mentions = [path for path in self.live_surfaces() if "共享检查点规则" in path.read_text(encoding="utf-8")]
        self.assertTrue(mentions, "no live surface mentions the checkpoint contract")
        for path in mentions:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertTrue(CONTRACT in text or OPS_SKILL in text,
                                "must link the contract or name the skill that links it")

    def test_ops_skill_links_an_existing_contract(self):
        skill = self.plugin / "skills" / OPS_SKILL / "SKILL.md"
        links = re.findall(r"\]\(([^)]*workflow-checkpoints\.md)\)", skill.read_text(encoding="utf-8"))
        self.assertTrue(links, "spec-guard-ops must link the checkpoint contract")
        for link in links:
            self.assertEqual((skill.parent / link).resolve(), self.target.resolve())
        self.assertTrue(self.target.is_file())

    def test_templates_carry_the_instruction_and_contract_covers_stops(self):
        templates = list((self.plugin / "templates").glob("*-block-local.md"))
        self.assertTrue(templates)
        for path in templates:
            self.assertIn("检查点", path.read_text(encoding="utf-8"), str(path))
        text = self.target.read_text(encoding="utf-8")
        for heading in (
            "## 需求确认",
            "## 阶段交接",
            "## Plan 检查点分级",
            "## 出事处理",
            "## 批准节奏",
            "## 自治档位与接管配置",
            "## 返工与小模块",
            "## 延期项",
            "## 变更记录与 UI 自验",
            "## 权限、未知结果与取消",
            "## 极简实现护栏",
        ):
            with self.subTest(heading=heading):
                self.assertIn(heading, text)
        for scenario in ("设计 → 计划", "计划 → 实现", "实现 → 验证", "交付前",
                         "权限被拒绝", "结果未知", "取消或暂停"):
            self.assertIn(scenario, text)

    def test_session_handoff_is_retired_everywhere_it_could_be_offered(self):
        # context-after-compact: no command, skill, reference or hint offers the retired handoff command.
        self.assertFalse((self.plugin / "commands" / "handoff.md").exists())
        self.assertFalse((self.plugin / "hooks" / "session_handoff.py").exists())
        texts = [*(self.plugin / "commands").glob("*.md"), *(self.plugin / "skills").glob("*/SKILL.md"),
                 *(self.plugin / "references").glob("*.md"), self.plugin / "hooks" / "module_stage.py",
                 self.plugin / "hooks" / "phase-guard.sh", REPO_ROOT / "docs" / "workflow.md",
                 REPO_ROOT / "README.md"]
        for path in texts:
            text = path.read_text(encoding="utf-8")
            for needle in ("/spec-guard:handoff", "spec-guard handoff", "session_handoff"):
                self.assertNotIn(needle, text, "%s still offers %s" % (path, needle))
        phase = (self.plugin / "commands" / "phase.md").read_text(encoding="utf-8")
        self.assertNotIn("生成可直接粘贴的交接文本", phase)

    def test_formal_deferral_rule_and_template_lines(self):
        checkpoint = self.section("## 延期项")
        for phrase in ("- [ ] 延期：<事项>；恢复条件：<条件>", "Resume when:", "经用户同意",
                       "检查点（`gate`／`report`）与空恢复条件不能延期"):
            self.assertIn(phrase, checkpoint)
        for name in ("claude-block-local.md", "codex-block-local.md"):
            template = (self.plugin / "templates" / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                self.assertIn("`- [ ] 延期：<事项>；恢复条件：<条件>`", template)
                self.assertIn("共享检查点规则「延期项」", template)

    def test_checkpoint_default_is_report(self):
        tiers = self.section("## Plan 检查点分级")
        for phrase in ("没标级别的中间检查点按 `report`", "最后一个检查点没标级别时按 `gate`",
                       "推送与不可逆操作必须标 `gate`"):
            self.assertIn(phrase, tiers)
        for path in [self.target, *self.block_surfaces(), self.plugin / "skills" / OPS_SKILL / "SKILL.md"]:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                for retired in ("未标注的检查点按 `gate`", "未标注按 `gate`", "未标注的按 `gate`", "未标级别按 gate"):
                    self.assertNotIn(retired, text)

    def test_ui_self_verification_and_no_remote_write(self):
        ui = self.section("## 变更记录与 UI 自验")
        for phrase in ("UI 自验", "控制台零报错", "UI 未验证"):
            self.assertIn(phrase, ui)
        for path in (self.plugin / "templates").glob("*-block-local.md"):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                for phrase in ("不论 Plan 是否预计到", "UI 未验证", "不能勾完成"):
                    self.assertIn(phrase, text)
        for phrase in ("默认授权推送", "默认授权开 PR", "默认推送"):
            self.assertNotIn(phrase, self.target.read_text(encoding="utf-8"))

    def test_the_convention_block_is_short(self):
        for name, limit in (("claude-block-local.md", 4000), ("codex-block-local.md", 3800)):
            path = self.plugin / "templates" / name
            with self.subTest(name=name):
                self.assertLessEqual(len(path.read_bytes()), limit)
                text = path.read_text(encoding="utf-8")
                for phrase in ("`report` 检查点把验证结果记入 todo 后继续",
                               "推送与不可逆操作须标 `gate`、到了要停",
                               "停在 gate 前、交审前或要停下问用户前",
                               "能力图审阅、Spec 交审、Plan 交审、中途 gate、最终验收",
                               "项目自己的规则更严时以项目为准",
                               "文件数与提交号"):
                    self.assertIn(phrase, text)

    def test_templates_point_at_project_config(self):
        for name in ("claude-block-local.md", "codex-block-local.md"):
            template = (self.plugin / "templates" / name).read_text(encoding="utf-8")
            with self.subTest(name=name):
                for phrase in ("`.agent/config.json`", "/spec-guard:config", "产物语言", "批准节奏"):
                    self.assertIn(phrase, template)

    def test_incident_and_takeover_sections(self):
        incident = self.section("## 出事处理")
        for phrase in ("同一原因最多修两次", "不弱化已有测试", "不自动撤回"):
            self.assertIn(phrase, incident)
        takeover = self.section("## 自治档位与接管配置")
        for phrase in ("`takeover`", "`moduleTakeover`", "`narrow`"):
            self.assertIn(phrase, takeover)

    def test_user_facing_text_uses_the_shared_terms(self):
        # display-terms: 审查 for technical checks, 批准 for the user's decision, 验收 for the final acceptance.
        # Current product text only; spec/, tasks/, CHANGELOG and docs/ subdirectories are records and stay as written.
        repo = REPO_ROOT
        files = [path for folder in ("commands", "skills", "templates", "references")
                 for path in sorted((self.plugin / folder).rglob("*.md"))]
        files += [path for path in sorted((self.plugin / "hooks").iterdir())
                  if path.suffix in (".py", ".sh") and not path.name.startswith("test")]
        files += [repo / "README.md", repo / "README.en.md", repo / "AGENTS.md", repo / "CLAUDE.md"]
        files += sorted((repo / "docs").glob("*.md"))
        found = []
        for path in files:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for word in ("评审", "审核", "审批"):
                    if word in line:
                        found.append("%s:%d %s" % (path.relative_to(repo), number, word))
        self.assertEqual(found, [], "\n".join(found))


class LeanDesignAndGuardInvariants(unittest.TestCase):
    """lean-design-and-guard: canary assertions for minimal design baseline, cross-diff caller check and Never Cut lines."""

    def test_lean_implementation_invariants_survive(self):
        node_rules_text = (PLUGIN_ROOT / "references" / "node-rules.md").read_text(encoding="utf-8")
        checkpoint_text = (PLUGIN_ROOT / CONTRACT).read_text(encoding="utf-8")

        guard_marker = "## 极简实现护栏\n"
        self.assertIn(guard_marker, node_rules_text)
        guard_start = node_rules_text.index(guard_marker)
        guard_end = node_rules_text.find("\n## ", guard_start + len(guard_marker))
        guard_body = node_rules_text[guard_start:] if guard_end < 0 else node_rules_text[guard_start:guard_end]
        for phrase in ("已有代码复用", "最小可读实现", "全部调用方", "信任边界校验", "防数据丢失", "回归用例",
                       "停点汇报要点与验收表格"):
            with self.subTest(guard_phrase=phrase):
                self.assertIn(phrase, guard_body)
        # test_lite_workflow asserts `交审` never appears in lite BUILDING output.
        self.assertNotIn("交审", guard_body)

        final_marker = "## 最终验收\n"
        final_start = node_rules_text.index(final_marker)
        final_end = node_rules_text.find("\n## ", final_start + len(final_marker))
        final_body = node_rules_text[final_start:] if final_end < 0 else node_rules_text[final_start:final_end]
        self.assertIn("极简实现护栏", node_rules_text)
        self.assertIn("验收结果", final_body)
        for phrase in ("最小可读实现", "diff 之外"):
            with self.subTest(checkpoint_phrase=phrase):
                self.assertIn(phrase, checkpoint_text)


if __name__ == "__main__":
    unittest.main()
