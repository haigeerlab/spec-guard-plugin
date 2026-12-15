"""map-view: the read-only module progress table and its JSON. No network."""
import json
import re
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from _paths import HOOKS_DIR, PLUGIN_ROOT, ensure_hooks_on_path

ensure_hooks_on_path()

SCRIPT = str(HOOKS_DIR / "map_view.py")
PLUGIN_JSON = PLUGIN_ROOT / ".claude-plugin" / "plugin.json"

TOP_KEYS = {"schemaVersion", "generatedAt", "generator", "project", "head", "stage", "activeModule",
            "nextGate", "totals", "modules", "history", "reviewCadence", "deferredTotal"}
MODULE_KEYS = {"id", "position", "responsibility", "dependsOn", "status", "step", "progress",
               "missingDeps", "blocks", "gates", "deferred", "takeover", "lastTickAt",
               "firstTickAt", "tickCommits", "uncommittedTicks", "startedAt"}
HEAD_KEYS = {"sha", "branch", "unmerged", "unpushed", "committedAt"}
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null",
       "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main"]

GENERATED = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d")
STAMP = re.compile(r" · \d{4}-\d{2}-\d{2} \d{2}:\d{2}$", re.MULTILINE)


def steady(text, root):
    """A table compared across two runs: the project path and the header's generation time (to the minute) taken out,
    so two runs either side of a minute boundary still compare equal."""
    return GENERATED.sub("<generated>", text.replace(str(root), "ROOT"), count=1)


class Project:
    """Writes a capability map and per-module files into a temporary directory."""

    def __init__(self, rows, order, files, active=None):
        self.rows, self.order, self.files, self.active = rows, order, files, active

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "proj"
        (self.root / "spec").mkdir(parents=True)
        table = "".join("| %s | %s | %s |\n" % row for row in self.rows)
        (self.root / "spec" / "CAPABILITY-MAP.md").write_text(
            "# Capability Map: 测试项目\n\n| Module id | Responsibility | Depends on |\n|---|---|---|\n"
            + table + "\nBuild order: " + " → ".join(self.order) + "\n", encoding="utf-8")
        for rel, text in self.files.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        if self.active:
            (self.root / ".agent").mkdir()
            (self.root / ".agent" / "state.json").write_text(json.dumps({"activeModule": self.active}),
                                                            encoding="utf-8")
        return self

    def __exit__(self, *exc):
        self.tmp.cleanup()

    def run(self, *args, project=True, env=None, cwd=None):
        cmd = [sys.executable, "-B", SCRIPT, *args]
        if project:
            cmd += ["--project", str(self.root)]
        full_env = dict(os.environ)
        full_env.pop("CLAUDE_PROJECT_DIR", None)
        full_env.update(env or {})
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=full_env,
                              cwd=cwd or self.tmp.name)

    def json(self, *args):
        done = self.run("--json", *args)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)

    def git(self, *args):
        subprocess.run(GIT + list(args), cwd=self.root, check=True, capture_output=True, timeout=30)


# a done; b in_progress under a; c, d not_ready waiting on b/c; e ready under a; f not_ready waiting on e;
# g has only a Spec (step=plan); h is the active module mid-build; i depends on c and e (diamond).
ROWS = [("a", "基础", "—"), ("b", "质量门禁", "a"), ("c", "下游一", "b"), ("d", "下游二", "c"),
        ("e", "可开工", "a"), ("f", "等 e", "e"), ("g", "写 Plan 中", "a"), ("h", "构建中", "a"),
        ("i", "两路依赖", "c, e")]
ORDER = ["a", "b", "c", "d", "e", "f", "g", "h", "i"]
FILES = {
    "spec/a.md": "# a\n\nbody\n",
    "tasks/a/plan.md": "# Plan\n",
    "tasks/a/todo.md": "- [x] one\n- [x] Checkpoint 1（gate）：检查\n",
    "spec/b.md": "# b\n",
    "tasks/b/plan.md": "# Plan\n",
    "tasks/b/todo.md": "- [x] one\n- [ ] two\n",
    "spec/g.md": "# g\n",
    "spec/h.md": "# h\n",
    "tasks/h/plan.md": "# Plan\n",
    "tasks/h/todo.md": "- [x] t1\n- [ ] t2\n- [ ] Checkpoint 1（gate）：最终验收\n",
}


def fixture():
    return Project(ROWS, ORDER, FILES, active="h")


