#!/usr/bin/env bash
# setup-convention / teardown-convention 的回归：它们是插件里唯二写用户文件的操作，
# teardown 还是唯一的破坏性操作。每个用例都核对退出码、文件字节与目录状态。
set -euo pipefail

HOOKDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../plugins/spec-guard/hooks" && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
PASS=0
TEMPLATES="$HOOKDIR/../templates"
BEGIN='<!-- BEGIN:agent-skills-convention -->'
END='<!-- END:agent-skills-convention -->'

fail() { echo "  ❌ $1" >&2; exit 1; }
ok() { echo "  ✅ $1"; PASS=$((PASS + 1)); }

project() {  # $1=名字；新建一个 git 项目并设为 $P
  P="$WORK/$1"
  mkdir -p "$P"
  git -C "$P" init -q
}

run() {  # $1=脚本 其余=参数；在 $P 中运行，返回退出码，输出存到 $OUT
  local script="$1"; shift
  set +e
  OUT="$(CLAUDE_PROJECT_DIR="$P" /bin/bash "$HOOKDIR/$script" "$@" </dev/null 2>&1)"
  RC=$?
  set -e
}

snapshot() {  # 目录树与文件内容的指纹，用来证明“什么都没改”
  (cd "$P" && find . -path ./.git -prune -o -print | LC_ALL=C sort && \
    find . -path ./.git -prune -o -type f -print | LC_ALL=C sort | while read -r f; do cksum "$f"; done)
}

markers() { grep -Ec "^[[:space:]]*($BEGIN|$END)[[:space:]]*$" "$1" || true; }

# D17：派活规则段已退役。$1=文件 $2=END 标记 $3=规则模板：照旧版 setup --dispatch 的样子，把规则段插到块尾。
add_retired_rule() { python3 - "$@" <<'PY'
import sys
path, end, rule = sys.argv[1:4]
lines = [l for l in open(rule, encoding="utf-8").read().splitlines() if not l.startswith("<!-- spec-guard: retired")]
text = open(path, encoding="utf-8").read()
text = text.replace("\n" + end, "\n" + "\n".join(lines) + "\n\n" + end, 1)
open(path, "w", encoding="utf-8").write(text)
PY
}

# 安装历史声明块夹具（claude 或 codex），用于保留对 --replace、本地段与历史 teardown 的全量兼容回归
install_legacy_block() {  # [$1=claude|codex]
  local side="${1:-claude}" target begin end tpl
  if [ "$side" = codex ]; then
    target="$P/AGENTS.md"; begin='<!-- BEGIN:spec-guard-codex-convention -->'; end='<!-- END:spec-guard-codex-convention -->'; tpl="$TEMPLATES/codex-block-local.md"
  else
    target="$P/CLAUDE.md"; begin='<!-- BEGIN:agent-skills-convention -->'; end='<!-- END:agent-skills-convention -->'; tpl="$TEMPLATES/claude-block-local.md"
  fi
  mkdir -p "$P/spec" "$P/tasks" "$P/.agent"
  [ -f "$P/.agent/state.json" ] || printf '%s\n' '{"activeModule":""}' > "$P/.agent/state.json"
  [ -f "$target" ] && printf '\n' >> "$target"
  { printf '%s\n' "$begin"; python3 -B "$HOOKDIR/managed-block.py" compose "$tpl"; printf '%s\n' "$end"; } >> "$target"
  RC=0
}

# ── setup v2（默认纯配置零 .md + --lite + --with-md） ──
project dry
printf '# Mine\n' > "$P/CLAUDE.md"
before="$(snapshot)"
run setup-convention.sh local --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -F 'workflow=strict' >/dev/null <<<"$OUT" || fail "dry-run 不应改动任何文件
$OUT"
ok "dry-run 只预览"

project fresh-v2
printf '# Mine\n' > "$P/CLAUDE.md"
cp "$P/CLAUDE.md" "$WORK/claude-untouched"
run setup-convention.sh local
[ "$RC" -eq 0 ] || fail "首次 v2 setup 失败
$OUT"
[ -d "$P/spec" ] && [ -d "$P/tasks" ] && [ -f "$P/.agent/state.json" ] && [ -f "$P/.agent/config.json" ] || fail "v2 setup 没有建好约定目录与配置"
[ ! -e "$P/spec/CAPABILITY-MAP.md" ] || fail "v2 默认 setup 不应预拷贝空白 spec/CAPABILITY-MAP.md"
[ ! -e "$P/AGENTS.md" ] && cmp -s "$P/CLAUDE.md" "$WORK/claude-untouched" || fail "v2 默认 setup 不应改动 CLAUDE.md 或创建 AGENTS.md"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d=={"version":1,"workflow":"strict"}, d' "$P/.agent/config.json" \
  || fail "v2 setup 写下的 config.json 应为 {version:1, workflow:strict}"
grep -F 'IDLE' >/dev/null <<<"$(CLAUDE_PROJECT_DIR="$P" /bin/bash "$HOOKDIR/phase-guard.sh" </dev/null)" || fail "v2 setup 后 hook 未激活（预期 IDLE）"
ok "v2 默认 setup 零 .md 写入、不预建空白能力图、hook 从 IDLE 激活"
for phrase in 'Review cadence:' '`separate` (default)' '`combined`' 'one approval' '/spec-guard:config (Codex: spec-guard-ops config)' 'artifact language'; do
  grep -F -- "$phrase" >/dev/null <<<"$OUT" || fail "setup 完成时的输出应说明批准节奏，缺少「${phrase}」
$OUT"
done
ok "setup 完成时说明批准节奏的两种取值"

[ "$(cat "$P/.agent/state.json")" = '{"activeModule":""}' ] \
  || fail "setup 写下的 state.json 应恰为 {\"activeModule\":\"\"}，实际: $(cat "$P/.agent/state.json")"
ok "setup 写下的 state.json 只含 activeModule"

before="$(snapshot)"
run setup-convention.sh local
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -F 'already sets workflow=strict' >/dev/null <<<"$OUT" || fail "重复 v2 setup 应幂等跳过且零修改
$OUT"
ok "重复 v2 setup 幂等"

project fresh-lite
run setup-convention.sh local --lite
[ "$RC" -eq 0 ] || fail "--lite setup 失败: $OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="lite", d' "$P/.agent/config.json" \
  || fail "--lite 应写入 workflow=lite"
ok "--lite 写入 workflow=lite"

project fresh-with-md
printf '# Agents   \n' > "$P/AGENTS.md"
chmod 644 "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/with-md-orig"
run setup-convention.sh local --with-md
[ "$RC" -eq 0 ] || fail "--with-md 安装失败: $OUT"
python3 -B - "$P/AGENTS.md" "$WORK/with-md-orig" <<'PY' || fail "--with-md 应写入 <=5 行且包含完整指针与唯一有序标记，并逐字节保留原文"
import os, sys
from pathlib import Path
raw = Path(sys.argv[1]).read_bytes()
orig = Path(sys.argv[2]).read_bytes()
lines = raw.decode("utf-8").splitlines(keepends=True)
begins = [i for i, l in enumerate(lines) if l.strip() == "<!-- BEGIN:spec-guard -->"]
ends = [i for i, l in enumerate(lines) if l.strip() == "<!-- END:spec-guard -->"]
assert len(begins) == 1 and len(ends) == 1 and begins[0] < ends[0], (begins, ends)
block = lines[begins[0] : ends[0] + 1]
assert len(block) == 4, f"expected 4 lines, got {len(block)}: {block}"
block_str = "".join(block)
for needle in (".agent/config.json", "spec-guard-ops", "spec-guard-local"):
    assert needle in block_str, f"missing {needle} in thin pointer"
outside_before = "".join(lines[: begins[0]]).encode("utf-8")
assert outside_before == orig + b"\n", (outside_before, orig)
assert lines[ends[0] + 1 :] == []
assert (os.stat(sys.argv[1]).st_mode & 0o777) == 0o644
PY
# Ensure no-trailing-LF input also produces exact valid block without corrupting original line
project fresh-with-md-no-nl
printf '# AgentsNoNL' > "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/with-md-nonl-orig"
run setup-convention.sh local --with-md
[ "$RC" -eq 0 ] || fail "无末尾换行时 --with-md 安装失败: $OUT"
python3 -B - "$P/AGENTS.md" "$WORK/with-md-nonl-orig" <<'PY' || fail "无末尾换行时 --with-md 应保持原文且写入 <=5 行受管块与完整指针"
import sys
from pathlib import Path
raw = Path(sys.argv[1]).read_bytes()
orig = Path(sys.argv[2]).read_bytes()
lines = raw.decode("utf-8").splitlines(keepends=True)
begins = [i for i, l in enumerate(lines) if l.strip() == "<!-- BEGIN:spec-guard -->"]
ends = [i for i, l in enumerate(lines) if l.strip() == "<!-- END:spec-guard -->"]
assert len(begins) == 1 and len(ends) == 1 and begins[0] < ends[0] and (ends[0] - begins[0] + 1) == 4
block_str = "".join(lines[begins[0] : ends[0] + 1])
for needle in (".agent/config.json", "spec-guard-ops", "spec-guard-local"):
    assert needle in block_str, f"missing {needle} in thin pointer"
assert "".join(lines[: begins[0]]).encode("utf-8") == orig + b"\n\n"
assert lines[ends[0] + 1 :] == []
PY
run teardown-convention.sh
[ "$RC" -eq 0 ] && python3 -B -c 'import sys; from pathlib import Path; b=Path(sys.argv[1]).read_bytes(); assert b == b"# AgentsNoNL\n", repr(b)' "$P/AGENTS.md" \
  || fail "无末尾换行文件 teardown 应移除分隔空行并保留标准化换行正文"
