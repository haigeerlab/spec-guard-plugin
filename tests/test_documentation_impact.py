"""Module documentation decisions are explicit facts, never code-derived guesses."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from _paths import HOOKS_DIR, PLUGIN_ROOT, ensure_hooks_on_path

ensure_hooks_on_path()

from documentation_impact import ImpactError, main, parse_impact


BASELINE = """| Concern | Authority | Status | Rationale |
|---|---|---|---|
| product-direction | `docs/product.md` | verified | Product scope. |
| architecture | `docs/architecture.md` | target | Target architecture. |
| developer-entry | `README.md` | verified | Development entry. |
| integration-contract | `docs/api.md` | in-progress | External API contract. |
| operations | — | not-applicable | No operated service. |
"""

SPEC = """# Spec: alpha

## Documentation impact

| Concern | Decision | Rationale |
|---|---|---|
| product-direction | follow | The module stays within approved scope. |
| architecture | update | The target design needs a new module boundary. |
| developer-entry | follow | Existing commands remain valid. |
| integration-contract | create | The new endpoint needs an explicit contract. |
"""

PLAN = """# Plan: alpha

## Documentation delivery

| Concern | Planned artifact | Rationale |
|---|---|---|
| architecture | `docs/architecture.md` | Describe the module boundary. |
| integration-contract | `docs/api.md` | Publish the endpoint contract. |
"""


class SingleSourceTests(unittest.TestCase):
    def test_module_id_pattern_is_the_capability_map_one(self):
        # 2026-10-08 audit F16: one module id pattern, owned by capability_map.
        # `re.compile` caches equal patterns, so an identity check cannot see a copy; read the source instead.
        import ast
        tree = ast.parse((HOOKS_DIR / "documentation_impact.py").read_text(encoding="utf-8"))
        assigned = [target.id for node in ast.walk(tree) if isinstance(node, ast.Assign)
                    for target in node.targets if isinstance(target, ast.Name)]
        self.assertNotIn("MODULE_ID", assigned)
        imported = [alias.name for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom) and node.module == "capability_map" for alias in node.names]
        self.assertIn("MODULE_ID", imported)


class DocumentationImpactTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sg-doc-impact-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def valid_project(self):
        self.write("docs/DOCUMENTATION-BASELINE.md", BASELINE)
        self.write("spec/alpha.md", SPEC)
        self.write("tasks/alpha/plan.md", PLAN)

    def test_absent_baseline_keeps_module_silent(self):
        self.write("spec/alpha.md", SPEC)
        self.write("tasks/alpha/plan.md", PLAN)
        impact = parse_impact(self.root, "alpha")
        self.assertEqual(impact.state, "absent")
        self.assertEqual(impact.decisions, {})

    def test_valid_impact_covers_applicable_baseline_concerns(self):
        self.valid_project()
        impact = parse_impact(self.root, "alpha")
        self.assertEqual(impact.state, "valid")
        self.assertEqual(impact.decisions["architecture"].decision, "update")
        self.assertEqual(impact.delivery["integration-contract"].artifact,
                         "docs/api.md")
        self.assertNotIn("operations", impact.decisions)

    def test_missing_applicable_decision_is_rejected(self):
        self.valid_project()
        self.write("spec/alpha.md", SPEC.replace(
            "| developer-entry | follow | Existing commands remain valid. |\n", ""))
        with self.assertRaisesRegex(ImpactError, "developer-entry"):
            parse_impact(self.root, "alpha")

    def test_update_or_create_requires_matching_planned_delivery(self):
        self.valid_project()
        self.write("tasks/alpha/plan.md", PLAN.replace(
            "| integration-contract | `docs/api.md` | Publish the endpoint contract. |\n", ""))
        with self.assertRaisesRegex(ImpactError, "integration-contract"):
            parse_impact(self.root, "alpha")

    def test_update_must_plan_the_baseline_authority(self):
        self.valid_project()
        self.write("tasks/alpha/plan.md", PLAN.replace(
            "`docs/architecture.md`", "`docs/other.md`"))
        with self.assertRaisesRegex(ImpactError, "architecture"):
            parse_impact(self.root, "alpha")

    def test_unknown_decision_and_empty_rationale_are_rejected(self):
        self.valid_project()
        self.write("spec/alpha.md", SPEC.replace("| follow |", "| done |", 1))
        with self.assertRaisesRegex(ImpactError, "unknown decision"):
            parse_impact(self.root, "alpha")
        self.write("spec/alpha.md", SPEC.replace(
            "The module stays within approved scope.", ""))
        with self.assertRaisesRegex(ImpactError, "rationale"):
            parse_impact(self.root, "alpha")

    def test_spec_stage_without_plan(self):
        # Before the Plan exists, an update/create decision stops at the delivery check; the docs call this expected.
        self.write("docs/DOCUMENTATION-BASELINE.md", BASELINE)
        self.write("spec/alpha.md", SPEC)
        with self.assertRaisesRegex(ImpactError, "^module plan must be a regular file$"):
            parse_impact(self.root, "alpha")
        no_delivery = SPEC.replace("| update |", "| pending |").replace("| create |", "| not-applicable |")
        self.write("spec/alpha.md", no_delivery)
        self.assertEqual(parse_impact(self.root, "alpha").state, "valid")
        # A Plan that exists but is not a regular file reports the same line: that one is a real fault.
        self.write("spec/alpha.md", SPEC)
        self.write("elsewhere.md", PLAN)
        (self.root / "tasks" / "alpha").mkdir(parents=True)
        (self.root / "tasks" / "alpha" / "plan.md").symlink_to(self.root / "elsewhere.md")
        with self.assertRaisesRegex(ImpactError, "^module plan must be a regular file$"):
            parse_impact(self.root, "alpha")
        plugin = PLUGIN_ROOT
        for path in (plugin / "references" / "documentation-impact.md", plugin / "commands" / "documentation-impact.md"):
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                for phrase in ("module plan must be a regular file", "预期结果", "不能当作完整的 `valid`",
                               "`follow`、`pending` 或 `not-applicable`", "再跑一次", "才是异常"):
                    self.assertIn(phrase, text)

    def test_fenced_example_tables_are_ignored(self):
        self.valid_project()
        self.write("spec/alpha.md", SPEC + """
```markdown
| Concern | Decision | Rationale |
|---|---|---|
| product-direction | pending | Example only. |
```
""")
        self.assertEqual(parse_impact(self.root, "alpha").state, "valid")

    def test_fence_closes_only_on_a_matching_bare_fence(self):
        example = """| Concern | Decision | Rationale |
|---|---|---|
| product-direction | pending | Example only. |
"""
        for name, fenced in (("shorter fence inside a longer one", "````markdown\n```\n" + example + "````\n"),
                             ("info string is not a closing fence", "```markdown\n```python\n" + example + "```\n")):
            with self.subTest(name):
                self.valid_project()
                self.write("spec/alpha.md", SPEC + "\n" + fenced)
                self.assertEqual(parse_impact(self.root, "alpha").state, "valid")

    def test_cli_reports_absent_valid_and_invalid_without_writing(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.root), "--module", "alpha"]), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "absent")

        self.valid_project()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.root), "--module", "alpha"]), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "valid")

        self.write("tasks/alpha/plan.md", "# Plan\n")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--project", str(self.root), "--module", "alpha"]), 1)
        self.assertEqual(json.loads(output.getvalue())["state"], "invalid")


if __name__ == "__main__":
    unittest.main()