class RetiredAutonomyTest(unittest.TestCase):
    """takeover-config & lite-core interface contract (interface 2.0)."""

    def test_no_autonomy_field(self):
        files = {"spec/a.md": "# a\n", "tasks/a/plan.md": "# Plan\n", "tasks/a/todo.md": "- [x] one\n",
                 ".agent/config.json": json.dumps({"version": 1, "autonomyTier": "standard",
                                                   "moduleAutonomy": {"a": "relaxed"}})}
        with Project([("a", "基础", "—")], ["a"], files) as project:
            for module in project.json()["modules"]:
                self.assertNotIn("autonomy", module)

    def test_interface_version(self):
        data = json.loads((PLUGIN_ROOT / "interface.json").read_text(encoding="utf-8"))
        self.assertEqual(data["interface"], "2.0")
        self.assertIn("none", data["takeover"]["presets"])
        self.assertIn("hooks/lite_cli.py", data["liteCli"]["statusCommand"])


class TakeoverTest(unittest.TestCase):
    """takeover-config (C2): each module's takeover items and source."""
    ROWS = [("a", "基础", "—"), ("b", "下游", "a")]
    HUMAN = {"design": "human", "merge": "human", "release": "human"}

    def project(self, config=None, files=None):
        base = {"spec/a.md": "# a\n", "tasks/a/plan.md": "# Plan\n", "tasks/a/todo.md": "- [x] one\n"}
        base.update(files or {})
        if config is not None:
            base[".agent/config.json"] = json.dumps(dict(version=1, **config))
        return Project(self.ROWS, ["a", "b"], base)

    def takeover(self, project):
        return {m["id"]: m["takeover"] for m in project.json()["modules"]}

    def test_without_config(self):
        with self.project() as project:
            self.assertEqual(self.takeover(project), {
                m: dict(self.HUMAN, source="default", widerThanProject=False, narrowed=None, preset="none")
                for m in ("a", "b")})

    def test_keys_match_the_interface(self):
        from map_view import TAKEOVER_FIELDS
        interface = json.loads((PLUGIN_ROOT / "interface.json").read_text(encoding="utf-8"))
        self.assertEqual(set(interface["mapView"]["takeover"]["fields"]), set(TAKEOVER_FIELDS))
        with self.project({"takeover": "design"}) as project:
            for row in self.takeover(project).values():
                self.assertEqual(set(row), set(TAKEOVER_FIELDS))

    def test_module_entry_and_project_value(self):
        with self.project({"takeover": "design", "moduleTakeover": {"a": "merge"}}) as project:
            self.assertEqual(self.takeover(project), {
                "a": dict(self.HUMAN, design="reviewer", merge="auto",
                          source="moduleTakeover", widerThanProject=True, narrowed=None, preset="merge"),
                "b": dict(self.HUMAN, design="reviewer", source="takeover", widerThanProject=False,
                          narrowed=None, preset="design")})
        with self.project({"takeover": "merge", "moduleTakeover": {"a": {"release": "prepare"}}}) as project:
            self.assertEqual(self.takeover(project)["a"],
                             dict(self.HUMAN, release="prepare", source="moduleTakeover", widerThanProject=True,
                                  narrowed=None, preset=None))

    def test_invalid_entries_fall_back(self):
        with self.project({"takeover": "design", "moduleTakeover": {"a": "fast"}}) as project:
            self.assertEqual(self.takeover(project)["a"],
                             dict(self.HUMAN, design="reviewer", source="default (config invalid)",
                                  widerThanProject=False, narrowed=None, preset="design"))

    def test_narrowed(self):
        record = {"from": "merge", "to": "plan", "source": "autopilot", "reason": "secret words",
                  "at": "2026-11-21T00:00:00Z"}
        with self.project({"takeover": "plan", "moduleTakeover": {"a": "none"},
                           "takeoverNarrowed": {"project": record, "a": dict(record, to="none")}}) as project:
            takeover = self.takeover(project)
            self.assertEqual(takeover["a"]["narrowed"], {"from": "merge", "source": "autopilot", "at": "2026-11-21T00:00:00Z"})
            self.assertEqual(takeover["b"]["narrowed"], {"from": "merge", "source": "autopilot", "at": "2026-11-21T00:00:00Z"})
            self.assertNotIn("secret words", json.dumps(project.json()))
        with self.project() as project:
            self.assertIsNone(self.takeover(project)["a"]["narrowed"])

    def test_text_unchanged(self):
        with self.project() as plain:
            baseline = steady(plain.run().stdout, plain.root)
        with self.project({"takeover": "merge", "moduleTakeover": {"a": "none"}}) as project:
            self.assertEqual(steady(project.run().stdout, project.root), baseline)


