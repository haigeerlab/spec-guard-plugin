"""Isolated tests for portable Local ticket inventory."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from _paths import HOOKS_DIR, ensure_hooks_on_path

ensure_hooks_on_path()

import local_ticket_archive
from local_ledger_runtime import RuntimeContractError
from local_ticket_archive import archive_project, verify_archive
from local_ticket_bind import bind_journal, preview_binding
from local_ticket_portability import InventoryError, inventory_project, main
from local_ticket_restore import prove_restore, restore_archive
from local_ticket_handoff import _first_contributor_names, _issue_events, _source_digest
from local_ticket_preview import create_preview, render_body, target_facts
from local_ticket_journal import (active_journal, binding_checksum,
                                  discover_journal_candidates, entry_key, journal_candidate_status,
                                  journal_path,
                                  publication_lock, read_journal, write_entry)
from local_ticket_lock import MAGIC, acquire_lock


PROJECT_ID = "01M37F8MKQRSB562YCBQ004QGJ"


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True,
    ).stdout.strip()


def event(event_id, action="create.issue", payload=None):
    return {"v": 1, "id": [event_id, None], action: payload or {"id": "ISSUE1"}}


class SourceInventoryTests(unittest.TestCase):
    def test_first_contributor_name_does_not_change_on_later_rename(self):
        events = [{"action": "create.contributor", "payload": {"id": "U1", "name": "Ada"}},
                  {"action": "create.contributor", "payload": {"id": "U1", "name": "Renamed"}}]
        self.assertEqual(_first_contributor_names(events)["U1"], "Ada")

    def test_source_digest_and_body_ignore_volatile_display_checks(self):
        source = {"projectId": PROJECT_ID, "issueId": "I1",
                  "formatVersion": 2,
                  "sourceDigest": "a" * 64,
                  "issue": {"description": "Current", "isClosed": False},
                  "events": [{"id": "E1", "action": "add.issue", "userId": "U1",
                              "payload": {"id": "I1"}, "actorName": "Ada"}],
                  "attachments": [],
                  "codeReferences": [{"sha": "a" * 40, "sourceCommitReachable": True,
                                      "targetCommitReachable": None}]}
        digest = _source_digest(source["events"])
        body = render_body(source)
        source["codeReferences"][0]["sourceCommitReachable"] = False
        self.assertEqual(render_body(source), body)
        source["formatVersion"] = 1
        self.assertIn("source commit missing", render_body(source))
        source["formatVersion"] = 2
        source["events"][0]["actorName"] = "Renamed"
        self.assertEqual(_source_digest(source["events"]), digest)
        source["events"][0]["payload"]["id"] = "I2"
        self.assertNotEqual(_source_digest(source["events"]), digest)

    @classmethod
    def setUpClass(cls):
        # Build the repository and its state worktree once; every test copies it and repairs the worktree links.
        # This replaces eight git calls per test with one.
        # Inherit these settings in every git subprocess, including the code under test.
        count = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
        settings = {"GIT_CONFIG_COUNT": str(count + 2)}
        for index, (key, value) in enumerate(
                (("maintenance.auto", "false"), ("gc.auto", "0")), start=count):
            settings["GIT_CONFIG_KEY_%d" % index] = key
            settings["GIT_CONFIG_VALUE_%d" % index] = value
        environment = patch.dict(os.environ, settings)
        environment.start()
        cls.addClassCleanup(environment.stop)
        cls._template = tempfile.TemporaryDirectory(prefix="sg-portability-template-")
        base = Path(cls._template.name)
        root = base / "repo"
        root.mkdir()
        state_root = base / "global" / "worktrees" / PROJECT_ID
        state_root.parent.mkdir(parents=True)
        git(root, "init", "-q")
        # No background maintenance: a maintenance.lock appearing and vanishing while copytree walks the
        # template made the copy fail now and then.  The setting is copied into every test repository too.
        git(root, "config", "gc.auto", "0")
        git(root, "config", "maintenance.auto", "false")
        git(root, "config", "user.email", "test@example.invalid")
        git(root, "config", "user.name", "Test")
        config = root / ".epiq" / "project.json"
        config.parent.mkdir()
        config.write_text(json.dumps({
            "projectId": PROJECT_ID,
            "stateBranch": "__epiq_state__",
            "createdAt": "2026-10-01T00:00:00.000Z",
        }), encoding="utf-8")
        (root / "README.md").write_text("fixture source\n", encoding="utf-8")
        git(root, "add", ".epiq/project.json", "README.md")
        git(root, "commit", "-qm", "initialize fixture")
        git(root, "worktree", "add", "-q", "--orphan", "-b", "__epiq_state__", str(state_root))
        state_config = state_root / ".epiq" / "project.json"
        state_config.parent.mkdir()
        state_config.write_bytes(config.read_bytes())
        git(state_root, "add", ".epiq/project.json")
        git(state_root, "commit", "-qm", "state genesis")

    @classmethod
    def tearDownClass(cls):
        cls._template.cleanup()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="sg-portability-source-")
        self.addCleanup(temporary.cleanup)
        template = Path(self._template.name)
        self.root = Path(temporary.name) / "repo"
        self.global_dir = Path(temporary.name) / "global"
        self.state_root = self.global_dir / "worktrees" / PROJECT_ID
        transient = shutil.ignore_patterns("*.lock")
        shutil.copytree(template / "repo", self.root, symlinks=True, ignore=transient)
        shutil.copytree(template / "global", self.global_dir, symlinks=True, ignore=transient)
        git(self.root, "worktree", "repair", str(self.state_root))
        environment = patch.dict(os.environ, {"EPIQ_GLOBAL_DIR": str(self.global_dir)})
        environment.start()
        self.addCleanup(environment.stop)
        self.events = self.state_root / ".epiq" / "events"
        self.media = self.state_root / ".epiq" / "media"
        self.events.mkdir(parents=True)
        self.media.mkdir(parents=True)

    def write_events(self, name, *entries):
        target = self.events / name
        target.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")
        return target

    def test_inventory_includes_tracked_live_rotated_folded_and_media_without_writes(self):
        image = b"GIF89a" + b"fixture-image"
        media_hash = hashlib.sha256(image).hexdigest()
        (self.media / (media_hash + ".gif")).write_bytes(image)
        attachment = event("EV4", "add.issue.attachment", {
            "id": "ATT1", "issue": "ISSUE1", "hash": media_hash,
            "ext": "gif", "name": "image", "bytes": len(image),
        })
        self.write_events("actor.jsonl", event("EV1"), event("EV2"))
        self.write_events("actor~pending.jsonl", event("EV3"))
        self.write_events("actor~pending-fixture-folded-1.jsonl", attachment)
        self.write_events("actor~pending-fixture-folded-2-f1.jsonl", event("EV1"))
        before = {
            item.relative_to(self.state_root).as_posix(): item.read_bytes()
            for directory in (self.events, self.media) for item in directory.iterdir()
        }
        worktrees_before = git(self.root, "worktree", "list", "--porcelain")

        result = inventory_project(self.root)

        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["projectId"], PROJECT_ID)
        self.assertEqual(result["eventIds"], ["EV1", "EV2", "EV3", "EV4"])
        self.assertEqual(result["eventFileCount"], 4)
        self.assertEqual(result["mediaCount"], 1)
        self.assertEqual(len(result["files"]), 5)
        self.assertEqual(worktrees_before, git(self.root, "worktree", "list", "--porcelain"))
        self.assertEqual(before, {
            item.relative_to(self.state_root).as_posix(): item.read_bytes()
            for directory in (self.events, self.media) for item in directory.iterdir()
        })

    def test_conflicting_duplicate_event_id_is_rejected(self):
        self.write_events("actor.jsonl", event("EV1", payload={"id": "FIRST"}))
        self.write_events("actor~pending.jsonl", event("EV1", payload={"id": "SECOND"}))
        with self.assertRaisesRegex(InventoryError, "duplicate-event-conflict"):
            inventory_project(self.root)

    def test_duplicate_id_from_different_actor_is_not_collapsed(self):
        self.write_events("actor-a.jsonl", event("EV1"))
        self.write_events("actor-b.jsonl", event("EV1"))
        with self.assertRaisesRegex(InventoryError, "duplicate-event-conflict"):
            inventory_project(self.root)

    def test_foreign_worktree_is_not_read_as_own_ledger(self):
        other = self.root.parent / "other"
        other.mkdir()
        git(other, "init", "-q")
        git(other, "config", "user.email", "test@example.invalid")
        git(other, "config", "user.name", "Test")
        config = other / ".epiq" / "project.json"
        config.parent.mkdir()
        config.write_bytes((self.root / ".epiq" / "project.json").read_bytes())
        git(other, "add", ".epiq/project.json")
        git(other, "commit", "-qm", "copied identity")
        with self.assertRaisesRegex(InventoryError, "source-unknown"):
            inventory_project(other)

    def test_moved_project_retains_old_mapping_states_after_worktree_repair(self):
        self.write_events("actor.jsonl", event("EV1"))
        journal_root = self.root.parent / "private-journal"
        old_mapping = journal_path(self.root, PROJECT_ID, journal_root)
        for state, issue_id in (("planned", "I1"), ("partial", "I2"),
                                ("verified", "I3")):
            key = entry_key(PROJECT_ID, issue_id, {
                "platform": "github", "host": "github.com", "targetId": 42,
            })
            write_entry(old_mapping, key, {"state": state, "sourceDigest": "a" * 64})

        moved = self.root.parent / "moved-repo"
        self.root.rename(moved)
        git(moved, "worktree", "repair", str(self.state_root))

        self.assertEqual(inventory_project(moved)["state"], "ready")
        current_mapping = journal_path(moved, PROJECT_ID, journal_root)
        self.assertNotEqual(current_mapping, old_mapping)
        self.assertFalse(current_mapping.exists())
        candidates = discover_journal_candidates(moved, PROJECT_ID, journal_root)
        self.assertEqual(candidates["state"], "manual-reconciliation-required")
        self.assertEqual(candidates["candidates"][0]["stateCounts"], {
            "conflict": 0, "partial": 1, "planned": 1, "verified": 1,
        })
        self.assertEqual(len(read_journal(old_mapping)["entries"]), 3)

    def test_bind_preview_reviews_moved_mapping_without_writing_source(self):
        issue_id = "ISSUE1"
        self.write_events("actor.jsonl", event("EV1", "add.issue", {"id": issue_id}))
        journal_root = self.root.parent / "private-journal"
        destination = {"platform": "github", "host": "github.com",
                       "target": "team/repo", "targetId": 42}
        snapshot_events = [{"id": "EV1", "action": "add.issue",
                            "payload": {"id": issue_id}}]
        digest = _source_digest(snapshot_events)
        old_mapping = journal_path(self.root, PROJECT_ID, journal_root)
        key = entry_key(PROJECT_ID, issue_id, destination)
        write_entry(old_mapping, key, {"state": "partial", "digestVersion": 2,
                                       "sourceDigest": digest, "destination": destination})
        old_common = Path(git(self.root, "rev-parse", "--path-format=absolute",
                              "--git-common-dir"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive, journal_root=journal_root)
        moved = self.root.parent / "moved-repo"
        self.root.rename(moved)
        git(moved, "worktree", "repair", str(self.state_root))
        mapping_before = old_mapping.read_bytes()
        inventory_before = inventory_project(moved)
        fake_snapshot = {"sourceDigest": digest, "events": snapshot_events}
        output = self.root.parent / "bind-preview.json"

        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            result = preview_binding(moved, old_mapping.parent.parent.name, output,
                                     self.root.parent / "runtime", old_common_dir=old_common,
                                     journal_root=journal_root)
        preview = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["state"], "journal-bind-previewed")
        self.assertEqual(preview["entries"][0]["issueId"], issue_id)
        self.assertEqual(preview["entries"][0]["sourceMatch"], "current")
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertEqual(old_mapping.read_bytes(), mapping_before)
        self.assertEqual(inventory_project(moved), inventory_before)
        self.assertFalse(journal_path(moved, PROJECT_ID, journal_root).exists())

        archive_preview = self.root.parent / "archive-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            preview_binding(moved, old_mapping.parent.parent.name, archive_preview,
                            self.root.parent / "runtime", archive=archive,
                            journal_root=journal_root)
        self.assertEqual(json.loads(archive_preview.read_text())["evidence"]["kind"],
                         "archive")
        inside_archive = archive / "bind-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            with self.assertRaisesRegex(InventoryError, "output must be a new file"):
                preview_binding(moved, old_mapping.parent.parent.name, inside_archive,
                                self.root.parent / "runtime", archive=archive,
                                journal_root=journal_root)
        self.assertFalse(inside_archive.exists())

        prefix = self.root.parent / "prefix-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value={
                "sourceDigest": "b" * 64,
                "events": snapshot_events + [{"id": "EV2", "action": "update.issue",
                                            "payload": {"issue": issue_id}}]}):
            preview_binding(moved, old_mapping.parent.parent.name, prefix,
                            self.root.parent / "runtime", old_common_dir=old_common,
                            journal_root=journal_root)
        self.assertEqual(json.loads(prefix.read_text())["entries"][0]["sourceMatch"],
                         "prefix")

        wrong = self.root.parent / "wrong-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value={
                "sourceDigest": "b" * 64,
                "events": [{"id": "OTHER", "action": "add.issue",
                            "payload": {"id": issue_id}}]}):
            with self.assertRaisesRegex(InventoryError, "source digest cannot be proven"):
                preview_binding(moved, old_mapping.parent.parent.name, wrong,
                                self.root.parent / "runtime", old_common_dir=old_common,
                                journal_root=journal_root)
        self.assertFalse(wrong.exists())

        old_common.mkdir(parents=True)
        occupied = self.root.parent / "occupied-preview.json"
        with self.assertRaisesRegex(InventoryError, "still occupied"):
            preview_binding(moved, old_mapping.parent.parent.name, occupied,
                            self.root.parent / "runtime", old_common_dir=old_common,
                            journal_root=journal_root)
        self.assertFalse(occupied.exists())
        old_common.rmdir()

        write_entry(old_mapping, key, {"state": "partial", "digestVersion": 1,
                                       "sourceDigest": "c" * 64,
                                       "destination": destination})
        legacy = self.root.parent / "legacy-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            with self.assertRaisesRegex(InventoryError, "source digest cannot be proven"):
                preview_binding(moved, old_mapping.parent.parent.name, legacy,
                                self.root.parent / "runtime", old_common_dir=old_common,
                                journal_root=journal_root)
        self.assertFalse(legacy.exists())

    def test_bind_preview_refuses_multiple_candidates_and_missing_mapping(self):
        self.write_events("actor.jsonl", event("EV1", "add.issue", {"id": "ISSUE1"}))
        journal_root = self.root.parent / "private-journal"
        old_mapping = journal_path(self.root, PROJECT_ID, journal_root)
        write_entry(old_mapping, "a" * 64, {"state": "partial"})
        old_common = Path(git(self.root, "rev-parse", "--path-format=absolute",
                              "--git-common-dir"))
        moved = self.root.parent / "moved-repo"
        self.root.rename(moved)
        git(moved, "worktree", "repair", str(self.state_root))
        clone = self.root.parent / "same-id-clone"
        clone.mkdir()
        git(clone, "init", "-q")
        other_mapping = journal_path(clone, PROJECT_ID, journal_root)
        write_entry(other_mapping, "b" * 64, {"state": "planned"})
        output = self.root.parent / "bind-preview.json"
        with patch("local_ticket_bind.snapshot_issue",
                   side_effect=AssertionError("must stop before source snapshot")):
            with self.assertRaisesRegex(InventoryError, "unrelated candidates"):
                preview_binding(moved, old_mapping.parent.parent.name, output,
                                self.root.parent / "runtime", old_common_dir=old_common,
                                journal_root=journal_root)
        self.assertFalse(output.exists())

        for path in other_mapping.parent.iterdir():
            path.unlink()
        other_mapping.parent.rmdir()
        other_mapping.parent.parent.rmdir()
        old_mapping.unlink()
        with self.assertRaisesRegex(InventoryError, "canonical mapping is unavailable"):
            preview_binding(moved, old_mapping.parent.parent.name, output,
                            self.root.parent / "runtime", old_common_dir=old_common,
                            journal_root=journal_root)
        self.assertFalse(output.exists())

    def test_bind_rechecks_preview_and_installs_only_private_pointer(self):
        issue_id = "ISSUE1"
        self.write_events("actor.jsonl", event("EV1", "add.issue", {"id": issue_id}))
        journal_root = self.root.parent / "private-journal"
        destination = {"platform": "github", "host": "github.com",
                       "target": "team/repo", "targetId": 42}
        events = [{"id": "EV1", "action": "add.issue", "payload": {"id": issue_id}}]
        digest = _source_digest(events)
        entry = {"state": "partial", "digestVersion": 2,
                 "sourceDigest": digest, "destination": destination}
        old_mapping = journal_path(self.root, PROJECT_ID, journal_root)
        key = entry_key(PROJECT_ID, issue_id, destination)
        write_entry(old_mapping, key, entry)
        old_common = Path(git(self.root, "rev-parse", "--path-format=absolute",
                              "--git-common-dir"))
        moved = self.root.parent / "moved-repo"
        self.root.rename(moved)
        git(moved, "worktree", "repair", str(self.state_root))
        preview_file = self.root.parent / "bind-preview.json"
        fake_snapshot = {"sourceDigest": digest, "events": events}
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            preview_binding(moved, old_mapping.parent.parent.name, preview_file,
                            self.root.parent / "runtime", old_common_dir=old_common,
                            journal_root=journal_root)

        preview_bytes = preview_file.read_bytes()
        preview_file.write_bytes(preview_bytes.replace(b'"partial"', b'"verified"'))
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            with self.assertRaisesRegex(InventoryError, "preview-stale"):
                bind_journal(moved, preview_file, self.root.parent / "runtime",
                             journal_root=journal_root, confirm=True)
        preview_file.write_bytes(preview_bytes)
        preview_file.chmod(0o644)
        with self.assertRaisesRegex(InventoryError, "not private"):
            bind_journal(moved, preview_file, self.root.parent / "runtime",
                         journal_root=journal_root, confirm=True)
        preview_file.chmod(0o600)

        write_entry(old_mapping, key, {**entry, "state": "conflict"})
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            with self.assertRaisesRegex(InventoryError, "preview-stale"):
                bind_journal(moved, preview_file, self.root.parent / "runtime",
                             journal_root=journal_root, confirm=True)
        pointer = journal_path(moved, PROJECT_ID, journal_root).with_name("binding.json")
        self.assertFalse(pointer.exists())

        write_entry(old_mapping, key, entry)
        mapping_before = old_mapping.read_bytes()
        current_mapping = journal_path(moved, PROJECT_ID, journal_root)
        current_mapping.parent.mkdir(parents=True, mode=0o700)
        current_mapping.parent.parent.chmod(0o700)
        install_lock = current_mapping.parent.parent / (
            "binding." + PROJECT_ID + ".install.lock")
        held = acquire_lock(install_lock, "journal-bind-busy")
        try:
            with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
                with self.assertRaisesRegex(InventoryError, "journal-bind-busy"):
                    bind_journal(moved, preview_file, self.root.parent / "runtime",
                                 journal_root=journal_root, confirm=True)
        finally:
            os.close(held)
        original_link = os.link

        def interrupt_pointer(source, target):
            if Path(target).name == "binding.json":
                raise OSError("interrupted install")
            return original_link(source, target)

        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot), \
             patch("local_ticket_bind.os.link", side_effect=interrupt_pointer):
            with self.assertRaisesRegex(OSError, "interrupted install"):
                bind_journal(moved, preview_file, self.root.parent / "runtime",
                             journal_root=journal_root, confirm=True)
        self.assertFalse(pointer.exists())
        self.assertEqual(old_mapping.read_bytes(), mapping_before)
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            result = bind_journal(moved, preview_file, self.root.parent / "runtime",
                                  journal_root=journal_root, confirm=True)
        self.assertEqual(result["state"], "journal-bound")
        self.assertEqual(old_mapping.read_bytes(), mapping_before)
        self.assertEqual(pointer.stat().st_mode & 0o777, 0o600)
        self.assertFalse(journal_path(moved, PROJECT_ID, journal_root).exists())
        pointer_data = json.loads(pointer.read_text())
        self.assertEqual(pointer_data["canonicalPartition"], old_mapping.parent.parent.name)
        self.assertNotIn(str(old_common), pointer.read_text())
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            with self.assertRaisesRegex(InventoryError, "already active"):
                bind_journal(moved, preview_file, self.root.parent / "runtime",
                             journal_root=journal_root, confirm=True)

    def test_second_move_follows_original_mapping_and_rejects_broken_chain(self):
        issue_id = "ISSUE1"
        self.write_events("actor.jsonl", event("EV1", "add.issue", {"id": issue_id}))
        journal_root = self.root.parent / "private-journal"
        destination = {"platform": "github", "host": "github.com",
                       "target": "team/repo", "targetId": 42}
        events = [{"id": "EV1", "action": "add.issue", "payload": {"id": issue_id}}]
        digest = _source_digest(events)
        old_mapping = journal_path(self.root, PROJECT_ID, journal_root)
        write_entry(old_mapping, entry_key(PROJECT_ID, issue_id, destination), {
            "state": "partial", "digestVersion": 2,
            "sourceDigest": digest, "destination": destination,
        })
        old_common = Path(git(self.root, "rev-parse", "--path-format=absolute",
                              "--git-common-dir"))
        second = self.root.parent / "second"
        self.root.rename(second)
        git(second, "worktree", "repair", str(self.state_root))
        fake_snapshot = {"sourceDigest": digest, "events": events}
        first_preview = self.root.parent / "first-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            preview_binding(second, old_mapping.parent.parent.name, first_preview,
                            self.root.parent / "runtime", old_common_dir=old_common,
                            journal_root=journal_root)
            bind_journal(second, first_preview, self.root.parent / "runtime",
                         journal_root=journal_root, confirm=True)

        second_mapping = journal_path(second, PROJECT_ID, journal_root)
        second_pointer = second_mapping.with_name("binding.json")
        second_common = Path(git(second, "rev-parse", "--path-format=absolute",
                                 "--git-common-dir"))
        third = self.root.parent / "third"
        second.rename(third)
        git(third, "worktree", "repair", str(self.state_root))
        third_preview = self.root.parent / "third-preview.json"
        with patch("local_ticket_bind.snapshot_issue", return_value=fake_snapshot):
            preview_binding(third, second_mapping.parent.parent.name, third_preview,
                            self.root.parent / "runtime", old_common_dir=second_common,
                            journal_root=journal_root)
            data = json.loads(third_preview.read_text())
            self.assertEqual(data["bindingChain"], [second_mapping.parent.parent.name,
                                                     old_mapping.parent.parent.name])
            self.assertEqual(data["canonicalPartition"], old_mapping.parent.parent.name)
            bind_journal(third, third_preview, self.root.parent / "runtime",
                         journal_root=journal_root, confirm=True)
        path, token, unresolved = active_journal(third, PROJECT_ID, journal_root)
        self.assertEqual(path, old_mapping)
        self.assertIsNotNone(token)
        self.assertIsNone(unresolved)
        self.assertFalse(journal_path(third, PROJECT_ID, journal_root).exists())
        status = journal_candidate_status(third, PROJECT_ID, journal_root)
        self.assertEqual(status["state"], "bound")
        self.assertEqual({item["bindingStatus"] for item in status["candidates"]},
                         {"alias", "canonical"})

        archive = self.root.parent / "bound-archive"
        archive_project(third, archive, journal_root=journal_root)
        self.assertEqual(verify_archive(archive)["state"], "verified")
        manifest = json.loads((archive / "manifest.json").read_text())
        self.assertEqual(manifest["formatVersion"], 2)
        self.assertEqual((archive / ".spec-guard/mapping.json").read_bytes(),
                         old_mapping.read_bytes())
        proof_file = archive / ".spec-guard/binding-provenance.json"
        proof = json.loads(proof_file.read_text())
        self.assertEqual(len(proof["bindings"]), 2)
        self.assertNotIn(str(old_common), proof_file.read_text())
        restored = self.root.parent / "restored"
        restored.mkdir()
        git(restored, "init", "-q")
        git(restored, "config", "user.name", "Restore Fixture")
        git(restored, "config", "user.email", "restore@example.invalid")
        restored_global = self.root.parent / "restored-global"
        restored_global.mkdir()
        materialized = [{"id": "EV1", "action": "add.issue",
                         "payload": {"id": issue_id}}]
        event_digest = hashlib.sha256(json.dumps(
            materialized, sort_keys=True, ensure_ascii=False,
            separators=(",", ":")).encode()).hexdigest()
        with patch("local_ticket_restore.prove_restore", return_value={
                "projectId": PROJECT_ID, "eventCount": 1, "mediaCount": 0,
                "eventDigest": event_digest}), \
             patch("local_ticket_restore.node_status", return_value={"path": "/bin/false"}), \
             patch("local_ticket_restore._call", return_value={"eventLog": materialized}):
            self.assertEqual(restore_archive(
                archive, restored, restored_global, self.root.parent / "runtime",
                confirm=True)["state"], "restored")
        self.assertFalse((restored / ".spec-guard").exists())
        self.assertFalse(journal_path(restored, PROJECT_ID, journal_root).exists())

        proof["bindings"][0]["canonicalPartition"] = "f" * 64
        proof_file.write_text(json.dumps(proof))
        for record in manifest["files"]:
            if record["path"] == ".spec-guard/binding-provenance.json":
                record["size"] = proof_file.stat().st_size
                record["sha256"] = hashlib.sha256(proof_file.read_bytes()).hexdigest()
        (archive / "manifest.json").write_text(json.dumps(manifest))
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

        original_pointer = second_pointer.read_text()
        value = json.loads(original_pointer)
        value["candidatePartition"] = journal_path(third, PROJECT_ID, journal_root).parent.parent.name
        value["bindingSha256"] = binding_checksum(value)
        second_pointer.write_text(json.dumps(value))
        with self.assertRaisesRegex(InventoryError, "cycle"):
            active_journal(third, PROJECT_ID, journal_root)
        second_pointer.write_text(original_pointer)
        value = json.loads(original_pointer)
        value["canonicalPartition"] = "d" * 64
        value["bindingSha256"] = binding_checksum(value)
        second_pointer.write_text(json.dumps(value))
        with self.assertRaisesRegex(InventoryError, "canonical partition differs"):
            active_journal(third, PROJECT_ID, journal_root)
        second_pointer.write_text(original_pointer)
        second_pointer.unlink()
        with self.assertRaisesRegex(InventoryError, "canonical mapping is unavailable"):
            active_journal(third, PROJECT_ID, journal_root)
        second_pointer.write_text(original_pointer)
        second_pointer.chmod(0o600)
        clone = self.root.parent / "independent-clone"
        clone.mkdir()
        git(clone, "init", "-q")
        write_entry(journal_path(clone, PROJECT_ID, journal_root), "e" * 64,
                    {"state": "partial"})
        self.assertEqual(active_journal(third, PROJECT_ID, journal_root)[2]["state"],
                         "manual-reconciliation-required")
        self.assertEqual({item["bindingStatus"] for item in
                          journal_candidate_status(third, PROJECT_ID, journal_root)["candidates"]},
                         {"alias", "canonical", "unrelated"})

    def test_empty_event_directory_is_not_a_complete_initialized_ledger(self):
        with self.assertRaisesRegex(InventoryError, "invalid-event-log"):
            inventory_project(self.root)

    def test_bad_jsonl_and_missing_media_are_rejected(self):
        (self.events / "actor.jsonl").write_text("not json\n", encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "invalid-event-log"):
            inventory_project(self.root)
        self.write_events("actor.jsonl", event("EV1", "add.issue.attachment", {
            "id": "ATT1", "issue": "ISSUE1", "hash": "a" * 64,
            "ext": "gif", "name": "image", "bytes": 12,
        }))
        with self.assertRaisesRegex(InventoryError, "missing-media"):
            inventory_project(self.root)

    def test_tampered_media_is_rejected(self):
        image = b"GIF89a" + b"fixture-image"
        media_hash = hashlib.sha256(image).hexdigest()
        (self.media / (media_hash + ".gif")).write_bytes(image + b"tampered")
        self.write_events("actor.jsonl", event("EV1", "add.issue.attachment", {
            "id": "ATT1", "issue": "ISSUE1", "hash": media_hash,
            "ext": "gif", "name": "image", "bytes": len(image),
        }))
        with self.assertRaisesRegex(InventoryError, "invalid-media"):
            inventory_project(self.root)

    def test_inventory_rejects_project_identity_directory_symlink(self):
        self.write_events("actor.jsonl", event("EV1"))
        external = self.root.parent / "external-identity"
        (self.root / ".epiq").rename(external)
        (self.root / ".epiq").symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(InventoryError, "source-unknown"):
            inventory_project(self.root)

    def test_archive_preserves_bundle_and_raw_pending_bytes(self):
        tracked = self.write_events("actor.jsonl", event("EV1"))
        pending = self.write_events("actor~pending.jsonl", event("EV2"))
        archive = self.root.parent / "archive"

        created = archive_project(self.root, archive)
        verified = verify_archive(archive)

        self.assertEqual(created["state"], "archived")
        self.assertEqual(verified["state"], "verified")
        self.assertEqual((archive / ".epiq/events" / tracked.name).read_bytes(), tracked.read_bytes())
        self.assertEqual((archive / ".epiq/events" / pending.name).read_bytes(), pending.read_bytes())
        self.assertTrue((archive / "state.bundle").is_file())
        self.assertEqual(git(self.root, "status", "--porcelain", "--untracked-files=all"), "")

    def test_archive_verification_rejects_tampered_event_and_missing_bundle(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        event_copy = archive / ".epiq/events/actor.jsonl"
        event_copy.write_bytes(event_copy.read_bytes() + b"tampered")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)
        event_copy.write_bytes(self.events.joinpath("actor.jsonl").read_bytes())
        (archive / "state.bundle").unlink()
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_refuses_output_inside_source_or_an_existing_directory(self):
        self.write_events("actor.jsonl", event("EV1"))
        inside = self.root / "backup"
        with self.assertRaisesRegex(InventoryError, "archive-output-unsafe"):
            archive_project(self.root, inside)
        self.assertFalse(inside.exists())
        existing = self.root.parent / "existing"
        existing.mkdir()
        with self.assertRaisesRegex(InventoryError, "archive-output-exists"):
            archive_project(self.root, existing)

    def test_archive_refuses_output_in_sibling_worktree(self):
        self.write_events("actor.jsonl", event("EV1"))
        sibling = self.root.parent / "sibling"
        git(self.root, "worktree", "add", "-q", "-b", "sibling", str(sibling), "HEAD")
        output = sibling / "private-archive"
        with self.assertRaisesRegex(InventoryError, "archive-output-unsafe"):
            archive_project(self.root, output)
        self.assertFalse(output.exists())

    def test_archive_refuses_filesystem_without_private_directory_permissions(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        original = local_ticket_archive._require_private_directory

        def reject_output(path):
            if path == archive:
                raise InventoryError("archive-output-unsafe: destination is not private")
            original(path)

        with patch("local_ticket_archive._require_private_directory", side_effect=reject_output):
            with self.assertRaisesRegex(InventoryError, "archive-output-unsafe"):
                archive_project(self.root, archive)
        self.assertFalse(archive.exists())
        world_readable = self.root.parent / "world-readable"
        world_readable.mkdir(mode=0o755)
        world_readable.chmod(0o755)
        with self.assertRaisesRegex(InventoryError, "archive-output-unsafe"):
            original(world_readable)

    def test_archive_rejects_state_branch_with_source_history(self):
        git(self.root, "worktree", "remove", str(self.state_root))
        git(self.root, "branch", "-D", "__epiq_state__")
        git(self.root, "worktree", "add", "-q", "-b", "__epiq_state__",
            str(self.state_root), "HEAD")
        self.events.mkdir(parents=True)
        self.media.mkdir(parents=True)
        self.write_events("actor.jsonl", event("EV1"))
        with self.assertRaisesRegex(InventoryError, "archive-source-history"):
            archive_project(self.root, self.root.parent / "unsafe-archive")

    def test_archive_verification_rejects_unlisted_symlink(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        (archive / "unexpected").symlink_to(self.root)
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_verification_rejects_bundle_tree_symlink(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        crafted = self.root.parent / "crafted-bundle"
        crafted.mkdir()
        git(crafted, "init", "-q")
        git(crafted, "config", "user.email", "test@example.invalid")
        git(crafted, "config", "user.name", "Test")
        git(crafted, "checkout", "-q", "--orphan", "__epiq_state__")
        (crafted / ".epiq").mkdir()
        (crafted / ".epiq" / "events").symlink_to(self.root.parent / "outside")
        git(crafted, "add", ".epiq")
        git(crafted, "commit", "-qm", "unsafe tree")
        bundle = archive / "state.bundle"
        bundle.unlink()
        git(crafted, "bundle", "create", str(bundle), "refs/heads/__epiq_state__")
        manifest_path = archive / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["stateHead"] = git(crafted, "rev-parse", "HEAD")
        bundle_record = next(item for item in manifest["files"]
                             if item["path"] == "state.bundle")
        bundle_record["size"] = bundle.stat().st_size
        bundle_record["sha256"] = hashlib.sha256(bundle.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_and_verify_cli_return_json_outcomes(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["archive", "--project", str(self.root),
                                   "--output", str(archive)]), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "archived")
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["verify", "--archive", str(archive)]), 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "verified")

    def test_archive_verification_rejects_mismatched_project_identity(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        manifest = archive / "manifest.json"
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        payload["projectId"] = "DIFFERENT"
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_verification_rejects_mismatched_event_ids(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        manifest_path = archive / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["eventIds"] = ["MISSING"]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_verification_rejects_traversal_manifest(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        manifest = archive / "manifest.json"
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        payload["files"][0]["path"] = "../outside"
        manifest.write_text(json.dumps(payload), encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_rejects_source_change_after_initial_inventory(self):
        source = self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        original = local_ticket_archive.inventory_project
        calls = 0

        def inventory_then_change(project):
            nonlocal calls
            result = original(project)
            calls += 1
            if calls == 1:
                with source.open("ab") as handle:
                    handle.write((json.dumps(event("EV2")) + "\n").encode("utf-8"))
            return result

        with patch("local_ticket_archive.inventory_project", side_effect=inventory_then_change):
            with self.assertRaisesRegex(InventoryError, "source-changed"):
                archive_project(self.root, archive)
        self.assertFalse(archive.exists())

    def test_restore_proof_reports_epiq_readback_failure(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        with (patch("local_ticket_restore.runtime_status", return_value={"state": "ready"}),
              patch("local_ticket_restore.node_status", return_value={
                  "state": "ready", "path": "/usr/bin/node",
              }),
              patch("local_ticket_restore.mcp_tool_call",
                    side_effect=RuntimeContractError("unreadable fixture"))):
            with self.assertRaisesRegex(InventoryError, "restore-proof-failed"):
                prove_restore(archive, self.root.parent / "fake-runtime")

    def test_restore_requires_confirmation_and_empty_target(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        target = self.root.parent / "target"
        target.mkdir()
        git(target, "init", "-q")
        global_dir = self.root.parent / "target-global"
        global_dir.mkdir()
        with self.assertRaisesRegex(InventoryError, "confirmation-required"):
            restore_archive(archive, target, global_dir, self.root.parent / "runtime",
                            confirm=False)
        (target / "README.md").write_text("existing work\n", encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "target-not-empty"):
            restore_archive(archive, target, global_dir, self.root.parent / "runtime",
                            confirm=True)
        self.assertFalse((target / ".epiq").exists())

    def test_restore_refuses_existing_global_state(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        target = self.root.parent / "target"
        target.mkdir()
        git(target, "init", "-q")
        global_dir = self.root.parent / "target-global"
        global_dir.mkdir()
        (global_dir / "config.json").write_text("existing", encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "target-not-empty"):
            restore_archive(archive, target, global_dir, self.root.parent / "runtime",
                            confirm=True)
        self.assertFalse((target / ".epiq").exists())

    def test_restore_refuses_existing_branch_even_without_project_files(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        target = self.root.parent / "target"
        target.mkdir()
        git(target, "init", "-q")
        git(target, "fetch", "-q", str(archive / "state.bundle"),
            "refs/heads/__epiq_state__:refs/heads/__epiq_state__")
        global_dir = self.root.parent / "target-global"
        global_dir.mkdir()
        with self.assertRaisesRegex(InventoryError, "target-not-empty"):
            restore_archive(archive, target, global_dir, self.root.parent / "runtime",
                            confirm=True)
        self.assertFalse((target / ".epiq").exists())

    def test_restore_preserves_partial_target_for_diagnosis(self):
        self.write_events("actor.jsonl", event("EV1"))
        archive = self.root.parent / "archive"
        archive_project(self.root, archive)
        target = self.root.parent / "target"
        target.mkdir()
        git(target, "init", "-q")
        git(target, "config", "user.email", "test@example.invalid")
        git(target, "config", "user.name", "Test")
        global_dir = self.root.parent / "target-global"
        global_dir.mkdir()
        proof = {"state": "proved", "eventDigest": "fixture"}

        def interrupted(*arguments):
            (target / ".epiq").mkdir()
            (target / ".epiq" / "partial").write_text("preserve", encoding="utf-8")
            raise OSError("injected failure")

        with (patch("local_ticket_restore.prove_restore", return_value=proof),
              patch("local_ticket_restore._populate_archive", side_effect=interrupted)):
            with self.assertRaisesRegex(InventoryError, "restore-incomplete"):
                restore_archive(archive, target, global_dir, self.root.parent / "runtime",
                                confirm=True)
        self.assertEqual((target / ".epiq" / "partial").read_text(), "preserve")
        lock = target / ".git" / "spec-guard-local-restore.lock"
        self.assertEqual(lock.read_bytes(), MAGIC)
        descriptor = acquire_lock(lock, "target-busy")
        os.close(descriptor)

    def test_handoff_includes_changes_to_related_comment(self):
        events = [
            {"id": "E1", "action": "add.issue", "payload": {"id": "I1"}},
            {"id": "E2", "action": "add.issue.comment",
             "payload": {"id": "C1", "issue": "I1", "md": "Original"}},
            {"id": "E3", "action": "edit.comment",
             "payload": {"id": "C1", "md": "Revised"}},
            {"id": "E4", "action": "edit.description",
             "payload": {"id": "I1", "md": "Current"}},
            {"id": "E5", "action": "add.issue", "payload": {"id": "I2"}},
        ]
        self.assertEqual([item["id"] for item in _issue_events(events, "I1")],
                         ["E1", "E2", "E3", "E4"])

    def test_preview_is_private_and_contains_full_history_markers(self):
        snapshot = {
            "projectId": PROJECT_ID, "issueId": "I1", "formatVersion": 2,
            "sourceDigest": "a" * 64,
            "issue": {"title": "Scope", "description": "New scope"},
            "attachments": [],
            "codeReferences": [],
            "events": [
                {"id": "01M3SX6JX0VMYEMES73BMEHQED", "action": "edit.description",
                 "payload": {"id": "I1", "md": "Old scope"}, "userId": "A1",
                 "actorName": "Ada"},
                {"id": "01M3SX6KH9C5E0W8KVH9PG1KW2", "action": "edit.description",
                 "payload": {"id": "I1", "md": "New scope"}, "userId": "A1",
                 "actorName": "Ada"},
            ],
        }
        output = self.root.parent / "preview.json"
        metadata = {"full_name": "team/repo", "private": True, "has_issues": True,
                    "permissions": {"push": True}, "id": 42}
        runner = lambda arguments: json.dumps(metadata)
        with patch("local_ticket_preview.snapshot_issue", return_value=snapshot):
            result = create_preview(self.root, "I1", self.root.parent / "runtime",
                                    "github", "github.com", "team/repo", "private",
                                    output, runner=runner)
        preview = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["state"], "previewed")
        self.assertEqual(preview["formatVersion"], 2)
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.assertIn("Old scope", preview["body"])
        self.assertIn("New scope", preview["body"])
        self.assertEqual(preview["body"].count("spec-guard-local-event:v1"), 2)
        self.assertIn("spec-guard-local-ticket:v1", preview["body"])
        self.assertNotIn(str(self.root), output.read_text(encoding="utf-8"))

    def test_preview_refuses_output_in_sibling_worktree(self):
        sibling = self.root.parent / "sibling"
        git(self.root, "worktree", "add", "-q", "-b", "sibling", str(sibling), "HEAD")
        metadata = {"full_name": "team/repo", "private": True, "has_issues": True,
                    "permissions": {"push": True}, "id": 42}
        with patch("local_ticket_preview.snapshot_issue",
                   return_value={"projectId": PROJECT_ID}):
            with self.assertRaisesRegex(InventoryError, "preview-output-unsafe"):
                create_preview(self.root, "I1", self.root.parent / "runtime",
                               "github", "github.com", "team/repo", "private",
                               sibling / "private-preview.json",
                               runner=lambda arguments: json.dumps(metadata))

    def test_gitlab_http_attachment_preview_names_both_limits(self):
        snapshot = {
            "projectId": PROJECT_ID, "issueId": "I1", "sourceDigest": "a" * 64,
            "issue": {"title": "Synthetic", "description": "Test"},
            "attachments": [{"hash": "b" * 64, "ext": "png", "bytes": 1}],
            "codeReferences": [], "events": [],
        }
        metadata = {"path_with_namespace": "group/project", "id": 19,
                    "web_url": "http://gitlab.example.test/group/project",
                    "visibility": "private", "issues_enabled": True,
                    "permissions": {"project_access": {"access_level": 30}}}
        output = self.root.parent / "http-preview.json"
        with patch("local_ticket_preview.snapshot_issue", return_value=snapshot):
            create_preview(self.root, "I1", self.root.parent / "runtime",
                           "gitlab", "gitlab.example.test", "group/project",
                           "private", output,
                           runner=lambda arguments: json.dumps(metadata))
        limitations = json.loads(output.read_text(encoding="utf-8"))["limitations"]
        self.assertTrue(any("HTTP" in item for item in limitations))
        self.assertTrue(any("attachment bytes" in item for item in limitations))

    def test_preview_rejects_unknown_permission_and_visibility_mismatch(self):
        limited = {"full_name": "team/repo", "private": False, "has_issues": True,
                   "permissions": {"pull": True}, "id": 42}
        with self.assertRaisesRegex(InventoryError, "provider-unavailable"):
            target_facts("github", "github.com", "team/repo",
                         runner=lambda arguments: json.dumps(limited))
        limited["permissions"] = {"push": True}
        with self.assertRaisesRegex(InventoryError, "visibility"):
            create_preview(self.root, "I1", self.root.parent / "runtime",
                           "github", "github.com", "team/repo", "private",
                           self.root.parent / "preview.json",
                           runner=lambda arguments: json.dumps(limited))

    def test_gitlab_preview_requires_issue_permission(self):
        metadata = {"path_with_namespace": "group/project", "visibility": "internal",
                    "web_url": "https://gitlab.example.test/group/project",
                    "issues_enabled": True, "permissions": {
                        "project_access": {"access_level": 20},
                        "group_access": None,
                    }, "id": 19}
        with self.assertRaisesRegex(InventoryError, "provider-unavailable"):
            target_facts("gitlab", "gitlab.example.test", "group/project",
                         runner=lambda arguments: json.dumps(metadata))
        metadata["permissions"]["project_access"]["access_level"] = 30
        facts = target_facts("gitlab", "gitlab.example.test", "group/project",
                             runner=lambda arguments: json.dumps(metadata))
        self.assertEqual(facts["visibility"], "internal")
        self.assertEqual(facts["targetId"], 19)

    def test_private_mapping_journal_is_versioned_and_clone_scoped(self):
        base = self.root.parent / "private-journals"
        destination = {"platform": "github", "host": "github.com", "targetId": 42}
        path = journal_path(self.root, PROJECT_ID, base)
        key = entry_key(PROJECT_ID, "I1", destination)
        write_entry(path, key, {"state": "planned", "sourceDigest": "a" * 64,
                                "destination": destination})
        self.assertEqual(read_journal(path)["entries"][key]["state"], "planned")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        clone = self.root.parent / "clone"
        clone.mkdir()
        git(clone, "init", "-q")
        self.assertNotEqual(journal_path(clone, PROJECT_ID, base), path)

    def test_candidate_discovery_is_read_only_when_root_is_absent(self):
        base = self.root.parent / "missing-journals"
        result = discover_journal_candidates(self.root, PROJECT_ID, base)
        self.assertEqual(result["state"], "clear")
        self.assertEqual(result["candidates"], [])
        self.assertFalse(base.exists())

    def test_candidate_cli_is_read_only(self):
        base = self.root.parent / "missing-journals"
        output = io.StringIO()
        with patch("local_ticket_journal.default_journal_root", return_value=base), \
                redirect_stdout(output):
            code = main(["journal-candidates", "--project", str(self.root)])
        self.assertEqual(code, 0, output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["state"], "clear")
        self.assertFalse(base.exists())

    def test_candidate_cli_finds_old_partition_after_project_move(self):
        base = self.root.parent / "private-journals"
        old = journal_path(self.root, PROJECT_ID, base)
        write_entry(old, "a" * 64, {"state": "partial"})
        moved = self.root.parent / "moved-repo"
        self.root.rename(moved)
        output = io.StringIO()
        with patch("local_ticket_journal.default_journal_root", return_value=base), \
                redirect_stdout(output):
            code = main(["journal-candidates", "--project", str(moved)])
        self.assertEqual(code, 0, output.getvalue())
        result = json.loads(output.getvalue())
        self.assertEqual(result["state"], "manual-reconciliation-required")
        self.assertEqual(result["candidates"][0]["stateCounts"]["partial"], 1)
        self.assertFalse(Path(result["currentPath"]).exists())

    def test_linked_worktree_shares_current_partition_without_false_candidate(self):
        base = self.root.parent / "private-journals"
        current = journal_path(self.root, PROJECT_ID, base)
        write_entry(current, "a" * 64, {"state": "planned"})
        linked = self.root.parent / "linked"
        git(self.root, "worktree", "add", "-q", "-b", "candidate-test", str(linked))
        result = discover_journal_candidates(linked, PROJECT_ID, base)
        self.assertEqual(result["state"], "clear")
        self.assertEqual(result["candidates"], [])
        self.assertEqual(Path(result["currentPath"]), current)

    def test_candidate_discovery_fails_closed_for_unsafe_or_damaged_partition(self):
        base = self.root.parent / "private-journals"
        current = journal_path(self.root, PROJECT_ID, base)
        other = base / ("a" * 64) / PROJECT_ID
        other.mkdir(parents=True, mode=0o700)
        base.chmod(0o700)
        other.parent.chmod(0o700)
        other.chmod(0o700)
        other.joinpath("mapping.json").symlink_to(current)
        with self.assertRaisesRegex(InventoryError, "journal-discovery-unsafe"):
            discover_journal_candidates(self.root, PROJECT_ID, base)
        other.joinpath("mapping.json").unlink()
        other.joinpath("mapping.json").write_text("not json", encoding="utf-8")
        other.joinpath("mapping.json").chmod(0o600)
        with self.assertRaisesRegex(InventoryError, "journal-discovery-invalid"):
            discover_journal_candidates(self.root, PROJECT_ID, base)

    def test_publication_lock_can_reopen_retained_file_and_excludes_concurrent_writer(self):
        path = journal_path(self.root, PROJECT_ID, self.root.parent / "private-journals")
        key = entry_key(PROJECT_ID, "ISSUE1", {"platform": "github", "host": "github.com",
                                               "targetId": 42})
        with publication_lock(path, key):
            with self.assertRaisesRegex(InventoryError, "journal-busy"):
                with publication_lock(path, key):
                    pass
        self.assertTrue(path.with_name("mapping." + key + ".publish.lock").exists())
        with publication_lock(path, key):
            self.assertTrue(path.with_name("mapping." + key + ".publish.lock").exists())

    def test_new_lock_file_is_fully_initialized_before_publication(self):
        lock = self.root.parent / "atomic.lock"
        original_link = os.link

        def inspect_link(source, destination):
            self.assertEqual(Path(source).read_bytes(), MAGIC)
            self.assertFalse(Path(destination).exists())
            return original_link(source, destination)

        with patch("local_ticket_lock.os.link", side_effect=inspect_link) as linked:
            descriptor = acquire_lock(lock, "journal-busy")
        self.assertEqual(linked.call_count, 1)
        os.close(descriptor)
        self.assertEqual(lock.read_bytes(), MAGIC)

    def test_legacy_empty_lock_is_not_silently_stolen(self):
        path = journal_path(self.root, PROJECT_ID, self.root.parent / "private-journals")
        key = entry_key(PROJECT_ID, "ISSUE1", {"platform": "github", "host": "github.com",
                                               "targetId": 42})
        with publication_lock(path, key):
            pass
        lock = path.with_name("mapping." + key + ".publish.lock")
        lock.write_text("")
        with self.assertRaisesRegex(InventoryError, "journal-busy"):
            with publication_lock(path, key):
                pass

    def test_lock_owner_crash_releases_retained_file(self):
        lock = self.root.parent / "crash.lock"
        code = ("import sys; from local_ticket_lock import acquire_lock; "
                "acquire_lock(sys.argv[1], 'journal-busy'); print('locked', flush=True); "
                "sys.stdin.read()")
        child = subprocess.Popen([sys.executable, "-B", "-c", code, str(lock)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True,
                                 cwd=HOOKS_DIR)
        try:
            self.assertEqual(child.stdout.readline().strip(), "locked")
            with self.assertRaisesRegex(InventoryError, "journal-busy"):
                acquire_lock(lock, "journal-busy")
            child.kill()
            child.wait(timeout=5)
            descriptor = acquire_lock(lock, "journal-busy")
            os.close(descriptor)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
            child.stdin.close()
            child.stdout.close()
            child.stderr.close()

    def test_journal_rejects_symlink_and_broad_root(self):
        destination = {"platform": "github", "host": "github.com", "targetId": 42}
        key = entry_key(PROJECT_ID, "I1", destination)
        entry = {"state": "partial"}
        broad = self.root.parent / "broad"
        broad.mkdir(mode=0o755)
        broad.chmod(0o755)
        with self.assertRaisesRegex(InventoryError, "journal-unsafe"):
            write_entry(journal_path(self.root, PROJECT_ID, broad), key, entry)
        self.assertEqual(broad.stat().st_mode & 0o777, 0o755)
        pointer = self.root.parent / "pointer"
        pointer.symlink_to(broad, target_is_directory=True)
        with self.assertRaisesRegex(InventoryError, "journal-unsafe"):
            write_entry(journal_path(self.root, PROJECT_ID, pointer), key, entry)

    def test_next_archive_exports_private_mapping_snapshot(self):
        self.write_events("actor.jsonl", event("EV1"))
        journal_root = self.root.parent / "private-journals"
        destination = {"platform": "github", "host": "github.com", "targetId": 42}
        key = entry_key(PROJECT_ID, "I1", destination)
        with patch("local_ticket_journal.default_journal_root", return_value=journal_root):
            path = journal_path(self.root, PROJECT_ID)
            write_entry(path, key, {"state": "partial", "sourceDigest": "a" * 64})
            archive = self.root.parent / "archive"
            archive_project(self.root, archive)
            self.assertEqual(verify_archive(archive)["state"], "verified")
        exported = archive / ".spec-guard" / "mapping.json"
        self.assertEqual(read_journal(exported)["entries"][key]["state"], "partial")
        exported.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(InventoryError, "archive-invalid"):
            verify_archive(archive)

    def test_archive_rejects_mapping_with_broad_permissions(self):
        self.write_events("actor.jsonl", event("EV1"))
        journal_root = self.root.parent / "private-journals"
        path = journal_path(self.root, PROJECT_ID, journal_root)
        write_entry(path, "a" * 64, {"state": "partial"})
        path.chmod(0o644)
        archive = self.root.parent / "archive"
        with self.assertRaisesRegex(InventoryError, "archive-source-unsafe"):
            archive_project(self.root, archive, journal_root=journal_root)
        self.assertFalse(archive.exists())


if __name__ == "__main__":
    unittest.main()
