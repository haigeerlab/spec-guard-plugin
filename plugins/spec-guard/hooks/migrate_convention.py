#!/usr/bin/env python3
"""Migrate legacy CLAUDE.md / AGENTS.md spec-guard convention blocks to pure `.agent/config.json`.

Two-phase atomic behavior:
1. Validate `.agent/config.json` and preview-check every legacy block via `managed-block.py`
   before modifying any file.
2. With `--confirm`, strip legacy template blocks (preserving `<!-- BEGIN:spec-guard-local -->`
   lines and all outside content verbatim), ensure `.agent/config.json` declares `workflow`
   (defaulting to `"strict"` when unset on enabled projects), and remove retired keys
   (`autonomyTier`, `moduleAutonomy`).  Never touches `spec/`, `tasks/`, or `.agent/state.json`.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
_BLOCK_TOOL_MOD = None


def _deps():
    here = str(HERE)
    if here not in sys.path:
        sys.path.insert(0, here)
    import project_config
    return project_config


def _block_tool():
    global _BLOCK_TOOL_MOD
    if _BLOCK_TOOL_MOD is None:
        spec = importlib.util.spec_from_file_location("managed_block", BLOCK_TOOL)
        if spec is None or spec.loader is None:
            raise MigrationError("missing-block-tool", f"cannot load helper: {BLOCK_TOOL}", 2)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _BLOCK_TOOL_MOD = module
    return _BLOCK_TOOL_MOD

BLOCK_TOOL = HERE / "managed-block.py"
TEMPLATES_DIR = HERE.parent / "templates"
KNOWN_TEMPLATES = (
    "claude-block-local.md",
    "codex-block-local.md",
    "claude-dispatch-rule.md",
    "codex-dispatch-rule.md",
)

LEGACY_BLOCKS = (
    ("CLAUDE.md", "<!-- BEGIN:agent-skills-convention -->", "<!-- END:agent-skills-convention -->"),
    ("AGENTS.md", "<!-- BEGIN:spec-guard-codex-convention -->", "<!-- END:spec-guard-codex-convention -->"),
)


class MigrationError(Exception):
    """Fail-closed validation or execution failure."""

    def __init__(self, code: str, message: str, exit_code: int = 2) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code


def _known_paths() -> list[str]:
    paths: list[str] = []
    for name in KNOWN_TEMPLATES:
        tpl = TEMPLATES_DIR / name
        if tpl.is_file():
            paths.append(str(tpl))
    return paths


def _inspect_block(root: Path, filename: str, begin: str, end: str, known_paths: list[str]) -> dict[str, Any] | None:
    project_config = _deps()
    managed_block = _block_tool()
    path = root / filename
    raw, state, identity, mode = project_config.read_file_snapshot(path, max_bytes=None, root=root)
    if state == "absent":
        return None
    if raw is None or identity is None:
        if path.is_symlink():
            raise MigrationError("symlink-target", f"{filename} is a symlink; refusing to modify", 2)
        raise MigrationError("unreadable-md", f"cannot read {filename}", 2)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MigrationError("unreadable-md", f"cannot read {filename}: {exc}", 2) from exc

    lines = io.StringIO(text, newline="").readlines()
    pat = re.compile(rf"^\s*(?:{re.escape(begin)}|{re.escape(end)})\s*$")
    if not any(pat.match(line) for line in lines):
        return None
    try:
        plan = managed_block.plan_remove_lines(
            lines, begin, end, known_paths, error_cls=managed_block.BlockError, preserve_whitespace=True
        )
    except Exception as exc:
        raise MigrationError("invalid-block-markers", f"{filename}: {exc}", 1) from exc

    return {
        "file": filename,
        "begin": begin,
        "end": end,
        "totalLines": plan["total_lines"],
        "removalsCount": len(plan["removed"]),
        "needsAcceptRemovals": plan["needs_accept"],
        "keptLocalLines": plan["kept_local_lines"],
        "afterText": plan["output_text"],
        "preflightBytes": raw,
        "preflightId": identity,
        "preflightMode": mode,
    }


def _has_active_state(root: Path) -> bool:
    state_file = root / ".agent" / "state.json"
    if state_file.is_symlink() or not state_file.is_file():
        return False
    try:
        content = state_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(re.search(r'"activeModule"\s*:', content))


def _plan_config(root: Path, has_legacy_blocks: bool) -> dict[str, Any]:
    project_config = _deps()
    agent_dir = root / project_config.RELATIVE_PATH.parent
    if agent_dir.is_symlink() or (agent_dir.exists() and not agent_dir.is_dir()):
        raise MigrationError("agent-dir-unsafe", ".agent exists and is not a directory", 2)
    cfg_path = root / project_config.RELATIVE_PATH
    if cfg_path.is_symlink():
        raise MigrationError("config-symlink", f"{project_config.RELATIVE_PATH} is a symlink; refusing to modify", 2)

    values, problems, rest, cfg_preflight_bytes, cfg_preflight_id, cfg_preflight_mode, cfg_existed = (
        project_config.read_config_snapshot(root)
    )
    bad = [p for p in problems if p in project_config.STRUCTURAL]
    if bad:
        raise MigrationError(
            "config-invalid",
            f"{project_config.RELATIVE_PATH} is invalid ({bad[0]}); fix or remove it first",
            2,
        )
    if "workflow-invalid" in problems:
        raise MigrationError(
            "workflow-invalid",
            f"{project_config.RELATIVE_PATH} has an invalid workflow value; fix or unset it before migrating",
            2,
        )

    removed_retired: list[str] = []
    new_rest: dict[str, Any] = {}
    for k, v in rest.items():
        if k in project_config.RETIRED:
            removed_retired.append(k)
        else:
            new_rest[k] = v

    has_state = _has_active_state(root)
    updated = dict(values)
    added_workflow: str | None = None
    existing_workflow = values.get("workflow")
    if existing_workflow is None and (has_legacy_blocks or has_state):
        updated["workflow"] = "strict"
        added_workflow = "strict"

    before_text = project_config.render(values, rest) if cfg_existed else ""
    changed = bool(removed_retired or added_workflow is not None)
    after_text = project_config.render(updated, new_rest) if (cfg_existed or changed) else ""
    if changed and before_text == after_text:
        changed = False
    if changed and len(after_text.encode("utf-8")) > project_config.MAX_BYTES:
        raise MigrationError(
            "config-too-large",
            f"{project_config.RELATIVE_PATH} exceeds {project_config.MAX_BYTES} bytes after migration",
            2,
        )

    return {
        "exists": cfg_existed,
        "changed": changed,
        "addedWorkflow": added_workflow,
        "preservedWorkflow": existing_workflow,
        "removedRetiredKeys": removed_retired,
        "updatedValues": updated,
        "newRest": new_rest,
        "afterText": after_text,
        "preflightExisted": cfg_existed,
        "preflightBytes": cfg_preflight_bytes,
        "preflightId": cfg_preflight_id,
        "preflightMode": cfg_preflight_mode,
        "problems": [p for p in problems if p != "retired-key"],
    }


def run_migration(root: Path, confirm: bool, accept_removals: bool) -> tuple[int, dict[str, Any]]:
    project_config = _deps()
    resolved = root.resolve()
    if not resolved.is_dir():
        raise MigrationError("project-missing", f"project directory does not exist: {root}", 2)
    if not BLOCK_TOOL.is_file():
        raise MigrationError("missing-block-tool", f"missing helper: {BLOCK_TOOL}", 2)

    known_paths = _known_paths()
    if confirm:
        with project_config.project_write_lock(resolved):
            return _run_migration_impl(project_config, resolved, known_paths, True, accept_removals)
    return _run_migration_impl(project_config, resolved, known_paths, False, accept_removals)


def _run_migration_impl(
    project_config, resolved: Path, known_paths: list[str], confirm: bool, accept_removals: bool
) -> tuple[int, dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for filename, begin, end in LEGACY_BLOCKS:
        info = _inspect_block(resolved, filename, begin, end, known_paths)
        if info is not None:
            blocks.append(info)

    cfg = _plan_config(resolved, has_legacy_blocks=bool(blocks))
    blocked_files = [
        {"file": b["file"], "lines": b["needsAcceptRemovals"]}
        for b in blocks
        if b["needsAcceptRemovals"]
    ]
    can_apply = not (blocked_files and not accept_removals)
    nothing_to_do = not blocks and not cfg["changed"]

    preserved_local_lines = sum(b["keptLocalLines"] for b in blocks)
    if nothing_to_do:
        status = "already-migrated" if cfg["preservedWorkflow"] is not None else "nothing-to-migrate"
    elif confirm and not can_apply:
        status = "refused-needs-accept-removals"
    elif confirm:
        status = "migrated"
    else:
        status = "preview"

    report: dict[str, Any] = {
        "project": str(resolved),
        "dryRun": not confirm,
        "status": status,
        "canApply": can_apply,
        "blocks": [
            {
                "file": b["file"],
                "totalLines": b["totalLines"],
                "removalsCount": b["removalsCount"],
                "keptLocalLines": b["keptLocalLines"],
                "needsAcceptRemovals": b["needsAcceptRemovals"],
            }
            for b in blocks
        ],
        "preservedLocalLines": preserved_local_lines,
        "config": {
            "path": str(project_config.RELATIVE_PATH),
            "changed": cfg["changed"],
            "addedWorkflow": cfg["addedWorkflow"],
            "preservedWorkflow": cfg["preservedWorkflow"],
            "removedRetiredKeys": cfg["removedRetiredKeys"],
        },
        "warnings": [f"config-ignored:{p}" for p in cfg["problems"]],
    }

    if nothing_to_do:
        return 0, report

    if confirm and not can_apply:
        return 1, report

    if not confirm:
        return 0, report

    # Confirm execution inside lock: persist journal & backups, then apply atomically.
    import shutil
    import tempfile
    cfg_path = resolved / project_config.RELATIVE_PATH
    agent_dir = cfg_path.parent

    backup_dir = Path(tempfile.mkdtemp(prefix="spec-guard-migrate-backup-"))
    tx = project_config.ProjectTransaction(resolved, backup_dir)
    try:
        for b in blocks:
            md_path = resolved / b["file"]
            try:
                tx.commit_write(
                    md_path,
                    b["afterText"],
                    True,
                    b["preflightBytes"],
                    b["preflightId"],
                    b["preflightMode"],
                )
            except FileExistsError as exc:
                raise MigrationError("concurrent-modification", f"{b['file']} changed during migration; aborted cleanly", 2) from exc
            except OSError as exc:
                raise MigrationError("block-remove-failed", f"failed removing block from {b['file']}: {exc}", 1) from exc

        if cfg["changed"]:
            try:
                if not agent_dir.exists():
                    agent_dir.mkdir(parents=True, exist_ok=True)
                    tx.record_created_dir(".agent")
                _written_cfg, written_cfg_id = tx.commit_write(
                    cfg_path,
                    cfg["afterText"],
                    cfg["preflightExisted"],
                    cfg["preflightBytes"],
                    cfg["preflightId"],
                    cfg["preflightMode"],
                    create_parent=True,
                )
            except FileExistsError as exc:
                raise MigrationError("concurrent-modification", f"{project_config.RELATIVE_PATH} changed during migration; aborted cleanly", 2) from exc
            except OSError as exc:
                raise MigrationError("config-write-failed", f"failed writing {project_config.RELATIVE_PATH}: {exc}", 2) from exc
            rb_vals, rb_probs, rb_rest, _rb_raw, rb_id, _rb_mode, rb_existed = project_config.read_config_snapshot(resolved)
            if (
                not rb_existed
                or rb_id != written_cfg_id
                or any(p in project_config.STRUCTURAL for p in rb_probs)
                or rb_vals != cfg["updatedValues"]
                or rb_rest != cfg["newRest"]
            ):
                raise MigrationError("config-readback-mismatch", f"{project_config.RELATIVE_PATH} readback mismatch", 2)
        elif cfg["preservedWorkflow"] in ("strict", "lite"):
            rb_vals, rb_probs, _rb_rest, rb_raw, rb_id, _rb_mode, rb_existed = project_config.read_config_snapshot(resolved)
            if (
                not rb_existed
                or rb_id != cfg["preflightId"]
                or rb_raw != cfg["preflightBytes"]
                or any(p in project_config.STRUCTURAL for p in rb_probs)
                or rb_vals.get("workflow") != cfg["preservedWorkflow"]
            ):
                raise MigrationError("concurrent-modification", f"{project_config.RELATIVE_PATH} changed during migration; aborted cleanly", 2)
        tx.mark_clean()
        shutil.rmtree(backup_dir, ignore_errors=True)
    except Exception as orig_exc:
        rb_ok, rollback_errors = tx.rollback()
        if not rb_ok:
            msg = f"{orig_exc}; rollback incomplete ({'; '.join(rollback_errors)}); backup kept at {backup_dir}"
            code = getattr(orig_exc, "code", "rollback-incomplete")
            exit_code = getattr(orig_exc, "exit_code", 2)
            raise MigrationError(code, msg, exit_code) from orig_exc
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise

    return 0, report


def _render_text(report: dict[str, Any]) -> str:
    lines: list[str] = []
    status = report["status"]
    lines.append("═══ spec-guard 约定迁移 ═══")
    lines.append(f"  作用目录: {report['project']}")
    if status in ("already-migrated", "nothing-to-migrate"):
        wf = report["config"]["preservedWorkflow"]
        if status == "already-migrated":
            lines.append(f"  ⏭ 无需迁移：已使用纯配置模式（workflow={wf}），未发现旧版 .md 约定块与退役键")
        else:
            lines.append("  ⏭ 无需迁移：未检测到 spec-guard 旧版约定块或需要补齐的配置")
        return "\n".join(lines)

    applied = status == "migrated"
    prefix = "✅ " if applied else ("[dry-run] " if report["dryRun"] else "[refused] ")
    for b in report["blocks"]:
        action = "已移除旧约定块" if applied else "将移除旧约定块"
        lines.append(
            f"  {prefix}{b['file']} {action}（{b['totalLines']} 行，保留本地段 {b['keptLocalLines']} 行，块外内容原样保留）"
        )
        for line in b["needsAcceptRemovals"]:
            lines.append(f"    - 需要 --accept-removals 确认的非模板行: {line}")

    cfg = report["config"]
    if cfg["changed"]:
        details: list[str] = []
        if cfg["addedWorkflow"]:
            details.append(f"设置 workflow={cfg['addedWorkflow']}")
        if cfg["removedRetiredKeys"]:
            details.append("移除退役键 " + ", ".join(cfg["removedRetiredKeys"]))
        verb = "已更新" if applied else "将更新"
        lines.append(f"  {prefix}{cfg['path']} {verb}（{'；'.join(details)}）")
    elif cfg["preservedWorkflow"]:
        lines.append(f"  ⏭ {cfg['path']} 已配置 workflow={cfg['preservedWorkflow']}，保持不变")

    if status == "refused-needs-accept-removals":
        lines.append("  ❌ 存在不在模板内且未放入 spec-guard-local 的手写行；未改动任何文件。")
        lines.append("     请将这些行移入 <!-- BEGIN:spec-guard-local --> ... <!-- END:spec-guard-local -->，或在用户确认删除后加 --accept-removals --confirm。")
    elif report["dryRun"]:
        if not report["canApply"]:
            lines.append("  ⚠️ 预览发现需要 --accept-removals 的非模板行；确认删除需附加 --accept-removals --confirm。")
        lines.append("（dry-run; 未改动任何文件，确认后请追加 --confirm 执行）")
    else:
        lines.append("  ✅ 迁移完成：spec/、tasks/ 与 .agent/state.json 均未改动")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migrate legacy CLAUDE.md/AGENTS.md convention blocks to pure `.agent/config.json`."
    )
    parser.add_argument("--project", default=".")
    parser.add_argument("--dry-run", action="store_true", help="Preview migration without writing files (default)")
    parser.add_argument("--confirm", action="store_true", help="Apply validated migration changes atomically")
    parser.add_argument(
        "--accept-removals",
        action="store_true",
        help="Allow removing non-template lines inside legacy convention blocks outside spec-guard-local",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    if args.dry_run and args.confirm:
        msg = "--dry-run cannot be combined with --confirm; no files were changed"
        if args.json:
            print(json.dumps({"error": "conflicting-flags", "message": msg}, ensure_ascii=False))
        else:
            print(f"  ❌ {msg}", file=sys.stderr)
        return 2

    try:
        code, report = run_migration(Path(args.project), confirm=args.confirm, accept_removals=args.accept_removals)
    except MigrationError as exc:
        if args.json:
            print(json.dumps({"error": exc.code, "message": exc.message}, ensure_ascii=False))
        else:
            print(f"  ❌ {exc.message}", file=sys.stderr)
        return exc.exit_code

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_render_text(report))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