class DeferralTest(unittest.TestCase):
    """formal-deferral: a module whose only unchecked items are formal deferrals is done; its dependents can start."""
    ROWS = [("a", "基础", "—"), ("b", "下游", "a"), ("c", "另一个下游", "a")]
    TODO = ("- [x] one\n- [ ] 延期：故障注入；恢复条件：Mock 服务支持故障注入\n"
            "- [ ] Deferred: real entry; Resume when: the backoffice entry ships\n")

    def project(self, todo):
        return Project(self.ROWS, ["a", "b", "c"], {"spec/a.md": "# a\n", "tasks/a/plan.md": "# Plan\n", "tasks/a/todo.md": todo})

    def test_done_with_deferrals_and_downstream_ready(self):
        with self.project(self.TODO) as project:
            data = project.json()
            a, b, c = data["modules"]
            self.assertEqual((a["status"], b["status"], c["status"]), ("done", "in_progress", "ready"))
            self.assertEqual(a["progress"], {"done": 1, "total": 1})
            self.assertEqual(a["deferred"], [{"item": "故障注入", "resumeWhen": "Mock 服务支持故障注入"},
                                             {"item": "real entry", "resumeWhen": "the backoffice entry ships"}])
            self.assertEqual(b["deferred"], [])
            self.assertEqual(data["deferredTotal"], 2)
            out = project.run().stdout
            self.assertIn("| 1 | a | 基础 | ✅ 已完成（延期 2） |", out)
            self.assertIn("\n延期项：\n- a · 故障注入 · 恢复条件：Mock 服务支持故障注入\n"
                          "- a · real entry · 恢复条件：the backoffice entry ships\n", out)

    def test_deferral_without_condition_stays_in_progress(self):
        with self.project("- [x] one\n- [ ] 延期：故障注入\n") as project:
            data = project.json()
            self.assertEqual([m["status"] for m in data["modules"]], ["in_progress", "not_ready", "not_ready"])
            self.assertEqual(data["deferredTotal"], 0)
            self.assertNotIn("延期项：", project.run().stdout)

    def test_deferral_text_is_cleaned_in_the_table(self):
        with self.project("- [x] one\n- [ ] 延期：a\x1b[31m|b；恢复条件：c\n") as project:
            out = project.run().stdout
            self.assertNotIn("\x1b", out)
            self.assertIn("- a · a", out)


class StatusTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = fixture().__enter__()
        cls.data = cls.project.json()
        cls.by_id = {m["id"]: m for m in cls.data["modules"]}

    @classmethod
    def tearDownClass(cls):
        cls.project.__exit__(None, None, None)

    def test_four_states(self):
        got = {m: self.by_id[m]["status"] for m in ORDER}
        self.assertEqual(got, {"a": "done", "b": "in_progress", "c": "not_ready", "d": "not_ready",
                               "e": "ready", "f": "not_ready", "g": "in_progress", "h": "in_progress",
                               "i": "not_ready"})
        self.assertEqual(self.data["totals"], {"done": 1, "in_progress": 3, "ready": 1, "not_ready": 4})

    def test_position_and_fields(self):
        self.assertEqual([m["position"] for m in self.data["modules"]], list(range(1, 10)))
        self.assertEqual(self.by_id["i"]["dependsOn"], ["c", "e"])
        self.assertEqual(self.by_id["b"]["responsibility"], "质量门禁")

    def test_missing_deps_are_direct_only(self):
        self.assertEqual(self.by_id["c"]["missingDeps"], ["b"])
        self.assertEqual(self.by_id["d"]["missingDeps"], ["c"])
        self.assertEqual(self.by_id["f"]["missingDeps"], ["e"])
        self.assertEqual(self.by_id["i"]["missingDeps"], ["c", "e"])
        self.assertEqual(self.by_id["e"]["missingDeps"], [])

    def test_blocks_count_transitive_not_done(self):
        self.assertEqual(self.by_id["b"]["blocks"], {"count": 3, "ids": ["c", "d", "i"]})
        self.assertEqual(self.by_id["e"]["blocks"], {"count": 2, "ids": ["f", "i"]})
        self.assertEqual(self.by_id["a"]["blocks"]["count"], 8)
        self.assertEqual(self.by_id["d"]["blocks"], {"count": 0, "ids": []})

    def test_step_and_progress(self):
        self.assertEqual(self.by_id["g"]["step"], "plan")
        self.assertEqual(self.by_id["b"]["step"], "build")
        self.assertEqual(self.by_id["h"]["step"], "build")
        self.assertEqual(self.by_id["h"]["progress"], {"done": 1, "total": 3})
        self.assertEqual(self.by_id["g"]["progress"], {"done": 0, "total": 0})
        for module in ("a", "c", "e", "f"):
            self.assertIsNone(self.by_id[module]["step"], module)

    def test_project_level_fields(self):
        self.assertEqual(self.data["stage"], "BUILDING")
        self.assertEqual(self.data["activeModule"], "h")
        self.assertEqual(self.data["nextGate"], "Checkpoint 1（gate）：最终验收")
        self.assertEqual(self.data["project"], {"root": str(self.project.root.resolve()), "title": "Capability Map: 测试项目"})

    def test_key_sets_are_fixed(self):
        self.assertEqual(set(self.data), TOP_KEYS)
        self.assertEqual(self.data["schemaVersion"], 1)
        for module in self.data["modules"]:
            self.assertEqual(set(module), MODULE_KEYS)
        self.assertEqual(set(self.data["head"]), HEAD_KEYS)
        self.assertEqual(set(self.data["totals"]), {"done", "in_progress", "ready", "not_ready"})

    def test_generator_and_time(self):
        version = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["version"]
        self.assertEqual(self.data["generator"], {"name": "spec-guard", "version": version})
        self.assertRegex(self.data["generatedAt"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")

    def test_not_a_git_repository(self):
        self.assertEqual(self.data["head"], {"sha": None, "branch": None, "unmerged": None, "unpushed": None,
                                             "committedAt": None})
        self.assertEqual(self.data["history"], "unavailable")
        self.assertTrue(all(m["lastTickAt"] is None and m["firstTickAt"] is None
                            and m["tickCommits"] is None and m["uncommittedTicks"] is None
                            and m["startedAt"] is None for m in self.data["modules"]))
        self.assertIn("（没有 git 历史：不显示勾选时间）", self.project.run().stdout)

    def test_table_header_and_rows(self):
        out = self.project.run().stdout
        lines = out.splitlines()
        self.assertIn("Capability Map: 测试项目 · 9 个模块 · ✅ 1 🔨 3 🟢 1 ○ 4 · ", lines[0])
        self.assertIn("下一个 gate：Checkpoint 1（gate）：最终验收", out)
        self.assertIn("未合入主线：判断不了；未推送：判断不了", out)
        self.assertIn("| 2 | b | 质量门禁 | 🔨 进行中 1/2 |", out)
        self.assertIn("| 5 | e | 可开工 | 🟢 可以开始 |", out)
        self.assertIn("| 7 | g | 写 Plan 中 | 🔨 写 Plan |", out)
        self.assertIn("| 8 | h | 构建中 | 🔨 进行中 1/3 |", out)
        self.assertIn("| 1 | a | 基础 | ✅ 已完成 |", out)
        self.assertIn("| 3–4 | 2 个未就绪 | | ○ |", out)
        self.assertIn("| 6 | 1 个未就绪 | | ○ |", out)
        self.assertIn("| 9 | 1 个未就绪 | | ○ |", out)
        self.assertNotIn("| 3 | c |", out)

    def test_all_expands(self):
        out = self.project.run("--all").stdout
        self.assertIn("| 3 | c | 下游一 | ○ 未就绪：缺 b |", out)
        self.assertIn("| 6 | f | 等 e | ○ 未就绪：缺 e |", out)
        self.assertNotIn("个未就绪", out)


class FoldTest(unittest.TestCase):
    ROWS = [("p1", "x" * 60, "—"), ("p2", "y", "p1"), ("p3", "z", "p2"), ("q", "w", "p3")]
    DONE = "- [x] one\n"

    def make(self):
        files = {}
        for module in ("p1", "p2", "p3"):
            files["spec/%s.md" % module] = "# %s\n" % module
            files["tasks/%s/plan.md" % module] = "# Plan\n"
            files["tasks/%s/todo.md" % module] = self.DONE
        files["spec/q.md"] = "# q\n"
        return Project(self.ROWS, ["p1", "p2", "p3", "q"], files)

    def test_done_rows_fold_except_the_last(self):
        with self.make() as project:
            out = project.run().stdout
            self.assertIn("| 1–2 | 其余 2 个已完成 | | ✅ |", out)
            self.assertIn("| 3 | p3 |", out)
            self.assertNotIn("| 1 | p1 |", out)
            full = project.run("--all").stdout
            self.assertIn("| 1 | p1 | " + "x" * 40 + "… |", full)

    def test_stage_done(self):
        with self.make() as project:
            (project.root / "tasks" / "q").mkdir()
            (project.root / "tasks" / "q" / "plan.md").write_text("# Plan\n", encoding="utf-8")
            (project.root / "tasks" / "q" / "todo.md").write_text(self.DONE, encoding="utf-8")
            data = project.json()
            self.assertEqual(data["stage"], "DONE")


class ExitCodeTest(unittest.TestCase):
    def test_no_capability_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([sys.executable, "-B", SCRIPT, "--project", tmp, "--json"],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 3)
            self.assertEqual(json.loads(done.stdout), {"schemaVersion": 1, "error": "no-capability-map"})
            self.assertTrue(done.stderr.strip())
            plain = subprocess.run([sys.executable, "-B", SCRIPT, "--project", tmp],
                                   capture_output=True, text=True, timeout=30)
            self.assertEqual((plain.returncode, plain.stdout), (3, ""))

    def test_unreadable_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "spec").mkdir()
            (Path(tmp) / "spec" / "CAPABILITY-MAP.md").write_text("# Map\n\nno table here\n", encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", SCRIPT, "--project", tmp, "--json"],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode, 4)
            data = json.loads(done.stdout)
            self.assertEqual((data["schemaVersion"], data["error"]), (1, "unreadable"))
            self.assertTrue(data["detail"])

    def test_bad_project_path_is_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            for target in (str(Path(tmp) / "missing"), __file__):
                done = subprocess.run([sys.executable, "-B", SCRIPT, "--project", target, "--json"],
                                      capture_output=True, text=True, timeout=30)
                self.assertEqual(done.returncode, 2, target)
                self.assertEqual(done.stdout, "")

    def test_project_from_environment(self):
        with fixture() as project:
            done = project.run("--json", project=False, env={"CLAUDE_PROJECT_DIR": str(project.root)})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout)["activeModule"], "h")