project fresh-with-md
before="$(snapshot)"
run setup-convention.sh local --with-md
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -F 'already has the spec-guard pointer block' >/dev/null <<<"$OUT" || fail "重复 --with-md 应幂等跳过且零修改
$OUT"
run teardown-convention.sh
[ "$RC" -eq 0 ] && cmp -s "$P/AGENTS.md" "$WORK/with-md-orig" || fail "teardown 应移除瘦指针并逐字节还原 AGENTS.md
$OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$P/.agent/config.json" \
  || fail "teardown 后 workflow 应为 off"
[ -f "$P/.agent/state.json" ] || fail "纯配置 teardown 应保留 state.json 原名"
ok "--with-md 瘦指针安装与 teardown 往返"

project local-blank-start
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
python3 -B - "$P/CLAUDE.md" <<'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
old = "<!-- END:agent-skills-convention -->"
local_sec = "\n<!-- BEGIN:spec-guard-local -->\n\nkeep-leading-blank\n<!-- END:spec-guard-local -->\n"
assert old in text
Path(sys.argv[1]).write_text(text.replace(old, local_sec + old, 1), encoding="utf-8")
PY
run teardown-convention.sh --accept-removals
[ "$RC" -eq 0 ] && python3 -B -c 'import sys; from pathlib import Path; b=Path(sys.argv[1]).read_bytes(); assert b == b"# Mine\n\n\nkeep-leading-blank\n", repr(b)' "$P/CLAUDE.md" \
  || fail "本地段以空行开头时 teardown 必须逐字节保留本地段前导空行"
ok "本地段首行为空行时 teardown 逐字节保留"

project pure-config-roundtrip
run setup-convention.sh local
touch "$P/spec/CAPABILITY-MAP.md" "$P/spec/alpha.md"
mkdir -p "$P/tasks/alpha"
printf 'plan\n' > "$P/tasks/alpha/plan.md"
printf '%s\n' '{"activeModule":"alpha"}' > "$P/.agent/state.json"
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] || fail "纯配置 teardown --dry-run 不应改动任何文件
$OUT"
run teardown-convention.sh
[ "$RC" -eq 0 ] || fail "纯配置 teardown 失败
$OUT"
[ -f "$P/.agent/state.json" ] && [ ! -e "$P/.agent/state.json.disabled" ] || fail "纯配置 teardown 应保留 state.json 而不是改名"
[ -f "$P/spec/alpha.md" ] && [ -f "$P/tasks/alpha/plan.md" ] && [ -f "$P/spec/CAPABILITY-MAP.md" ] || fail "纯配置 teardown 不应删除 spec 与 tasks"
[ -z "$(CLAUDE_PROJECT_DIR="$P" /bin/bash "$HOOKDIR/phase-guard.sh" </dev/null)" ] || fail "纯配置 teardown 后 hook 应静默"
grep -F '已验证：hook 不再注入任何内容' >/dev/null <<<"$OUT" || fail "纯配置 teardown 应核对 hook 已停止"
run teardown-convention.sh
[ "$RC" -eq 2 ] || fail "已 off 的纯配置项目再次 teardown 应退出 2（实际 ${RC}）"
run setup-convention.sh local
[ "$RC" -eq 0 ] && grep -F '"activeModule":"alpha"' "$P/.agent/state.json" >/dev/null || fail "重新 setup 应保留原 activeModule
$OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="strict", d' "$P/.agent/config.json" \
  || fail "重新 setup 应恢复 workflow=strict"
ok "纯配置 setup → teardown(workflow=off) → 重新 setup 完整闭环"

project v2-refusals
mkdir -p "$P/.agent"
printf '{broken' > "$P/.agent/config.json"
before="$(snapshot)"
run setup-convention.sh local
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "config.json 损坏时 setup 应拒绝且不改文件"

project v2-mutual-exclusion
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
printf '{"version": 1, "workflow": "strict"}\n' > "$P/.agent/config.json"
before="$(snapshot)"
for bad_combo in "--replace --with-md" "--replace --lite"; do
  run setup-convention.sh local $bad_combo
  [ "$RC" -eq 2 ] && [ "$(snapshot)" = "$before" ] && grep -F 'cannot be combined' >/dev/null <<<"$OUT" \
    || fail "${bad_combo} 在正常配置项目下应报参数互斥（退出 2，实际 ${RC}）且零修改: $OUT"
done

project spec-file-conflict
printf 'not-a-dir\n' > "$P/spec"
before="$(snapshot)"
run setup-convention.sh local --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail "spec 被普通文件占用时 --dry-run 也应预先拒绝且零修改: $OUT"
run setup-convention.sh local
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ -f "$P/spec" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail "spec 被普通文件占用时 setup 应拒绝且不写 .agent/config.json: $OUT"
project with-md-symlink
printf 'outside\n' > "$WORK/outside.md"
cp "$WORK/outside.md" "$WORK/with-md-outside-orig"
ln -s "$WORK/outside.md" "$P/AGENTS.md"
before="$(snapshot)"
run setup-convention.sh local --with-md
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && cmp -s "$WORK/outside.md" "$WORK/with-md-outside-orig" \
  && [ -L "$P/AGENTS.md" ] && [ "$(readlink "$P/AGENTS.md")" = "$WORK/outside.md" ] \
  && [ ! -e "$P/.agent/config.json" ] || fail "AGENTS.md 为符号链接时 --with-md 应拒绝且零写入"
project legacy-teardown-disabled-conflict
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
cp "$P/CLAUDE.md" "$WORK/conflict-claude"
printf '%s\n' '{"activeModule":"old"}' > "$P/.agent/state.json.disabled"
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "并存 state.json.disabled 时 teardown --dry-run 也应拒绝且零改动"
run teardown-convention.sh
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && cmp -s "$P/CLAUDE.md" "$WORK/conflict-claude" \
  && grep -F '"old"' "$P/.agent/state.json.disabled" >/dev/null || fail "并存 state.json.disabled 时 teardown 应拒绝并零改动"
project setup-state-dir-conflict
mkdir -p "$P/.agent/state.json"
before="$(snapshot)"
run setup-convention.sh local
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail ".agent/state.json 被目录占用时 setup 应前置拒绝且不写 config"
project teardown-with-existing-link
TARGET_LINK="$WORK/linked-target-proj"
mkdir -p "$TARGET_LINK/.agent"
git -C "$TARGET_LINK" init -q
CLAUDE_PROJECT_DIR="$TARGET_LINK" /bin/bash "$HOOKDIR/setup-convention.sh" local >/dev/null
printf '%s\n' '{"version":1,"workflow":"strict","artifactLanguage":"zh-CN"}' > "$TARGET_LINK/.agent/config.json"
mkdir -p "$P/.agent"
printf '{"version":1,"project":"%s"}\n' "$TARGET_LINK" > "$P/.agent/spec-guard-link.json"
run setup-convention.sh local
[ "$RC" -eq 0 ] || fail "含指向的目录自身 setup 失败: $OUT"
run teardown-convention.sh --keep-state --dry-run
[ "$RC" -eq 0 ] && grep -F 'workflow=strict' >/dev/null <<<"$OUT" || fail "纯配置项目 --keep-state --dry-run 应成功说明保留: $OUT"
run teardown-convention.sh --keep-state
[ "$RC" -eq 0 ] && grep -F '纯配置模式启用' >/dev/null <<<"$OUT" || fail "纯配置项目 --keep-state 不应误报未启用（实际 ${RC}）: $OUT"
run teardown-convention.sh
[ "$RC" -eq 0 ] && grep -F '本目录自身约定已停用' >/dev/null <<<"$OUT" \
  && ! grep -F '不再注入任何内容' >/dev/null <<<"$OUT" \
  || fail "保留中文关联目标项目指向时 teardown 应说明指向仍生效且不误报静默: $OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$P/.agent/config.json" \
  || fail "teardown 应持久化 workflow=off 而不被关联项目回滚"
printf '{"version":1,"project":"%s"}\n' "$WORK/missing-linked-dir" > "$P/.agent/spec-guard-link.json"
run setup-convention.sh local
[ "$RC" -eq 0 ] || fail "失效指向目录自身 setup 失败: $OUT"
run teardown-convention.sh
[ "$RC" -eq 0 ] || fail "失效指向存在时 teardown 自身约定不应回滚: $OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$P/.agent/config.json" \
  || fail "失效指向存在时 teardown 仍应持久化 workflow=off"
ok "损坏 config、参数冲突、--with-md 软链、state 冲突、--keep-state 纯配置与中文指向 teardown 均安全通过"

project fresh-legacy-default
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
cp "$P/CLAUDE.md" "$WORK/legacy-default-orig"
run setup-convention.sh local
[ "$RC" -eq 0 ] && cmp -s "$P/CLAUDE.md" "$WORK/legacy-default-orig" \
  || fail "已有历史声明块时普通 setup 不应改写 CLAUDE.md
$OUT"
ok "已有历史声明块时普通 setup 逐字节保留原块"

project large-existing-state
mkdir -p "$P/.agent"
python3 -B -c 'import json,sys; open(sys.argv[1],"w",encoding="utf-8").write(json.dumps({"activeModule":"","pad":"x"*70000}))' "$P/.agent/state.json"
cp "$P/.agent/state.json" "$WORK/large-state-orig"
run setup-convention.sh local --dry-run
[ "$RC" -eq 0 ] || fail "超过 64KB 的已有 state.json 在 --dry-run 时不应被拒: $OUT"
run setup-convention.sh local
[ "$RC" -eq 0 ] && cmp -s "$P/.agent/state.json" "$WORK/large-state-orig" \
  || fail "超过 64KB 的已有 state.json 在真实 setup 时应保留原文件通过: $OUT"
ok "超过 64KB 的已有 state.json 在预览与真实 setup 均原样保留"

