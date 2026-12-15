#!/usr/bin/env bash
# The legacy tracker bridge must be removed from the shipped plugin, not merely
# hidden from a phase suggestion.
set -u

if [ "${1:-}" != "" ]; then
  ROOT="$(cd "$1" && pwd)" || { echo "cannot resolve root: $1" >&2; exit 2; }
else
  ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
PLUGIN="$ROOT/plugins/spec-guard"
FAIL=0

missing() {
  if [ -e "$PLUGIN/$1" ]; then
    printf '  ❌ retired surface still shipped: %s\n' "$1"
    FAIL=$((FAIL + 1))
  else
    printf '  ✅ retired surface absent: %s\n' "$1"
  fi
}

absent_from() {
  local needle="$1"
  shift
  local hits rc
  hits="$(grep -rnE --exclude=test-retire-legacy-tracker-bridge.sh "$needle" "$@" 2>&1)"
  rc=$?
  if [ "$rc" -eq 1 ]; then
    printf '  ✅ active shipped surface has no %s reference\n' "$needle"
  elif [ "$rc" -eq 0 ]; then
    printf '  ❌ active shipped surface still references %s\n%s\n' "$needle" "$hits"
    FAIL=$((FAIL + 1))
  else
    printf '  ❌ cannot scan for %s (grep exit %s)\n%s\n' "$needle" "$rc" "$hits"
    FAIL=$((FAIL + 1))
  fi
}

echo '═══ legacy tracker bridge retirement ═══'
for path in \
  skills/spec-github-bridge \
  skills/spec-gitlab-bridge \
  commands/sync-map.md \
  commands/next.md \
  commands/deliver.md \
  commands/bind-workspace.md \
  hooks/gitlab-bridge.sh \
  hooks/gitlab_tracker.py \
  hooks/sync-map-gitlab.sh \
  hooks/workspace_binding.py; do
  missing "$path"
done

absent_from 'spec-github-bridge|spec-gitlab-bridge|sync-map-gitlab|gitlab-bridge\.sh|workspace_binding' \
  "$PLUGIN/commands" "$PLUGIN/skills" "$PLUGIN/templates" "$PLUGIN/hooks/hooks.json"

absent_from 'Epic issue|远端 tracker|feat/<id>' "$PLUGIN/templates"

absent_from 'spec-github-bridge`|spec-gitlab-bridge`|/sync-map' \
  "$ROOT/README.md" "$ROOT/AGENTS.md" "$ROOT/docs/design.md" "$ROOT/docs/maintainer-workflow.md"

absent_from 'spec-github-bridge|spec-gitlab-bridge|sync-map|workspace_binding|spec-guard:handoff|spec-guard handoff|session_handoff|spec-guard:collaboration' \
  "$ROOT/spec/CAPABILITY-MAP.md"

RETIRED_PATTERN='sync-map|spec-github-bridge|spec-gitlab-bridge|workspace_binding|bind-workspace|spec-guard:collaboration'
ISSUE_WRITE_PATTERN='gh issue (create|edit)|glab issue (create|update)'
STATE_FIELD_PATTERN='retired_tracker|["'"'"']tracker["'"'"'][[:space:]]*\]|get\(["'"'"']tracker["'"'"']|"tracker"[[:space:]]*:|'"'"'tracker'"'"'[[:space:]]*:|["'"'"']tracker["'"'"'][[:space:]]+in[[:space:]]'

scan_surface() {
  local pattern="$1" label="$2"
  local file lineno content rel
  while IFS= read -r file; do
    while IFS=: read -r lineno content; do
      [ -n "$lineno" ] || continue
      rel="${file#"$ROOT"/}"
      printf '  ❌ %s references %s: %s:%s\n%s\n' "$rel" "$label" "$rel" "$lineno" "    $content"
      FAIL=$((FAIL + 1))
    done < <(grep -nE "$pattern" "$file" 2>/dev/null)
  done < <(find "$PLUGIN" "$ROOT/evals" "$ROOT/scripts" -type f \
             -not -path '*/__pycache__/*' \
             -not -name 'test_*' \
             -not -name 'test-*' 2>/dev/null)
}

echo ''
echo '═══ broadened surface scan (all non-test files under plugins/spec-guard) ═══'
scan_surface "$RETIRED_PATTERN" 'retired identifier'
scan_surface "$ISSUE_WRITE_PATTERN" 'Issue-writing command'
scan_surface "$STATE_FIELD_PATTERN" 'retired state.json tracker field'

[ "$FAIL" -eq 0 ] || exit 1
printf '  ✅ legacy tracker bridge is absent from the distributed surface\n'
