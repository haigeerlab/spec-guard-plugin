#!/usr/bin/env python3
"""Validate and atomically edit an explicitly delimited managed block."""

from __future__ import print_function

import difflib
import os
import re
import sys
import tempfile


class BlockError(Exception):
    """Invalid block or marker structure."""


def fail(message):
    print("声明块无效：%s" % message, file=sys.stderr)
    raise SystemExit(1)


def _fail_with(message, error_cls=None):
    if error_cls is not None:
        raise error_cls(message)
    fail(message)


def locate_lines(lines, begin, end, error_cls=None):
    begins = [index for index, line in enumerate(lines) if line.strip() == begin]
    ends = [index for index, line in enumerate(lines) if line.strip() == end]
    if len(begins) != 1 or len(ends) != 1:
        _fail_with("BEGIN 和 END 必须各恰好出现一次（当前 %d/%d）" % (len(begins), len(ends)), error_cls)
    if begins[0] >= ends[0]:
        _fail_with("BEGIN 必须位于 END 之前", error_cls)
    return begins[0], ends[0]


def locate(path, begin, end):
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            lines = handle.readlines()
    except OSError as error:
        fail("无法读取 %s：%s" % (path, error))
    start, finish = locate_lines(lines, begin, end)
    return lines, start, finish


LOCAL_BEGIN = "<!-- BEGIN:spec-guard-local -->"
LOCAL_END = "<!-- END:spec-guard-local -->"


def local_section(block, error_cls=None):
    """(start, end) indexes of the one local section inside block lines, or None; malformed -> fail."""
    begins = [index for index, line in enumerate(block) if line.strip() == LOCAL_BEGIN]
    ends = [index for index, line in enumerate(block) if line.strip() == LOCAL_END]
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
        _fail_with("本地段标记 %s / %s 必须各恰好出现一次且 BEGIN 在前（当前 %d/%d）"
                   % (LOCAL_BEGIN, LOCAL_END, len(begins), len(ends)), error_cls)
    return begins[0], ends[0]


def _text(lines):
    return [line.rstrip("\r\n") for line in lines if line.strip()]


_UNIT_START = re.compile(r"([-*+]|\d+[.)])(\s|$)|#|\||<!--")
_FENCE = re.compile(r"(`{3,}|~{3,})")


def _units(lines):
    """reflow-tolerant-replace: [(shown, key, raw)] per list item or paragraph, so a formatter that only re-wraps lines
    (or changes whitespace) removes nothing. shown joins the unit's lines with one space; key drops all whitespace
    and the continuation lines' `>` prefixes; raw is the unit as written (whitespace-only-preview counts the units
    whose raw text differs). Lines inside a code fence are one unit each."""
    units, current, fence = [], None, None
    for raw in lines:
        line = raw.strip()
        if fence:
            units.append(([line], False, [raw.rstrip("\r\n")]))
            current = None
            if line.startswith(fence) and not line.lstrip("`~").strip():
                fence = None
            continue
        if not line:
            current = None
            continue
        match = _FENCE.match(line)
        if match:
            fence = match.group(1)
            units.append(([line], False, [raw.rstrip("\r\n")]))
            current = None
            continue
        quoted = line.startswith(">")
        content = line.lstrip("> ").strip() if quoted else line
        if current is not None and current[1] == quoted and not _UNIT_START.match(content):
            current[0].append(content)
            current[2].append(raw.rstrip("\r\n"))
            continue
        current = ([line], quoted, [raw.rstrip("\r\n")])
        units.append(current)
        if content.startswith(("#", "|", "<!--")):
            current = None  # headings, table rows and comments never take continuation lines
    return [(" ".join(rows), re.sub(r"\s+", "", "".join(rows)), "\n".join(raws)) for rows, _quoted, raws in units]


def _keys(units):
    return set(unit[1] for unit in units)


def compose(body, local):
    """convention-block-blank-lines: the block's inner lines, with one blank line inside each marker and around the local section."""
    while body and not body[0].strip():
        body = body[1:]
    while body and not body[-1].strip():
        body = body[:-1]
    inner = ["\n"] + body
    if local:
        inner += ["\n"] + local
    return inner + ["\n"]


