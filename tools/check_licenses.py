"""Fail when an installed Python package is under a GPL or AGPL licence.

Scope: this screens Python package metadata only (the License field and the
licence classifiers that pip-licenses reads). It does not inspect binaries
bundled inside wheels, and it does not see programs such as ffmpeg. Those are
reviewed by hand and recorded in THIRD_PARTY_NOTICES.md.

Run it inside an environment where Adapt is installed:

    python -m pip install pip-licenses
    python tools/check_licenses.py

Rule, applied to each package's licence string:

* The string is split into tokens on parentheses, "/", ",", ";", and the
  words AND and OR, with or without spaces around them.
* "A OR B" passes when at least one side passes, so "MIT OR GPL-3.0-only" and
  "LGPL-2.1-only OR GPL-3.0-only" pass: the user can pick the permissive or
  LGPL option. Parentheses group.
* Every other joiner ("AND", "/", ",", ";", or plain adjacency) means all
  parts must pass. "LGPL-2.1/GPL-3.0" and "LGPL / GPL" therefore fail.
* A part fails if it names GPL or AGPL, after LGPL names are set aside. LGPL
  alone is allowed.
* Anything that cannot be parsed (dangling operator, unbalanced parenthesis,
  empty group) fails.
* There are no exceptions. "GPL ... WITH GCC-exception" fails too. A package
  that needs one must be reviewed by hand and this script changed on purpose.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

DENIED = re.compile(r"(?<![A-Za-z])A?GPL|GNU General Public|GNU Affero", re.IGNORECASE)
# LGPL names, removed before looking for GPL.
LGPL_NAMES = re.compile(
    r"GNU\s+(?:Library\s+or\s+)?(?:Lesser|Library)\s+General\s+Public"
    r"|(?:Library\s+or\s+)?Lesser\s+General\s+Public"
    r"|LGPL[\w.+-]*",
    re.IGNORECASE,
)

# pip-licenses is a build-time checker, not something Adapt imports.
IGNORED = {"pip-licenses", "prettytable", "wcwidth"}

_TOKEN = re.compile(r"\(|\)|/|,|;|\bAND\b|\bOR\b|[^()/,;]+?(?=[()/,;]|\bAND\b|\bOR\b|$)")
_JOINERS = {"/", ",", ";", "AND"}


class _ParseError(ValueError):
    pass


def _atom_denied(atom: str) -> bool:
    return bool(DENIED.search(LGPL_NAMES.sub(" ", atom)))


def _parse_or(tokens: list[str], pos: int) -> tuple[bool, int]:
    denied, pos = _parse_and(tokens, pos)
    alternatives = [denied]
    while pos < len(tokens) and tokens[pos] == "OR":
        denied, pos = _parse_and(tokens, pos + 1)
        alternatives.append(denied)
    return all(alternatives), pos


def _parse_and(tokens: list[str], pos: int) -> tuple[bool, int]:
    denied, pos = _parse_primary(tokens, pos)
    while pos < len(tokens) and tokens[pos] not in ("OR", ")"):
        if tokens[pos] in _JOINERS:
            pos += 1
        right, pos = _parse_primary(tokens, pos)  # adjacency also means AND
        denied = denied or right
    return denied, pos


def _parse_primary(tokens: list[str], pos: int) -> tuple[bool, int]:
    if pos >= len(tokens):
        raise _ParseError("unexpected end")
    token = tokens[pos]
    if token == "(":
        denied, pos = _parse_or(tokens, pos + 1)
        if pos >= len(tokens) or tokens[pos] != ")":
            raise _ParseError("missing )")
        return denied, pos + 1
    if token in _JOINERS or token in ("OR", ")"):
        raise _ParseError(f"unexpected {token}")
    return _atom_denied(token), pos + 1


def is_denied(license_text: str) -> bool:
    """True when the licence string fails the rule in the module docstring."""
    tokens = [t.strip() for t in _TOKEN.findall(license_text) if t.strip()]
    if not tokens:
        return False
    try:
        denied, pos = _parse_or(tokens, 0)
        if pos != len(tokens):
            raise _ParseError("trailing tokens")
    except _ParseError:
        return True  # fail closed
    return denied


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
        if p["Name"].lower() not in IGNORED and is_denied(p["License"])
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
