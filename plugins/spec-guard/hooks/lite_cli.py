#!/usr/bin/env python3
"""Multi-workspace lite CLI for spec-guard (`status` and `delivery-check`).

Allows explicit `--project <dir>` inspection without relying on single-cwd host hooks.
Uses Python 3.9+ standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from capability_map import MODULE_ID, MapError, parse_map
import module_stage
import project_config

CHECKBOX_DONE_RE = re.compile(r"^\s*-\s*\[[xX]\]\s+(.+)$")
CHECKBOX_OPEN_RE = re.compile(r"^\s*-\s*\[\s\]\s+(.+)$")
HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$")
MILESTONE_HEADING_RE = re.compile(r"^#{2,4}\s+.*(M\d+|里程碑|Milestone).*", re.I)

ASSET_BUCKETS = (
    "依赖与配置",
    "接口与契约",
    "状态与核心逻辑",
    "视图与页面",
    "测试与文档",
)


def classify_asset_layer(path: str) -> str:
    """Map a repository-relative path into the 5-layer anti-black-box taxonomy."""
    lower = path.lower().replace("\\", "/")
    name = lower.rsplit("/", 1)[-1]
    parts = lower.split("/")

    if (
        name in ("package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock",
                 "pyproject.toml", "requirements.txt", "go.mod", "cargo.toml", "tsconfig.json")
        or name.endswith((".yml", ".yaml", ".toml", ".ini", ".env", ".config.js", ".config.ts", ".config.mjs"))
        or parts[0] in (".github", ".agent")
        or name == "validate.sh"
    ):
        return "依赖与配置"

    if (
        "test" in name
        or name.startswith("test_")
        or parts[0] in ("docs", "spec", "tasks", "evals")
        or lower.endswith((".md", ".txt"))
    ):
        return "测试与文档"

    if (
        any(seg in parts for seg in ("api", "apis", "protocol", "protocols", "schema", "schemas", "types", "contracts", "events"))
        or name in ("interface.json", "interfaces.ts", "protocol.ts", "api.ts")
        or name.endswith((".proto", ".graphql"))
    ):
        return "接口与契约"

    if (
        any(seg in parts for seg in ("pages", "views", "components", "screens", "ui", "styles", "commands", "skills"))
        or lower.endswith((".tsx", ".jsx", ".vue", ".svelte", ".css", ".scss", ".less", ".html"))
    ):
        return "视图与页面"

    return "状态与核心逻辑"


def parse_todo_counts(todo_path: Path) -> dict:
    """Count completed vs open checklist items in a module's `todo.md`."""
    if not todo_path.is_file():
        return {"present": False, "done": 0, "open": 0, "openItems": []}
    try:
        content = todo_path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return {"present": False, "done": 0, "open": 0, "openItems": []}
    done, open_items = 0, []
    for line in content.splitlines():
        if CHECKBOX_DONE_RE.match(line):
            done += 1
        else:
            matched = CHECKBOX_OPEN_RE.match(line)
            if matched:
                open_items.append(matched.group(1).strip())
    return {"present": True, "done": done, "open": len(open_items), "openItems": open_items}


def _extract_milestones(map_path: Path) -> list[str]:
    if not map_path.is_file():
        return []
    try:
        content = map_path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return []
    milestones = []
    for line in content.splitlines():
        clean = line.strip()
        if MILESTONE_HEADING_RE.match(clean):
            milestones.append(re.sub(r"^#+\s*", "", clean))
    return milestones


