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

Terminology and architecture are detailed in [concepts](docs/concepts.md) and [design](docs/design.md) (in Chinese).

## Prerequisites

- [agent-skills](https://github.com/addyosmani/agent-skills) plugin installed;
- `bash`, `git`, `python3` (3.9+, macOS built-in is fine);
- Host: Claude Code, Codex (CLI or desktop app), or Antigravity (AGY).

## Quick start

**1. Install the plugin**

| Claude Code | Codex | Antigravity (AGY) |
|---|---|---|
| `/plugin marketplace add haigeerlab/spec-guard-plugin` | `codex plugin marketplace add haigeerlab/spec-guard-plugin --ref v0.111.0` | `agy plugin install <local-clone>/plugins/spec-guard` (or link/copy `plugins/spec-guard` to `~/.gemini/config/plugins/spec-guard`) |
| `/plugin install spec-guard@spec-guard-marketplace` | `codex plugin add spec-guard@spec-guard-marketplace` | Natively loads `plugins/spec-guard/.antigravity-plugin/plugin.json`, `skills/`, and root `hooks.json` |
| Reopen session and trust the `UserPromptSubmit` and `SessionStart` hooks in `/hooks` | From Codex 0.164: approve spec-guard's 3 hooks under `/hooks`, then reopen session | Open a new session; `PreInvocation` and `SessionStart` run `./hooks/agy-phase-guard.sh` |

Set Codex `--ref` to the version from the [latest release](https://github.com/haigeerlab/spec-guard-plugin/releases).

**2. Enable it in a project**

Run `/spec-guard:setup-convention` (with `--lite` if desired), review the preview, and confirm. Codex and AGY users invoke the `spec-guard-ops` skill (`--host=agy --lite` for AGY). By default setup writes `.agent/config.json` cleanly without modifying `CLAUDE.md` or `AGENTS.md` (pass `--with-md` to add a 4-line pointer block; see [convention block](docs/convention-block.md)).

**3. Start a multi-module project**

Use agent-skills' `/spec` to draft the capability map, then create per-module Specs, `/plan` plans, and `/build` implementations. Stage hints tell the agent what comes next.

## Core commands (6)

| Command (Claude Code) | What it does |
|---|---|
| `/spec-guard:setup-convention` | Install local multi-module convention (`--lite`, `--with-md`, `--replace`, `--dry-run`) |
| `/spec-guard:teardown-convention` | Disable or remove convention while keeping `spec/` and `tasks/` |
| `/spec-guard:phase` | Inspect current stage, active module, and suggested next step |
| `/spec-guard:verify-artifacts` | Validate capability map, module Specs, config, deferrals, and side checklists |
| `/spec-guard:config` | View or update `.agent/config.json` (`workflow`, `artifactLanguage`, `reviewCadence`, `takeover`, `reuseMap`, etc.) |
| `/spec-guard:map` | Read-only module progress table (`--all`, `--json`) |

Codex and AGY use `spec-guard-ops`, which also exposes `hooks/lite_cli.py` (`status` / `delivery-check`) for multi-workspace snapshots and 5-layer delivery inspection. See [command reference](docs/commands.md) (in Chinese).

## What it looks like & self-check

Once enabled, the agent receives stage hints in context like this:

```text
## spec-guard local workflow

Current stage: **NEEDS_PLAN**

- Capability map: present
- Current module: `billing` (next in Build order)
- Modules 3 · Specs 2 · Plans 1 · In progress 0 · Done 1

Suggested next step: create `tasks/billing/plan.md` and `tasks/billing/todo.md` (for example with `/plan`).
```

Self-check:

- Run `/spec-guard:phase` and confirm it reports the same stage;
- Run `/spec-guard:verify-artifacts` and confirm it passes;
- In projects where setup was never run, hooks exit silently with zero extra prompt injection.

## Updating and uninstalling

- **Update**: in Claude Code run `claude plugin marketplace update spec-guard-marketplace`, update the plugin, and open a new session; in Codex bump `--ref`, run `codex plugin marketplace upgrade`, and re-approve the 3 hooks in `/hooks`; in AGY re-run `agy plugin install` and open a new session.
- **Uninstall**: run `/spec-guard:teardown-convention` in the project first (keeps `spec/` and `tasks/`), then remove the plugin from your host.

## Data, privacy & external interface

- **Strictly local & offline**: Hooks and all 6 commands only read local `spec/`, `tasks/`, `.agent/`, and local git refs. No telemetry or network calls.
- **External interface**: `plugins/spec-guard/interface.json` (`2.0`) exposes `mapView`, `takeover`, `moduleTakeover`, `takeoverNarrow`, and `liteCli` for companion plugins such as `autopilot`.

## Position in the haigeerlab AI Harness

spec-guard **can be installed completely standalone** without other plugins. Within the haigeerlab AI Engineering Harness, it serves as **Slot 1's multi-module architecture and resumable-artifact extension**:

- **Boundary with `agent-skills` and `autopilot`**: small changes or single-module service/frontend repos only need [autopilot-hub](https://github.com/haigeerlab/autopilot-hub) (4-step design gate, 2-strike debug circuit breaker, `t4-guard`); add `spec-guard` when a multi-week multi-module project needs capability-map isolation and per-module `spec/<id>.md` / `tasks/<id>/` tracking. When paired with `autopilot` in the same repo, both coordinate via `strict-min` and **never push duplicate prompts in the same workflow slot**.
- **Ecosystem repos**:
  - **[autopilot-hub](https://github.com/haigeerlab/autopilot-hub)** (Core Governance Hub): 3-host rule injection, design gate, Diff de-slop, PR loop, and remote `t4-guard`.
  - **[spec-guard-plugin](https://github.com/haigeerlab/spec-guard-plugin)** (this repo · Slot 1 extension): multi-module capability map, per-module `spec/` / `tasks/` isolation, and `workflow: "lite"` delivery checks.
  - **[kb-plugin](https://github.com/haigeerlab/kb-plugin)** (Slot 0 / 4): local personal knowledge base (`/kb:ask`, `/kb:save`, `/kb:compile`, `/kb:lint`).
  - **[delegate-plugin](https://github.com/haigeerlab/delegate-plugin)** (Slot 3): cross-vendor read-only review (Codex / Claude Code / AGY) and explicitly authorized delegated execution.
  - **[agent-relay](https://github.com/haigeerlab/agent-relay)** (optional standalone flank · stable maintenance): same-Mac cross-host session mailbox and `agent-relay memo` notebook.
- **Archived repos** (not for new work): [module-crew](https://github.com/haigeerlab/module-crew) (frozen archive) and `session-protocol` (local wire-contract archive).

## Documentation

- **Core docs (L1, in Chinese)**: [PRD](docs/PRD.md) · [Architecture](docs/ARCHITECTURE.md) · [Glossary](docs/GLOSSARY.md) · [Flows & States](docs/FLOWS-AND-STATES.md) · [ADRs](docs/decisions/README.md)
- [Getting started: first module](docs/getting-started.md) · [Workflow](docs/workflow.md) · [Command reference](docs/commands.md)
- [Convention block](docs/convention-block.md) · [Troubleshooting](docs/troubleshooting.md) · [Design & architecture](docs/design.md)
- [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [Changelog](CHANGELOG.md)

> **Visitor guide**: users only need this page and `docs/`; `spec/` keeps repository module contracts while historical one-off reports and completed `tasks/` were cleaned up (preserved in Git).

## License

[MIT](LICENSE)