project with-md-broken-codex-marker
printf '# Agents\n\n<!-- BEGIN:spec-guard-codex-convention -->\n' > "$P/AGENTS.md"
before="$(snapshot)"
run setup-convention.sh local --with-md --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail "AGENTS.md 仅含残缺 Codex 标记时 --with-md --dry-run 应拒绝而非跳过: $OUT"
run setup-convention.sh local --with-md
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail "AGENTS.md 仅含残缺 Codex 标记时 --with-md 真实安装应拒绝且零修改: $OUT"
ok "AGENTS.md 含残缺 Codex 旧标记时 --with-md 预览与安装均一致拒绝"

project teardown-symlink-thin-refused
mkdir -p "$P/.agent"
printf '{"version": 1, "workflow": "strict"}\n' > "$P/.agent/config.json"
{ printf '%s\n' '<!-- BEGIN:spec-guard -->'; cat "$TEMPLATES/thin-pointer.md"; printf '\n%s\n' '<!-- END:spec-guard -->'; } > "$WORK/sym-thin-outside.md"
cp "$WORK/sym-thin-outside.md" "$WORK/sym-thin-outside-orig"
ln -s "$WORK/sym-thin-outside.md" "$P/AGENTS.md"
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] \
  && cmp -s "$WORK/sym-thin-outside.md" "$WORK/sym-thin-outside-orig" \
  && [ -L "$P/AGENTS.md" ] && [ "$(readlink "$P/AGENTS.md")" = "$WORK/sym-thin-outside.md" ] \
  || fail "瘦指针为符号链接时 teardown --dry-run 应直接拒绝: $OUT"
run teardown-convention.sh
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] \
  && cmp -s "$WORK/sym-thin-outside.md" "$WORK/sym-thin-outside-orig" \
  && [ -L "$P/AGENTS.md" ] && [ "$(readlink "$P/AGENTS.md")" = "$WORK/sym-thin-outside.md" ] \
  && grep -F '"workflow": "strict"' "$P/.agent/config.json" >/dev/null \
  || fail "瘦指针为符号链接时真实 teardown 应拒绝并保留 workflow=strict 与外部文件: $OUT"
ok "瘦指针位于符号链接中时 teardown 预览与执行均拒绝且零修改"

project with-md-broken-local-section
{ printf '%s\n' '<!-- BEGIN:spec-guard -->'; cat "$TEMPLATES/thin-pointer.md"; printf '\n<!-- BEGIN:spec-guard-local -->\n<!-- END:spec-guard -->\n'; } > "$P/AGENTS.md"
before="$(snapshot)"
run setup-convention.sh local --with-md --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/.agent/config.json" ] \
  || fail "瘦指针含残缺 spec-guard-local 时 --with-md --dry-run 应拒绝: $OUT"

project teardown-symlink-state-refused
printf '# Agents\n' > "$P/AGENTS.md"
install_legacy_block codex
printf '{"activeModule":"alpha"}\n' > "$WORK/sym-state-outside.json"
cp "$WORK/sym-state-outside.json" "$WORK/sym-state-outside-orig.json"
rm -f "$P/.agent/state.json"
ln -s "$WORK/sym-state-outside.json" "$P/.agent/state.json"
before="$(snapshot)"
run teardown-convention.sh --host=codex --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && cmp -s "$WORK/sym-state-outside.json" "$WORK/sym-state-outside-orig.json" \
  && [ -L "$P/.agent/state.json" ] && [ "$(readlink "$P/.agent/state.json")" = "$WORK/sym-state-outside.json" ] \
  || fail "state.json 为符号链接时 teardown --dry-run 应拒绝且零修改: $OUT"
ok "残缺瘦指针本地段预览拒绝与 state.json 符号链接预览拒绝一致"

# ── 历史声明块 --replace 与向后兼容 ─────────────────────
project fresh
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
cp "$P/CLAUDE.md" "$WORK/installed"
run setup-convention.sh local --replace --dry-run
[ "$RC" -eq 0 ] && cmp -s "$P/CLAUDE.md" "$WORK/installed" || fail "历史块预览不应改动文件
$OUT"

python3 - "$P/CLAUDE.md" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1]); t = p.read_text(encoding="utf-8")
p.write_text(t.replace("能力图", "被手改的能力图", 1) + "\n# Tail\n", encoding="utf-8")
PY
# convention-block-local-lines：手改过的行是用户的行，删掉它要先经用户接受。
before="$(snapshot)"
run setup-convention.sh local --replace
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] && grep -F '被手改的能力图' >/dev/null <<<"$OUT" \
  && grep -F -- '--accept-removals' >/dev/null <<<"$OUT" || fail "块内有手改行时 --replace 应拒绝、列出该行且不改文件
$OUT"
ok "--replace 遇到手改行：拒绝、列出该行、不改文件"
# review-residual-fixes（C3）：会被拒时先判定再写，目录与状态文件也一个都不建。
SAVED_P="$P"
project replace-refused-fresh
cp "$SAVED_P/CLAUDE.md" "$P/CLAUDE.md"
before="$(snapshot)"
run setup-convention.sh local --replace
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] && [ ! -e "$P/spec" ] && [ ! -e "$P/tasks" ] && [ ! -e "$P/.agent" ] \
  && grep -F '被手改的能力图' >/dev/null <<<"$OUT" || fail "--replace 被拒时不应建 spec/、tasks/、.agent/
$OUT"
ok "--replace 被拒时不建目录与状态文件"
P="$SAVED_P"
run setup-convention.sh local --replace --accept-removals
[ "$RC" -eq 0 ] || fail "--replace --accept-removals 失败
$OUT"
[ "$(tail -1 "$P/CLAUDE.md")" = "# Tail" ] && ! grep -F '被手改的能力图' "$P/CLAUDE.md" >/dev/null && [ "$(markers "$P/CLAUDE.md")" -eq 2 ] || fail "--replace 应恢复模板并保留标记外内容"
ok "--replace --accept-removals 恢复模板正文，标记外内容不动"

# 本地段：块内用标记圈出的行在 --replace 后原样保留，放在新块末尾。
LB='<!-- BEGIN:spec-guard-local -->'; LE='<!-- END:spec-guard-local -->'
project local-keep
install_legacy_block claude
python3 - "$P/CLAUDE.md" "$BEGIN" "$LB" "$LE" <<'PY'
import sys
from pathlib import Path
p, begin, lb, le = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
t = p.read_text(encoding="utf-8")
t = t.replace(begin + "\n", begin + "\n" + lb + "\n- 本项目自己的规则\n" + le + "\n", 1)
p.write_text(t, encoding="utf-8")
PY
before="$(snapshot)"
run setup-convention.sh local --replace --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && ! grep -F 'will remove' >/dev/null <<<"$OUT" || fail "只有本地段时预览不应列出删除，也不应改文件
$OUT"
run setup-convention.sh local --replace
[ "$RC" -eq 0 ] || fail "只有本地段时 --replace 不需要接受
$OUT"
python3 - "$P/CLAUDE.md" "$BEGIN" "$END" "$LB" "$LE" "$TEMPLATES/claude-block-local.md" <<'PY' || fail "本地段应原样保留在新块末尾，模板正文完整"
import sys
from pathlib import Path
p, begin, end, lb, le, tpl = sys.argv[1:7]
lines = Path(p).read_text(encoding="utf-8").splitlines()
body = lines[lines.index(begin) + 1:lines.index(end)]
# convention-block-blank-lines: one blank line inside each block marker and before the local section.
assert body[-4:] == [lb, "- 本项目自己的规则", le, ""], body[-4:]
assert body[0] == "" and body[-5] == "", (body[0], body[-5])
assert body[1:-5] == Path(tpl).read_text(encoding="utf-8").splitlines(), "template part differs"
PY
ok "本地段原样保留在新块末尾，模板正文完整"

# 预览逐行列出将删除与将新增的行。
python3 - "$P/CLAUDE.md" "$END" <<'PY'
import sys
from pathlib import Path
p, end = Path(sys.argv[1]), sys.argv[2]
t = p.read_text(encoding="utf-8").replace("能力图", "被手改的能力图", 1)
p.write_text(t.replace(end, "- 一行手写规则\n" + end, 1), encoding="utf-8")
PY
before="$(snapshot)"
run setup-convention.sh local --replace --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -F 'will remove: - 一行手写规则' >/dev/null <<<"$OUT" \
  && grep -F 'will add:' >/dev/null <<<"$OUT" && ! grep -F 'will remove: - 本项目自己的规则' >/dev/null <<<"$OUT" || fail "预览应逐行列出将删除与将新增的行，不列本地段
$OUT"
ok "预览逐行列出将删除与将新增的行，本地段不在其中"

# 本地段标记无效时拒绝、不改文件。
for case in two-sections reversed unpaired; do
  project "local-$case"
  install_legacy_block claude
  python3 - "$P/CLAUDE.md" "$BEGIN" "$LB" "$LE" "$case" <<'PY'