def project_status(root: Path) -> dict:
    """Collect a hook-independent snapshot of workflow, active module, map & module todos."""
    resolved = root.resolve()
    values, problems = project_config.load(resolved)
    workflow = values.get("workflow", project_config.DEFAULTS["workflow"])

    active_module = module_stage.active_module(resolved)

    map_path = resolved / "spec" / "CAPABILITY-MAP.md"
    modules = []
    map_status = "absent"
    map_error = None
    if map_path.is_file():
        try:
            parsed = parse_map(map_path)
            map_status = "present"
            for row in parsed.rows:
                todo_info = parse_todo_counts(resolved / "tasks" / row.module_id / "todo.md")
                spec_present = (resolved / "spec" / f"{row.module_id}.md").is_file()
                modules.append({
                    "id": row.module_id,
                    "responsibility": row.responsibility,
                    "dependsOn": list(row.depends_on),
                    "milestone": row.milestone,
                    "status": row.status,
                    "spec": spec_present,
                    "todo": todo_info,
                })
        except (OSError, MapError, UnicodeError) as error:
            map_status = "invalid"
            map_error = str(error)

    return {
        "project": str(resolved),
        "workflow": workflow,
        "configProblems": problems,
        "activeModule": active_module,
        "mapStatus": map_status,
        "mapError": map_error,
        "milestones": _extract_milestones(map_path),
        "modules": modules,
    }


def _git_changed_files(root: Path, base: str | None) -> tuple[list[str], str | None]:
    """Return sorted changed relative paths against `--base` (or working tree vs HEAD)."""
    if not root.is_dir():
        return [], "not-a-git-repo"
    if base is not None:
        if not base or base.startswith("-") or any(ch in base for ch in ("\x00", "\n", "\r")):
            return [], "invalid-base"
    try:
        check = subprocess.run(["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                               capture_output=True, text=True)
    except OSError as error:
        return [], str(error)
    if check.returncode != 0:
        return [], "not-a-git-repo"
    if base:
        proc = subprocess.run(
            ["git", "-C", str(root), "diff", "--name-only", base, "--"],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            return [], (proc.stderr or "git diff failed").strip()
        files = sorted({line.strip() for line in proc.stdout.splitlines() if line.strip()})
        return files, None
    tracked = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "-uall"],
                             capture_output=True, text=True)
    if tracked.returncode != 0:
        return [], "git status failed"
    paths = []
    for raw in tracked.stdout.splitlines():
        if len(raw) > 3:
            entry = raw[3:].strip()
            if " -> " in entry:
                entry = entry.split(" -> ", 1)[1].strip()
            if entry:
                paths.append(entry)
    return sorted(set(paths)), None


_TEST_PLAN_ENTRY_ID_RE = re.compile(r"^(?:(?:FN|SC|IX|TP|SEC|REL)-[A-Z0-9-]+|S\d+)$")
_TEST_PLAN_STATUS_HEADERS = frozenset({"status", "状态", "结果状态"})


def _probe_harness_manifest(root: Path) -> dict | None:
    manifest_path = root / ".harness" / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"present": True, "valid": False, "deferredGates": [], "gatesByStage": {}}
    if not isinstance(data, dict):
        return {"present": True, "valid": False, "deferredGates": [], "gatesByStage": {}}
    gates = data.get("gates") if isinstance(data.get("gates"), dict) else {}
    deferred = []
    by_stage = {"module": [], "milestone": [], "final": []}
    for name, spec in gates.items():
        if not isinstance(spec, dict):
            continue
        stage = spec.get("stage", "module")
        if stage in by_stage:
            by_stage[stage].append(name)
        if spec.get("status") == "deferred":
            deferred.append(name)
    return {
        "present": True,
        "valid": True,
        "deferredGates": sorted(deferred),
        "gatesByStage": {k: sorted(v) for k, v in by_stage.items()},
    }


def _probe_test_plan(root: Path) -> dict | None:
    plan_path = root / "docs" / "TEST-PLAN.md"
    if not plan_path.is_file():
        return None
    try:
        text = plan_path.read_text(encoding="utf-8", errors="replace")
    except (OSError, UnicodeError):
        return {"present": True, "readable": False, "pending": 0, "fail": 0, "blocked": 0}
    in_fence = False
    in_table = False
    status_col = None
    counts = {"pending": 0, "fail": 0, "blocked": 0}
    for raw_line in text.splitlines():
        if re.match(r"^\s*(?:```|~~~)", raw_line):
            in_fence = not in_fence
            in_table = False
            status_col = None
            continue
        if in_fence:
            continue
        stripped = raw_line.strip()
        if not stripped.startswith("|"):
            in_table = False
            status_col = None
            continue
        inner = stripped[1:-1] if stripped.endswith("|") else stripped[1:]
        cells = [cell.strip() for cell in inner.split("|")]
        if all(cell and set(cell) <= set("-: ") for cell in cells):
            continue
        if not in_table:
            in_table = True
            status_col = None
            for idx, header in enumerate(cells):
                cleaned = re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", header.strip("`* ").lower()).strip()
                if cleaned in _TEST_PLAN_STATUS_HEADERS:
                    status_col = idx
                    break
            continue
        if status_col is None or not cells or status_col >= len(cells):
            continue
        entry_id = cells[0].strip("` ").strip()
        if not _TEST_PLAN_ENTRY_ID_RE.fullmatch(entry_id):
            continue
        st = cells[status_col].strip("` ").upper()
        if st == "PENDING":
            counts["pending"] += 1
        elif st == "FAIL":
            counts["fail"] += 1
        elif st == "BLOCKED":
            counts["blocked"] += 1
    return {"present": True, "readable": True, **counts}


