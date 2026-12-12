本仓库通过 `.agent/config.json` 启用 `spec-guard`（Claude 用 `/spec-guard:phase` / `/spec-guard:config`，Codex / AGY 用 `spec-guard-ops` skill）。
本地规则写在块外，或置于 `<!-- BEGIN:spec-guard-local -->` … `<!-- END:spec-guard-local -->` 之间。