import sys
from pathlib import Path
p, begin, lb, le, case = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
extra = {"two-sections": [lb, "a", le, lb, "b", le], "reversed": [le, "a", lb], "unpaired": [lb, "a"]}[case]
t = p.read_text(encoding="utf-8")
p.write_text(t.replace(begin + "\n", begin + "\n" + "\n".join(extra) + "\n", 1), encoding="utf-8")
PY
  before="$(snapshot)"
  run setup-convention.sh local --replace --accept-removals
  [ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "${case}：本地段标记无效应拒绝且不改文件
$OUT"
  ok "${case}：本地段标记无效时拒绝，不改文件"
done

project accept-alone
run setup-convention.sh local --accept-removals
[ "$RC" -eq 2 ] || fail "--accept-removals 不配合 --replace 应是用法错误
$OUT"
ok "--accept-removals 单独给出是用法错误"

for case in duplicate missing-end; do
  project "$case"
  if [ "$case" = duplicate ]; then
    printf '%s\n' '# Mine' "$BEGIN" 'a' "$END" "$BEGIN" 'b' "$END" > "$P/CLAUDE.md"
  else
    printf '%s\n' '# Mine' "$BEGIN" 'a' > "$P/CLAUDE.md"
  fi
  before="$(snapshot)"
  run setup-convention.sh local --replace
  [ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "${case}：无效标记应拒绝且不留下任何文件
$OUT"
  ok "${case} 标记被拒绝，没有建目录或改文件"
done

project prose
printf '%s\n' "正文提到 \`$BEGIN\` 不算声明块。" > "$P/CLAUDE.md"
run setup-convention.sh local
[ "$RC" -eq 0 ] && [ "$(markers "$P/CLAUDE.md")" -eq 0 ] && [ -f "$P/.agent/config.json" ] || fail "正文提及标记时 v2 setup 应正常激活纯配置且不动 CLAUDE.md
$OUT"
ok "正文提及标记不影响 setup"

# ── 历史块 teardown ─────────────────────────────────────
project roundtrip
printf '# Mine\n\nkeep me\n' > "$P/CLAUDE.md"
cp "$P/CLAUDE.md" "$WORK/original"
install_legacy_block claude
cp "$TEMPLATES/CAPABILITY-MAP.md" "$P/spec/CAPABILITY-MAP.md"
touch "$P/spec/alpha.md"; mkdir -p "$P/tasks/alpha"; printf 'plan\n' > "$P/tasks/alpha/plan.md"
printf '%s\n' '{"activeModule":"alpha"}' > "$P/.agent/state.json"
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] || fail "teardown --dry-run 不应改动任何文件
$OUT"
ok "teardown dry-run 只预览"

run teardown-convention.sh
[ "$RC" -eq 0 ] || fail "teardown 失败
$OUT"
cmp -s "$P/CLAUDE.md" "$WORK/original" || fail "setup→teardown 往返后 CLAUDE.md 应逐字节还原"
[ ! -e "$P/.agent/state.json" ] && [ -f "$P/.agent/state.json.disabled" ] || fail "teardown 应停用 state.json"
[ -f "$P/spec/alpha.md" ] && [ -f "$P/tasks/alpha/plan.md" ] && [ -f "$P/spec/CAPABILITY-MAP.md" ] || fail "teardown 不应删除用户的 spec 与 tasks"
[ -z "$(CLAUDE_PROJECT_DIR="$P" /bin/bash "$HOOKDIR/phase-guard.sh" </dev/null)" ] || fail "teardown 后 hook 应静默"
grep -F '已验证：hook 不再注入任何内容' >/dev/null <<<"$OUT" || fail "teardown 应实际核对 hook 已停止"
ok "teardown 逐字节还原声明块外内容，保留用户产物，hook 静默"

run teardown-convention.sh
[ "$RC" -eq 2 ] || fail "未启用的项目 teardown 应退出 2（实际 ${RC}）"
ok "未启用的项目 teardown 什么都不做"

before="$(snapshot)"
run setup-convention.sh local --dry-run
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] && grep -F 'state.json.disabled' >/dev/null <<<"$OUT" || fail "停用状态存在时 dry-run 应明确拒绝且不写入\n$OUT"
run setup-convention.sh local
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "重新 setup 不得新建空 state 覆盖停用上下文\n$OUT"
mv "$P/.agent/state.json.disabled" "$P/.agent/state.json"
run setup-convention.sh local
[ "$RC" -eq 0 ] && grep -F '"activeModule":"alpha"' "$P/.agent/state.json" >/dev/null && [ ! -e "$P/.agent/state.json.disabled" ] || fail "显式恢复后 setup 应保留原活动模块\n$OUT"
ok "停用状态阻止静默重建，显式恢复后上下文不变"

project state-conflict
mkdir -p "$P/.agent"
printf '%s\n' '{"activeModule":""}' > "$P/.agent/state.json"
printf '%s\n' '{"activeModule":"alpha"}' > "$P/.agent/state.json.disabled"
before="$(snapshot)"
run setup-convention.sh local
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "活动和停用状态并存时应拒绝且不写入\n$OUT"
ok "并存状态要求人工处理，不选择任一副本"

project keep
install_legacy_block claude
run teardown-convention.sh --keep-state
[ "$RC" -eq 0 ] && [ -f "$P/.agent/state.json" ] && [ "$(markers "$P/CLAUDE.md")" -eq 0 ] || fail "--keep-state 应移除声明块但保留 state
$OUT"
ok "--keep-state 保留 state.json"

project bad-teardown
install_legacy_block claude
printf '%s\n' "$BEGIN" 'dup' "$END" >> "$P/CLAUDE.md"
before="$(snapshot)"
run teardown-convention.sh
[ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "重复标记时 teardown 应拒绝且不停用 state
$OUT"
ok "重复标记时 teardown 拒绝，state 保持原样"

project prose-teardown
mkdir -p "$P/.agent"
printf '%s\n' '{"activeModule":""}' > "$P/.agent/state.json"
printf '%s\n' "正文提到 \`$BEGIN\` 不算声明块。" > "$P/CLAUDE.md"
cp "$P/CLAUDE.md" "$WORK/prose-original"
run teardown-convention.sh
[ "$RC" -eq 0 ] && cmp -s "$P/CLAUDE.md" "$WORK/prose-original" && [ -f "$P/.agent/state.json.disabled" ] || fail "正文提及标记时 teardown 应只停用 state
$OUT"
ok "正文提及标记不影响 teardown"

project codex
printf '# Agents\n' > "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/agents-original"
install_legacy_block codex
[ -f "$P/AGENTS.md" ] && grep -Fx '<!-- BEGIN:spec-guard-codex-convention -->' "$P/AGENTS.md" >/dev/null || fail "Codex 夹具应写入 AGENTS.md"
run teardown-convention.sh --host=codex
[ "$RC" -eq 0 ] && cmp -s "$P/AGENTS.md" "$WORK/agents-original" || fail "Codex 往返后 AGENTS.md 应逐字节还原
$OUT"
ok "Codex 主机的 setup 与 teardown 往返"

# teardown-local-section：本地段的内容留在原位置；其余手写行要 --accept-removals。
add_local() {  # $1=文件 $2=END 标记 其余=本地段里的行
  local file="$1" end="$2"; shift 2
  python3 - "$file" "$end" "$@" <<'PY'
import sys
path, end, rows = sys.argv[1], sys.argv[2], sys.argv[3:]
text = open(path, encoding="utf-8").read()
local = "<!-- BEGIN:spec-guard-local -->\n" + "".join(r + "\n" for r in rows) + "<!-- END:spec-guard-local -->\n"
open(path, "w", encoding="utf-8").write(text.replace(end, local + end, 1))
PY
}
add_hand() {  # $1=文件 $2=BEGIN 标记 $3=手写行：放在块正文第一行
  python3 - "$1" "$2" "$3" <<'PY'
import sys
path, begin, row = sys.argv[1:4]
text = open(path, encoding="utf-8").read()
open(path, "w", encoding="utf-8").write(text.replace(begin + "\n", begin + "\n" + row + "\n", 1))
PY
}

project teardown-local
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
add_local "$P/CLAUDE.md" "$END" '- 本地规则一' '- 本地规则二'
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] || fail "本地段 teardown 预览应成功且不改文件
$OUT"
grep -F 'keeps the local section in place (2 lines)' >/dev/null <<<"$OUT" || fail "预览应说明本地段 2 行留在原位置
$OUT"
grep -F 'needs --accept-removals' >/dev/null <<<"$OUT" && fail "只有本地段时预览不应要求 --accept-removals
$OUT"
run teardown-convention.sh
[ "$RC" -eq 0 ] || fail "只有本地段时 teardown 不需要 --accept-removals
$OUT"
[ "$(cat "$P/CLAUDE.md")" = "$(printf '# Mine\n\n- 本地规则一\n- 本地规则二')" ] || fail "本地段内容应留在块原位置、标记去掉，实际:
$(cat "$P/CLAUDE.md")"
[ -f "$P/.agent/state.json.disabled" ] || fail "本地段 teardown 仍应停用 state.json"
grep -F '2' >/dev/null <<<"$(grep -F '本地段' <<<"$OUT")" || fail "完成提示应说明本地段留在原位置的行数
$OUT"
ok "teardown 把本地段内容留在原位置，去掉本地段标记"

project teardown-hand
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
add_local "$P/CLAUDE.md" "$END" '- 本地规则'
add_hand "$P/CLAUDE.md" "$BEGIN" '- 一行手写规则'
before="$(snapshot)"
run teardown-convention.sh --dry-run
[ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] || fail "有手写行时 teardown 预览也不改文件
$OUT"
grep -F 'will remove: - 一行手写规则   [needs --accept-removals]' >/dev/null <<<"$OUT" || fail "预览应逐行列出需接受的手写行
$OUT"
grep -F 'will remove: - 本地规则' >/dev/null <<<"$OUT" && fail "预览不应把本地段的行列为删除
$OUT"
run teardown-convention.sh
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] || fail "有手写行时 teardown 不带参数应退出 1，指令文件与 state 都不变（实际 ${RC}）
$OUT"
grep -F -- '- 一行手写规则' >/dev/null <<<"$OUT" && grep -F -- '--accept-removals' >/dev/null <<<"$OUT" || fail "拒绝时应列出手写行并提示 --accept-removals
$OUT"
run teardown-convention.sh --accept-removals
[ "$RC" -eq 0 ] && [ "$(cat "$P/CLAUDE.md")" = "$(printf '# Mine\n\n- 本地规则')" ] && [ -f "$P/.agent/state.json.disabled" ] \
  || fail "带 --accept-removals 后应移除手写行、保留本地段内容并停用 state