class GitTest(unittest.TestCase):
    def test_unpushed_and_unmerged(self):
        with fixture() as project:
            remote = Path(project.tmp.name) / "remote.git"
            subprocess.run(GIT + ["init", "--bare", str(remote)], check=True, capture_output=True, timeout=30)
            project.git("init")
            project.git("add", "-A")
            project.git("commit", "-m", "一")
            project.git("remote", "add", "origin", str(remote))
            project.git("push", "-u", "origin", "main")
            (project.root / "extra.txt").write_text("x", encoding="utf-8")
            project.git("add", "-A")
            project.git("commit", "-m", "二")
            head = project.json()["head"]
            self.assertEqual(head["branch"], "main")
            self.assertRegex(head["sha"], r"^[0-9a-f]{40}$")
            self.assertEqual(head["unpushed"], {"count": 1, "upstream": "origin/main"})
            self.assertEqual(head["unmerged"], {"count": 1, "base": "origin/main"})
            self.assertIn("未合入主线：1 个提交（相对 origin/main）；未推送：1 个提交", project.run().stdout)
            project.git("checkout", "--detach")
            head = project.json()["head"]
            self.assertIsNone(head["branch"])
            self.assertIsNone(head["unpushed"])

    def test_branch_without_upstream(self):
        with fixture() as project:
            project.git("init")
            project.git("add", "-A")
            project.git("commit", "-m", "一")
            head = project.json()["head"]
            self.assertEqual(head["branch"], "main")
            self.assertIsNone(head["unpushed"])
            self.assertIsNone(head["unmerged"])