def _scope_modules(status: dict, target_module: str | None, scope: str) -> list[str]:
    all_mods = status.get("modules", [])
    if scope == "final":
        return [m["id"] for m in all_mods]
    if scope == "milestone" and target_module:
        target = next((m for m in all_mods if m["id"] == target_module), None)
        ms = target.get("milestone") if target else None
        if ms:
            return [m["id"] for m in all_mods if m.get("milestone") == ms]
    return [target_module] if target_module else []


def delivery_check(
    root: Path,
    *,
    module: str | None = None,
    base: str | None = None,
    scope: str = "module",
) -> dict:
    """Summarize contract criteria, open todo items, 5-layer assets, and optional harness/TEST-PLAN state."""
    status = project_status(root)
    warnings = []
    if scope not in ("module", "milestone", "final"):
        warnings.append(f"无效 scope：{scope}，已回退为 module")
        scope = "module"
    target_module = status.get("activeModule")
    if module is not None:
        if isinstance(module, str) and MODULE_ID.fullmatch(module):
            target_module = module
        else:
            target_module = None
            warnings.append(f"无效模块名：{module}")
    resolved = Path(status["project"])

    scoped_ids = _scope_modules(status, target_module, scope)
    mods_by_id = {m["id"]: m for m in status.get("modules", [])}
    criteria = []
    spec_headings = []
    total_done = 0
    total_open = 0
    all_open_items = []
    todo_present = False
    status_drift = []
    for mod_id in scoped_ids:
        spec_file = resolved / "spec" / f"{mod_id}.md"
        if spec_file.is_file():
            try:
                spec_text = spec_file.read_text(encoding="utf-8", errors="replace")
            except (OSError, UnicodeError) as error:
                spec_text = ""
                warnings.append(f"Spec 读取失败（{mod_id}）：{error}")
            for line in spec_text.splitlines():
                h = HEADING_RE.match(line)
                if h:
                    spec_headings.append(h.group(1).strip())
                m = re.match(r"^\s*(?:[-*]|\d+\.)\s+(S\d+\b.*)$", line)
                if m:
                    criteria.append(m.group(1).strip())
        mod_todo = parse_todo_counts(resolved / "tasks" / mod_id / "todo.md")
        if mod_todo["present"]:
            todo_present = True
            total_done += mod_todo["done"]
            total_open += mod_todo["open"]
            all_open_items.extend(mod_todo["openItems"])
        mod_meta = mods_by_id.get(mod_id)
        if mod_meta and mod_meta.get("status") is not None:
            has_plan = (resolved / "tasks" / mod_id / "plan.md").is_file()
            if has_plan and mod_todo["open"] == 0 and (mod_meta["status"] or "").upper() != "PASS":
                status_drift.append(mod_id)
    todo_info = {
        "present": todo_present,
        "done": total_done,
        "open": total_open,
        "openItems": all_open_items,
    }

    changed, git_note = _git_changed_files(resolved, base)
    layers = {bucket: [] for bucket in ASSET_BUCKETS}
    for path in changed:
        layers[classify_asset_layer(path)].append(path)

    harness_info = _probe_harness_manifest(resolved)
    test_plan_info = _probe_test_plan(resolved)

    if todo_info["open"] > 0:
        label = f"范围 `{scope}`" if scope != "module" else f"模块 `{target_module}`"
        warnings.append(f"{label} 仍有 {todo_info['open']} 项未勾选 todo")
    if status_drift:
        warnings.append(f"能力图 Status 未同步为 PASS：{', '.join(status_drift[:5])}")
    if layers["依赖与配置"]:
        warnings.append(f"触及依赖或配置：{', '.join(layers['依赖与配置'][:5])}")
    if layers["接口与契约"]:
        warnings.append(f"触及接口或契约：{', '.join(layers['接口与契约'][:5])}")
    if harness_info and harness_info.get("valid") is False:
        warnings.append("检测到 .harness/manifest.json 但无法解析为合法 JSON")
    elif harness_info and harness_info["deferredGates"]:
        warnings.append(f"arch-harness 仍有 deferred 门禁：{', '.join(harness_info['deferredGates'][:5])}")
    if harness_info and harness_info.get("valid") and scope in ("milestone", "final"):
        warnings.append(f"建议运行：arch-harness check --stage {scope}")
    if test_plan_info and test_plan_info.get("readable"):
        tp_issues = test_plan_info["pending"] + test_plan_info["fail"] + test_plan_info["blocked"]
        if tp_issues > 0:
            warnings.append(
                f"docs/TEST-PLAN.md 尚有待闭项：PENDING={test_plan_info['pending']}, "
                f"FAIL={test_plan_info['fail']}, BLOCKED={test_plan_info['blocked']}"
            )
    if git_note:
        warnings.append(f"Git 变更未读取：{git_note}")

    return {
        "project": status["project"],
        "workflow": status["workflow"],
        "scope": scope,
        "module": target_module,
        "scopedModules": scoped_ids,
        "specHeadings": spec_headings,
        "acceptanceCriteria": criteria,
        "todo": todo_info,
        "changedCount": len(changed),
        "layers": layers,
        "harness": harness_info,
        "testPlan": test_plan_info,
        "warnings": warnings,
    }