$OUT
$(cat "$P/CLAUDE.md")"
ok "teardown 遇到手写行先拒绝，--accept-removals 后移除"

for case in two reversed unpaired; do
  project "teardown-local-$case"
  printf '# Mine\n' > "$P/CLAUDE.md"
  install_legacy_block claude
  case "$case" in
    two) add_local "$P/CLAUDE.md" "$END" '- a'; add_local "$P/CLAUDE.md" "$END" '- b' ;;
    reversed) python3 - "$P/CLAUDE.md" "$END" <<'PY'
import sys
p, end = sys.argv[1:3]
t = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(t.replace(end, "<!-- END:spec-guard-local -->\n- a\n<!-- BEGIN:spec-guard-local -->\n" + end, 1))
PY
    ;;
    unpaired) python3 - "$P/CLAUDE.md" "$END" <<'PY'
import sys
p, end = sys.argv[1:3]
t = open(p, encoding="utf-8").read()
open(p, "w", encoding="utf-8").write(t.replace(end, "<!-- BEGIN:spec-guard-local -->\n- a\n" + end, 1))
PY
    ;;
  esac
  before="$(snapshot)"
  run teardown-convention.sh --accept-removals
  [ "$RC" -ne 0 ] && [ "$(snapshot)" = "$before" ] || fail "本地段标记损坏（${case}）时 teardown 应拒绝且不改任何文件
$OUT"
done
ok "本地段标记损坏时 teardown 拒绝，state 保持原样"

project teardown-accept-noblock
mkdir -p "$P/.agent"
printf '%s\n' '{"activeModule":""}' > "$P/.agent/state.json"
before="$(snapshot)"
run teardown-convention.sh --accept-removals
[ "$RC" -eq 2 ] && [ "$(snapshot)" = "$before" ] || fail "没有约定块时 --accept-removals 应是用法错误（退出 2，实际 ${RC}）
$OUT"
ok "没有约定块时 --accept-removals 退出 2"

project teardown-dispatch
printf '# Mine\n' > "$P/CLAUDE.md"
cp "$P/CLAUDE.md" "$WORK/dispatch-original"
install_legacy_block claude
add_retired_rule "$P/CLAUDE.md" "$END" "$TEMPLATES/claude-dispatch-rule.md"
run teardown-convention.sh
[ "$RC" -eq 0 ] && cmp -s "$P/CLAUDE.md" "$WORK/dispatch-original" || fail "只有派活规则段时 teardown 不需要接受，且逐字节还原
$OUT"
ok "派活规则段属于已知行，teardown 不需要接受"

project teardown-codex-local
printf '# Agents\n' > "$P/AGENTS.md"
install_legacy_block codex
add_local "$P/AGENTS.md" '<!-- END:spec-guard-codex-convention -->' '- codex 本地规则'
add_hand "$P/AGENTS.md" '<!-- BEGIN:spec-guard-codex-convention -->' '- codex 手写'
before="$(snapshot)"
run teardown-convention.sh --host=codex
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] || fail "Codex：有手写行时 teardown 应拒绝且不改文件
$OUT"
run teardown-convention.sh --host=codex --accept-removals
[ "$RC" -eq 0 ] && [ "$(cat "$P/AGENTS.md")" = "$(printf '# Agents\n\n- codex 本地规则')" ] || fail "Codex：接受后应只留下本地段内容
$OUT
$(cat "$P/AGENTS.md")"
ok "Codex 主机的 teardown 同样保留本地段、拒绝手写行"

# 删掉声明块后仍只凭 state.json 的 activeModule 激活：激活信号不因删除 tracker 字段而减少。
# 放在最后，避免改写 $P 影响前面依赖同一个项目的用例。
project signal-only
install_legacy_block claude
touch "$P/spec/CAPABILITY-MAP.md"
rm -f "$P/CLAUDE.md"
grep -F 'MAP_ONLY' >/dev/null <<<"$(CLAUDE_PROJECT_DIR="$P" /bin/bash "$HOOKDIR/phase-guard.sh" </dev/null)" \
  || fail "没有声明块时，仅凭 state.json 的 activeModule 应仍然激活"
ok "仅凭 activeModule 激活，不依赖声明块"

# ── build-task-dispatch 规则段已退役（D17）──────────────
DISPATCH_MARKER='<!-- spec-guard: build-task-dispatch -->'
RETIRED_LINE='  • retired build-task-dispatch rule section will be removed'
for host in claude codex; do
  tpl="$TEMPLATES/${host}-dispatch-rule.md"
  [ -f "$tpl" ] || fail "规则段模板 ${host}-dispatch-rule.md 应保留（只供识别旧声明块）"
  grep -F 'retired' <<<"$(head -n 1 "$tpl")" >/dev/null || fail "${host} 规则段模板首行应注明已退役"
  [ "$(grep -Fxc "$DISPATCH_MARKER" "$tpl")" -eq 1 ] || fail "${host} 规则段模板应仍含旧开关标记，供识别旧块"
done
ok "规则段模板保留且注明已退役"

# $1=文件 $2=BEGIN $3=END：输出两条标记之间的正文（不含标记行）
block_body() { awk -v b="$2" -v e="$3" '{s=$0; gsub(/^[ \t\r]+|[ \t\r]+$/, "", s)} s==e{inb=0} inb{print} s==b{inb=1}' "$1"; }
host_run() { run setup-convention.sh local ${HOSTARG:+"$HOSTARG"} "$@"; }
host_legacy_seed() { if [ "${HT:-}" = "AGENTS.md" ]; then install_legacy_block codex; else install_legacy_block claude; fi; }
# $1=期望内容文件（模板按序拼接）：块的非空行与它的非空行逐字相同，且块按标准写法排空行。
block_is() { block_body "$P/$HT" "$HB" "$HE" > "$WORK/actual-body"; blank_lines_ok "$P/$HT" "$HB" "$HE" \
  && python3 -c 'import sys; t=lambda f: [l for l in open(f, encoding="utf-8").read().splitlines() if l.strip()]; sys.exit(t(sys.argv[1]) != t(sys.argv[2]))' \
     "$WORK/actual-body" "$1"; }
# convention-block-blank-lines：$1=文件 $2=BEGIN $3=END。块标记与本地段标记前后各恰好一个空行
# （文件开头与末尾除外；本地段只查外侧），标记前不留两个空行。
blank_lines_ok() { python3 - "$@" <<'PY'
import sys
path, begin, end = sys.argv[1:4]
lines = [l.rstrip("\r") for l in open(path, encoding="utf-8").read().split("\n")]
if lines and lines[-1] == "":
    lines.pop()
marks = {begin, end, "<!-- BEGIN:spec-guard-local -->", "<!-- END:spec-guard-local -->",
         "<!-- spec-guard: build-task-dispatch -->"}
start = next(i for i, l in enumerate(lines) if l.strip() == begin)
finish = next(i for i, l in enumerate(lines) if l.strip() == end)
for i in range(start, finish + 1):
    if lines[i].strip() not in marks:
        continue
    # The local section's inside belongs to the project: only its outside is checked.
    mark = lines[i].strip()
    if i > 0 and lines[i - 1].strip() and mark != "<!-- END:spec-guard-local -->":
        sys.exit("no blank line before line %d: %s" % (i + 1, lines[i]))
    if i + 1 < len(lines) and lines[i + 1].strip() and mark != "<!-- BEGIN:spec-guard-local -->":
        sys.exit("no blank line after line %d: %s" % (i + 1, lines[i]))
    if i > 1 and i - 1 > start and not lines[i - 2].strip() and lines[i].strip() != begin:
        sys.exit("two blank lines before line %d" % (i + 1))
PY
}
for host in claude codex; do
  if [ "$host" = codex ]; then
    HB='<!-- BEGIN:spec-guard-codex-convention -->'; HE='<!-- END:spec-guard-codex-convention -->'
    HT=AGENTS.md; HOSTARG=--host=codex
  else
    HB="$BEGIN"; HE="$END"; HT=CLAUDE.md; HOSTARG=""
  fi
  BASE="$TEMPLATES/${host}-block-local.md"; RULE="$TEMPLATES/${host}-dispatch-rule.md"
  base_body="$WORK/${host}-base-body"
  cat "$BASE" > "$base_body"

  project "${host}-dispatch-default"
  host_legacy_seed
  [ "$RC" -eq 0 ] && block_is "$base_body" && ! grep -F "$DISPATCH_MARKER" "$P/$HT" >/dev/null || fail "${host}：夹具块应与基础模板逐字相同、不含派活标记
$OUT"
  ok "${host}：setup 不写规则段，块与基础模板逐字相同"

  for flag in --dispatch --no-dispatch; do
    project "${host}${flag}-retired"
    before="$(snapshot)"
    host_run "$flag"
    [ "$RC" -eq 2 ] && [ "$(snapshot)" = "$before" ] && grep -F 'retired' >/dev/null <<<"$OUT" || fail "${host}：${flag} 应退出 2、说明已退役且不改文件
