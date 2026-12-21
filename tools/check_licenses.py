"""Fail when an installed Python package is under a GPL or AGPL licence.

Scope: this screens Python package metadata only (the License field and the
licence classifiers that pip-licenses reads). It does not inspect binaries
bundled inside wheels, and it does not see programs such as ffmpeg. Those are
reviewed by hand and recorded in THIRD_PARTY_NOTICES.md.

Run it inside an environment where Adapt is installed:

    python -m pip install pip-licenses
    python tools/check_licenses.py

Rule, applied to each package's licence string:

* Strings joined by ";" (pip-licenses joins several metadata sources this
  way) all have to pass.
* In an SPDX expression, "A OR B" passes when at least one side passes, so
  "MIT OR GPL-3.0-only" and "LGPL-2.1-only OR GPL-3.0-only" pass because the
  user can pick the permissive or LGPL option. "A AND B" needs both sides.
  Parentheses group.
* A legacy slash form such as "LGPL-2.1-only / GPL-3.0-only" is ambiguous (it
  may mean AND), so it is treated as AND and fails when any part is GPL.
* LGPL is allowed. GPL and AGPL fail. An expression that cannot be parsed
  fails.
* "GPL ... WITH GCC-exception" (the GCC Runtime Library Exception) fails
  unless the package is in REVIEWED_GCC_EXCEPTION below.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

# "GPL" or "AGPL" not preceded by a letter, so "LGPL" does not match.
DENIED = re.compile(
    r"(?<![A-Za-z])A?GPL|GNU General Public|GNU Affero",
    re.IGNORECASE,
)
LGPL = re.compile(r"Lesser|LGPL|GNU Library", re.IGNORECASE)
GCC_EXCEPTION = re.compile(r"GCC[- ]exception|GCC Runtime Library Exception", re.IGNORECASE)

# Reviewed exceptions. Each entry needs a reason. Review by the project owner
# or counsel is still pending; see THIRD_PARTY_NOTICES.md.
REVIEWED_GCC_EXCEPTION = {
    # NumPy wheels bundle libgfortran/libgcc inside libscipy_openblas. Their
    # licence text names "GPL-3.0-or-later WITH GCC-exception-3.1". The
    # exception allows linking into non-GPL programs. The package metadata
    # does not currently show this, so the entry only matters if it starts to.
    "numpy",
}

# pip-licenses is a build-time checker, not something Adapt imports.
IGNORED = {"pip-licenses", "prettytable", "wcwidth"}

_TOKEN = re.compile(r"\(|\)|\bAND\b|\bOR\b|[^()]+?(?=\(|\)|\bAND\b|\bOR\b|$)")


def _atom_denied(atom: str, package: str) -> bool:
    atom = atom.strip()
    if not atom:
        return False
    if GCC_EXCEPTION.search(atom):
        return package.lower() not in REVIEWED_GCC_EXCEPTION and bool(DENIED.search(atom))
    if LGPL.search(atom):
        return False
    return bool(DENIED.search(atom))


def _parse_or(tokens: list[str], pos: int, package: str) -> tuple[bool, int]:
    denied, pos = _parse_and(tokens, pos, package)
    alternatives = [denied]
    while pos < len(tokens) and tokens[pos] == "OR":
        denied, pos = _parse_and(tokens, pos + 1, package)
        alternatives.append(denied)
    return all(alternatives), pos


def _parse_and(tokens: list[str], pos: int, package: str) -> tuple[bool, int]:
    denied, pos = _parse_primary(tokens, pos, package)
    while pos < len(tokens) and tokens[pos] == "AND":
        right, pos = _parse_primary(tokens, pos + 1, package)
        denied = denied or right
    return denied, pos


def _parse_primary(tokens: list[str], pos: int, package: str) -> tuple[bool, int]:
    if pos >= len(tokens):
        raise ValueError("unexpected end of expression")
    token = tokens[pos]
    if token == "(":
        denied, pos = _parse_or(tokens, pos + 1, package)
        if pos >= len(tokens) or tokens[pos] != ")":
            raise ValueError("missing )")
        return denied, pos + 1
    if token in (")", "AND", "OR"):
        raise ValueError(f"unexpected {token}")
    # Legacy slash form: ambiguous, so treat as AND.
    parts = re.split(r"\s+/\s+", token)
    return any(_atom_denied(p, package) for p in parts), pos + 1


def is_denied(license_text: str, package: str = "") -> bool:
    """True when the licence string fails the rule in the module docstring."""
    for part in license_text.split(";"):
        part = part.strip()
        if not part:
            continue
        # Only parse as an SPDX expression when it has SPDX operators.
        # Free text such as a classifier "(GPLv3)" must keep its parentheses.
        if re.search(r"\b(AND|OR)\b", part):
            tokens = [t.strip() for t in _TOKEN.findall(part) if t.strip()]
            try:
                denied, pos = _parse_or(tokens, 0, package)
                if pos != len(tokens):
                    raise ValueError("trailing tokens")
            except ValueError:
                return True  # fail closed
        else:
            denied = any(_atom_denied(p, package) for p in re.split(r"\s+/\s+", part))
        if denied:
            return True
    return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fail when an installed Python package has a GPL or AGPL licence "
            "in its package metadata. LGPL is allowed. This does not inspect "
            "files bundled inside wheels or programs such as ffmpeg."
        ),
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.parse_args(argv)
    out = subprocess.run(
        [sys.executable, "-m", "piplicenses", "--format=json", "--with-system"],
        check=True, capture_output=True, text=True,
    ).stdout
    bad = [
        p for p in json.loads(out)
        if p["Name"].lower() not in IGNORED and is_denied(p["License"], p["Name"])
    ]
    for p in bad:
        print(f"GPL-licensed package: {p['Name']} {p['Version']} ({p['License']})")
    if bad:
        print("Remove the package or ask for a licence review.")
        return 1
    print("No GPL or AGPL packages found in Python package metadata.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
