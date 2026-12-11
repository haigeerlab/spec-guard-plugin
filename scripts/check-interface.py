#!/usr/bin/env python3
"""校验 plugins/spec-guard/interface.json 与代码一致（plugin-interface）。

interface.json 是给其他插件读的只读接口说明：接口版本、map-view 入口、JSON schemaVersion、退出码与取值含义。
这里只核对它与代码常量对得上，不运行 map_view。用法：check-interface.py [interface.json 路径]。
"""
import json
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "plugins" / "spec-guard" / "hooks"
sys.path.insert(0, str(HOOKS))
import checkout_role  # noqa: E402
import map_view  # noqa: E402
import module_scope  # noqa: E402
import module_stage  # noqa: E402
import project_config  # noqa: E402
import regression_view  # noqa: E402
import verification  # noqa: E402

ENTRIES = ("moduleConcurrency", "scopeCheck", "checkoutRole", "reviewMark", "gateTick",
           "scopeOverlap", "declaredScope",
           "takeover", "moduleTakeover", "takeoverNarrow")  # crew-interface: 1.1; gate-tick: 1.7;
# scope-overlap-interface: 1.10; pre-declared-scope and autonomy-tier: 1.11; module-autonomy: 1.14; takeover-config: 1.15
MAP_VIEW_KEYS = ("command", "schemaVersion", "contract", "exitCodes", "values")
# review-card-sections: interface 1.5; the session-protocol 【等待用户】「类型」 codes of the kinds spec-guard produces.
REVIEW_KINDS = ("capability-map", "spec", "plan", "spec-plan", "checkpoint", "final", "stuck")
COMMON_LINES = ("注意", "推荐理由", "批了会怎样")


def problems(path: Path) -> list:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return ["读不出 %s：%s" % (path, error)]
    found = []
    if not isinstance(data, dict) or not re.fullmatch(r"\d+\.\d+", str(data.get("interface", ""))):
        found.append("interface 必须是 <主>.<次> 形式的字符串")
    view = data.get("mapView") if isinstance(data, dict) else None
    if not isinstance(view, dict):
        return found + ["缺少 mapView"]
    if view.get("schemaVersion") != map_view.SCHEMA_VERSION:
        found.append("mapView.schemaVersion 为 %r，map_view.SCHEMA_VERSION 为 %r"
                     % (view.get("schemaVersion"), map_view.SCHEMA_VERSION))
    values = view.get("values") if isinstance(view.get("values"), dict) else {}
    for key, expected in (("review", module_stage.REVIEW_STATES),
                          ("externalReview", module_stage.EXTERNAL_REVIEW_STATES),
                          ("reviewApprovedBy", map_view.APPROVED_BY),  # codex-approval: 1.15
                          ("codexRoute", map_view.CODEX_ROUTE),  # codex-route-guard: 1.16
                          ("importantReasons", module_stage.IMPORTANT_REASONS)):  # important-requirement: 1.15
        got = values.get(key)
        if not isinstance(got, dict) or set(got) != set(expected):
            found.append("mapView.values.%s 的取值为 %s，代码为 %s"
                         % (key, sorted(got) if isinstance(got, dict) else got, sorted(expected)))
    found += _scripts(path, "mapView.command", view.get("command"))
    return (found + _progress_facts(view) + _deferral(view) + _milestone(view) + _acceptance(view) + _review_rounds(view) + _design_approval(view) + _flow(view) + _autonomy_gone(data, view) + _takeover_view(view) + _concurrency(path, data, view)
            + _review_kinds(path, data) + _regression_view(path, data) + _verification(path, data, view)
            + _skill_bridge(path, data))


