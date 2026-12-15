#!/usr/bin/env python3
"""校验 plugins/spec-guard/interface.json 与代码一致（plugin-interface v2 lite-core）。"""
import json
import re
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "plugins" / "spec-guard" / "hooks"
sys.path.insert(0, str(HOOKS))
import map_view  # noqa: E402
import project_config  # noqa: E402

ENTRIES = ("takeover", "moduleTakeover", "takeoverNarrow", "liteCli")
MAP_VIEW_KEYS = ("command", "schemaVersion", "exitCodes", "progressFacts", "deferral", "takeover")
RETIRED_ENTRIES = ("autonomyTier", "moduleAutonomy", "checkoutRole", "reviewMark", "gateTick")


def _scripts(path: Path, label: str, command) -> list:
    scripts = [arg for arg in command if isinstance(arg, str) and arg.endswith(".py")] if isinstance(command, list) else []
    if not scripts:
        return ["%s 里没有脚本" % label]
    return ["%s 引用的 %s 不存在" % (label, script) for script in scripts if not (path.parent / script).is_file()]


def _progress_facts(view: dict) -> list:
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
    block = view.get("deferral")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 deferral 说明"]
    if set(fields) != set(map_view.DEFERRAL_FIELDS):
        return ["mapView.deferral.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.DEFERRAL_FIELDS))]
    return []


def _takeover_view(view: dict) -> list:
    block = view.get("takeover")
    fields = block.get("fields") if isinstance(block, dict) else None
    if not isinstance(fields, dict):
        return ["mapView 缺少 takeover 说明"]
    if set(fields) != set(map_view.TAKEOVER_FIELDS):
        return ["mapView.takeover.fields 为 %s，代码为 %s" % (sorted(fields), sorted(map_view.TAKEOVER_FIELDS))]
    return []


def _autonomy_gone(data: dict, view: dict) -> list:
    found = ["入口 %s 已退役，不应再出现" % key for key in RETIRED_ENTRIES if key in data]
    if "autonomy" in view:
        found.append("mapView.autonomy 已在 1.25 删除，不应再出现")
    return found


def _takeover(data: dict) -> list:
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


def _entries(path: Path, data: dict, view: dict) -> list:
    found = ["mapView 缺少 %s" % key for key in MAP_VIEW_KEYS if key not in view]
    missing = [key for key in ENTRIES if not isinstance(data.get(key), dict)]
    if missing:
        return found + ["缺少入口 %s" % key for key in missing]
    found += _takeover(data)
    found += _scripts(path, "takeoverNarrow.command", data["takeoverNarrow"].get("command"))
    sources = data["takeoverNarrow"].get("values", {}).get("source")
    if not isinstance(sources, dict) or set(sources) != set(project_config.SOURCES):
        found.append("takeoverNarrow.values.source 为 %s，代码为 %s"
                     % (sorted(sources or {}), sorted(project_config.SOURCES)))
    found += _scripts(path, "liteCli.statusCommand", data["liteCli"].get("statusCommand"))
    found += _scripts(path, "liteCli.deliveryCheckCommand", data["liteCli"].get("deliveryCheckCommand"))
    return found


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
    found += _scripts(path, "mapView.command", view.get("command"))
    return (found + _progress_facts(view) + _deferral(view) + _takeover_view(view)
            + _autonomy_gone(data, view) + _entries(path, data, view))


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