$OUT"
  done
  ok "${host}：--dispatch 与 --no-dispatch 都已退役，退出 2，不改文件"

  project "${host}-dispatch-old-block"
  host_legacy_seed
  add_retired_rule "$P/$HT" "$HE" "$RULE"
  grep -Fx "$DISPATCH_MARKER" "$P/$HT" >/dev/null || fail "${host}：测试夹具应带旧规则段"
  before="$(snapshot)"
  host_run --replace --dry-run
  [ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -Fx "$RETIRED_LINE" >/dev/null <<<"$OUT" \
    && ! grep -F 'needs --accept-removals' >/dev/null <<<"$OUT" || fail "${host}：旧块带规则段时预览应单列退役行、不需要 --accept-removals
$OUT"
  host_run --replace
  [ "$RC" -eq 0 ] && block_is "$base_body" && grep -Fx "$RETIRED_LINE" >/dev/null <<<"$OUT" || fail "${host}：--replace 应移除旧规则段，块回到基础模板
$OUT"
  host_run --replace --dry-run
  ! grep -F "$RETIRED_LINE" >/dev/null <<<"$OUT" || fail "${host}：规则段移除后预览不应再有退役行
$OUT"
  ok "${host}：--replace 自动移除旧规则段，预览单列一行"

  # 标记行带缩进、文件是 CRLF 时，仍认作旧规则段。
  project "${host}-dispatch-crlf"
  host_legacy_seed
  add_retired_rule "$P/$HT" "$HE" "$RULE"
  python3 - "$P/$HT" "$DISPATCH_MARKER" <<'PY'
import sys
from pathlib import Path
p, mark = Path(sys.argv[1]), sys.argv[2]
t = p.read_text(encoding="utf-8").replace(mark, "  " + mark + " ")
p.write_bytes(t.replace("\n", "\r\n").encode("utf-8"))
PY
  host_run --replace --dry-run
  grep -Fx "$RETIRED_LINE" >/dev/null <<<"$OUT" || fail "${host}：CRLF 与缩进的标记行应仍认作旧规则段
$OUT"
  ok "${host}：CRLF 文件与带缩进的标记行仍认作旧规则段"

  # 正文里提到标记、或标记不在块内，都不算旧规则段。
  project "${host}-dispatch-prose"
  host_legacy_seed
  python3 - "$P/$HT" "$HE" "$DISPATCH_MARKER" <<'PY'
import sys
from pathlib import Path
p, end, mark = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
t = p.read_text(encoding="utf-8")
t = t.replace(end, "正文提到 `%s` 不算开启。\n%s" % (mark, end), 1) + "\n%s\n" % mark
p.write_text(t, encoding="utf-8")
PY
  host_run --replace --accept-removals
  [ "$RC" -eq 0 ] && block_is "$base_body" && ! grep -F "$RETIRED_LINE" >/dev/null <<<"$OUT" || fail "${host}：块内行中提及或块外的标记不应算旧规则段
$OUT"
  ok "${host}：块内正文提及或块外的标记不算旧规则段"
done

# ── convention-block-blank-lines：标准空行写法、旧写法升级、本地段 ──
for host in claude codex; do
  if [ "$host" = codex ]; then
    HB='<!-- BEGIN:spec-guard-codex-convention -->'; HE='<!-- END:spec-guard-codex-convention -->'
    HT=AGENTS.md; HOSTARG=--host=codex
  else
    HB="$BEGIN"; HE="$END"; HT=CLAUDE.md; HOSTARG=""
  fi
  mode=off; {
    project "${host}-blank-${mode}-fresh"
    host_legacy_seed
    [ "$RC" -eq 0 ] && blank_lines_ok "$P/$HT" "$HB" "$HE" || fail "${host}/${mode}：新建文件里的块每条标记前后应各一个空行
$(cat "$P/$HT")"
    cp "$P/$HT" "$WORK/${host}-${mode}-canonical"
    project "${host}-blank-${mode}-existing"
    printf '# Mine\n\ntext\n' > "$P/$HT"
    host_legacy_seed
    [ "$RC" -eq 0 ] && blank_lines_ok "$P/$HT" "$HB" "$HE" || fail "${host}/${mode}：追加到已有文件的块每条标记前后应各一个空行
$(cat "$P/$HT")"
    ok "${host}/${mode}：新建块每条标记前后各一个空行"

    cp "$P/$HT" "$WORK/canonical"
    host_run --replace --dry-run
    [ "$RC" -eq 0 ] && grep -F 'block content unchanged' >/dev/null <<<"$OUT" && ! grep -F 'will adjust blank lines' >/dev/null <<<"$OUT" \
      && ! grep -F 'will adjust whitespace' >/dev/null <<<"$OUT" \
      || fail "${host}/${mode}：标准写法再预览应为 block content unchanged，不报空白调整
$OUT"
    host_run --replace
    [ "$RC" -eq 0 ] && cmp -s "$P/$HT" "$WORK/canonical" || fail "${host}/${mode}：标准写法再 --replace 应逐字节不变"
    ok "${host}/${mode}：标准写法再 --replace 不变，预览报 unchanged"

    # 旧写法：去掉每条标记内侧／两侧紧邻的空行（块外 BEGIN 前那一行保留）。
    python3 - "$P/$HT" "$HB" "$HE" <<'PY'
import sys
path, begin, end = sys.argv[1:4]
lines = open(path, encoding="utf-8").read().split("\n")
marks = {begin, end, "<!-- spec-guard: build-task-dispatch -->"}
keep = []
for i, l in enumerate(lines):
    after_mark = i > 0 and lines[i - 1].strip() in marks
    before_inner_mark = i + 1 < len(lines) and lines[i + 1].strip() in marks - {begin}
    if not l.strip() and (after_mark or before_inner_mark) and i != len(lines) - 1:
        continue
    keep.append(l)
open(path, "w", encoding="utf-8").write("\n".join(keep))
PY
    blank_lines_ok "$P/$HT" "$HB" "$HE" 2>/dev/null && fail "${host}/${mode}：测试夹具应是旧写法"
    before="$(snapshot)"
    host_run --replace --dry-run
    [ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && grep -E 'will adjust blank lines: add [1-9][0-9]*, remove 0' >/dev/null <<<"$OUT" \
      && ! grep -F 'needs --accept-removals' >/dev/null <<<"$OUT" && ! grep -F 'block content unchanged' >/dev/null <<<"$OUT" \
      || fail "${host}/${mode}：旧写法预览应列出补空行、不需要 --accept-removals
$OUT"
    host_run --replace
    [ "$RC" -eq 0 ] && cmp -s "$P/$HT" "$WORK/canonical" || fail "${host}/${mode}：旧写法 --replace 后应与新建块逐字节相同
$(diff "$WORK/canonical" "$P/$HT")"
    ok "${host}/${mode}：旧写法升级预览如实列出空行，写入后与新建块相同"
  }

  # 本地段：旧写法紧贴着，--replace 后前后有空行、内部原样；内部已被格式化器补过空行时再替换不变。
  project "${host}-blank-local"
  host_legacy_seed
  python3 - "$P/$HT" "$HE" <<'PY'
import sys
path, end = sys.argv[1:3]
t = open(path, encoding="utf-8").read()
t = t.replace("\n\n" + end, "\n<!-- BEGIN:spec-guard-local -->\n- 本地一\n<!-- END:spec-guard-local -->\n" + end, 1)
open(path, "w", encoding="utf-8").write(t)
PY
  host_run --replace
  [ "$RC" -eq 0 ] && blank_lines_ok "$P/$HT" "$HB" "$HE" && grep -Fx -- '- 本地一' "$P/$HT" >/dev/null \
    && python3 -c 'import sys; t=open(sys.argv[1],encoding="utf-8").read(); sys.exit("<!-- BEGIN:spec-guard-local -->\n\n- 本地一" in t)' "$P/$HT" \
    || fail "${host}：本地段前后应有空行、内部原样
$(cat "$P/$HT")"
  ok "${host}：本地段前后补空行，内部原样保留"
  python3 - "$P/$HT" <<'PY'
import sys
path = sys.argv[1]
t = open(path, encoding="utf-8").read()
t = t.replace("<!-- BEGIN:spec-guard-local -->\n- 本地一\n<!-- END:spec-guard-local -->",
              "<!-- BEGIN:spec-guard-local -->\n\n- 本地一\n\n<!-- END:spec-guard-local -->", 1)
open(path, "w", encoding="utf-8").write(t)
PY
  cp "$P/$HT" "$WORK/formatted"
  host_run --replace --dry-run
  grep -F 'block content unchanged' >/dev/null <<<"$OUT" || fail "${host}：格式化过的本地段预览应为 unchanged
$OUT"
  host_run --replace
  [ "$RC" -eq 0 ] && cmp -s "$P/$HT" "$WORK/formatted" || fail "${host}：格式化过的本地段再 --replace 应逐字节不变
$(diff "$WORK/formatted" "$P/$HT")"
  ok "${host}：格式化器整理过的本地段再 --replace 不变"
done

# replace-only-existing：--replace 只替换已有块、从不新建。目标文件没有块时拒绝（退出 1），文件与目录一个都不建，
# 并提示该在哪一侧运行；--dry-run 给同样的结论。
refused() {  # $1=用例名 $2=提示里必须有的文字 其余=setup 参数；要求退出 1 且 snapshot 不变
  local name="$1" hint="$2"; shift 2
  local before; before="$(snapshot)"
  run setup-convention.sh "$@"
  [ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] && grep -F -- "$hint" >/dev/null <<<"$OUT" \
    && grep -F -- '--replace 只替换已有块' >/dev/null <<<"$OUT" && ! grep -F 'append a convention block' >/dev/null <<<"$OUT" \
    || fail "${name}：应拒绝、提示「${hint}」且什么都不改
$OUT"
  ok "$name"
}
project replace-codex-only
install_legacy_block codex
cp "$P/AGENTS.md" "$WORK/agents-only"
refused "块只在 AGENTS.md：Claude 侧 --replace 被拒并提示改用 --host=codex" '约定块在 AGENTS.md：改用 --host=codex' local --replace
refused "块只在 AGENTS.md：Claude 侧 --replace --dry-run 同样被拒" '约定块在 AGENTS.md：改用 --host=codex' local --replace --dry-run
[ ! -e "$P/CLAUDE.md" ] || fail "被拒后不应新建 CLAUDE.md"
project replace-codex-only-fresh
cp "$WORK/agents-only" "$P/AGENTS.md"
refused "块只在 AGENTS.md、还没有目录：被拒时不建 spec/、tasks/、.agent/" '约定块在 AGENTS.md' local --replace
[ ! -e "$P/spec" ] && [ ! -e "$P/tasks" ] && [ ! -e "$P/.agent" ] || fail "被拒时不应建目录"

project replace-claude-only
install_legacy_block claude
refused "块只在 CLAUDE.md：Codex 侧 --replace 被拒并提示去掉 --host=codex" '约定块在 CLAUDE.md：去掉 --host=codex' local --host=codex --replace
[ ! -e "$P/AGENTS.md" ] || fail "被拒后不应新建 AGENTS.md"

project replace-none
printf '# Mine\n' > "$P/CLAUDE.md"
refused "两侧都没有块：--replace 被拒并提示去掉 --replace" '要新建纯配置约定，去掉 --replace 再运行' local --replace
refused "两侧都没有块：--replace --dry-run 同样被拒" '要新建纯配置约定，去掉 --replace 再运行' local --replace --dry-run
refused "两侧都没有块：Codex 侧 --replace 同样被拒" '要新建纯配置约定，去掉 --replace 再运行' local --host=codex --replace

project replace-both
install_legacy_block claude && install_legacy_block codex
[ "$RC" -eq 0 ] || fail "夹具：两侧 setup 失败
$OUT"
run setup-convention.sh local --replace
[ "$RC" -eq 0 ] || fail "两侧都有块时 Claude 侧 --replace 应照常替换
$OUT"
run setup-convention.sh local --host=codex --replace
[ "$RC" -eq 0 ] && [ "$(markers "$P/CLAUDE.md")" -eq 2 ] || fail "两侧都有块时 Codex 侧 --replace 应照常替换
$OUT"
ok "两侧都有块：两边各自 --replace 照常替换"

# reflow-tolerant-replace：格式化工具（proseWrap: 'never'）只改折行与空白时不算删减；真删了字照旧要 --accept-removals。
reflow() {  # $1=文件：像 oxfmt 那样把每个软换行（续行缩进、相邻两行「>」之间）换成一个空格
  python3 - "$1" <<'PY'
import re, sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
text = re.sub(r"\n[ \t]+(?=\S)", " ", text)
while True:
    joined = re.sub(r"(?m)^(>[^\n]*)\n> ?", r"\1 ", text)
    if joined == text:
        break
    text = joined
open(path, "w", encoding="utf-8").write(text)
PY
}
wrap() {  # $1=文件：块里超过 60 字的行在第一个「；」或「，」后折开，续行缩进两格；输出折开的行数
  python3 - "$1" <<'PY'
import re, sys
path = sys.argv[1]
out = []
for line in open(path, encoding="utf-8").read().split("\n"):
    match = re.search("[；，]", line[20:]) if len(line) > 60 and line.startswith(("- ", "> ")) else None
    if match:
        cut = 20 + match.end()
        line = line[:cut] + "\n" + ("> " if line.startswith(">") else "  ") + line[cut:]
    out.append(line)
open(path, "w", encoding="utf-8").write("\n".join(out))
print(sum(1 for line in out if "\n" in line))
PY
}
edit_text() {  # $1=文件 $2=原文 $3=改成；原文必须存在
  python3 - "$@" <<'PY'
import sys
path, old, new = sys.argv[1:4]
text = open(path, encoding="utf-8").read()
assert old in text, old
open(path, "w", encoding="utf-8").write(text.replace(old, new, 1))
PY
}
no_accept_needed() {  # $1=用例名：预览成功、不改文件、不列需要接受的删减
  [ "$RC" -eq 0 ] && [ "$(snapshot)" = "$before" ] && ! grep -F 'needs --accept-removals' >/dev/null <<<"$OUT" \
    || fail "$1：只差折行与空白，不应要求 --accept-removals
$OUT"
}
for side in claude codex; do
  if [ "$side" = codex ]; then
    HOSTARG=--host=codex HT=AGENTS.md HB='<!-- BEGIN:spec-guard-codex-convention -->' HE='<!-- END:spec-guard-codex-convention -->'
  else
    HOSTARG='' HT=CLAUDE.md HB="$BEGIN" HE="$END"
  fi
  project "reflow-$side"
  printf '# Mine\n' > "$P/$HT"
  host_legacy_seed
  [ "$RC" -eq 0 ] || fail "夹具：${side} 侧 setup 失败
$OUT"
  cuts="$(wrap "$P/$HT")"   # 模板已是每条一行：先折开（像旧模板），再像 oxfmt 那样拼回，中文标点后会多一个空格
  reflow "$P/$HT"
  grep -Eq '[；，] ' "$P/$HT" || fail "夹具：${side} 侧拼回后应带上格式化工具加的空格"
  cp "$P/$HT" "$WORK/reflowed-$side"
  before="$(snapshot)"
  host_run --replace --dry-run
  no_accept_needed "${side} 侧：拼成单行后 --replace --dry-run"
  # whitespace-only-preview：只差空白的段汇总成一行，个数等于改动的段数；不报 unchanged，也不列删除。
  grep -Fx "    will adjust whitespace or line wrapping: ${cuts} paragraph(s)" >/dev/null <<<"$OUT" \
    && ! grep -F 'block content unchanged' >/dev/null <<<"$OUT" && ! grep -F 'will remove:' >/dev/null <<<"$OUT" \
    || fail "${side} 侧：拼成单行后预览应报 ${cuts} 段空白调整
$OUT"
  host_run --replace
  [ "$RC" -eq 0 ] && block_is "$TEMPLATES/$side-block-local.md" || fail "${side} 侧：拼成单行后 --replace 应成功并写回模板
$OUT"
  ok "${side} 侧：格式化工具拼成单行后 --replace 不要求 --accept-removals"

  cp "$WORK/reflowed-$side" "$P/$HT"
  before="$(snapshot)"
  run teardown-convention.sh ${HOSTARG:+"$HOSTARG"} --dry-run
  no_accept_needed "${side} 侧：拼成单行后 teardown 预览"
  run teardown-convention.sh ${HOSTARG:+"$HOSTARG"}
  [ "$RC" -eq 0 ] && [ "$(cat "$P/$HT")" = '# Mine' ] || fail "${side} 侧：拼成单行后 teardown 应移除整块
$OUT
$(cat "$P/$HT")"
  ok "${side} 侧：格式化工具拼成单行后 teardown 不要求 --accept-removals"
done

# 有续行的旧块（0.86.1 及以前的模板、会把长行折开的格式化工具）升级到每条一行的模板，同样不报删减。
for side in claude codex; do
  if [ "$side" = codex ]; then
    HOSTARG=--host=codex HT=AGENTS.md
  else
    HOSTARG='' HT=CLAUDE.md
  fi
  project "wrapped-$side"
  printf '# Mine\n' > "$P/$HT"
  host_legacy_seed
  cuts="$(wrap "$P/$HT")"
  grep -Eq '^  [^ -]' "$P/$HT" || fail "夹具：${side} 侧没有折出续行"
  before="$(snapshot)"
  host_run --replace --dry-run
  no_accept_needed "${side} 侧：有续行的旧块 --replace --dry-run"
  grep -Fx "    will adjust whitespace or line wrapping: ${cuts} paragraph(s)" >/dev/null <<<"$OUT" || fail "${side} 侧：有续行的旧块预览应报 ${cuts} 段空白调整
$OUT"
  run teardown-convention.sh ${HOSTARG:+"$HOSTARG"} --dry-run
  no_accept_needed "${side} 侧：有续行的旧块 teardown 预览"
  ok "${side} 侧：有续行的旧块升级到每条一行的模板、teardown 都不要求 --accept-removals"
done
[ "$(grep -Ec '^  [^ -]' "$TEMPLATES/claude-block-local.md" "$TEMPLATES/codex-block-local.md" | awk -F: '{s+=$2} END{print s}')" -eq 0 ] \
  || fail "约定块模板应每条规则一行，不留缩进续行"
ok "约定块模板每条规则一行"

# 反例：拼成单行后真删了字、删了整条规则，--replace 与 teardown 照旧拒绝；改一个词列出一删一增。
HOSTARG='' HT=CLAUDE.md HB="$BEGIN" HE="$END"
project reflow-cut
cp "$WORK/reflowed-claude" "$P/CLAUDE.md"
edit_text "$P/CLAUDE.md" '，**不跨模块取**' ''
before="$(snapshot)"
host_run --replace
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] && grep -F -- '--accept-removals' >/dev/null <<<"$OUT" \
  || fail "拼成单行后删掉几个字：--replace 应拒绝且不改文件
$OUT"
run teardown-convention.sh
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] || fail "拼成单行后删掉几个字：teardown 应拒绝且不改文件
$OUT"
ok "拼成单行后删掉几个字：--replace 与 teardown 照旧拒绝"

