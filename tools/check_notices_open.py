"""Fail while THIRD_PARTY_NOTICES.md has an unresolved item.

An unresolved item is a line that starts with "OPEN:" (after optional list or
quote marks). Each such line names the component and the missing fact. They are
fine in the source repository. A closed build must not ship while any exists.

    python tools/check_notices_open.py [path-to-notices]

Exit 0 when there are none, 1 when there are (each is printed), 2 when the file
is missing.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "THIRD_PARTY_NOTICES.md"
_OPEN = re.compile(r"^[\s>*-]*OPEN:", re.IGNORECASE)


def open_items(text: str) -> list[tuple[int, str]]:
    """Return (line number, line) for each OPEN line outside fenced code blocks."""
    items, fenced = [], False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and _OPEN.match(line):
            items.append((number, line.strip()))
    return items


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT
    if not path.is_file():
        print(f"{path}: not found")
        return 2
    items = open_items(path.read_text(encoding="utf-8"))
    for number, line in items:
        print(f"{path.name}:{number}: {line}")
    if items:
        print(f"{len(items)} OPEN item(s) in {path.name}: resolve them before a closed build.")
        return 1
    print(f"No OPEN items in {path.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
