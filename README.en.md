# spec-guard

[简体中文](README.md) | English

spec-guard is a lightweight multi-module companion plugin for [agent-skills](https://github.com/addyosmani/agent-skills), supporting Claude Code, Codex, and Antigravity (AGY).
When a requirement is split into a capability map and multiple modules, agent-skills' `/plan` overwrites the single shared `tasks/plan.md` and `todo.md`; spec-guard isolates `spec/<id>.md`, `tasks/<id>/plan.md`, and `todo.md` per module and injects the current stage automatically.

## Use cases and limits

**Good fit**: you already use agent-skills on a multi-module project, or want non-blocking progress tracking via `workflow: "lite"` with resumable local Spec/Plan/todo artifacts.

**Not needed**: single-file scripts or one-off small changes where agent-skills' single-Spec flow is sufficient.

| Problem | What spec-guard does |
|---|---|
| Multiple modules overwrite a single `tasks/plan.md` | Per-module layout under `spec/` and `tasks/<id>/` governed by `spec/CAPABILITY-MAP.md` |
| The agent loses track of the active module and next step | Automatic stage hint injection (or one-line digest when state is unchanged) |
| Context compaction or new sessions lose progress | All progress and config live in local files (`spec/`, `tasks/`, `.agent/`) |

Limits:

- Installing it **never activates anything automatically**; projects without setup stay completely silent.
- Stage hints and `map`, `phase`, `verify-artifacts`, `lite_cli.py` are strictly local and offline.
- Setup, teardown, and config writes always preview first and require confirmation.

## Core concepts

- **Capability map** `spec/CAPABILITY-MAP.md`: one table of modules, responsibilities, and dependencies plus a `Build order` line.
- **Module**: one row in the capability map, with `spec/<id>.md`, `tasks/<id>/plan.md`, and `tasks/<id>/todo.md`.
- **Stage**: `IDLE`, `MAP_ONLY`, `NEEDS_SPEC`, `NEEDS_PLAN`, `BUILDING`, `MODULE_DONE`, or `DONE`.
- **Workflow mode**: `.agent/config.json` supports `"workflow": "strict"` (default), `"lite"` (non-blocking mid-stage progression with `lite_cli.py` delivery checks), and `"off"`.

## Prerequisites

- [agent-skills](https://github.com/addyosmani/agent-skills) plugin installed;
- `bash`, `git`, `python3` (3.9+, macOS built-in is fine);
- Host: Claude Code, Codex (CLI or desktop app), or Antigravity (AGY).

## Quick start

**1. Install the plugin**

| Claude Code | Codex | Antigravity (AGY) |
|---|---|---|
| `/plugin marketplace add haigeerlab/spec-guard-plugin` | `codex plugin marketplace add haigeerlab/spec-guard-plugin --ref v0.110.0` | `agy plugin install <local-clone>/plugins/spec-guard` (or link/copy `plugins/spec-guard` to `~/.gemini/config/plugins/spec-guard`) |
| `/plugin install spec-guard@spec-guard-marketplace` | `codex plugin add spec-guard@spec-guard-marketplace` | Natively loads `plugins/spec-guard/.antigravity-plugin/plugin.json`, `skills/`, and root `hooks.json` |
| Reopen session and trust the `UserPromptSubmit` and `SessionStart` hooks in `/hooks` | From Codex 0.164: approve spec-guard's 3 hooks under `/hooks`, then reopen session | Open a new session; `PreInvocation` and `SessionStart` run `./hooks/agy-phase-guard.sh` |

**2. Enable it in a project**

Run `/spec-guard:setup-convention` (with `--lite` if desired), review the preview, and confirm. Codex and AGY users invoke the `spec-guard-ops` skill. By default setup writes `.agent/config.json` cleanly without modifying `CLAUDE.md` or `AGENTS.md` (pass `--with-md` to add a 4-line pointer block).

## Core commands (6)

| Command (Claude Code) | What it does |
|---|---|
| `/spec-guard:setup-convention` | Install local multi-module convention (`--lite`, `--with-md`, `--replace`, `--dry-run`) |
| `/spec-guard:teardown-convention` | Disable or remove convention while keeping `spec/` and `tasks/` |
| `/spec-guard:phase` | Inspect current stage, active module, and suggested next step |
| `/spec-guard:verify-artifacts` | Validate capability map, module Specs, config, deferrals, and side checklists |
| `/spec-guard:config` | View or update `.agent/config.json` (`workflow`, `artifactLanguage`, `reviewCadence`, `takeover`, `reuseMap`, etc.) |
| `/spec-guard:map` | Read-only module progress table (`--all`, `--json`) |

Codex and AGY use `spec-guard-ops`, which also exposes `hooks/lite_cli.py` (`status` / `delivery-check`) for multi-workspace snapshots and 5-layer delivery inspection. See [command reference](docs/commands.md) (Chinese).

## Data, privacy & external interface

- **Strictly local & offline**: Hooks and all 6 commands only read local `spec/`, `tasks/`, `.agent/`, and local git refs. No telemetry or network calls.
- **External interface**: `plugins/spec-guard/interface.json` (`2.0`) exposes `mapView`, `takeover`, `moduleTakeover`, `takeoverNarrow`, and `liteCli`.

## License

[MIT](LICENSE)
