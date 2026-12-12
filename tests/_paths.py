"""Path bootstrap for tests residing in the repository-root `tests/` directory."""
from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = REPO_ROOT / "plugins" / "spec-guard"
HOOKS_DIR = PLUGIN_ROOT / "hooks"


def ensure_hooks_on_path() -> Path:
    """Idempotently prepend `plugins/spec-guard/hooks` to `sys.path` and return it."""
    hooks_str = str(HOOKS_DIR)
    if hooks_str not in sys.path:
        sys.path.insert(0, hooks_str)
    return HOOKS_DIR
