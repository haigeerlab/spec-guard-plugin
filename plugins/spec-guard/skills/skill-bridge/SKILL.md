---
name: skill-bridge
description: 诊断本机宿主（Claude Code / Codex / AGY）上 agent-skills 安装情况、MCP 配置状态、同域搭档插件与单点融合路由就绪度（只读）。
---

# Skill Bridge（跨三宿主按需融合体检）

只读诊断技能：不写文件、不联网、不调用 `codex` 或 `git` 等外部命令，汇总当前宿主的 `agent-skills` 实盘安装清单、MCP 配置态（`configured` / `disabled` / `unknown`）、同域搭档插件与逐项 Skill 就绪摘要。

## 解析环境并运行体检

与 `commands/skill-bridge.md` 共用同一套基于本地可信插件记录的只读定位逻辑（Claude 代入 `ROOT="${CLAUDE_PLUGIN_ROOT}"`，其余场景按环境变量或 `~/.claude`、`~/.codex`、`~/.gemini/config` 可信记录定位；完整流转约定可参见 `spec-guard-ops`）：

```bash
ROOT="${CLAUDE_PLUGIN_ROOT}"
[ -n "$ROOT" ] || ROOT="${PLUGIN_ROOT:-}"
LOCATED="$(SG_PRESET_ROOT="$ROOT" python3 -B -c '
import json, os, re, stat
from pathlib import Path

MAX_BYTES = 65536
MAX_SCAN = 200

def within_dir(cand, root, strict_child=False, no_symlink=False):
    try:
        if no_symlink and cand.is_symlink():
            return None
        r = root.resolve(strict=True)
        t = cand.resolve(strict=True)
        if os.path.commonpath([str(r), str(t)]) != str(r) or not t.is_dir():
            return None
        if strict_child and t == r:
            return None
        return t
    except (OSError, RuntimeError, ValueError):
        return None

def within_reg(cand, root):
    try:
        r = root.resolve(strict=True)
        t = cand.resolve(strict=True)
        if os.path.commonpath([str(r), str(t)]) != str(r):
            return None
        return t if stat.S_ISREG(t.stat().st_mode) else None
    except (OSError, RuntimeError, ValueError):
        return None

def bounded_text(path, root):
    t = within_reg(path, root)
    if t is None:
        return None
    try:
        fd = os.open(str(t), os.O_RDONLY)
        with os.fdopen(fd, "rb") as h:
            st = os.fstat(h.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
                return None
            raw = h.read(MAX_BYTES + 1)
        return raw.decode("utf-8") if len(raw) <= MAX_BYTES else None
    except (OSError, UnicodeDecodeError):
        return None

def bounded_json(path, root):
    txt = bounded_text(path, root)
    if txt is None:
        return None
    try:
        obj = json.loads(txt)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None

def valid_root(cand_path, boundary=None, strict_child=False):
    try:
        c = Path(cand_path).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None
    if boundary is not None and within_dir(c, boundary, strict_child=strict_child) is None:
        return None
    for rel in ("skill_router.py", "project_link.py", "sibling_plugins.py"):
        if within_reg(c / "hooks" / rel, c) is None:
            return None
    for rel in ("skills-catalog.json", "host-profiles.json"):
        if bounded_json(c / "registry" / rel, c) is None:
            return None
    return str(c)

def host_from_env():
    env_h = os.environ.get("SPEC_GUARD_HOST", "").strip().lower()
    if env_h in ("claude", "codex", "agy"):
        return env_h
    if os.environ.get("CODEX_THREAD_ID") or os.environ.get("CODEX_HOME"):
        return "codex"
    if os.environ.get("ANTIGRAVITY_CONFIG_DIR") or os.environ.get("ANTIGRAVITY_AGENT") or os.environ.get("AGY_ACCOUNT"):
        return "agy"
    if os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "claude"
    return ""

def host_from_path(p):
    parts = Path(p).parts if p else ()
    if ".codex" in parts:
        return "codex"
    if ".gemini" in parts:
        return "agy"
    if ".claude" in parts:
        return "claude"
    return ""

def find_from_dir():
    explicit = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if explicit:
        return explicit
    cur = Path.cwd().resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / ".git").exists():
            return str(candidate)
    return str(cur)

def semver_key(name):
    parts = []
    for part in name.lstrip("vV").split("."):
        if not part.isascii() or not part.isdigit():
            return None
        parts.append(int(part))
    return tuple(parts) if parts else None

def bounded_subdirs(dir_path):
    items = []
    total = 0
    try:
        with os.scandir(str(dir_path)) as it:
            for e in it:
                total += 1
                if total > MAX_SCAN:
                    return [], True
                p = Path(e.path)
                if within_dir(p, dir_path, True) is not None:
                    items.append(p)
    except OSError:
        return [], False
    return items, False

def main_local_settings(proj):
    txt = bounded_text(proj / ".git", proj)
    if not txt or not txt.startswith("gitdir:"):
        return ()
    gd_raw = txt[7:].strip()
    if not gd_raw or "\x00" in gd_raw:
        return ()
    try:
        gd = (proj / gd_raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return ()
    cm_txt = bounded_text(gd / "commondir", gd)
    if not cm_txt:
        return ()
    cm_raw = cm_txt.strip()
    if not cm_raw or "\x00" in cm_raw:
        return ()
    try:
        cm = (gd / cm_raw).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return ()
    return (cm.parent,) if cm != gd else ()

def locate():
    preset = os.environ.get("SG_PRESET_ROOT", "")
    from_dir = find_from_dir()
    from_path = Path(from_dir)
    hint = host_from_env()
    if preset and not preset.startswith("$" + "{"):
        ok_root = valid_root(preset)
        return ok_root or "", hint or host_from_path(preset) or "auto", from_dir
    order = [hint] if hint else []
    for h in ("claude", "codex", "agy"):
        if h not in order:
            order.append(h)
    for h in order:
        if h == "claude":
            home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
            rec = bounded_json(home / "plugins" / "installed_plugins.json", home) or {}
            plugins = rec.get("plugins") if isinstance(rec.get("plugins"), dict) else {}
            enabled = {}
            s_cands = [(home / "settings.json", home)]
            proj_claude = within_dir(from_path / ".claude", from_path, True, True)
            if proj_claude is not None:
                s_cands.append((proj_claude / "settings.json", proj_claude))
            for mc_root in main_local_settings(from_path):
                mc_claude = within_dir(mc_root / ".claude", mc_root, True, True)
                if mc_claude is not None:
                    s_cands.append((mc_claude / "settings.local.json", mc_claude))
            if proj_claude is not None:
                s_cands.append((proj_claude / "settings.local.json", proj_claude))
            for sp, bnd in s_cands:
                d = bounded_json(sp, bnd)
                if d and isinstance(d.get("enabledPlugins"), dict):
                    enabled.update(d["enabledPlugins"])
            for k, installs in list(plugins.items())[:MAX_SCAN]:
                if not isinstance(k, str) or k.split("@", 1)[0] != "spec-guard" or enabled.get(k) is not True:
                    continue
                for ins in (installs[:MAX_SCAN] if isinstance(installs, list) else []):
                    if not isinstance(ins, dict):
                        continue
                    ip = ins.get("installPath")
                    scoped = ins.get("projectPath")
                    if not isinstance(ip, str) or not ip.strip():
                        continue
                    if scoped is not None:
                        try:
                            if not isinstance(scoped, str) or Path(scoped).resolve(strict=True) != from_path.resolve(strict=True):
                                continue
                        except (OSError, RuntimeError, ValueError):
                            continue
                    ok_root = valid_root(ip)
                    if ok_root:
                        return ok_root, "claude", from_dir
        elif h == "codex":
            home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
            text = bounded_text(home / "config.toml", home) or ""
            q = chr(39)
            esc_map = {"\"": "\"", "\\": "\\", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
            def dec_toml(raw):
                out = []
                i = 0
                n = len(raw)
                while i < n:
                    ch = raw[i]
                    if ch != "\\":
                        out.append(ch); i += 1; continue
                    i += 1
                    if i >= n: raise ValueError("esc")
                    e = raw[i]
                    if e in esc_map: out.append(esc_map[e]); i += 1
                    elif e == "u" and i + 5 <= n: out.append(chr(int(raw[i+1:i+5], 16))); i += 5
                    elif e == "U" and i + 9 <= n: out.append(chr(int(raw[i+1:i+9], 16))); i += 9
                    else: raise ValueError("esc")
                return "".join(out)
            def iter_stmts(src):
                stmts = []
                buf = []
                i = 0; n = len(src)
                in_d = in_s = ml_b = ml_l = esc = seen_eq = in_c = False
                bd = 0
                while i < n:
                    ch = src[i]
                    if in_c:
                        if ch == "\n":
                            in_c = False
                            if bd == 0:
                                st = "".join(buf).strip()
                                if st: stmts.append(st)
                                buf = []; seen_eq = False
                            else: buf.append(" ")
                        i += 1; continue
                    if ml_b:
                        if esc: esc = False; buf.append(ch); i += 1; continue
                        if ch == "\\": esc = True; buf.append(ch); i += 1; continue
                        if src.startswith("\"\"\"", i):
                            run = 3
                            while i + run < n and src[i + run] == "\"":
                                run += 1
                            if run > 5: raise ValueError("q5")
                            buf.append("\"" * run); i += run; ml_b = False; continue
                        buf.append(ch); i += 1; continue
                    if ml_l:
                        if src.startswith(q * 3, i):
                            run = 3
                            while i + run < n and src[i + run] == q:
                                run += 1
                            if run > 5: raise ValueError("q5")
                            buf.append(q * run); i += run; ml_l = False; continue
                        buf.append(ch); i += 1; continue
                    if in_d:
                        if ch == "\n": raise ValueError("nl")
                        if esc: esc = False
                        elif ch == "\\": esc = True
                        elif ch == "\"": in_d = False
                        buf.append(ch); i += 1; continue
                    if in_s:
                        if ch == "\n": raise ValueError("nl")
                        if ch == q: in_s = False
                        buf.append(ch); i += 1; continue
                    if src.startswith("\"\"\"", i): ml_b = True; buf.append("\"\"\""); i += 3; continue
                    if src.startswith(q * 3, i): ml_l = True; buf.append(q * 3); i += 3; continue
                    if ch == "\"": in_d = True; buf.append(ch); i += 1; continue
                    if ch == q: in_s = True; buf.append(ch); i += 1; continue
                    if ch == "#": in_c = True; i += 1; continue
                    if ch == "=" and not seen_eq and bd == 0: seen_eq = True; buf.append(ch); i += 1; continue
                    if seen_eq:
                        if ch in "[{": bd += 1
                        elif ch in "]}":
                            bd -= 1
                            if bd < 0: raise ValueError("bd")
                    if ch == "\n" and bd == 0:
                        st = "".join(buf).strip()
                        if st: stmts.append(st)
                        buf = []; seen_eq = False; i += 1; continue
                    buf.append(" " if ch == "\n" else ch); i += 1
                if in_d or in_s or ml_b or ml_l or bd != 0: raise ValueError("eof")
                tail = "".join(buf).strip()
                if tail: stmts.append(tail)
                return stmts
            def split_keys(expr):
                parts = []; i = 0; n = len(expr)
                while i < n:
                    while i < n and expr[i].isspace(): i += 1
                    if i >= n: raise ValueError("dot")
                    ch = expr[i]
                    if ch in ("\"", q):
                        qt = ch; i += 1; st = i; esc = False
                        while i < n:
                            c = expr[i]
                            if qt == "\"" and esc: esc = False
                            elif qt == "\"" and c == "\\": esc = True
                            elif c == qt: break
                            i += 1
                        else: raise ValueError("qt")
                        seg = expr[st:i]; i += 1
                        parts.append(dec_toml(seg) if qt == "\"" else seg)
                    else:
                        st = i
                        while i < n and (expr[i].isalnum() or expr[i] in "_-"): i += 1
                        seg = expr[st:i]
                        if not seg: raise ValueError("bare")
                        parts.append(seg)
                    while i < n and expr[i].isspace(): i += 1
                    if i < n:
                        if expr[i] != ".": raise ValueError("sep")
                        i += 1
                        if i >= n: raise ValueError("dot")
                return parts
            def split_kv(st):
                idq = isq = iesc = False
                for j, c in enumerate(st):
                    if idq:
                        if iesc: iesc = False
                        elif c == "\\": iesc = True
                        elif c == "\"": idq = False
                    elif isq:
                        if c == q: isq = False
                    else:
                        if c == "\"": idq = True
                        elif c == q: isq = True
                        elif c == "=": return st[:j], st[j + 1:]
                raise ValueError("eq")
            market = None
            market_states = {}
            try:
                for clean in iter_stmts(text):
                    if clean.startswith("[["):
                        if not clean.endswith("]]") or not split_keys(clean[2:-2].strip()):
                            market_states = {}; break
                        market = None; continue
                    if clean.startswith("["):
                        if not clean.endswith("]"): market_states = {}; break
                        ks = split_keys(clean[1:-1].strip())
                        if len(ks) == 2 and ks[0] == "plugins" and ks[1].startswith("spec-guard@"):
                            market = ks[1].split("@", 1)[1]
                        else:
                            market = None
                        continue
                    kr, vr = split_kv(clean)
                    kp = split_keys(kr.strip())
                    vs = vr.strip()
                    if not vs:
                        raise ValueError("val")
                    if market and len(kp) == 1 and kp[0].lower() == "enabled":
                        if vs in ("true", "false"):
                            market_states[market] = (vs == "true")
            except ValueError:
                market_states = {}
            plugins_dir = within_dir(home / "plugins", home, True)
            cache_root = within_dir(plugins_dir / "cache", plugins_dir, True) if plugins_dir else None
            if cache_root is None:
                continue
            for m_name, is_on in market_states.items():
                if not is_on:
                    continue
                market_dir = within_dir(cache_root / m_name, cache_root, True)
                cache = within_dir(market_dir / "spec-guard", market_dir, True) if market_dir else None
                if cache is None:
                    continue
                vers, truncated = bounded_subdirs(cache)
                if truncated or not vers:
                    continue
                if len(vers) == 1:
                    ok_root = valid_root(vers[0], cache, True)
                    if ok_root:
                        return ok_root, "codex", from_dir
                    continue
                parsed = [(semver_key(p.name), p) for p in vers]
                if parsed and all(k is not None for k, _ in parsed):
                    best = max(parsed, key=lambda x: (x[0], x[1].name))[1]
                    ok_root = valid_root(best, cache, True)
                    if ok_root:
                        return ok_root, "codex", from_dir
        elif h == "agy":
            home = Path(os.environ.get("ANTIGRAVITY_CONFIG_DIR") or Path.home() / ".gemini" / "config")
            cfg_path = home / "config.json"
            cfg = bounded_json(cfg_path, home)
            plugins_dir = within_dir(home / "plugins", home, True)
            cand = within_dir(plugins_dir / "spec-guard", plugins_dir, True) if plugins_dir else None
            if cand is None or (cfg is None and os.path.lexists(str(cfg_path))):
                continue
            man = bounded_json(cand / ".antigravity-plugin" / "plugin.json", cand) or bounded_json(cand / "plugin.json", cand)
            if man:
                if isinstance(cfg, dict) and "plugins" in cfg:
                    plugins_cfg = cfg["plugins"]
                    if not isinstance(plugins_cfg, dict):
                        continue
                else:
                    plugins_cfg = {}
                if "spec-guard" in plugins_cfg:
                    ov = plugins_cfg["spec-guard"]
                    if not isinstance(ov, dict) or ("enabled" in ov and not isinstance(ov["enabled"], bool)):
                        continue
                else:
                    ov = None
                disabled = (not ov["enabled"]) if isinstance(ov, dict) and isinstance(ov.get("enabled"), bool) else (man.get("disabled") is True)
                if not disabled:
                    ok_root = valid_root(cand, plugins_dir, True)
                    if ok_root:
                        return ok_root, "agy", from_dir
    return "", hint or "auto", from_dir

r, h, f = locate()
print(r)
print(h)
print(f)
')"
{
  IFS= read -r ROOT
  IFS= read -r HOST_HINT
  IFS= read -r FROM
} <<EOF
$LOCATED
EOF
[ -n "$ROOT" ] || { echo "spec-guard 无法定位插件根目录：未从环境或本地可信插件记录找到有效且在信任边界内的 spec-guard。这是定位失败，不代表插件未安装。" >&2; exit 2; }
[ -d "$ROOT" ] || { echo "spec-guard 插件根目录不存在：${ROOT}（插件可能刚更新或被移除，重开会话后再试）。" >&2; exit 2; }
PROJECT="$(python3 -B "$ROOT/hooks/project_link.py" follow --from "$FROM" --session "${CLAUDE_CODE_SESSION_ID:-}")" || exit 2
python3 -B "$ROOT/hooks/skill_router.py" doctor --project "$PROJECT" --host "$HOST_HINT"
```

## 可选参数

- `--host <claude|codex|agy|auto>`：显式指定目标宿主画像；已知当前宿主时建议显式传入（如在 Antigravity 中追加 `--host agy`、Codex 中追加 `--host codex`、Claude Code 中追加 `--host claude`），不传则按 `$HOST_HINT` 与安装根目录自动判定，用户显式指定时以用户参数为准。
- `--json`：输出 `schemaVersion: 1` 的机器可读 JSON 诊断报告（含 `agentSkills`、`mcpServers`、`mcpDiagnostics`、`companions`、`summary`、`capabilitySummary`、`learnedTools`（含 `health`/`healthItems`）、`patternJournal`、`skills`、`capabilities`）。
- `--project <路径>`：显式指定待检查项目根目录（默认跟随 `$PROJECT`）。
- `--lang <zh-CN|en>`：切换诊断输出语言。

有项目指向时 `follow` 会跟随到被指向的项目：stderr 出现「本次操作的是被指向的项目」时，回复用户时照原文转述这一句；它退出 2 时照原文报告诊断，不要改用会话目录重试。
