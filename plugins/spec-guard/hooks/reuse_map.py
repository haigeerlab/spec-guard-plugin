"""Read-only, bounded codebase reuse map injected once per non-quiet design/build phase.

Zero disk writes, zero symlink following, strict path/symbol allowlists, and
monotonic deadline fail-open so hook latency stays bounded and prompt-safe.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import time
from pathlib import Path

MAX_CHARS = 2000
DEFAULT_BUDGET_SEC = 1.5
GIT_TIMEOUT_SEC = 0.5
MAX_FILES = 4000
MAX_SCAN_DEPTH = 6
MAX_FILE_BYTES = 65536
MAX_SYMBOLS_PER_DIR = 20

SAFE_PATH = re.compile(r"^[A-Za-z0-9._/@+\-]{1,260}\Z")
SAFE_SYMBOL = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,79}\Z")

SKIP_DIRS = frozenset({
    ".git", "node_modules", "dist", "build", "out", "vendor", "venv", ".venv",
    "__pycache__", ".next", "target", "tests", "__tests__", "fixtures",
    "spec", "tasks", ".agent", ".epiq", ".github", ".gitlab",
})
SKIP_FILE_RE = re.compile(
    r"(?:_test\.[^/]+|\.test\.[^/]+|\.spec\.[^/]+|\.min\.[^/]+|\.d\.ts)\Z",
    re.IGNORECASE,
)
SHARED_DIR_RE = re.compile(
    r"(?:^|/)(?:utils?|helpers?|lib|common|shared|services?|components?|hooks?|core|models?|schemas?|api)(?:/|\Z)",
    re.IGNORECASE,
)
SUPPORTED_EXTS = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".sh"})

_PY_SYM = re.compile(r"^(?:async\s+def|def|class)\s+([A-Za-z][A-Za-z0-9_]*)\b", re.MULTILINE)
_JS_EXPORT_SYM = re.compile(
    r"^export\s+(?:default\s+)?(?:async\s+)?(?:function\*?|class|const|let|var|type|interface|enum)\s+([A-Za-z][A-Za-z0-9_]*)\b",
    re.MULTILINE,
)
_JS_TOP_SYM = re.compile(r"^(?:async\s+)?(?:function\*?|class)\s+([A-Za-z][A-Za-z0-9_]*)\b", re.MULTILINE)
_GO_SYM = re.compile(r"^(?:func|type)\s+([A-Z][A-Za-z0-9_]*)\b", re.MULTILINE)
_RS_SYM = re.compile(
    r"^pub(?:\([^)]*\))?\s+(?:async\s+)?(?:unsafe\s+)?(?:fn|struct|enum|trait|type|const)\s+([A-Za-z][A-Za-z0-9_]*)\b",
    re.MULTILINE,
)
_SH_SYM = re.compile(r"^(?:function\s+)?([A-Za-z][A-Za-z0-9_]*)\s*\(\s*\)", re.MULTILINE)

_EXTRACTORS = {
    ".py": (_PY_SYM,),
    ".js": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".jsx": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".ts": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".tsx": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".mjs": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".cjs": (_JS_EXPORT_SYM, _JS_TOP_SYM),
    ".go": (_GO_SYM,),
    ".rs": (_RS_SYM,),
    ".sh": (_SH_SYM,),
}


def _valid_candidate(rel: str) -> bool:
    """Return True only when `rel` passes character allowlists and noise filters."""
    if not rel or not SAFE_PATH.fullmatch(rel):
        return False
    if rel.startswith("/") or rel.endswith("/") or "//" in rel:
        return False
    parts = rel.split("/")
    for part in parts[:-1]:
        if part in (".", "..") or part in SKIP_DIRS or part.startswith("."):
            return False
    name = parts[-1]
    if name in (".", "..") or name.startswith(".") or SKIP_FILE_RE.search(name):
        return False
    return os.path.splitext(name)[1].lower() in SUPPORTED_EXTS


def _git_files(root: Path, deadline: float) -> list[str] | None:
    """Enumerate tracked files via `git ls-files -z` within a strict timeout."""
    if not (root / ".git").exists():
        return None
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return []
    timeout = max(0.05, min(GIT_TIMEOUT_SEC, remaining))
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    raw_items = proc.stdout.decode("utf-8", errors="replace").split("\0")
    candidates: list[str] = []
    for item in raw_items:
        if _valid_candidate(item):
            candidates.append(item)
            if len(candidates) >= MAX_FILES:
                break
    return candidates


def _scandir_files(root: Path, deadline: float) -> list[str]:
    """Fallback bounded non-symlink filesystem walk."""
    candidates: list[str] = []
    stack: list[tuple[Path, str, int]] = [(root, "", 0)]
    while stack and len(candidates) < MAX_FILES:
        if time.monotonic() >= deadline:
            break
        cur_dir, prefix, depth = stack.pop()
        try:
            with os.scandir(cur_dir) as it:
                entries = sorted(it, key=lambda entry: entry.name)
        except OSError:
            continue
        subdirs: list[tuple[Path, str, int]] = []
        for entry in entries:
            if time.monotonic() >= deadline or len(candidates) >= MAX_FILES:
                break
            name = entry.name
            if name in (".", "..") or name.startswith("."):
                continue
            try:
                if entry.is_symlink():
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                is_file = not is_dir and entry.is_file(follow_symlinks=False)
            except OSError:
                continue
            rel = "%s/%s" % (prefix, name) if prefix else name
            if is_dir:
                if depth < MAX_SCAN_DEPTH and name not in SKIP_DIRS and SAFE_PATH.fullmatch(rel):
                    subdirs.append((Path(entry.path), rel, depth + 1))
            elif is_file and _valid_candidate(rel):
                candidates.append(rel)
        for item in reversed(subdirs):
            stack.append(item)
    return candidates


def _read_safe_text(root: Path, rel: str) -> str:
    """Verify every path segment is non-symlink, then read at most MAX_FILE_BYTES."""
    cur = root
    parts = rel.split("/")
    try:
        root_st = os.lstat(cur)
        if not stat.S_ISDIR(root_st.st_mode):
            return ""
        for part in parts[:-1]:
            cur = cur / part
            st = os.lstat(cur)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
                return ""
        target = cur / parts[-1]
        st = os.lstat(target)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            return ""
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(target), flags)
        try:
            fst = os.fstat(fd)
            if not stat.S_ISREG(fst.st_mode):
                return ""
            raw = os.read(fd, MAX_FILE_BYTES)
        finally:
            os.close(fd)
    except OSError:
        return ""
    return raw.decode("utf-8", errors="replace")


def _extract_symbols(ext: str, text: str) -> list[str]:
    """Extract allowlisted top-level public symbol names from source text."""
    patterns = _EXTRACTORS.get(ext)
    if not patterns or not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for pattern in patterns:
        for match in pattern.finditer(text):
            sym = match.group(1)
            if sym not in seen and SAFE_SYMBOL.fullmatch(sym):
                seen.add(sym)
                found.append(sym)
    return found


def _format_map(by_dir: dict[str, list[str]], zh: bool, max_chars: int) -> str:
    """Format directory-grouped symbols strictly within `max_chars`."""
    if not by_dir or max_chars <= 0:
        return ""
    header = (
        "代码库复用地图（已有共享模块，优先复用；需要细节再读文件）："
        if zh else
        "Codebase reuse map (reuse existing shared code first; read a file only when details are needed):"
    )
    omit_tpl = "（另有 %d 个目录未列出）" if zh else "(%d more directories omitted)"
    if len(header) >= max_chars:
        return ""

    ordered_dirs = sorted(by_dir, key=lambda d: (0 if SHARED_DIR_RE.search(d) else 1, d))
    lines = [header]
    used = len(header)
    listed = 0
    total = len(ordered_dirs)

    for idx, dir_key in enumerate(ordered_dirs):
        syms = by_dir[dir_key]
        shown = syms[:MAX_SYMBOLS_PER_DIR]
        sym_str = ", ".join(shown) + (", ..." if len(syms) > MAX_SYMBOLS_PER_DIR else "")
        line = "- %s/: %s" % (dir_key, sym_str)
        rem = total - 1 - idx
        reserve = (1 + len(omit_tpl % rem)) if rem > 0 else 0
        if used + 1 + len(line) + reserve <= max_chars:
            lines.append(line)
            used += 1 + len(line)
            listed += 1
            continue
        # When the very first directory has long symbol lists, trim symbols to fit within budget if possible.
        if listed == 0:
            prefix = "- %s/: " % dir_key
            avail = max_chars - used - 1 - reserve - len(prefix)
            if avail > 0:
                trimmed: list[str] = []
                cur_len = 0
                for sym in shown:
                    add = len(sym) + (2 if trimmed else 0)
                    if cur_len + add + 5 > avail:
                        break
                    trimmed.append(sym)
                    cur_len += add
                if trimmed:
                    short_line = prefix + ", ".join(trimmed) + ", ..."
                    lines.append(short_line)
                    listed += 1
        break

    if listed == 0:
        return ""
    omitted = total - listed
    if omitted > 0:
        lines.append(omit_tpl % omitted)
    return "\n".join(lines)


def build_map(
    root: str | Path,
    zh: bool = False,
    budget_sec: float = DEFAULT_BUDGET_SEC,
    max_chars: int = MAX_CHARS,
) -> str:
    """Return a prompt-safe compact directory->symbols map, or "" on empty/disabled/timeout."""
    if budget_sec <= 0 or max_chars <= 0:
        return ""
    try:
        root_path = Path(root)
        if not root_path.is_dir() or root_path.is_symlink():
            return ""
        deadline = time.monotonic() + budget_sec
        files = _git_files(root_path, deadline)
        if files is None:
            files = _scandir_files(root_path, deadline)
        if not files:
            return ""

        files.sort(key=lambda rel: (0 if SHARED_DIR_RE.search(rel) else 1, rel))
        by_dir: dict[str, list[str]] = {}
        seen_per_dir: dict[str, set[str]] = {}

        for rel in files:
            if time.monotonic() >= deadline:
                break
            text = _read_safe_text(root_path, rel)
            if not text:
                continue
            ext = os.path.splitext(rel)[1].lower()
            syms = _extract_symbols(ext, text)
            if not syms:
                continue
            parent = rel.rsplit("/", 1)[0] if "/" in rel else "."
            bucket = by_dir.setdefault(parent, [])
            seen = seen_per_dir.setdefault(parent, set())
            for sym in syms:
                if sym not in seen:
                    seen.add(sym)
                    bucket.append(sym)
                    if len(bucket) > MAX_SYMBOLS_PER_DIR:
                        break
        return _format_map(by_dir, zh, max_chars)
    except Exception:
        return ""