def _blank_changes(old, new):
    """(blank lines added, blank lines removed) going from old to new block lines."""
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in ("delete", "replace"):
            removed += sum(1 for line in old[i1:i2] if not line.strip())
        if tag in ("insert", "replace"):
            added += sum(1 for line in new[j1:j2] if not line.strip())
    return added, removed


def plan_remove_lines(lines, begin, end, known_names, error_cls=None, preserve_whitespace=False):
    """Compute removal preview & output from in-memory lines without touching disk."""
    start, finish = locate_lines(lines, begin, end, error_cls=error_cls)
    block = lines[start + 1:finish]
    section = local_section(block, error_cls=error_cls)
    inner = block[section[0] + 1:section[1]] if section else []
    current = block[:section[0]] + block[section[1] + 1:] if section else block
    if inner and not inner[-1].endswith(("\n", "\r")):
        inner[-1] += "\n"
    known_text = _known(known_names)
    removed = _units(current)
    needs_accept = [unit[0] for unit in removed if unit[1] not in known_text]
    output = lines[:start] + inner + lines[finish + 1:]
    if not preserve_whitespace:
        # Retain the historical one-blank-line normalization when no local section was kept,
        # never stripping blank lines that belong inside `spec-guard-local`.
        if not inner:
            if len(output) > start > 0 and output[start - 1].strip() == "" and start < len(output) and output[start].strip() == "":
                del output[start]
        # 末尾块最多回收 1 个安装分隔空行：原文件以 \n 结尾时逐字节还原；
        # 原文件无末尾换行时，安装会补齐行尾 \n 与分隔空行，拆除仅回收分隔空行并保留规范行尾 \n。
        if start == len(output) and start > 0 and output[start - 1].strip() == "":
            del output[start - 1]
    return {
        "total_lines": finish - start + 1,
        "removed": removed,
        "needs_accept": needs_accept,
        "known_text": known_text,
        "has_local_section": bool(section),
        "kept_local_lines": len(_text(inner)),
        "removed_count": finish - start + 1 - len(inner),
        "output_text": "".join(output),
    }


def plan_replace_lines(lines, begin, end, body_lines, known_names, error_cls=None):
    """Compute block replacement preview & output from in-memory lines without touching disk."""
    start, finish = locate_lines(lines, begin, end, error_cls=error_cls)
    body = list(body_lines)
    if body and not body[-1].endswith(("\n", "\r")):
        body[-1] += "\n"
    block = lines[start + 1:finish]
    section = local_section(block, error_cls=error_cls)
    local = block[section[0]:section[1] + 1] if section else []
    current = block[:section[0]] + block[section[1] + 1:] if section else block
    if local and not local[-1].endswith(("\n", "\r")):
        local[-1] += "\n"
    # reflow-tolerant-replace: compared per list item or paragraph, ignoring line wrapping and whitespace.
    new_units, old_units = _units(body), _units(current)
    new_keys, old_keys = _keys(new_units), _keys(old_units)
    removed = [unit for unit in old_units if unit[1] not in new_keys]
    added = [unit[0] for unit in new_units if unit[1] not in old_keys]
    # whitespace-only-preview: units kept by the comparison above whose text as written still changes.
    new_raws = set((unit[1], unit[2]) for unit in new_units)
    rewrapped = sum(1 for unit in old_units if unit[1] in new_keys and (unit[1], unit[2]) not in new_raws)
    known_text = _known(known_names)
    needs_accept = [unit[0] for unit in removed if unit[1] not in known_text]
    inner = compose(body, local)
    blank_added, blank_removed = _blank_changes(block, inner)
    return {
        "removed": removed,
        "added": added,
        "rewrapped": rewrapped,
        "known_text": known_text,
        "needs_accept": needs_accept,
        "blank_added": blank_added,
        "blank_removed": blank_removed,
        "unchanged": inner == block,
        "local_lines": len(local),
        "replaced_count": finish - start - 1,
        "output_text": "".join(lines[: start + 1] + inner + lines[finish:]),
    }


def _options(rest, action):
    """[--known FILE]... [--accept-removals] [--dry-run] [--check] -> (known, accept, dry, check)."""
    rest = list(rest)
    known, accept, dry, check = [], False, False, False
    while rest:
        option = rest.pop(0)
        if option == "--known" and rest:
            known.append(rest.pop(0))
        elif option == "--accept-removals":
            accept = True
        elif option == "--dry-run":
            dry = True
        elif option == "--check" and action == "replace":
            check = True
        else:
            raise SystemExit("unknown %s option: %s" % (action, option))
    return known, accept, dry, check


