"""rules-at-nodes: the phase hint attaches the stop rules of the node the current module is at. No network."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from _paths import HOOKS_DIR, ensure_hooks_on_path

ensure_hooks_on_path()

import module_stage  # noqa: E402
from module_stage import describe, node_rules, stop_node  # noqa: E402

SCRIPT = str(HOOKS_DIR / "module_stage.py")
MAP = (
    "# Capability Map\n| Module id | Responsibility | Depends on |\n|---|---|---|\n"
    "| alpha | x | — |\n\nBuild order: alpha\n"
)
PLAIN_PLAN = "# Plan\n"


class Project:
    """A one-module project; `files` maps relative paths to text."""

    def __init__(self, files, zh=True):
        self.files, self.zh = files, zh

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        files = {"spec/CAPABILITY-MAP.md": MAP, **self.files}
        if self.zh:
            config = json.loads(files.get(".agent/config.json", '{"version": 1}'))
            files[".agent/config.json"] = json.dumps(dict(config, artifactLanguage="zh-CN"))
        for rel, text in files.items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text, encoding="utf-8")
        return self

    def __exit__(self, *exc):
        self.tmp.cleanup()


def building(todo, spec="# alpha\n", plan=PLAIN_PLAN):
    return {"spec/alpha.md": spec, "tasks/alpha/plan.md": plan, "tasks/alpha/todo.md": todo}


class StopNode(unittest.TestCase):
    def node(self, files, stage):
        with Project(files) as p:
            return stop_node(p.root, "alpha", stage)

    def test_needs_spec_is_the_spec_review(self):
        self.assertEqual(self.node({}, "NEEDS_SPEC"), "spec-review")

    def test_needs_plan_is_the_plan_review(self):
        self.assertEqual(self.node({"spec/alpha.md": "# a\n"}, "NEEDS_PLAN"), "plan-review")

    def test_a_middle_gate(self):
        files = building("- [x] t\n- [ ] 检查点 1（gate）：中途\n- [ ] t2\n- [ ] 最终验收（gate）\n")
        self.assertEqual(self.node(files, "BUILDING"), "mid-gate")

    def test_the_final_gate(self):
        files = building("- [x] t\n- [ ] 最终验收（gate）\n- [ ] 发版后的核对\n")
        self.assertEqual(self.node(files, "BUILDING"), "final-gate")

    def test_on_the_way_there_is_no_node(self):
        files = building("- [ ] t\n- [ ] 检查点 1（report）\n- [ ] 最终验收（gate）\n")
        self.assertIsNone(self.node(files, "BUILDING"))
        self.assertIsNone(self.node(files, "MODULE_DONE"))
        self.assertIsNone(self.node(files, "DONE"))

    def test_unreadable_todo_is_no_gate(self):
        files = building("- [ ] t\n")
        with Project(files) as p:
            (p.root / "tasks/alpha/todo.md").unlink()
            (p.root / "tasks/alpha/todo.md").mkdir()
            self.assertIsNone(stop_node(p.root, "alpha", "BUILDING"))


class NodeRules(unittest.TestCase):
    def test_each_kind_reads_its_section(self):
        for kind, title in (
            ("map-review", "## 能力图审阅"),
            ("spec-review", "## Spec 交审"),
            ("plan-review", "## Plan 交审"),
            ("mid-gate", "## 中途 gate"),
            ("final-gate", "## 最终验收"),
        ):
            with self.subTest(kind=kind):
                text = node_rules(kind)
                self.assertTrue(text.startswith(title + "\n"), text[:40])
                self.assertNotIn("\n## ", text)

    def test_final_gate_asks_to_merge_with_the_acceptance(self):
        text = node_rules("final-gate")
        for phrase in ("验收通过、合并吗？", "验收通过并合并", "只验收，先不合", "不等 CI 跑完"):
            self.assertIn(phrase, text)

    def test_missing_file_section_or_kind_is_empty(self):
        self.assertEqual(node_rules("nonsense"), "")
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(module_stage, "NODE_RULES", Path(tmp) / "node-rules.md"):
                self.assertEqual(node_rules("final-gate"), "")
            (Path(tmp) / "node-rules.md").write_text("# 停点规则\n\n## 能力图审阅\n\n- x\n", encoding="utf-8")
            with mock.patch.object(module_stage, "NODE_RULES", Path(tmp) / "node-rules.md"):
                self.assertEqual(node_rules("final-gate"), "")
                self.assertIn("- x", node_rules("map-review"))

    def test_command_line(self):
        out = subprocess.run([sys.executable, "-B", SCRIPT, ".", "--node-rules", "map-review"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("## 能力图审阅"))
        out = subprocess.run([sys.executable, "-B", SCRIPT, ".", "--node-rules", "nonsense"], capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout), (0, ""))


class Describe(unittest.TestCase):
    def test_the_final_gate_carries_its_rules(self):
        with Project(building("- [x] t\n- [ ] 最终验收（gate）\n")) as p:
            out = describe(p.root)
        self.assertIn("\n\n停点规则（最终验收）：\n\n", out)
        self.assertIn("验收通过、合并吗？", out)
        self.assertLess(out.index("建议下一步"), out.index("停点规则（最终验收）"))

    def test_english_label_with_the_chinese_section(self):
        with Project(building("- [x] t\n- [ ] 最终验收（gate）\n"), zh=False) as p:
            out = describe(p.root)
        self.assertIn("\n\nStop rules (final acceptance):\n\n## 最终验收", out)

    def test_on_the_way_there_is_nothing_attached(self):
        with Project(building("- [ ] t\n- [ ] 最终验收（gate）\n")) as p:
            out = describe(p.root)
        self.assertNotIn("停点规则（", out)

    def test_the_spec_review_when_no_spec_yet(self):
        with Project({}) as p:
            out = describe(p.root)
        self.assertIn("停点规则（Spec 交审）：", out)

    def test_without_the_file_the_output_is_unchanged(self):
        files = building("- [x] t\n- [ ] 最终验收（gate）\n")
        with Project(files) as p:
            with tempfile.TemporaryDirectory() as tmp:
                with mock.patch.object(module_stage, "NODE_RULES", Path(tmp) / "absent.md"):
                    bare = describe(p.root)
            full = describe(p.root)
        self.assertNotIn("停点规则", bare)
        self.assertTrue(full.startswith(bare))


class LeanGuardBlock(unittest.TestCase):
    """lean-design-and-guard: attach lean implementation guard in BUILDING, off stops and DONE."""

    def test_building_attaches_guard_in_both_languages(self):
        for zh, label in (
            (True, "\n\n极简实现护栏：\n\n## 极简实现护栏"),
            (False, "\n\nLean implementation guard:\n\n## 极简实现护栏"),
        ):
            with self.subTest(stage="BUILDING", zh=zh):
                with Project(building("- [ ] t\n- [ ] 最终验收（gate）\n"), zh=zh) as p:
                    out = describe(p.root)
                self.assertIn(label, out)
                self.assertIn("已有代码复用", out)
                self.assertNotIn("停点规则（", out)
                self.assertNotIn("Stop rules", out)

    def test_stops_and_done_do_not_attach_guard(self):
        cases = (
            ("spec-review", {}),
            ("plan-review", {"spec/alpha.md": "# alpha\n"}),
            ("mid-gate", building("- [ ] 检查点 1（gate）：中途\n- [ ] 最终验收（gate）\n")),
            ("final-gate", building("- [x] t\n- [ ] 最终验收（gate）\n")),
            ("MODULE_DONE", {
                "spec/CAPABILITY-MAP.md": (
                    "# Capability Map\n| Module id | Responsibility | Depends on |\n|---|---|---|\n"
                    "| alpha | x | — |\n| beta | y | alpha |\n\nBuild order: alpha, beta\n"
                ),
                ".agent/state.json": json.dumps({"activeModule": "alpha"}),
                **building("- [x] t\n- [x] 最终验收（gate）\n"),
            }),
            ("DONE", building("- [x] t\n- [x] 最终验收（gate）\n")),
        )
        for name, files in cases:
            with self.subTest(case=name):
                with Project(files, zh=True) as p:
                    out = describe(p.root)
                self.assertNotIn("极简实现护栏：", out)
                self.assertNotIn("Lean implementation guard:", out)

    def test_missing_node_rules_and_quiet_injection_short_circuit(self):
        with Project(building("- [ ] t\n- [ ] 最终验收（gate）\n"), zh=True) as p:
            with tempfile.TemporaryDirectory() as tmp:
                with mock.patch.object(module_stage, "NODE_RULES", Path(tmp) / "absent.md"):
                    bare = describe(p.root)
            self.assertNotIn("极简实现护栏：", bare)
            full = describe(p.root, state_extra="loc")
            state_code = full.rsplit("<!-- spec-guard-state: ", 1)[1].split(" -->", 1)[0]
            brief = describe(p.root, state_extra="loc", last_state=state_code)
            self.assertTrue(brief.startswith("spec-guard: "))
            self.assertNotIn("极简实现护栏：", brief)


class ReuseMapTests(unittest.TestCase):
    """codebase-reuse-map: bounded, safe, lazy directory-to-symbols reuse map."""

    def test_extracts_multilang_symbols_prioritizes_shared_and_filters_noise(self):
        import reuse_map
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                "src/z_feature.py": "def build_feature():\n    pass\n\ndef _private_helper():\n    pass\n\nclass FeatureRunner:\n    pass\n",
                "src/shared/helpers.ts": "export function formatMoney() {}\nexport class MoneyBox {}\nfunction internalFn() {}\n",
                "pkg/cmd.go": "package pkg\nfunc RunCommand() {}\nfunc privateGo() {}\ntype PublicCfg struct {}\n",
                "crates/lib.rs": "pub fn open_store() {}\npub struct Store {}\nfn hidden_rs() {}\n",
                "scripts/task.sh": "run_task() {\n  true\n}\n",
                "node_modules/pkg/index.js": "export function ShouldSkip() {}\n",
                "tests/test_app.py": "def test_should_skip():\n    pass\n",
                "src/app.test.ts": "export function testShouldSkip() {}\n",
                "src/types.d.ts": "export interface ShouldSkip {}\n",
            }
            for rel, body in files.items():
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body, encoding="utf-8")
            (root / "src/big.py").write_text(("x = 1\n" * 12000) + "\ndef after_limit_fn():\n    pass\n", encoding="utf-8")

            zh_out = reuse_map.build_map(root, zh=True)
            self.assertTrue(zh_out.startswith("代码库复用地图（已有共享模块，优先复用；需要细节再读文件）：\n"))
            self.assertIn("- src/shared/: formatMoney, MoneyBox, internalFn", zh_out)
            self.assertIn("- src/: build_feature, FeatureRunner", zh_out)
            self.assertIn("- pkg/: RunCommand, PublicCfg", zh_out)
            self.assertIn("- crates/: open_store, Store", zh_out)
            self.assertIn("- scripts/: run_task", zh_out)
            for forbidden in ("_private_helper", "privateGo", "hidden_rs", "ShouldSkip", "test_should_skip",
                              "testShouldSkip", "after_limit_fn"):
                self.assertNotIn(forbidden, zh_out)
            self.assertLess(zh_out.index("- src/shared/:"), zh_out.index("- pkg/:"))
            self.assertLess(zh_out.index("- src/shared/:"), zh_out.index("- src/:"))

    def test_safe_path_rejects_malicious_names_and_ignores_symlinks_and_loops(self):
        import reuse_map
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            root.mkdir()
            (root / "lib").mkdir()
            (root / "lib" / "good.py").write_text("def real_helper():\n    pass\n", encoding="utf-8")
            outside = Path(tmp) / "outside.py"
            outside.write_text("def secret_fn():\n    pass\n", encoding="utf-8")
            bad_name = "bad<prompt>\nignore.py"
            try:
                (root / "lib" / bad_name).write_text("def evil_fn():\n    pass\n", encoding="utf-8")
            except OSError:
                pass
            try:
                os.symlink(outside, root / "lib" / "sym_file.py")
                os.symlink(root, root / "lib" / "loop_dir")
            except (OSError, NotImplementedError):
                pass
            out = reuse_map.build_map(root, zh=False)
            self.assertIn("real_helper", out)
            self.assertNotIn("evil_fn", out)
            self.assertNotIn("secret_fn", out)
            self.assertNotIn("bad<prompt>", out)

    def test_budget_truncation_and_fail_open_timeout(self):
        import reuse_map
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in range(40):
                d = root / ("mod_%02d" % i)
                d.mkdir()
                syms = "\n".join("def func_%02d_%02d():\n    pass\n" % (i, j) for j in range(8))
                (d / "api.py").write_text(syms, encoding="utf-8")
            out = reuse_map.build_map(root, zh=True)
            self.assertLessEqual(len(out), reuse_map.MAX_CHARS)
            self.assertIn("（另有 ", out)
            self.assertEqual(reuse_map.build_map(root, zh=True, budget_sec=0), "")

    def test_describe_lazy_attach_respects_quiet_injection_state_key_and_off_switch(self):
        import reuse_map
        files = {
            **building("- [ ] work\n- [ ] 最终验收（gate）\n"),
            "lib/utils.py": "def shared_util():\n    pass\n",
        }
        with Project(files, zh=True) as p:
            first = describe(p.root, state_extra="loc")
            self.assertIn("代码库复用地图", first)
            self.assertIn("shared_util", first)
            self.assertLess(first.index("shared_util"), first.index("<!-- spec-guard-state: "))
            state_code = first.rsplit("<!-- spec-guard-state: ", 1)[1].split(" -->", 1)[0]

            (p.root / "lib/utils.py").write_text(
                "def shared_util():\n    pass\ndef another_util():\n    pass\n", encoding="utf-8"
            )
            with mock.patch.object(reuse_map, "build_map", side_effect=AssertionError("must not run on brief")) as patched:
                brief = describe(p.root, state_extra="loc", last_state=state_code)
            patched.assert_not_called()
            self.assertTrue(brief.startswith("spec-guard: "))
            self.assertNotIn("代码库复用地图", brief)

            (p.root / ".agent/config.json").write_text(
                json.dumps({"version": 1, "artifactLanguage": "zh-CN", "workflow": "lite"}), encoding="utf-8"
            )
            lite_out = describe(p.root, state_extra="loc", last_state=state_code)
            self.assertIn("another_util", lite_out)

            (p.root / ".agent/config.json").write_text(
                json.dumps({"version": 1, "artifactLanguage": "zh-CN", "workflow": "lite", "reuseMap": "off"}),
                encoding="utf-8",
            )
            with mock.patch.object(reuse_map, "build_map", side_effect=AssertionError("must not run when off")) as patched_off:
                off_out = describe(p.root, state_extra="loc", last_state="different")
            patched_off.assert_not_called()
            self.assertNotIn("代码库复用地图", off_out)


if __name__ == "__main__":
    unittest.main()