project reflow-drop
cp "$WORK/reflowed-claude" "$P/CLAUDE.md"
python3 - "$P/CLAUDE.md" <<'PY'
import sys
path = sys.argv[1]
lines = open(path, encoding="utf-8").read().split("\n")
kept = [l for l in lines if not l.startswith("- 报告一个任务做完时")]
assert len(kept) == len(lines) - 1
open(path, "w", encoding="utf-8").write("\n".join(kept))
PY
before="$(snapshot)"
host_run --replace --dry-run
[ "$RC" -eq 0 ] && grep -F 'will add: - 报告一个任务做完时' >/dev/null <<<"$OUT" || fail "删掉整条规则后预览应列出把它加回
$OUT"
edit_text "$P/CLAUDE.md" '- 切换 `activeModule` 前' '- 切换 `activeModule` 之前'
before="$(snapshot)"
host_run --replace --dry-run
[ "$RC" -eq 0 ] && grep -F 'will remove: - 切换 `activeModule` 之前' >/dev/null <<<"$OUT" \
  && grep -F 'will add: - 切换 `activeModule` 前' >/dev/null <<<"$OUT" || fail "改一个词：预览应列出一删一增
$OUT"
host_run --replace
[ "$RC" -eq 1 ] && [ "$(snapshot)" = "$before" ] || fail "改一个词：--replace 不带 --accept-removals 应拒绝
$OUT"
ok "拼成单行后删掉整条规则或改一个词：预览列出增删，改动的行照旧要接受"

