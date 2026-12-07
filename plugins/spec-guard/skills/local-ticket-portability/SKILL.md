---
name: local-ticket-portability
description: Archive, verify, restore, or explicitly hand off an enabled Local Epiq ticket ledger to GitHub or GitLab Issues; use for Local ticket portability, not ordinary ticket edits.
---

# Local ticket portability

Use the current project's pinned Epiq runtime and the CLI in
`hooks/local_ticket_portability.py`. Read `references/local-ticket-portability.md` for
commands, outputs, and failure states before a restore or hosted handoff.

Resolve the installed plugin root first (`ROOT`: in Codex/AGY, `spec-guard-ops`'s 解析环境 block — in AGY pass `PLUGIN_ROOT` from `agy plugin list --json` or `~/.gemini/config/plugins/spec-guard`; in Claude, the
substituted `ROOT="${CLAUDE_PLUGIN_ROOT}"` — the Bash environment has no such variable). Pass as `--project` the path this prints (in Claude Code pass `"$CLAUDE_CODE_SESSION_ID"` as `--session` instead):

```bash
FROM="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CODEX_THREAD_ID:-}"
```

When the session directory links to another project it follows the link and says so on stderr (`本次操作的是被指向的项目 …`);
relay that sentence verbatim. Exit 2 means the link is broken: report its diagnostic, do not fall back to the session directory.

Start with read-only `inventory`; `foreign` or `unknown` state worktree ownership is a stop,
not an empty ledger. A valid archive preserves raw event and media bytes, including pending
files. `verify --prove` uses disposable Git and Epiq state. It does not establish off-machine
durability; a separate copy must be verified on independent storage for that claim.
If a project path moved and `inventory` cannot read the state worktree, use read-only
`journal-candidates` to locate same-ID mapping partitions. This command only reads the
project identity and Git common dir; it does not prove that a candidate belongs to the
current checkout. Any candidate requires manual reconciliation before hosted publication.
Do not copy, merge, or delete a journal to get past the stop.
After an explicit path move, first inspect Git worktree ownership and repair it separately
when necessary. Use `journal-bind-preview` with the old absolute Git common-dir path or a
verified archive. Review every mapped issue, the candidate and canonical partitions, and
the warning that identical copied repositories cannot be distinguished from old journal
facts alone. Only after the user confirms that exact candidate may `journal-bind --confirm`
install a private pointer. It never rewrites the canonical mapping or calls a provider.
If the preview is stale, the old path is still occupied, a mapping key is unresolved, or
another candidate exists outside the binding chain, stop for manual reconciliation.
Do not install a pointer in the user's real home while only testing the feature.

Restore only to a user-selected empty Git repository and empty Epiq global directory after
showing the exact archive and paths. A restore commits the project identity in that new repo
and establishes a separate state worktree. Never move, prune, overwrite, or sync the original
ledger to make a restore fit.

For hosted handoff, generate a private `handoff-preview` for an explicit issue, host, project,
and visibility. Inspect the complete preview, including all history, comments, source digest,
attachment status, and code-reference limits. Obtain authorization for that exact target and
content before invoking `handoff-publish --confirm`. Recheck source and target facts at publish
time. A public target may expose Local history, so apply the session's external-communication
sanitization rules before any hosted write. Never use `epiq_sync` as a substitute.
For a handoff recorded by the older version 1 format, regenerate its preview with
`--legacy-format`; never replace an existing mapping journal to force a new format.

`verified` means the previewed snapshot was read back on the target; it does not make the
hosted provider the new daily Tracker. `partial`, `conflict`, and `publication-uncertain` leave
the Local source authoritative. Do not retry an uncertain create or comment just because an
immediate search is empty. Local does not need a PR/MR. This workflow does not mutate Proposal
Issues, the capability map, or `.agent/state.json`.