def _map_only_summary(
    root: Path,
    *,
    host: str | None,
    state_extra: str,
    last_state: str,
    plan_mode: bool,
    zh: bool,
) -> tuple[str, bool]:
    cfg_lines = module_stage.config_lines(root, host)
    key = module_stage.state_key("MAP_ONLY", "spec-review", zh, tuple(cfg_lines), state_extra)
    if last_state and key == last_state:
        return module_stage.brief_line(root, "MAP_ONLY", None, None, key, zh), True
    cfg_block = ("\n" + "\n".join(cfg_lines)) if cfg_lines else ""
    if zh:
        if plan_mode:
            next_step = (
                "当前处于只读 Plan Mode：先完成需求调研与方案定稿并交用户确认（切勿在 Plan Mode 内强写仓库文件）；"
                "退出 Plan Mode 后的第一步再落盘能力图或模块 Spec。"
            )
        else:
            next_step = "先跟用户确认第一个模块的需求，再在 `spec/` 下写第一份模块 Spec（workflow=lite：写完即可推进，不停下交审）。"
        body = (
            f"当前阶段: **MAP_ONLY**\n\n- 能力图: 已有\n- 模块 Spec: 没有{cfg_block}"
            f"\n\n建议下一步: {next_step}\n\n<!-- spec-guard-state: {key} -->"
        )
    else:
        if plan_mode:
            next_step = (
                "Currently in read-only Plan Mode: complete discovery and finalize the plan for user approval "
                "without writing repo files; write the capability map or first module spec as the first step after exiting Plan Mode."
            )
        else:
            next_step = "confirm the first module requirement, then write the first module spec under `spec/` (workflow=lite: proceed without review stop)."
        body = (
            f"Current stage: **MAP_ONLY**\n\n- Capability map: present\n- Module specs: absent{cfg_block}"
            f"\n\nSuggested next step: {next_step}\n\n<!-- spec-guard-state: {key} -->"
        )
    return body, False


