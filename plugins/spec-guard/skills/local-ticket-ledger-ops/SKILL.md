---
name: local-ticket-ledger-ops
description: Inspect, explicitly enable, or connect Spec Guard's optional same-Mac local ticket ledger.
---

# Local ticket ledger operations

Use this skill only for the optional Epiq-backed local ledger (a same-Mac fallback for linked worktrees when GitHub/GitLab Issues are unavailable; separate from `agent-relay` mailboxes). For day-to-day ticket CRUD, use the `ticket` skill. Detailed rules, lockfile/storage diagnostics, and host removal steps live in `references/local-ticket-ledger-runtime.md` — read it on demand before running install, initialize, or recovery actions.

## 1. Read-only status and storage check

Resolve the installed plugin root first (`ROOT`: in Codex/AGY, follow `spec-guard-ops`「解析环境」or `agy plugin list --json`; in Claude, `ROOT="${CLAUDE_PLUGIN_ROOT}"`), then check status:

```bash
FROM="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
PROJECT="$(python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CODEX_THREAD_ID:-}")" || exit 2
python3 -B "$ROOT/hooks/local_ledger_runtime.py" status --project-dir "$PROJECT" --format json
```

- When `follow` prints `本次操作的是被指向的项目 …` on stderr, relay it verbatim; exit 2 means the link is broken. In Claude Code pass `"$CLAUDE_CODE_SESSION_ID"` to `--session`.
- Report `absent`, `ready`, `initialized`, `conflict` (`foreign` state worktree — never move or delete without approval), or `invalid` verbatim. Inspect `project.stateWorktree` (`unknown` is unsafe for writes) and `runtime.lock` (`locked` vs `unlocked`).
- For explicit directory permission checks, run `storage-check --format json` (reads `EPIQ_GLOBAL_DIR` metadata only) or preview `storage-protect --format json` (add `--confirm-protect` only after explicit user authorization for that exact path).

## 2. Explicit runtime installation & repository initialization

Never install or initialize automatically on status success. Only after explicit user confirmation:

```bash
python3 -B "$ROOT/hooks/local_ledger_runtime.py" install --confirm-install --format json
python3 -B "$ROOT/hooks/local_ledger_runtime.py" install --confirm-install --replace-unlocked --format json
```

Before initializing a clean Git worktree, run `preflight` and inform the user about `.epiq/project.json` and `__epiq_state__`. Use `--local-only` by default when `origin` exists (`--allow-epiq-push` only on explicit push confirmation; mutually exclusive). Check `machineSetup` from `status --format json` first and omit already-configured flags (`--user-name`, `--preferred-editor`, `--auto-sync`):

```bash
FROM="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
PROJECT="$(python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CODEX_THREAD_ID:-}")" || exit 2
python3 -B "$ROOT/hooks/local_ledger_runtime.py" preflight --project-dir "$PROJECT" --format json
python3 -B "$ROOT/hooks/local_ledger_runtime.py" initialize --project-dir "$PROJECT" --local-only \
  --confirm-initialize --user-name "<display name>" \
  --preferred-editor "<editor command>" --auto-sync "<true|false>" --format json
```

After initialization, merge `.epiq/project.json` into the default branch. When `auto-sync` is false, back up `~pending` events via `local-ticket-portability`.

## 3. Host MCP adapter inspection & connection

Inspect read-only adapter snippets first:

```bash
python3 -B "$ROOT/hooks/local_ledger_adapters.py" codex
python3 -B "$ROOT/hooks/local_ledger_adapters.py" claude
python3 -B "$ROOT/hooks/local_ledger_adapters.py" agy
```

Only on explicit user request for that host, write user-scoped MCP config (never alter ChatGPT in Chrome, never overwrite existing same-name entries; restart the host afterwards):

```bash
python3 -B "$ROOT/hooks/local_ledger_adapters.py" install-codex --confirm-install
python3 -B "$ROOT/hooks/local_ledger_adapters.py" install-claude --confirm-install --claude-bin "$(command -v claude)"
python3 -B "$ROOT/hooks/local_ledger_adapters.py" install-agy --confirm-install
```

Claude installs gate the 10 high-risk Epiq tools (`epiq_sync`, `epiq_project_init`, `epiq_skill_install`, deletes/removals, contributor email tools) under `permissions.ask`; Codex omits them from `enabled_tools`; AGY relies on the `ticket` skill's per-call user confirmation. For legacy migration (`install-claude-guard --confirm-install`) or host uninstall steps, read `references/local-ticket-ledger-runtime.md`.
