#!/usr/bin/env bash
# spec-guard-ops（Codex 路由）必须能预览并执行 teardown；否则 Codex 用户没有入口做 Claude 侧
# /spec-guard:teardown-convention 能做的事（R4 前半）。能力历史两侧入口一致（决定 D16）：
# Codex history 节与 Claude /spec-guard:history-integrity 都只给 verify 与迁移预览，
# 不给 audit、correct，也不给 import --confirm。
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL="$REPO_ROOT/plugins/spec-guard/skills/spec-guard-ops/SKILL.md"

[ -f "$SKILL" ] || { echo "missing $SKILL" >&2; exit 1; }

TEARDOWN_SECTION="$(awk '/^## teardown$/{flag=1; next} /^## /{flag=0} flag' "$SKILL")"
[ -n "$TEARDOWN_SECTION" ] || {
  echo "spec-guard-ops lacks a teardown section" >&2
  exit 1
}
grep -Fq 'hooks/teardown-convention.sh' <<<"$TEARDOWN_SECTION" || {
  echo "teardown section does not invoke hooks/teardown-convention.sh" >&2
  exit 1
}
grep -Fq -- '--dry-run' <<<"$TEARDOWN_SECTION" || {
  echo "teardown section lacks a --dry-run preview step" >&2
  exit 1
}
grep -Fq '确认' <<<"$TEARDOWN_SECTION" || {
  echo "teardown section does not require explicit user confirmation before the real run" >&2
  exit 1
}

HISTORY_SECTION="$(awk '/^## history$/{flag=1; next} /^## /{flag=0} flag' "$SKILL")"
[ -n "$HISTORY_SECTION" ] || {
  echo "spec-guard-ops lacks a history section" >&2
  exit 1
}
COMMAND="$REPO_ROOT/plugins/spec-guard/commands/history-integrity.md"
[ -f "$COMMAND" ] || { echo "missing $COMMAND" >&2; exit 1; }
for entry in "Codex history section:$HISTORY_SECTION" "Claude history-integrity:$(cat "$COMMAND")"; do
  label="${entry%%:*}"
  text="${entry#*:}"
  for wanted in 'hooks/verify-history.sh' 'history-migration.py" preview'; do
    grep -Fq "$wanted" <<<"$text" || {
      echo "$label does not offer $wanted" >&2
      exit 1
    }
  done
  for removed in 'capability-history.py" audit' 'correct --confirm' 'import --confirm'; do
    if grep -Fq "$removed" <<<"$text"; then
      echo "$label still offers $removed" >&2
      exit 1
    fi
  done
done

# 验证 skill 给出的 teardown 命令行与预期固定参数完全一致，并用确定性参数阵列执行（不把 Markdown 交给 eval）
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
ROOT="$REPO_ROOT/plugins/spec-guard"
DRY_LINE="$(awk '/teardown-convention\.sh/ && /--dry-run/ {print; exit}' <<<"$TEARDOWN_SECTION")"
REAL_LINE="$(awk '/teardown-convention\.sh/ && !/--dry-run/ {print; exit}' <<<"$TEARDOWN_SECTION")"
WANT_DRY='CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex --dry-run'
WANT_REAL='CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex'
[ "$DRY_LINE" = "$WANT_DRY" ] || {
  echo "unexpected dry-run teardown line in spec-guard-ops: $DRY_LINE" >&2
  exit 1
}
[ "$REAL_LINE" = "$WANT_REAL" ] || {
  echo "unexpected real teardown line in spec-guard-ops: $REAL_LINE" >&2
  exit 1
}

PROJECT="$WORK/pure-config-project"
mkdir -p "$PROJECT"
git -C "$PROJECT" init -q >/dev/null
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/setup-convention.sh" local --host=codex >/dev/null
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="strict", d' "$PROJECT/.agent/config.json" || {
  echo "test fixture: setup-convention.sh did not write workflow=strict" >&2
  exit 1
}
cp "$PROJECT/.agent/config.json" "$WORK/pure-cfg-before"
cp "$PROJECT/.agent/state.json" "$WORK/pure-state-before"
DRY_OUT="$(CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex --dry-run)" || {
  echo "skill's dry-run teardown failed on pure-config project" >&2
  exit 1
}
grep -Fq 'dry-run' <<<"$DRY_OUT" || {
  echo "dry-run did not produce dry-run output: $DRY_OUT" >&2
  exit 1
}
cmp -s "$PROJECT/.agent/config.json" "$WORK/pure-cfg-before" && cmp -s "$PROJECT/.agent/state.json" "$WORK/pure-state-before" || {
  echo "dry-run must not modify pure-config config.json or state.json" >&2
  exit 1
}
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex >/dev/null || {
  echo "skill's real teardown failed on pure-config project" >&2
  exit 1
}
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$PROJECT/.agent/config.json" || {
  echo "real teardown did not set workflow=off on pure-config project" >&2
  exit 1
}

# 真实回环 B：历史 AGENTS.md 声明块项目，确认移除声明块
PROJECT="$WORK/legacy-project"
mkdir -p "$PROJECT/.agent"
git -C "$PROJECT" init -q >/dev/null
printf '%s\n' '{"activeModule":""}' > "$PROJECT/.agent/state.json"
{
  printf '%s\n\n' '<!-- BEGIN:spec-guard-codex-convention -->'
  cat "$ROOT/templates/codex-block-local.md"
  printf '\n%s\n' '<!-- END:spec-guard-codex-convention -->'
} > "$PROJECT/AGENTS.md"
DRY_OUT="$(CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex --dry-run)" || {
  echo "skill's dry-run teardown invocation failed against a legacy Codex project" >&2
  exit 1
}
grep -Fq 'dry-run' <<<"$DRY_OUT" || {
  echo "dry-run invocation did not produce dry-run output: $DRY_OUT" >&2
  exit 1
}
grep -Fq 'BEGIN:spec-guard-codex-convention' "$PROJECT/AGENTS.md" || {
  echo "dry-run must not modify AGENTS.md" >&2
  exit 1
}
CLAUDE_PROJECT_DIR="$PROJECT" /bin/bash "$ROOT/hooks/teardown-convention.sh" --host=codex >/dev/null || {
  echo "skill's real teardown invocation failed against a legacy Codex project" >&2
  exit 1
}
if grep -Fq 'BEGIN:spec-guard-codex-convention' "$PROJECT/AGENTS.md"; then
  echo "real teardown invocation did not remove the AGENTS.md convention block" >&2
  exit 1
fi

echo 'Codex spec-guard-ops teardown/history route regression passed'