project agy
printf '# Agents\n' > "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/agy-agents-original"
install_legacy_block codex
run teardown-convention.sh --host=agy
[ "$RC" -eq 0 ] && cmp -s "$P/AGENTS.md" "$WORK/agy-agents-original" || fail "AGY 历史块往返后 AGENTS.md 应逐字节还原
$OUT"
ok "AGY 主机的历史块 teardown 往返"

project agy-v2
run setup-convention.sh local --host=agy
[ "$RC" -eq 0 ] && [ ! -e "$P/AGENTS.md" ] && [ -f "$P/.agent/config.json" ] || fail "AGY v2 默认 setup 应写入纯配置且不改 AGENTS.md
$OUT"
run teardown-convention.sh --host=agy
[ "$RC" -eq 0 ] || fail "AGY v2 teardown 失败: $OUT"
python3 -B -c 'import json,sys; d=json.loads(open(sys.argv[1],encoding="utf-8").read()); assert d.get("workflow")=="off", d' "$P/.agent/config.json" \
  || fail "AGY v2 teardown 后 workflow 应为 off"
ok "AGY 主机的 v2 纯配置 setup 与 teardown 往返"

project teardown-rollback-clean
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
printf '{"version": 1, "workflow": "strict"}\n' > "$P/.agent/config.json"
cp "$P/CLAUDE.md" "$WORK/rb-clean-claude"
cp "$P/.agent/config.json" "$WORK/rb-clean-cfg"
FAKE_PLUGIN="$WORK/fake-plugin-fail"
mkdir -p "$FAKE_PLUGIN/hooks"
cat > "$FAKE_PLUGIN/hooks/phase-guard.sh" <<'SH'
#!/bin/sh
if grep -Fq 'BEGIN:agent-skills-convention' "${CLAUDE_PROJECT_DIR}/CLAUDE.md"; then
  echo "block still present before self-check" >&2
  exit 9
fi
if ! grep -Fq '"workflow": "off"' "${CLAUDE_PROJECT_DIR}/.agent/config.json"; then
  echo "workflow not switched to off before self-check" >&2
  exit 9
fi
: > "$SG_RB_CLEAN_MARKER"
echo "injected-after-teardown"
exit 1
SH
chmod +x "$FAKE_PLUGIN/hooks/phase-guard.sh"
set +e
OUT="$(SG_RB_CLEAN_MARKER="$WORK/rb-clean-hook-ran" CLAUDE_PROJECT_DIR="$P" CLAUDE_PLUGIN_ROOT="$FAKE_PLUGIN" /bin/bash "$HOOKDIR/teardown-convention.sh" </dev/null 2>&1)"
RC=$?
set -e
[ "$RC" -eq 1 ] && [ -f "$WORK/rb-clean-hook-ran" ] && cmp -s "$P/CLAUDE.md" "$WORK/rb-clean-claude" && cmp -s "$P/.agent/config.json" "$WORK/rb-clean-cfg" \
  || fail "hook 自检失败时 teardown 应触发假 hook 后再逐字节回滚指令文件与 config.json
$OUT"
ok "hook 自检失败时 teardown 逐字节回滚指令文件与 config.json"

project teardown-rollback-concurrent
printf '# Mine\n' > "$P/CLAUDE.md"
install_legacy_block claude
printf '{"version": 1, "workflow": "strict"}\n' > "$P/.agent/config.json"
cp "$P/CLAUDE.md" "$WORK/rb-race-claude-orig"
cp "$P/.agent/config.json" "$WORK/rb-race-cfg-orig"
FAKE_RACE="$WORK/fake-plugin-race"
mkdir -p "$FAKE_RACE/hooks"
cat > "$FAKE_RACE/hooks/phase-guard.sh" <<'SH'
#!/bin/sh
printf '# External Edit\n' > "${CLAUDE_PROJECT_DIR}/CLAUDE.md"
printf '{"version": 1, "workflow": "lite"}\n' > "${CLAUDE_PROJECT_DIR}/.agent/config.json"
exit 1
SH
chmod +x "$FAKE_RACE/hooks/phase-guard.sh"
set +e
OUT="$(TMPDIR="$WORK" CLAUDE_PROJECT_DIR="$P" CLAUDE_PLUGIN_ROOT="$FAKE_RACE" /bin/bash "$HOOKDIR/teardown-convention.sh" </dev/null 2>&1)"
RC=$?
set -e
KEPT_BAK="$(printf '%s\n' "$OUT" | sed -n 's/.*保留以便人工恢复: //p' | tail -n 1)"
case "$KEPT_BAK" in
  "$WORK"/*) ;;
  *) fail "保留的备份目录必须位于测试临时目录内，实际: $KEPT_BAK" ;;
esac
[ -n "$KEPT_BAK" ] && [ -d "$KEPT_BAK" ] && [ -f "$KEPT_BAK/journal.json" ] \
  || fail "保留的备份目录与 journal.json 必须存在: $KEPT_BAK"
python3 -B - "$KEPT_BAK" "$WORK/rb-race-claude-orig" "$WORK/rb-race-cfg-orig" <<'PY' || fail "保留的备份内容与原文件不一致"
import json, sys
from pathlib import Path
bak = Path(sys.argv[1])
journal = json.loads((bak / "journal.json").read_text(encoding="utf-8"))
by_rel = {e["rel"]: (bak / e["bak_name"]).read_bytes() for e in journal if e.get("bak_name")}
assert by_rel["CLAUDE.md"] == Path(sys.argv[2]).read_bytes(), "CLAUDE.md backup mismatch"
assert by_rel[".agent/config.json"] == Path(sys.argv[3]).read_bytes(), "config.json backup mismatch"
PY
[ "$RC" -eq 1 ] && [ "$(cat "$P/CLAUDE.md")" = '# External Edit' ] \
  && grep -F '"workflow": "lite"' >/dev/null <<<"$(cat "$P/.agent/config.json")" \
  || fail "teardown 回滚遇到并发修改时应跳过覆盖并保留新内容与备份
$OUT"
ok "teardown 回滚遇到并发修改时保留外部保存并留存备份"

project teardown-codex-coexist-blocks
printf '# Agents\n' > "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/coexist-orig"
install_legacy_block codex
printf '\n<!-- BEGIN:spec-guard -->\n' >> "$P/AGENTS.md"
cat "$TEMPLATES/thin-pointer.md" >> "$P/AGENTS.md"
printf '\n<!-- END:spec-guard -->\n' >> "$P/AGENTS.md"
run teardown-convention.sh --host=codex
[ "$RC" -eq 0 ] && cmp -s "$P/AGENTS.md" "$WORK/coexist-orig" \
  && [ -f "$P/.agent/state.json.disabled" ] || fail "AGENTS.md 同时存在历史块与瘦指针时 teardown 应一次原子拆除两块
$OUT"
ok "AGENTS.md 同时存在历史块与瘦指针时一次原子拆除两块"

project symlink-agent-dir-refused
EXT_AGENT="$WORK/external-agent-dir"
mkdir -p "$EXT_AGENT" "$P/spec" "$P/tasks"
printf '{"activeModule":"alpha"}\n' > "$EXT_AGENT/state.json"
cp "$EXT_AGENT/state.json" "$WORK/ext-state-orig"
printf '# Agents\n' > "$P/AGENTS.md"
{ printf '%s\n' '<!-- BEGIN:spec-guard-codex-convention -->'; python3 -B "$HOOKDIR/managed-block.py" compose "$TEMPLATES/codex-block-local.md"; printf '%s\n' '<!-- END:spec-guard-codex-convention -->'; } >> "$P/AGENTS.md"
cp "$P/AGENTS.md" "$WORK/symlink-agents-orig"
ln -s "$EXT_AGENT" "$P/.agent"
run teardown-convention.sh --host=codex
[ "$RC" -ne 0 ] && [ "$(ls -A "$EXT_AGENT")" = "state.json" ] \
  && cmp -s "$EXT_AGENT/state.json" "$WORK/ext-state-orig" \
  && [ ! -e "$EXT_AGENT/state.json.disabled" ] \
  && [ -L "$P/.agent" ] && [ "$(readlink "$P/.agent")" = "$EXT_AGENT" ] \
  && cmp -s "$P/AGENTS.md" "$WORK/symlink-agents-orig" \
  || fail "历史 teardown 在 .agent 为符号链接时必须拒绝且零改动外部与指令文件
$OUT"
run setup-convention.sh local --host=codex --replace
[ "$RC" -ne 0 ] && [ "$(ls -A "$EXT_AGENT")" = "state.json" ] \
  && cmp -s "$EXT_AGENT/state.json" "$WORK/ext-state-orig" \
  && [ -L "$P/.agent" ] && [ "$(readlink "$P/.agent")" = "$EXT_AGENT" ] \
  && cmp -s "$P/AGENTS.md" "$WORK/symlink-agents-orig" \
  || fail "setup --replace 在 .agent 为符号链接时必须拒绝且零改动
$OUT"
ok ".agent 为符号链接时历史 teardown 与 setup --replace 均拒绝修改外部状态"

echo "setup/teardown regression passed (${PASS} cases)"
