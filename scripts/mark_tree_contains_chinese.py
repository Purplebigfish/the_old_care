#!/usr/bin/env python3
# -*- coding: utf-8 -*-

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path
from typing import Iterable


CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def _normalize_prefix(prefix: str) -> str:
    # The indentation produced by `tree` may include invisible whitespace.
    # Normalize to plain spaces so we can group by 4 columns reliably.
    prefix = unicodedata.normalize("NFKC", prefix)
    prefix = "".join(" " if ch.isspace() else ch for ch in prefix)
    return prefix


def _depth_from_prefix(prefix: str) -> int:
    prefix = _normalize_prefix(prefix)
    # `tree` uses 4 columns per indent level by default: "│   " or "    ".
    # Sometimes there is an extra trailing space; // 4 makes this more tolerant.
    return len(prefix) // 4


def iter_tree_entries(tree_lines: Iterable[str], root: Path):
    """Yield tuples: (line_index, rel_path, is_dir)."""

    stack: list[str] = []

    for idx, line in enumerate(tree_lines):
        if line.strip() in {"./", "."}:
            continue

        m = re.match(r"^(?P<prefix>[\s│]*)(?P<branch>├──|└──) (?P<name>.+?)\s*$", line)
        if not m:
            continue

        prefix = m.group("prefix")
        name = m.group("name")
        depth = _depth_from_prefix(prefix)

        # Align the directory stack to current depth.
        if depth < 0:
            depth = 0
        stack = stack[:depth]

        rel_path = Path(*stack) / name
        abs_path = root / rel_path
        is_dir = abs_path.is_dir()

        yield idx, rel_path, is_dir

        if is_dir:
            stack.append(name)


def file_contains_cjk(path: Path, max_bytes: int = 50 * 1024 * 1024) -> bool:
    """Detect whether file contains any CJK unified ideographs.

    Best-effort: scan as bytes, decode as UTF-8 (ignore errors) and search.
    Large files are scanned up to max_bytes.
    """

    try:
        with path.open("rb") as f:
            remaining = max_bytes
            while remaining > 0:
                chunk = f.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)

                text = chunk.decode("utf-8", errors="ignore")
                if CJK_RE.search(text):
                    return True

            return False
    except (OSError, PermissionError):
        return False


def main() -> int:
    root = Path.cwd()
    tree_file = root / "file_tree.txt"

    if not tree_file.exists():
        print("Could not find 'file_tree.txt' in the repository root.", file=sys.stderr)
        return 2

    lines = tree_file.read_text(encoding="utf-8").splitlines(keepends=True)

    # Precompute which entries are (file + contains CJK characters).
    contains_map: dict[int, bool] = {}

    for line_idx, rel_path, is_dir in iter_tree_entries(lines, root):
        if is_dir:
            continue

        if rel_path.name == "file_tree.txt":
            continue

        abs_path = root / rel_path
        contains_map[line_idx] = file_contains_cjk(abs_path)

    # Write back: append "#CJK" to filenames that contain CJK characters.
    out_lines: list[str] = []
    for idx, line in enumerate(lines):
        if contains_map.get(idx) is True:
            if "#CJK" in line:
                out_lines.append(line)
            elif "#" in line:
                # If the user added other markers manually, avoid stacking markers.
                out_lines.append(line)
            else:
                out_lines.append(line.rstrip("\n") + " #CJK\n")
        else:
            out_lines.append(line)

    tree_file.write_text("".join(out_lines), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
