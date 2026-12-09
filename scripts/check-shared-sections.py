#!/usr/bin/env python3
"""Check that CLAUDE.md and AGENTS.md keep identical line-anchored shared sections."""
from pathlib import Path
import re
import sys

BLOCK = re.compile(r"^<!-- shared:begin -->\r?\n(.*?)^<!-- shared:end -->[ \t]*$", re.MULTILINE | re.DOTALL)
FILES = ("CLAUDE.md", "AGENTS.md")


def main(root: str) -> int:
    blocks = {}
    for name in FILES:
        path = Path(root, name)
        if not path.is_file():
            print(f"  ❌ 缺少 {name}", file=sys.stderr)
            return 1
        text = path.read_text(encoding="utf-8")
        if text.count("<!-- shared:begin -->") != text.count("<!-- shared:end -->"):
            print(f"  ❌ {name} 的 shared 标记不配对", file=sys.stderr)
            return 1
        blocks[name] = BLOCK.findall(text)
    if not blocks[FILES[0]]:
        print(f"  ❌ {FILES[0]} 没有找到完整共享段", file=sys.stderr)
        return 1
    if blocks[FILES[0]] != blocks[FILES[1]]:
        print(f"  ❌ {FILES[0]} 与 {FILES[1]} 的共享段不一致", file=sys.stderr)
        return 1
    print("  ✅ CLAUDE.md 与 AGENTS.md 共享段逐字一致")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "."))
