# Collaboration interface (Retired Archive)

> **Status (v0.110.0):** Archived. Collaboration moved into the standalone **agent-relay** plugin in v0.50.0, and as of **v0.110.0** Spec Guard has removed `agent_relay_probe.py` and performs **zero runtime probing** of `agent-relay`. The authoritative collaboration interface lives in the `agent-relay` repository (`docs/collaboration-interface.md` there).

## Historical Summary

- **Split history:** Session collaboration and local memos moved to the standalone **agent-relay** plugin (see [`docs/migrations/2026-10-07-collaboration-split.md`](migrations/2026-10-07-collaboration-split.md)); the transitional handoff command was removed in v0.54.0.
- **v0.110.0 convergence:** `plugins/spec-guard/hooks/agent_relay_probe.py` and related cross-plugin probe scripts were retired. Spec Guard commands, hooks, and `interface.json` (`2.0`) have no runtime dependency on or probing of `agent-relay`.