def _progress_facts(view: dict) -> list:
    """map-progress-facts: interface 1.2 describes every progress fact and every reviewCadence value the code uses."""
    facts = view.get("progressFacts")
    if not isinstance(facts, dict):
        return ["mapView 缺少 progressFacts 说明"]
    found = []
    fields = facts.get("fields")
    if not isinstance(fields, dict) or set(fields) != set(map_view.PROGRESS_FIELDS):
        found.append("mapView.progressFacts.fields 为 %s，代码为 %s"
                     % (sorted(fields) if isinstance(fields, dict) else fields, sorted(map_view.PROGRESS_FIELDS)))
    cadence = (facts.get("values") or {}).get("reviewCadence") if isinstance(facts.get("values"), dict) else None
    if not isinstance(cadence, dict) or set(cadence) != set(project_config.CADENCES):
        found.append("mapView.progressFacts.values.reviewCadence 的取值为 %s，代码为 %s"
                     % (sorted(cadence) if isinstance(cadence, dict) else cadence, sorted(project_config.CADENCES)))
    return found


def _deferral(view: dict) -> list:
    """formal-deferral: interface 1.12 describes every deferral field map_view writes."""
    block = view.get("deferral")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 deferral 说明"]
    if set(fields) != set(map_view.DEFERRAL_FIELDS):
        return ["mapView.deferral.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.DEFERRAL_FIELDS))]
    return []


def _milestone(view: dict) -> list:
    """milestone-stop: interface 1.13 describes the milestoneStop field map_view writes."""
    block = view.get("milestoneStop")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 milestoneStop 说明"]
    if set(fields) != set(map_view.MILESTONE_FIELDS):
        return ["mapView.milestoneStop.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.MILESTONE_FIELDS))]
    return []


def _acceptance(view: dict) -> list:
    """codex-final-acceptance: interface 1.15 describes the per-module acceptance record map_view writes."""
    block = view.get("acceptance")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 acceptance 说明"]
    if set(fields) != set(map_view.ACCEPTANCE_FIELDS):
        return ["mapView.acceptance.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.ACCEPTANCE_FIELDS))]
    return []


def _review_rounds(view: dict) -> list:
    """review-rounds-in-map: interface 1.17 describes the keys of one Codex round entry map_view writes."""
    block = view.get("reviewRounds")
    fields = block.get("entryFields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 reviewRounds 说明"]
    if set(fields) != set(map_view.REVIEW_ROUND_FIELDS):
        return ["mapView.reviewRounds.entryFields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.REVIEW_ROUND_FIELDS))]
    return []


def _design_approval(view: dict) -> list:
    """design-review: interface 1.20 describes the designApproval keys, its round entry and its status values."""
    block = view.get("designApproval")
    if not isinstance(block, dict) or not isinstance(block.get("fields"), dict):
        return ["mapView 缺少 designApproval 说明"]
    found = []
    if set(block["fields"]) != set(map_view.DESIGN_APPROVAL_FIELDS):
        found.append("mapView.designApproval.fields 为 %s，代码为 %s"
                     % (sorted(block["fields"]), sorted(map_view.DESIGN_APPROVAL_FIELDS)))
    statuses = block.get("statusValues")
    if not isinstance(statuses, dict) or list(statuses) != list(module_stage.DESIGN_STATUSES):
        found.append("mapView.designApproval.statusValues 为 %s，代码为 %s"
                     % (list(statuses) if isinstance(statuses, dict) else statuses, list(module_stage.DESIGN_STATUSES)))
    if list(map_view.DESIGN_ROUND_FIELDS[:len(map_view.REVIEW_ROUND_FIELDS)]) != list(map_view.REVIEW_ROUND_FIELDS):
        found.append("designApproval.rounds 的条目应以 reviewRounds 的字段开头")
    return found


def _flow(view: dict) -> list:
    """flow-doc-skeletons: interface 1.18 lists the tiers and the new steps map_view writes."""
    block = view.get("flow")
    if not isinstance(block, dict) or not isinstance(block.get("fields"), dict) or "tier" not in block["fields"]:
        return ["mapView 缺少 flow 说明"]
    found = []
    if block.get("tierValues") != list(module_stage.TIERS):
        found.append("mapView.flow.tierValues 为 %s，代码为 %s" % (block.get("tierValues"), list(module_stage.TIERS)))
    statuses = block.get("requirementConfirmStatus")  # requirement-confirm-gate: interface 1.19
    if not isinstance(statuses, dict) or list(statuses) != list(module_stage.REQUIREMENT_STATUSES):
        found.append("mapView.flow.requirementConfirmStatus 为 %s，代码为 %s"
                     % (list(statuses) if isinstance(statuses, dict) else statuses, list(module_stage.REQUIREMENT_STATUSES)))
    if "requirementConfirm" not in block["fields"]:
        found.append("mapView.flow.fields 缺少 requirementConfirm")
    steps = block.get("stepValues")
    if not isinstance(steps, dict) or set(steps) != set(map_view.FLOW_STEPS.values()):
        found.append("mapView.flow.stepValues 为 %s，代码为 %s"
                     % (sorted(steps) if isinstance(steps, dict) else steps, sorted(map_view.FLOW_STEPS.values())))
    return found


RETIRED_ENTRIES = ("autonomyTier", "moduleAutonomy")  # takeover-config rework: removed in interface 1.25


def _autonomy_gone(data: dict, view: dict) -> list:
    """takeover-config rework (1.25): the retired entries and /map's autonomy field stay removed."""
    found = ["入口 %s 已在 1.25 删除，不应再出现" % key for key in RETIRED_ENTRIES if key in data]
    if "autonomy" in view:
        found.append("mapView.autonomy 已在 1.25 删除，不应再出现")
    return found


def _takeover_view(view: dict) -> list:
    """takeover-config: interface 1.15 describes every per-module takeover field map_view writes."""
    block = view.get("takeover")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 takeover 说明"]
    if set(fields) != set(map_view.TAKEOVER_FIELDS):
        return ["mapView.takeover.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.TAKEOVER_FIELDS))]
    return []


def _takeover(data: dict) -> list:
    """takeover-config: the takeover entry lists exactly the items, values and presets project_config defines."""
    entry = data["takeover"]
    found = []
    items = entry.get("items")
    if not isinstance(items, dict) or {key: tuple(value) for key, value in items.items()
                                       if isinstance(value, list)} != project_config.ITEMS:
        found.append("takeover.items 与 project_config.ITEMS 不一致")
    presets = entry.get("presets")
    if not isinstance(presets, dict) or set(presets) != set(project_config.PRESETS):
        found.append("takeover.presets 为 %s，代码为 %s" % (sorted(presets or {}), sorted(project_config.PRESETS)))
    return found


def _scripts(path: Path, label: str, command) -> list:
    scripts = [arg for arg in command if isinstance(arg, str) and arg.endswith(".py")] if isinstance(command, list) else []
    if not scripts:
        return ["%s 里没有脚本" % label]
    return ["%s 引用的 %s 不存在" % (label, script) for script in scripts if not (path.parent / script).is_file()]


def _concurrency(path: Path, data: dict, view: dict) -> list:
    """crew-interface: the 1.1 entries exist, name real scripts and list the values the code uses; 1.0 stays whole."""
    found = ["mapView 缺少 1.0 的 %s" % key for key in MAP_VIEW_KEYS if key not in view]
    if not isinstance(view.get("concurrency"), dict):
        found.append("mapView 缺少 concurrency 说明")
    missing = [key for key in ENTRIES if not isinstance(data.get(key), dict)]
    if missing:
        return found + ["缺少入口 %s" % key for key in missing]
    found += _scripts(path, "scopeCheck.command", data["scopeCheck"].get("command"))
    found += _scripts(path, "reviewMark.command", data["reviewMark"].get("command"))
    found += _scripts(path, "gateTick.command", data["gateTick"].get("command"))
    found += _scripts(path, "scopeOverlap.command", data["scopeOverlap"].get("command"))
    found += _scripts(path, "declaredScope.command", data["declaredScope"].get("command"))
    found += _takeover(data)
    found += _scripts(path, "takeoverNarrow.command", data["takeoverNarrow"].get("command"))
    sources = data["takeoverNarrow"].get("values", {}).get("source")
    if not isinstance(sources, dict) or set(sources) != set(project_config.SOURCES):
        found.append("takeoverNarrow.values.source 为 %s，代码为 %s"
                     % (sorted(sources or {}), sorted(project_config.SOURCES)))
    commands = data["checkoutRole"].get("commands")
    for name, command in (commands.items() if isinstance(commands, dict) and commands else [("commands", None)]):
        found += _scripts(path, "checkoutRole.commands.%s" % name, command)
    checks = (("scopeCheck.values.scope", data["scopeCheck"].get("values", {}).get("scope"), set(module_scope.SCOPES), None),
              ("checkoutRole.values.role", data["checkoutRole"].get("values", {}).get("role"), set(checkout_role.ROLE_KINDS),
               lambda key: key.split()[0]),
              ("moduleConcurrency.values", data["moduleConcurrency"].get("values"), set(project_config.CONCURRENCY), None),
              ("scopeOverlap.values.error", data["scopeOverlap"].get("values", {}).get("error"),
               set(module_scope.OVERLAP_ERRORS), None),
              ("declaredScope.values.error", data["declaredScope"].get("values", {}).get("error"),
               set(module_scope.DECLARED_ERRORS), None))
    for label, got, expected, keyed in checks:
        names = {(keyed or (lambda key: key))(key) for key in got} if isinstance(got, dict) else None
        if names != expected:
            found.append("%s 的取值为 %s，代码为 %s" % (label, sorted(names) if names is not None else got, sorted(expected)))
    return found


def _regression_view(path: Path, data: dict) -> list:
    """regression-doc-check (1.23): the entry names real scripts and lists the methods and problem codes the parser uses."""
    entry = data.get("regressionView")
    if not isinstance(entry, dict):
        return ["缺少入口 regressionView"]
    found = _scripts(path, "regressionView.command", entry.get("command"))
    found += _scripts(path, "regressionView.usageCommand", entry.get("usageCommand"))
    if any(not isinstance(arg, str) or arg.startswith("[") for arg in entry.get("command") or []):
        found.append("regressionView.command 要能原样运行，可选参数放在 refArgs")
    if entry.get("refArgs") != ["--ref", "<git ref>"]:
        found.append("regressionView.refArgs 应为 [\"--ref\", \"<git ref>\"]")
    if entry.get("schemaVersion") != regression_view.SCHEMA_VERSION:
        found.append("regressionView.schemaVersion 与 regression_view.SCHEMA_VERSION 不一致")
    values = entry.get("values") if isinstance(entry.get("values"), dict) else {}
    for label, got, expected in (("method", values.get("method"), regression_view.METHODS),
                                 ("problem", values.get("problem"), regression_view.PROBLEM_CODES)):
        if not isinstance(got, dict) or set(got) != set(expected):
            found.append("regressionView.values.%s 为 %s，代码为 %s" % (label, sorted(got or {}), sorted(expected)))
    return found


def _verification(path: Path, data: dict, view: dict) -> list:
    """verification-criteria (1.24): the commands run as written, the problem codes match, /map describes its fields."""
    entry = data.get("verification")
    if not isinstance(entry, dict):
        return ["缺少入口 verification"]
    found = []
    for name in ("authorCommand", "checkCommand", "recordCommand"):
        command = entry.get(name)
        found += _scripts(path, "verification.%s" % name, command)
        if any(not isinstance(arg, str) or arg.startswith("[") for arg in command or []):
            found.append("verification.%s 要能原样运行，可选参数另列" % name)
    if entry.get("schema") != verification.SCHEMA or entry.get("schemaVersion") != verification.SCHEMA_VERSION:
        found.append("verification.schema／schemaVersion 与 verification.py 不一致")
    problems = (entry.get("values") or {}).get("problem")
    if not isinstance(problems, dict) or set(problems) != set(verification.PROBLEM_CODES):
        found.append("verification.values.problem 为 %s，代码为 %s" % (sorted(problems or {}), sorted(verification.PROBLEM_CODES)))
    fields = (view.get("verification") or {}).get("fields")
    if not isinstance(fields, dict) or set(fields) != set(map_view.VERIFICATION_FIELDS):
        found.append("mapView.verification.fields 为 %s，代码为 %s" % (sorted(fields or {}), sorted(map_view.VERIFICATION_FIELDS)))
    if not isinstance(view.get("usageVerification"), dict):
        found.append("mapView 缺少 usageVerification 说明")
    return found


def _skill_bridge(path: Path, data: dict) -> list:
    """skill-bridge-hooks (1.29): the skillBridge readiness command exists and declares valid hosts."""
    import skill_router
    entry = data.get("skillBridge")
    if not isinstance(entry, dict):
        return ["缺少入口 skillBridge"]
    cmd = entry.get("command")
    found = _scripts(path, "skillBridge.command", cmd)
    host_placeholder = "<" + "|".join(list(skill_router.VALID_HOSTS) + ["auto"]) + ">"
    expected_flags = {"--project": "<project-root>", "--host": host_placeholder}
    if not isinstance(cmd, list) or not all(isinstance(x, str) for x in cmd):
        found.append("skillBridge.command 应为字符串列表")
    elif cmd[:4] != ["python3", "-B", "hooks/skill_router.py", "doctor"]:
        found.append("skillBridge.command 应以 python3 -B hooks/skill_router.py doctor 开头")
    else:
        rest = cmd[4:]
        seen_opts: set[str] = set()
        saw_json = False
        idx = 0
        while idx < len(rest):
            tok = rest[idx]
            if tok == "--json" and not saw_json:
                saw_json = True
                idx += 1
            elif tok in expected_flags and tok not in seen_opts and idx + 1 < len(rest) and rest[idx + 1] == expected_flags[tok]:
                seen_opts.add(tok)
                idx += 2
            else:
                found.append("skillBridge.command 含无效或重复参数: %s" % tok)
                break
        if len(seen_opts) != len(expected_flags) or not saw_json:
            found.append("skillBridge.command 缺少必需参数 --project、--host 或 --json")
    if entry.get("readOnly") is not True:
        found.append("skillBridge.readOnly 应为 true")
    if entry.get("schemaVersion") != 1:
        found.append("skillBridge.schemaVersion 应为 1")
    if entry.get("hosts") != list(skill_router.VALID_HOSTS):
        found.append("skillBridge.hosts 为 %s，代码为 %s" % (entry.get("hosts"), list(skill_router.VALID_HOSTS)))
    return found


def _review_kinds(path: Path, data: dict) -> list:
    """review-card-sections: exactly the seven kinds, and every section and common line is named in the shared rules."""
    block = data.get("reviewKinds")
    if not isinstance(block, dict):
        return ["缺少 reviewKinds"]
    kinds = block.get("kinds") if isinstance(block.get("kinds"), dict) else {}
    found = []
    if set(kinds) != set(REVIEW_KINDS):
        found.append("reviewKinds.kinds 的类别为 %s，应为 %s" % (sorted(kinds), sorted(REVIEW_KINDS)))
    rules = path.parent / str(block.get("rules", ""))
    try:
        text = rules.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return found + ["reviewKinds.rules 指向的 %s 读不出" % block.get("rules")]
    for code, kind in kinds.items():
        sections = kind.get("sections") if isinstance(kind, dict) else None
        if not isinstance(kind, dict) or not isinstance(kind.get("label"), str) or not isinstance(sections, list) or not sections:
            found.append("reviewKinds.kinds.%s 要有 label 与非空的 sections" % code)
            continue
        found += ["reviewKinds.kinds.%s 的小项「%s」在共享检查点规则里找不到" % (code, name)
                  for name in sections if not isinstance(name, str) or name not in text]
    combined = [kinds.get(code, {}).get("sections") if isinstance(kinds.get(code), dict) else None for code in ("spec", "plan")]
    if isinstance(kinds.get("spec-plan"), dict) and None not in combined \
            and kinds["spec-plan"].get("sections") != combined[0] + combined[1]:
        found.append("reviewKinds.kinds.spec-plan 的小项应为 spec 的小项再接 plan 的小项")
    lines = block.get("commonLines")
    if lines != list(COMMON_LINES):
        found.append("reviewKinds.commonLines 为 %s，应为 %s" % (lines, list(COMMON_LINES)))
    found += ["reviewKinds.commonLines 的「%s」在共享检查点规则里找不到" % name
              for name in COMMON_LINES if name not in text]
    return found


def main(argv: list) -> int:
    path = Path(argv[1]) if len(argv) > 1 else HOOKS.parent / "interface.json"
    found = problems(path)
    for item in found:
        print("  ❌ interface.json：" + item)
    if found:
        return 1
    print("  ✅ interface.json 与代码一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