def hook_summary(
    root: Path,
    *,
    host: str = "",
    state_extra: str = "",
    last_state: str = "",
    plan_mode: bool = False,
) -> tuple[str, bool]:
    """Compute single-process phase-guard injection text for `workflow: lite`."""
    resolved = Path(root).resolve()
    norm_host = host if host in ("claude", "codex", "agy") else None
    values, _ = project_config.load(resolved)
    zh = values.get("artifactLanguage") == "zh-CN"

    map_path = resolved / "spec" / "CAPABILITY-MAP.md"
    if not map_path.exists() and not map_path.is_symlink():
        return "", False
    if not map_path.is_file() or not os.access(map_path, os.R_OK):
        reason = ("不是普通文件" if zh else "not a regular file") if not map_path.is_file() else (
            "没有读取权限" if zh else "no read permission"
        )
        return module_stage.unreadable_map(reason, zh), False

    spec_dir = resolved / "spec"
    has_module_specs = any(
        p.name != "CAPABILITY-MAP.md" and (p.exists() or p.is_symlink())
        for p in spec_dir.glob("*.md")
    )
    if not has_module_specs:
        return _map_only_summary(
            resolved,
            host=norm_host,
            state_extra=state_extra,
            last_state=last_state,
            plan_mode=plan_mode,
            zh=zh,
        )

    out = module_stage.describe(
        resolved,
        host=norm_host,
        state_extra=state_extra,
        last_state=last_state or None,
        plan_mode=plan_mode,
    )
    return out, out.startswith("spec-guard: ")


def _print_status(data: dict) -> None:
    print(f"project: {data['project']} (workflow={data['workflow']}, map={data['mapStatus']})")
    if data["activeModule"]:
        print(f"activeModule: {data['activeModule']}")
    if data["milestones"]:
        print("milestones: " + " · ".join(data["milestones"]))
    for mod in data["modules"]:
        t = mod["todo"]
        todo_text = f"{t['done']}/{t['done'] + t['open']} done" if t["present"] else "no todo"
        print(f"  - {mod['id']} ({todo_text}): {mod['responsibility']}")


def _print_delivery(data: dict) -> None:
    print(
        f"delivery-check: {data['project']} "
        f"(workflow={data['workflow']}, scope={data.get('scope', 'module')}, module={data['module'] or '-'})"
    )
    print(f"changed files: {data['changedCount']} · todo open: {data['todo']['open']}")
    for bucket in ASSET_BUCKETS:
        items = data["layers"][bucket]
        if items:
            print(f"  [{bucket}] {', '.join(items)}")
    for w in data["warnings"]:
        print(f"  [!] {w}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Spec Guard multi-workspace lite CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("status", help="Inspect workflow mode, capability map and module progress")
    st.add_argument("--project", default=".", help="Target project root")
    st.add_argument("--json", action="store_true")

    dc = sub.add_parser("delivery-check", help="Summarize 5-layer changed assets and contract/todo gaps")
    dc.add_argument("--project", default=".", help="Target project root")
    dc.add_argument("--module", help="Module id (defaults to activeModule)")
    dc.add_argument("--base", help="Git ref/commit to diff against (defaults to working tree)")
    dc.add_argument("--scope", choices=("module", "milestone", "final"), default="module", help="Check scope")
    dc.add_argument("--json", action="store_true")

    hs = sub.add_parser("hook-summary", help="Render single-process hook summary for workflow=lite")
    hs.add_argument("--project", default=".", help="Target project root")
    hs.add_argument("--host", default="", help="Host identifier (claude, codex, agy)")
    hs.add_argument("--state-extra", default="", help="Extra state checksum lines")
    hs.add_argument("--last-state", default="", help="Previously injected state checksum")
    hs.add_argument("--plan-mode", action="store_true", help="Whether host is in read-only Plan Mode")

    args = parser.parse_args(argv)
    if args.cmd == "status":
        data = project_status(Path(args.project))
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            _print_status(data)
        return 0 if data["mapStatus"] != "invalid" else 1

    if args.cmd == "hook-summary":
        text, _ = hook_summary(
            Path(args.project),
            host=args.host,
            state_extra=args.state_extra,
            last_state=args.last_state,
            plan_mode=args.plan_mode,
        )
        if text:
            print(text)
        return 0

    data = delivery_check(Path(args.project), module=args.module, base=args.base, scope=args.scope)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        _print_delivery(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