def _known(names):
    known_text = set()
    for name in names:
        with open(name, "r", encoding="utf-8", newline="") as handle:
            known_text.update(_keys(_units(handle.readlines())))
    return known_text


def _refuse(lines):
    print("these lines are not in the template and would be removed; move them into the local section "
          "(%s ... %s) or re-run with --accept-removals:" % (LOCAL_BEGIN, LOCAL_END), file=sys.stderr)
    for line in lines:
        print("  - %s" % line, file=sys.stderr)
    raise SystemExit(3)


def atomic_write(path, content):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    mode = os.stat(path).st_mode & 0o777
    descriptor, temporary = tempfile.mkstemp(prefix=".spec-guard-block-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main(argv):
    if argv[1:2] == ["compose"] and len(argv) == 3:
        # compose <body>: a new block's inner lines on stdout (setup-convention writes them between the markers)
        with open(argv[2], "r", encoding="utf-8", newline="") as handle:
            body = handle.readlines()
        if body and not body[-1].endswith(("\n", "\r")):
            body[-1] += "\n"
        sys.stdout.write("".join(compose(body, [])))
        return
    if len(argv) < 5:
        raise SystemExit("usage: managed-block.py <validate|replace|remove> <file> <begin> <end> [template] [options]")
    action, path, begin, end = argv[1:5]
    lines, start, finish = locate(path, begin, end)
    if action == "validate":
        local_section(lines[start + 1:finish])
        print(finish - start + 1)
        return
    if action == "replace":
        # replace <file> <begin> <end> <body> [--known FILE]... [--accept-removals] [--dry-run] [--check]
        # --check (review-residual-fixes): only the refusal below -- exit 3 with the same message, else 0; writes nothing.
        # convention-block-local-lines: the local section is carried over verbatim at the end of the new block;
        # removing any other line that is not in a --known template needs --accept-removals.
        if len(argv) < 6:
            raise SystemExit("replace requires a template path")
        known, accept, dry, check = _options(argv[6:], "replace")
        with open(argv[5], "r", encoding="utf-8", newline="") as handle:
            body = handle.readlines()
        plan = plan_replace_lines(lines, begin, end, body, known)
        if dry:
            for shown, key, _raw in plan["removed"]:
                print("will remove: %s%s" % (shown, "" if key in plan["known_text"] else "   [needs --accept-removals]"))
            for line in plan["added"]:
                print("will add: %s" % line)
            if plan["rewrapped"]:
                print("will adjust whitespace or line wrapping: %d paragraph(s)" % plan["rewrapped"])
            if plan["blank_added"] or plan["blank_removed"]:
                print("will adjust blank lines: add %d, remove %d" % (plan["blank_added"], plan["blank_removed"]))
            if plan["unchanged"]:
                print("block content unchanged")
            if plan["local_lines"]:
                print("keeps the local section (%d lines)" % plan["local_lines"])
            return
        if plan["needs_accept"] and not accept:
            _refuse(plan["needs_accept"])
        if check:
            return
        atomic_write(path, plan["output_text"])
        print(plan["replaced_count"])
        return
    if action == "remove":
        # remove <file> <begin> <end> [--known FILE]... [--accept-removals] [--dry-run]
        # teardown-local-section: the local section's lines stay where the block was (markers dropped);
        # removing any other line that is not in a --known template needs --accept-removals.
        known, accept, dry, _check = _options(argv[5:], "remove")
        plan = plan_remove_lines(lines, begin, end, known)
        if dry:
            for shown, key, _raw in plan["removed"]:
                print("will remove: %s%s" % (shown, "" if key in plan["known_text"] else "   [needs --accept-removals]"))
            if plan["has_local_section"]:
                print("keeps the local section in place (%d lines)" % plan["kept_local_lines"])
            return
        if plan["needs_accept"] and not accept:
            _refuse(plan["needs_accept"])
        atomic_write(path, plan["output_text"])
        # removed line count, then the number of local-section lines left in place
        print("%d %d" % (plan["removed_count"], plan["kept_local_lines"]))
        return
    raise SystemExit("unknown action: %s" % action)


if __name__ == "__main__":
    main(sys.argv)
