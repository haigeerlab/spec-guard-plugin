# spec-guard

[简体中文](README.md) | English

spec-guard is a companion plugin for [agent-skills](https://github.com/addyosmani/agent-skills), for Claude Code,
Codex, and Antigravity (AGY). agent-skills' `/spec` can already split a requirement into a capability map and one Spec per module, but `/plan`
always writes the same `tasks/plan.md` and `todo.md`, so modules overwrite each other and the next turn does not know how
far the work has got. spec-guard gives each module its own Spec, Plan and todo, and tells the agent at the start of
every turn which module to work on and how far it has got.

Linked documents other than this README are in Chinese.

## Use cases and limits

**Good fit**: you already use agent-skills, and your project splits into several modules, or several agents or
worktrees work on it in parallel.

**Not needed**: single-file scripts or one-off small changes; the single-Spec flow of agent-skills is enough.

It solves three problems:

| Problem | What spec-guard does |
|---|---|
| Modules share one `tasks/plan.md` and overwrite each other from the second module on | A multi-module layout: one capability map, and a Spec, Plan and todo per module |
| The agent does not know which module is current or how far it is | The current stage is injected at the start of every turn, e.g. "`NEEDS_PLAN`: write the plan for `billing`" |
| A new requirement turns up halfway, and editing the capability map by hand breaks it | Quick insert: propose a new module at a checkpoint; it is validated and previewed, and inserted after you confirm |

Limits:

- Installing it **does not switch anything on**. It works only in projects where setup has been run; it is silent everywhere else.
- The stage hint only reports facts and suggests a next step. It never writes files or changes anything remote.
- Writing the capability map, creating tickets, or changing GitHub/GitLab always shows a preview first and runs only after you explicitly confirm.

## Core concepts

- **Capability map** `spec/CAPABILITY-MAP.md`: one table listing every module, its responsibility and dependencies,
  plus one Build order line.
- **Module**: one row of the capability map. Each module has `spec/<module>.md` (the Spec) and
  `tasks/<module>/plan.md` and `todo.md`.
- **Stage**: spec-guard infers progress from those files, e.g. `MAP_ONLY` (only a capability map), `NEEDS_PLAN`,
  `BUILDING`, `MODULE_DONE`, `DONE`, and injects it for the agent: in full when the state changes, in a new session or
  after compaction, as one line on the other turns.
- **Quick insert and Proposal**: to add a requirement halfway, insert a module at a checkpoint; when the addition needs
  a recorded, reviewed decision, use the Proposal flow.

Terms and design reasons: [concepts](docs/concepts.md) (Chinese).

## Prerequisites

- The [agent-skills](https://github.com/addyosmani/agent-skills) plugin: `/spec`, `/plan` and `/build` come from it, not from spec-guard.
  Its [README](https://github.com/addyosmani/agent-skills#quick-start) is the authority for installing it; when this was written (2026-10-28):
  - Claude Code: `/plugin marketplace add addyosmani/agent-skills`, then `/plugin install agent-skills@addy-agent-skills`;
  - Codex: `codex plugin marketplace add addyosmani/agent-skills`, then `codex plugin add agent-skills@agent-skills`. Codex has no such slash
    commands; call the matching skill with `@`, for example `@spec-driven-development`;
  - Antigravity (AGY): likewise has no slash commands; install or enable the matching `agent-skills` skills (or use the equivalent AGY workflow);
- `bash`, `git`, `python3` (3.9 or later; the one that ships with macOS is fine);
- A host: Claude Code, Codex (CLI or desktop app), or Antigravity (AGY);
- Optional: `gh` (GitHub) or `glab` (GitLab) logged in for the Proposal flow or hosted tickets; macOS and Node.js for
  the local ticket ledger (in AGY, connect the `epiq` MCP via `local-ticket-ledger-ops`).

## Quick start

**1. Install the plugin**

| Claude Code | Codex | Antigravity (AGY) |
|---|---|---|
| `/plugin marketplace add haigeerlab/spec-guard-plugin` | `codex plugin marketplace add haigeerlab/spec-guard-plugin --ref v0.108.0` | `agy plugin install <local-clone>/plugins/spec-guard` (or link/copy `plugins/spec-guard` to `~/.gemini/config/plugins/spec-guard`) |
| `/plugin install spec-guard@spec-guard-marketplace` | `codex plugin add spec-guard@spec-guard-marketplace` | Natively loads `plugins/spec-guard/.antigravity-plugin/plugin.json`, `skills/`, and root `hooks.json` |
| Open a new session and review and trust spec-guard's `UserPromptSubmit` hook and its two `SessionStart` hooks under `/hooks` | From Codex 0.164: approve spec-guard's 3 hooks under `/hooks` in the command-line `codex`, then open a new session (see [Update and uninstall](#update-and-uninstall)); on earlier versions, just open a new session | Open a new session; `PreInvocation` and `SessionStart` automatically inject stage hints via `./hooks/agy-phase-guard.sh`. For the local ticket ledger, connect the `epiq` MCP via `local-ticket-ledger-ops` (`install-agy`) |

For Codex, use the version of the [latest release](https://github.com/haigeerlab/spec-guard-plugin/releases) as `--ref`.

**2. Enable it in a project**

| Claude Code | Codex | Antigravity (AGY) |
|---|---|---|
| Run `/spec-guard:setup-convention`, read the preview, confirm to write | Ask the agent to "install the convention in this project with spec-guard-ops", read the preview, confirm to write | Ask the agent to "install the convention in this project with spec-guard-ops", read the preview, confirm to write (`--host=agy`) |

Setup creates `spec/` and `tasks/`, and writes a [convention block](docs/convention-block.md) into `CLAUDE.md`
(`AGENTS.md` for Codex and AGY).

**3. Start a multi-module project**

Write the capability map with agent-skills' `/spec`, then for each module write the Spec, generate the plan with
`/plan`, and implement with `/build`. The stage hint tells the agent what to do at each step.

**Shortest path**: install the plugin → run setup once in the project → talk to the agent as usual and follow the
stage hint.

The full flow, what each stage means, and the two ways to add requirements: [workflow](docs/workflow.md) (Chinese). Using it for the
first time? Start with [getting started](docs/getting-started.md) (Chinese): a small example from install to the first module's
acceptance, with the stage hint the agent sees at every step, a table of what you do and what the agent does, and when to turn on each optional feature.

## Features at a glance

| Area | Command (Claude Code) | What it does |
|---|---|---|
| Convention and stage | `/spec-guard:setup-convention` | Install the multi-module convention in a project; `--replace` upgrades the block, `--dry-run` only previews |
| | `/spec-guard:teardown-convention` | Remove the convention and keep your Specs and plans |
| | `/spec-guard:phase` | Show the current stage and the suggested next step |
| | `/spec-guard:verify-artifacts` | Check the capability map, module Specs, review markers, usage drafts and other artifacts |
| | `/spec-guard:config` | View or set project config (artifact language, review cadence, `workflow: strict \| lite`, `reuseMap: on \| off` and more; every key is in the command reference) |
| | `/spec-guard:review-mark` | Record whether a Spec or Plan is approved; the agent runs it after you approve |
| | `/spec-guard:milestone-mark` | Record that a milestone of a usage draft is confirmed; the agent runs it after you pass it |
| | `/spec-guard:module-suspend` | Suspend or resume a module that is waiting on something outside |
| | `/spec-guard:link-project` | Point a session whose folder is not the project at the actual project |
| Adding requirements | `/spec-guard:add-module` | Insert a new requirement into the capability map as a module at a checkpoint (preview, then confirm) |
| | `/spec-guard:proposal-submit`, `proposal-review`, `proposal-promotion-preflight`, `proposal-promotion-proof`, `proposal-closeout` | The Proposal flow when the decision must be on record in an Issue: submit, review, preflight, proof, closeout |
| Tickets | `/spec-guard:ticket` | Record a bug or a request in plain language; the hosted flow when you choose GitHub/GitLab. Without the local ticket ledger enabled it only diagnoses and gives the step to enable it; see [optional features](docs/optional-features.md#本地事项账本) |
| | `/spec-guard:local-ticket-ledger` | Inspect or enable the local ticket ledger |
| | `/spec-guard:local-ticket-portability` | Verify, archive, restore or hand off local tickets |
| | `/spec-guard:tracker-default` | Set the project's default ticket backend, used only to prefill previews |
| Documentation and history | `/spec-guard:documentation-baseline`, `documentation-impact`, `documentation-verification` | The documentation baseline, a module's documentation impact, and the delivery check |
| | `/spec-guard:history-integrity` | Verify the capability history left by older versions |
| Reports | `/spec-guard:map` | Module progress table: status, review, what is blocking (suspended modules only) |
| | `/spec-guard:cost-report` | Tokens of the main agent and subagents and main-session turns, per task |
| Several modules at once | `/spec-guard:checkout-role` | Label each checkout's role when the switch is on |

Codex and Antigravity (AGY) do not load slash commands; say one sentence to the agent instead, for example "use spec-guard-ops to show the stage".
Arguments and output of every command, and what to say in Codex: [command reference](docs/commands.md) (Chinese).

## What it looks like, and a self-check

Once enabled, send the agent any message and it sees a stage hint like this in its context:

```text
## spec-guard local workflow

Current stage: **NEEDS_PLAN**

- Capability map: present
- Current module: `billing` (next in Build order)
- Modules 3 · Specs 2 · Plans 1 · In progress 0 · Done 1

Suggested next step: create `tasks/billing/plan.md` and `tasks/billing/todo.md` (for example with `/plan`).
```

Self-check:

- `/spec-guard:phase` shows the same stage information;
- `/spec-guard:verify-artifacts` should report every check as passed;
- `/spec-guard:skill-bridge` reports `agent-skills`, MCP readiness, core sensory tools (`user-browser`, `browser-devtools`, `desktop-control`, `browser-preview`, `docs-lookup`), local learned-tools health, and pattern-journal status across hosts; standalone sensory, anti-bloat domain sensing (`CLI -> disabled MCP -> official marketplace/open-source`), and scarce 4+1 distillation (`/spec-guard:distill`, routing KB items to `kb:save` when installed and enabled, or previewing a local Markdown draft when absent/disabled) also work without `agent-skills`, with preferences and pruning managed via `/spec-guard:learned-tools`;
- In a project where setup has not been run, the hook stays silent except when a high-confidence spot skill or sensory tool intent matches. That is expected.

## Update and uninstall

**Update**

| Claude Code | Codex | Antigravity (AGY) |
|---|---|---|
| `claude plugin marketplace update spec-guard-marketplace` | Change the `ref` of `[marketplaces.spec-guard-marketplace]` in `~/.codex/config.toml` to the new version | After updating the local clone, run `agy plugin install <local-clone>/plugins/spec-guard` to refresh `~/.gemini/config/plugins/spec-guard` |
| `claude plugin update spec-guard@spec-guard-marketplace`, then reopen the session | `codex plugin marketplace upgrade`, then open a new session | Open a new session (if symlinked, opening a new session takes effect directly) |

Claude Code fixes the plugin directory when a session starts: without reopening, commands in an already open session
keep calling the old version's scripts while the hook may already be the new one, so two versions mix.

From Codex 0.164, hook approval is bound to the plugin's contents: after every install or upgrade of spec-guard, its
3 hooks (1 `UserPromptSubmit`, 2 `SessionStart`) must be approved again, or they are skipped without an error and the
stage hint no longer appears. To approve:

1. Start the command-line `codex` in a terminal; it reports that hooks need review ("Hooks need review");
2. Open `/hooks` and approve spec-guard's 3 hooks;
3. Open a new session. Reopen any session that was already open.

The Codex desktop app may not show this prompt; if you use it and the stage hint is missing, approve under `/hooks` in
the command-line `codex`. `codex plugin marketplace upgrade` updates every marketplace at once, so other plugins' hooks
also show up in the list to approve.

Before Codex 0.164, only a newly added `SessionStart` hook had to be trusted once, followed by a Codex restart: coming
from 0.60.x or earlier, the one injected after compaction; coming from 0.68.x or earlier, also the one for session start
and clear.

In a project with an older convention block, preview `/spec-guard:setup-convention --replace --dry-run` after updating,
and replace once you have confirmed. Run it on the side that holds the block: add `--host=codex` (or `--host=agy`) when the block is in `AGENTS.md`,
and run it once per side when both `CLAUDE.md` and `AGENTS.md` have one; with no block in the target file `--replace` refuses
and names the side to use instead of creating one. Keep your own rules inside the block's local section
(`<!-- BEGIN:spec-guard-local -->` … `<!-- END:spec-guard-local -->`); replacing keeps it.

**Uninstall**

1. In every project that used it, run `/spec-guard:teardown-convention` (preview with `--dry-run` first). It removes
   the convention block and stops the stage hint; your `spec/` and `tasks/` stay.
2. If you used the local ticket ledger and connected it to a host, remove what it wrote into the host configuration
   before removing the plugin (skip this if you never connected it):
   - Claude Code: run `claude mcp remove --scope user spec-guard-local-ledger`, then delete the 10 rules starting with
     `mcp__spec-guard-local-ledger__` from `permissions.ask` in `~/.claude/settings.json`;
   - Codex: run `codex mcp remove spec_guard_local_ledger` (or delete the whole `[mcp_servers.spec_guard_local_ledger]`
     table from `~/.codex/config.toml` by hand);
   - Antigravity (AGY): delete the `spec-guard-local-ledger` entry under `mcpServers` in `~/.gemini/config/mcp_config.json`;
   - if you no longer use the ledger, you can delete the managed runtime `~/.spec-guard/local-ticket-ledger/runtime`
     (under `SPEC_GUARD_STATE_DIR` when that is set).

   The ledger data (`.epiq/` in the project, the `__epiq_state__` state worktree, `~/.epiq-global`) is your record and
   does not need to be deleted; to take it elsewhere, archive it with `local-ticket-portability` first.
3. Then remove the plugin: `claude plugin uninstall spec-guard@spec-guard-marketplace` for Claude Code;
   `codex plugin remove spec-guard@spec-guard-marketplace` for Codex, and
   `codex plugin marketplace remove spec-guard-marketplace` once you no longer need the source;
   `agy plugin uninstall spec-guard` for Antigravity (AGY).

## Requirements that span several modules: usage drafts and milestone stops

When one requirement splits into two or more modules, spec-guard lets you see how the result will be used before any work starts, and verifies it in
stages instead of putting it together for the first time only at the very end.

1. **Raise the requirement**: you describe it, the agent summarises it and you confirm it is complete. The next review shows both the new
   capability-map rows and a usage draft `spec/usage/<requirement>.md`: the entry points and which module owns each, two or three typical
   usages, and the milestones; a missing or surplus module is called out there. After approval, `/spec-guard:verify-artifacts` checks the
   draft's structure and the Build order.
2. **Add a module midway**: when you insert one with `/spec-guard:add-module`, the preview names the draft and milestone of the anchor and
   reminds you to add the new module to the milestone table; a wrong order or a module in two milestones is reported by `verify-artifacts`.
3. **A milestone is done**: after the last module of a milestone passes acceptance and is released, the stage hint reports a milestone stop.
   The agent does not start the next module; it runs the milestone's typical usages for real with the installed version and puts the commands
   and output in front of you. If you pass it, the agent previews `/spec-guard:milestone-mark`, records it in the draft once you confirm, and
   only then does the hint move on; if not, tasks are added to this milestone or the draft and the modules not yet started are revised.

The format is in `templates/USAGE.md`; the rules are in the "用法草案" section of the shared checkpoint rules. Single-module requirements get no
draft; projects without `spec/usage/` see no change.

## Automatic takeover (optional)

By default you approve every Spec (a requirement document in the new flow), design and final acceptance, and you merge and release
yourself. To step in less, give the project or a single module a takeover setting that hands some of these steps to a second reviewer and
autopilot. Projects without one see no change.

**New-flow modules** (the requirement document carries a `<!-- spec-guard: flow v2 tier=… -->` line) go requirement → design → regression
document → Plan → build → pre-merge verification. You always confirm the requirement in the conversation. The design goes to a second
reviewer by rule (it touches existing code, or the project turned `designReview` on), and an important requirement's design is always
yours to approve. Once the design is through, the regression document lists cases with steps, expected result, method (`command`,
`script`, `ai-operate` or `manual`) and evidence; every success criterion needs a case, and affected existing features are listed when the
design touches existing files (bug and small modules put their cases in the requirement document; a bug adds one once fixed).
`verify-artifacts` fails a document that does not follow this, and the stage hint names the problems. The Plan is approved automatically
as soon as it is written; going out of scope, touching T4 paths and irreversible steps still stop and ask you. Before the merge a session
that is **not an author** (autopilot) runs the regression document case by case; the verdict is pass, pass with notes, or fail, and only
provable problems block (a failing run, a bug a user would hit, a check that does not pass, a wrong document); style notes are recorded,
not blocking. Modules without the line keep the old rules (Spec → Plan → todo).

1. **Set it**: tell the agent something like "let a second reviewer pass the designs". It previews with `/spec-guard:config` who does each
   of the three steps (design, merge, release) and writes `.agent/config.json` once you confirm (`takeover`; `moduleTakeover` for one
   module). Presets are `none` (all yours; you approve every design), `design` (a second reviewer's pass lets a design through) and `merge`
   (plus an automatic merge), or set each step yourself. Widening goes one step at a time. The old values still read: `plan` reads as
   `none` and old-flow modules keep Codex approving their Plans; changing `plan` to `design` needs your words.
2. **How reviews work**: the second reviewer reviews the design with /delegate:review, at most two rounds, the second only checking the
   first; blocking findings after two rounds, or no reviewer available, come to you. An old-flow Spec or Plan given to Codex has the same
   two-round limit and is recorded `codex-approved` only when nothing blocks; the agent never reviews its own work.
   **Pre-merge verification** (new-flow modules): the session writing the code records itself as an author when it starts; the non-author
   writes a report after running the regression (format in
   [`plugins/spec-guard/references/verification-report.md`](plugins/spec-guard/references/verification-report.md)), and spec-guard checks
   that it stands -- every case has a result, a manual case has your words, the verdict follows the cases, the executor is not an author,
   and the verdict is bound to the patch and regression document of that moment (it lapses when either changes). Only then is it recorded,
   in the git directory, uncommitted. A new-flow module whose merge is automated passes its final acceptance only on a current, passing
   verdict; where the merge is yours, the acceptance tells you the verdict (or that there is none, and you decide). An old-flow module
   whose merge is automated still has Codex do the final acceptance on three pieces of evidence: its review of the final patch has nothing
   blocking, autopilot ran the checks on the same commit as a non-author, and both are about the current commit.
3. **What always stays with you**: the capability map; requirement confirmation; the requirement, Spec and design of an important
   requirement (several modules from one request, cross-module, or touching high-risk paths, decided by rule and not by the agent); an
   old-flow Plan whose "预先声明" (pre-declared) section is not empty. Tests that cannot be made to fail, decisions the Spec does not cover,
   high-risk irreversible steps and changes outside the declared scope still stop and ask you.
4. **Automatic step-down**: when autopilot or module-crew sees trouble it narrows the setting one step through a narrow-only entry and
   records why; to restore it, say so through config, one step at a time.

`/spec-guard:map --json` reports per module the takeover in effect (`takeover`, with an important requirement's design already counted as
yours), who actually approved (`reviewApprovedBy`, `designApproval`), whether it is an important requirement (`important`), the pre-merge
verification verdict (`verification`; a multi-module requirement's integration regression is under the top-level `usageVerification`) and
an old-flow module's Codex acceptance record (`acceptance`), for autopilot and module-crew to read. The rules are in the "自治档位与底线",
"批准标记" and "技术方案审查" sections and the "新流程模块按回归文档做合并前验证" entry of the shared checkpoint rules.

## Developing several modules at once (optional)

By default spec-guard moves one module at a time. When there are many modules and several are independent, several sessions can each work on
one: spec-guard does the **planning**, and the companion plugin module-crew does the **running** (opening sessions, creating worktrees,
messaging, merging). spec-guard does not depend on it: without module-crew, turning the switch on gives only the planning-layer
rules below. With the switch off none of this appears and nothing changes.

1. Set `moduleConcurrency` to `on` with `/spec-guard:config` (only once everyone is on 0.68.0; earlier versions treat the whole configuration as invalid; from 0.84.0 on, an unknown key is ignored on its own).
2. At the capability-map review the agent adds a concurrency assessment: which modules could become comma groups in the Build order, which are worth moving up.
3. Each module Spec gets a "并行边界" (concurrency boundary) section naming the directories it owns; `verify-artifacts` checks its format and the final acceptance marks files changed outside it.
4. `/spec-guard:map` lists the modules that can start together, overlapping boundaries, and the progress in each module worktree.
5. `/spec-guard:checkout-role` gives each checkout a role: a module checkout's stage hint points only at its module, the coordinating checkout is never told to build.

Who records review approvals and who merges locally is set out in its own section of the shared checkpoint rules ("协调会话的批准与合并"); merging into the remote is always yours.

## External interface

Other plugins that read progress and review state should use `interface.json` at the plugin root: for every entry it lists
(the read-only commands, the switch and checks used for developing several modules at once, and so on) it gives the format
version, the exit codes and what each value means, so a reader can check the interface version. See "对外接口" in [docs/design.md](docs/design.md).

## Data and privacy

- **What it reads**:
  - At the start of every turn the hook reads only this project's capability map, module Specs, plans, todos, the
    settings under `.agent/` and local git refs (it never fetches); on full non-quiet `NEEDS_DESIGN` / `BUILDING` turns when `reuseMap` is enabled (default `"on"`), it also extracts allowlisted top-level source symbols into a compact reuse map (`<=2000` chars, `<=1.5s` fail-open) alongside the lean implementation guard.
  - At review checkpoints or on-demand skill/sensing/doctor turns, it also reads this machine's plugin & MCP records, the local learned-tools store `~/.spec-guard/learned-tools/tools.json`, and the pattern journal `~/.spec-guard/pattern-journal/journal.json` (overridable via `SPEC_GUARD_STATE_DIR`).
  - From the session transcript the host provides it reads only the tail: the latest usage numbers (to suggest
    freeing context at a module boundary), the state code of its own last injection (one line when nothing changed)
    and compaction markers; on Codex it also reads the first record to tell an unattended run. It does not read the
    conversation between you and the agent.
  - In a project with the local ticket ledger enabled, the hook only checks whether `.epiq/project.json` exists; it
    does not read the ledger.
  - A project with only the ledger and no convention still gets the ledger reminders at session start, after a clear
    or a compaction, and when another session's message arrives.
- **What it writes**: the hook writes no files. Commands write only after you have seen a preview and confirmed (`--confirm`):
  `spec/`, `tasks/`, `.agent/` and the convention block in `CLAUDE.md`／`AGENTS.md` inside the project; machine state
  (including learned tools and pattern journal) goes to `~/.spec-guard/` (move it with `SPEC_GUARD_STATE_DIR`; never inside a git repository).
- **When it goes online**: only when you explicitly use one of these. Proposal commands, `ticket` with GitHub/GitLab,
  and archiving, restoring or handing over local tickets reach GitHub／GitLab through your local `gh`／`glab` and
  `git ls-remote`／`git fetch`, using the logins those tools already have; enabling the local ticket ledger installs
  its runtime with `npm ci` from the lock files shipped in the package. The hook and every other command, such as
  `map`, `phase`, `verify-artifacts`, `review-mark` and `cost-report`, stay offline.
- **Usage statistics and uploads**: `cost-report` reads the local Claude Code (`~/.claude/projects/`) and Codex
  (`~/.codex/sessions/`) session transcripts offline. It uses their token counts, user prompt times (to cut the module
  wrap-up), whether a tool call errored and subagent spawns (to count a subagent's usage toward the task that started
  it), only in memory during the run to attribute them to tasks; the output is counts only, never session content, and is printed to the terminal. The plugin has no
  telemetry and reports nothing anywhere.

Details: [design and architecture](docs/design.md) (Chinese).

## Troubleshooting

| Symptom | Check first |
|---|---|
| No stage hint appears | Has setup been run in this project? In Claude Code, is the hook trusted under `/hooks`? From Codex 0.164, did you approve the hooks again under `/hooks` in the command-line `codex` after upgrading? In AGY, is the root `hooks.json` loaded with the plugin and did you open a new session? |
| The stage is `MAP_INVALID` | Run `/spec-guard:verify-artifacts`; it points at what is wrong in the map, e.g. the header line of every module table when there is more than one |
| The hint says python3 is unavailable or cannot run | Check that `python3 --version` is 3.9 or later and on the PATH the host starts with; the hint returns on the next turn once fixed |
| spec-guard is missing in Codex / AGY | In Codex, run `codex plugin list` and check spec-guard is installed and enabled (after changing `ref`, run `codex plugin marketplace upgrade`); in AGY, run `agy plugin list` and check `~/.gemini/config/plugins/spec-guard` |

More cases (what `UNKNOWN`, `Paused`, `Suspended` and other hints mean): [troubleshooting](docs/troubleshooting.md)
(Chinese).

## Architecture and documentation

**Users**

- [Getting started](docs/getting-started.md): a real-run small example, who does what, choosing optional features
- [Workflow](docs/workflow.md): from nothing to delivery, two ways to add requirements
- [Command reference](docs/commands.md): arguments and output of every command, and the Codex mapping
- [Troubleshooting](docs/troubleshooting.md)
- [Concepts](docs/concepts.md)
- [Optional features](docs/optional-features.md): local ticket ledger, documentation governance, capability history;
  session collaboration has moved to the separate agent-relay plugin
- [Convention block](docs/convention-block.md): what setup writes into `CLAUDE.md` / `AGENTS.md`
- [Migrations](docs/migrations/), [changelog](CHANGELOG.md)

**Developers**

- [Design and architecture](docs/design.md)
- [Contributing](CONTRIBUTING.md)
- [Decisions](docs/decisions/)

**Maintainers** (releases and repository upkeep; not needed to use the plugin):
[maintainer workflow](docs/maintainer-workflow.md), [release process](docs/release-process.md),
[failure modes and review lenses](docs/lenses.md), [upstream analysis](docs/upstream-analysis.md).

This repository manages its own development with spec-guard: the root `spec/` and `tasks/` are this repository's
module records, not templates for users to copy.

## Development, contributing and feedback

- Found a bug or want something: open a [GitHub issue](https://github.com/haigeerlab/spec-guard-plugin/issues) with
  the matching template; [contributing](CONTRIBUTING.md) says what to include.
- Found a security vulnerability: do not open a public issue; report it privately as described in the
  [security policy](SECURITY.md) (Chinese).
- Want to change code: read [contributing](CONTRIBUTING.md) and [design and architecture](docs/design.md) first.
- Maintainer documents: see the "Maintainers" group above.

## License

[MIT](LICENSE)