class HistoryTest(unittest.TestCase):
    """lastTickAt / firstTickAt / tickCommits / history from committed git history only."""
    ROWS = [("alpha", "甲", "—"), ("beta", "乙", "alpha")]

    def make(self):
        files = {"spec/alpha.md": "# alpha\n", "spec/beta.md": "# beta\n",
                 "tasks/alpha/plan.md": "# Plan\n", "tasks/beta/plan.md": "# Plan\n",
                 "tasks/alpha/todo.md": "- [ ] a\n- [ ] b\n", "tasks/beta/todo.md": "- [ ] x\n- [ ] y\n"}
        return Project(self.ROWS, ["alpha", "beta"], files)

    @staticmethod
    def commit(project, when, message="改"):
        env = dict(os.environ, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)
        subprocess.run(GIT + ["add", "-A"], cwd=project.root, check=True, capture_output=True, timeout=30)
        subprocess.run(GIT + ["commit", "-q", "-m", message], cwd=project.root, check=True, capture_output=True,
                       timeout=30, env=env)

    @staticmethod
    def write(project, module, text):
        (project.root / "tasks" / module / "todo.md").write_text(text, encoding="utf-8")

    def history(self, project):
        project.git("init")
        self.commit(project, "2026-10-01T10:00:00+08:00")
        self.write(project, "alpha", "* [X] a\n- [ ] b\n")
        self.commit(project, "2026-10-02T10:00:00+08:00")
        self.write(project, "alpha", "* [X] a\n- [ ] b2\n")
        self.commit(project, "2026-10-03T10:00:00+08:00")
        self.write(project, "alpha", "* [ ] a\n- [ ] b2\n")
        self.write(project, "beta", "- [x] x\n- [ ] y\n")
        self.commit(project, "2026-10-04T10:00:00+08:00")
        self.write(project, "alpha", "* [X] a\n- [ ] b2\n")
        self.commit(project, "2026-10-05T10:00:00+08:00")

    def test_ticks_and_tick_commits(self):
        with self.make() as project:
            self.history(project)
            data = project.json()
            by_id = {m["id"]: m for m in data["modules"]}
            self.assertEqual(data["history"], "complete")
            self.assertEqual(by_id["alpha"]["lastTickAt"], "2026-10-05T10:00:00+08:00")
            self.assertEqual(by_id["beta"]["lastTickAt"], "2026-10-04T10:00:00+08:00")
            self.assertEqual((by_id["alpha"]["firstTickAt"], by_id["alpha"]["tickCommits"]),
                             ("2026-10-02T10:00:00+08:00", 2))
            self.assertEqual((by_id["beta"]["firstTickAt"], by_id["beta"]["tickCommits"]),
                             ("2026-10-04T10:00:00+08:00", 1))

    def test_text_edit_and_untick_do_not_count(self):
        with self.make() as project:
            project.git("init")
            self.commit(project, "2026-10-01T10:00:00+08:00")
            self.write(project, "alpha", "- [x] a\n- [ ] b\n")
            self.commit(project, "2026-10-02T10:00:00+08:00")
            self.write(project, "alpha", "- [x] a\n- [ ] b2\n")
            self.commit(project, "2026-10-03T10:00:00+08:00")
            self.write(project, "alpha", "- [ ] a\n- [ ] b2\n")
            self.commit(project, "2026-10-04T10:00:00+08:00")
            by_id = {m["id"]: m for m in project.json()["modules"]}
            self.assertEqual(by_id["alpha"]["lastTickAt"], "2026-10-02T10:00:00+08:00")
            self.assertIsNone(by_id["beta"]["lastTickAt"])
            self.assertEqual((by_id["beta"]["firstTickAt"], by_id["beta"]["tickCommits"]), (None, 0))

    def test_table_shows_elapsed_time(self):
        with self.make() as project:
            self.history(project)
            out = project.run(env={"SPEC_GUARD_MAP_NOW": "2026-10-07T12:00:00+08:00"}).stdout
            self.assertIn("🔨 进行中 1/2，上次勾选 2 天前", out)
            out = project.run(env={"SPEC_GUARD_MAP_NOW": "2026-10-04T15:30:00+08:00"}).stdout
            self.assertIn("上次勾选 5 小时前", out)
            out = project.run(env={"SPEC_GUARD_MAP_NOW": "2026-10-04T10:30:00+08:00"}).stdout
            self.assertIn("上次勾选 不到 1 小时前", out)
            self.assertNotIn("git 历史", out)

    def test_repository_without_commits_is_unavailable(self):
        with self.make() as project:
            project.git("init")
            self.assertEqual(project.json()["history"], "unavailable")

    def test_shallow_clone(self):
        with self.make() as project:
            self.history(project)
            clone = Path(project.tmp.name) / "clone"
            subprocess.run(GIT + ["clone", "-q", "--depth", "1", "file://" + str(project.root), str(clone)],
                           check=True, capture_output=True, timeout=60)
            done = subprocess.run([sys.executable, "-B", SCRIPT, "--project", str(clone), "--json"],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(json.loads(done.stdout)["history"], "shallow")
            table = subprocess.run([sys.executable, "-B", SCRIPT, "--project", str(clone)],
                                   capture_output=True, text=True, timeout=30).stdout
            self.assertIn("（浅克隆：较早的勾选可能看不到）", table)


class ProgressFactsTest(unittest.TestCase):
    """map-progress-facts: uncommittedTicks, startedAt, head.committedAt and reviewCadence."""
    ROWS = [("alpha", "甲", "—"), ("beta", "乙", "alpha"), ("gamma", "丙", "alpha")]
    NOW = {"SPEC_GUARD_MAP_NOW": "2026-10-04T10:00:00+08:00"}
    BASE = "- [x] a\n- [ ] b\n- [ ] c\n- [ ] d\n- [ ] e\n"

    def make(self, extra=None):
        files = {"spec/alpha.md": "# alpha\n", "tasks/alpha/plan.md": "# Plan\n", "tasks/alpha/todo.md": self.BASE}
        files.update(extra or {})
        return Project(self.ROWS, ["alpha", "beta", "gamma"], files)

    def init(self, project):
        project.git("init")
        HistoryTest.commit(project, "2026-10-02T10:00:00+08:00")

    @staticmethod
    def by_id(project):
        return {m["id"]: m for m in project.json()["modules"]}

    def test_uncommitted_ticks_are_counted_and_shown(self):
        with self.make() as project:
            self.init(project)
            HistoryTest.write(project, "alpha", "- [x] a\n- [x] b\n- [X] c\n* [x] d\n- [ ] e\n")
            data = project.json()
            by_id = {m["id"]: m for m in data["modules"]}
            self.assertEqual(by_id["alpha"]["uncommittedTicks"], 3)
            self.assertEqual(by_id["beta"]["uncommittedTicks"], 0)
            self.assertEqual(data["head"]["committedAt"], "2026-10-02T10:00:00+08:00")
            out = project.run(env=self.NOW).stdout
            self.assertIn("🔨 进行中 4/5，上次勾选 2 天前，3 项勾选未提交（最后一次提交 2 天前）", out)

    def test_committed_ticks_leave_the_table_unchanged(self):
        with self.make() as project:
            self.init(project)
            before = project.run(env=self.NOW).stdout
            HistoryTest.write(project, "alpha", "- [x] a\n- [x] b\n- [ ] c\n- [ ] d\n- [ ] e\n")
            HistoryTest.commit(project, "2026-10-03T10:00:00+08:00")
            self.assertEqual(self.by_id(project)["alpha"]["uncommittedTicks"], 0)
            after = project.run(env=self.NOW).stdout
            self.assertNotIn("勾选未提交", after)
            self.assertEqual(STAMP.sub("", after.replace("2/5", "1/5").replace("上次勾选 1 天前", "上次勾选 2 天前")),
                             STAMP.sub("", before))

    def test_untick_is_zero_not_negative(self):
        with self.make() as project:
            self.init(project)
            HistoryTest.write(project, "alpha", "- [ ] a\n- [ ] b\n- [ ] c\n- [ ] d\n- [ ] e\n")
            self.assertEqual(self.by_id(project)["alpha"]["uncommittedTicks"], 0)
            self.assertNotIn("勾选未提交", project.run(env=self.NOW).stdout)

    def test_untracked_todo_counts_every_tick(self):
        with self.make() as project:
            self.init(project)
            for rel, text in (("spec/gamma.md", "# gamma\n"), ("tasks/gamma/plan.md", "# Plan\n"),
                              ("tasks/gamma/todo.md", "- [x] one\n- [x] two\n- [ ] three\n")):
                (project.root / rel).parent.mkdir(parents=True, exist_ok=True)
                (project.root / rel).write_text(text, encoding="utf-8")
            by_id = self.by_id(project)
            self.assertEqual(by_id["gamma"]["uncommittedTicks"], 2)
            self.assertIsNone(by_id["gamma"]["startedAt"])

    def test_started_at_is_the_first_commit_of_the_spec(self):
        with self.make() as project:
            self.init(project)
            (project.root / "spec" / "beta.md").write_text("# beta\n", encoding="utf-8")
            HistoryTest.commit(project, "2026-10-03T10:00:00+08:00")
            (project.root / "spec" / "alpha.md").write_text("# alpha\n\nmore\n", encoding="utf-8")
            HistoryTest.commit(project, "2026-10-04T09:00:00+08:00")
            data = project.json()
            by_id = {m["id"]: m for m in data["modules"]}
            self.assertEqual(by_id["alpha"]["startedAt"], "2026-10-02T10:00:00+08:00")
            self.assertEqual(by_id["beta"]["startedAt"], "2026-10-03T10:00:00+08:00")
            self.assertIsNone(by_id["gamma"]["startedAt"])
            self.assertEqual(data["head"]["committedAt"], "2026-10-04T09:00:00+08:00")

    def test_repository_without_commits(self):
        with self.make() as project:
            project.git("init")
            data = project.json()
            self.assertIsNone(data["head"]["committedAt"])
            self.assertTrue(all(m["uncommittedTicks"] is None and m["startedAt"] is None for m in data["modules"]))

    def test_review_cadence_matches_the_config_summary(self):
        from project_config import summary
        cases = (None, '{"version": 1, "reviewCadence": "combined"}', '{"version": 1, "reviewCadence": "weekly"}')
        expected = ({"value": "separate", "source": "default"},
                    {"value": "combined", "source": ".agent/config.json"},
                    {"value": "separate", "source": "default (config invalid)"})
        for body, want in zip(cases, expected):
            with self.subTest(body=body):
                extra = {".agent/config.json": body} if body else None
                with self.make(extra) as project:
                    self.assertEqual(project.json()["reviewCadence"], want)
                    item = next(i for i in summary(project.root) if i["key"] == "reviewCadence")
                    self.assertEqual({"value": item["value"], "source": item["source"]}, want)


class GateCountTest(unittest.TestCase):
    """map-gate-count: per-module gates {total, done} from the working-tree todo, by the next-gate criterion."""
    ROWS = [("alpha", "甲", "—"), ("beta", "乙", "alpha"), ("gamma", "丙", "alpha")]
    TODO = ("- [x] Task 1\n"
            "- [x] Checkpoint 1（gate）：先停\n"
            "- [ ] Checkpoint 2（report）：记入 todo\n"
            "- [ ] Task 2\n"
            "- [ ] Checkpointing is not a checkpoint\n"
            "- [ ] Checkpoint 3：最终验收\n")

    def gates(self, files):
        with Project(self.ROWS, ["alpha", "beta", "gamma"], files) as project:
            return {m["id"]: m["gates"] for m in project.json()["modules"]}

    def test_gate_and_untiered_count_report_does_not(self):
        got = self.gates({"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": self.TODO})
        self.assertEqual(got["alpha"], {"total": 2, "done": 1})

    def test_all_checked_and_upper_case_x(self):
        todo = self.TODO.replace("- [ ] Checkpoint 3", "- [X] Checkpoint 3")
        got = self.gates({"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": todo})
        self.assertEqual(got["alpha"], {"total": 2, "done": 2})

    def test_no_checkpoint_is_zero_and_no_todo_is_null(self):
        got = self.gates({"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": "- [ ] one\n",
                          "spec/beta.md": "# b\n", "tasks/beta/plan.md": "# P\n"})
        self.assertEqual(got, {"alpha": {"total": 0, "done": 0}, "beta": None, "gamma": None})

    def test_present_without_git_history(self):
        with Project(self.ROWS, ["alpha", "beta", "gamma"],
                     {"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": self.TODO}) as project:
            data = project.json()
        self.assertEqual(data["history"], "unavailable")
        self.assertEqual(data["modules"][0]["gates"], {"total": 2, "done": 1})

    def test_untiered_middle_checkpoints_are_reports(self):
        todo = ("- [ ] Checkpoint 1：中途\n- [x] Checkpoint 2（gate）：已过\n- [ ] Task\n"
                "- [ ] Checkpoint 3：最终验收\n- [ ] 发版后的核对\n")
        got = self.gates({"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": todo})
        self.assertEqual(got["alpha"], {"total": 2, "done": 1})

    def test_single_untiered_checkpoint_and_report_last(self):
        got = self.gates({"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n",
                          "tasks/alpha/todo.md": "- [ ] Task\n- [ ] Checkpoint：验收\n",
                          "spec/beta.md": "# b\n", "tasks/beta/plan.md": "# P\n",
                          "tasks/beta/todo.md": "- [ ] Checkpoint 1：中途\n- [ ] Checkpoint 2（report）：收尾\n"})
        self.assertEqual(got["alpha"], {"total": 1, "done": 0})
        self.assertEqual(got["beta"], {"total": 0, "done": 0})

    def test_next_gate_skips_untiered_middle_checkpoints(self):
        todo = "- [ ] Checkpoint 1：中途\n- [ ] Task\n- [ ] Checkpoint 2：最终验收\n"
        with Project(self.ROWS, ["alpha", "beta", "gamma"],
                     {"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": todo},
                     active="alpha") as project:
            self.assertEqual(project.json()["nextGate"], "Checkpoint 2：最终验收")

    def test_next_gate_uses_the_same_criterion(self):
        with Project(self.ROWS, ["alpha", "beta", "gamma"],
                     {"spec/alpha.md": "# a\n", "tasks/alpha/plan.md": "# P\n", "tasks/alpha/todo.md": self.TODO},
                     active="alpha") as project:
            data = project.json()
        self.assertEqual(data["nextGate"], "Checkpoint 3：最终验收")

    def files(self, todos):
        out = {}
        for module, todo in todos.items():
            out.update({"spec/%s.md" % module: "# m\n", "tasks/%s/plan.md" % module: "# P\n",
                        "tasks/%s/todo.md" % module: todo})
        return out

    def test_chinese_checkpoint_forms_count(self):
        got = self.gates(self.files({
            "alpha": "- [x] T1：做事\n- [x] Task 2：测试（开始前未到位则 gate：等待）\n- [x] 最终验收（gate）\n",
            "beta": "- [x] T1\n- [x] 检查点 1（gate）：最终验收交审\n",
            "gamma": "- [x] T1\n- [x] G1（gate）\n- [ ] T2\n- [ ] 最终验收（gate）\n"}))
        self.assertEqual(got, {"alpha": {"total": 1, "done": 1}, "beta": {"total": 1, "done": 1},
                               "gamma": {"total": 2, "done": 1}})

    def test_chinese_untiered_rules(self):
        got = self.gates(self.files({
            "alpha": "- [ ] 检查点 1：中途\n- [ ] Task\n- [ ] 检查点 2：最终验收\n",
            "beta": "- [ ] Checkpoint：验收\n- [ ] Task 1：加依赖（report）\n",
            "gamma": "- [ ] Task\n- [ ] 最终验收\n"}))
        self.assertEqual(got, {"alpha": {"total": 1, "done": 0}, "beta": {"total": 1, "done": 0},
                               "gamma": {"total": 0, "done": 0}})

    def test_tiered_task_head_is_a_report_checkpoint(self):
        got = self.gates(self.files({"alpha": "- [ ] Task 1（report）：记一下\n- [ ] 最终验收（Gate）\n"}))
        self.assertEqual(got["alpha"], {"total": 1, "done": 0})

    def test_next_gate_finds_chinese_gate(self):
        with Project(self.ROWS, ["alpha", "beta", "gamma"],
                     self.files({"alpha": "- [x] G1（gate）\n- [ ] Task\n- [ ] 最终验收（gate）\n"}),
                     active="alpha") as project:
            self.assertEqual(project.json()["nextGate"], "最终验收（gate）")


if __name__ == "__main__":
    unittest.main()
