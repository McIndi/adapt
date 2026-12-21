"""Fail when an installed Python package is under a GPL or AGPL licence.

Scope: this screens Python package metadata only. It does not inspect
binaries bundled inside wheels, and it does not see programs such as ffmpeg.
Those are reviewed by hand and recorded in THIRD_PARTY_NOTICES.md.

Run it inside an environment where Adapt is installed (no other tool needed):

    python tools/check_licenses.py

It reads each installed distribution's metadata directly with
importlib.metadata. It does not use pip-licenses, which joins different
declarations into one string and hides which one said what.

Declarations read per package: License-Expression, License, and every
"License ::" classifier. Each one is judged on its own:

* An independent GPL or AGPL declaration fails, even when another declaration
  of the same package is permissive. The script does not try to decide
  whether two declarations describe one dual-licence choice. Such a package
  must be reviewed by hand and added to REVIEWED_PACKAGES.
* Inside one declaration, the string is split into tokens on parentheses,
  "/", ",", ";", and the words AND and OR, with or without spaces.
  "A OR B" passes when at least one side passes, so "MIT OR GPL-3.0-only"
  and "LGPL-2.1-only OR GPL-3.0-only" pass. Every other joiner (AND, "/",
  ",", ";", adjacency) means all parts must pass. Parentheses group.
* LGPL alone is allowed. GPL and AGPL fail.
* A declaration that cannot be parsed fails. A License field holding a full
  licence text (several lines, or over 200 characters) is not parsed: it
  fails if it mentions GPL or AGPL anywhere.
* A package with no usable declaration fails. "UNKNOWN", an empty License
  field and the bare classifier "License :: OSI Approved" are not usable and
  never count as a permitted alternative. Such a package passes only if it is
  in REVIEWED_PACKAGES by exact name and version, with a note on where its
  licence was checked.
* There is no exception for "GPL WITH GCC-exception".
"""
from __future__ import annotations

import argparse
import re
import sys
from importlib import metadata

DENIED = re.compile(r"(?<![A-Za-z])A?GPL|GNU General Public|GNU Affero", re.IGNORECASE)
# LGPL names, removed before looking for GPL.
LGPL_NAMES = re.compile(
    r"GNU\s+(?:Library\s+or\s+)?(?:Lesser|Library)\s+General\s+Public"
    r"|(?:Library\s+or\s+)?Lesser\s+General\s+Public"
    r"|LGPL[\w.+-]*",
    re.IGNORECASE,
)

# Packages with no usable licence metadata, reviewed by hand. Key: (lower-case
# name, exact version). Value: where the licence was checked.
REVIEWED_PACKAGES: dict[tuple[str, str], str] = {}

# Package names to skip. Keep empty unless a package is not part of the install.
IGNORED: set[str] = set()

_TOKEN = re.compile(r"\(|\)|/|,|;|\bAND\b|\bOR\b|[^()/,;]+?(?=[()/,;]|\bAND\b|\bOR\b|$)")
_JOINERS = {"/", ",", ";", "AND"}


class _ParseError(ValueError):
    pass


def _atom_denied(atom: str) -> bool:
    if atom.strip().upper() in {"UNKNOWN", "NONE", "NOASSERTION"}:
        return True  # not a licence, so never a permitted alternative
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
    if "\n" in license_text or len(license_text) > 200:
        # A full licence text pasted into the License field, not an
        # identifier. It cannot be parsed, so fail on any GPL or AGPL mention.
        return _atom_denied(license_text)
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


def declarations(dist: metadata.Distribution) -> list[str]:
    """Return each usable, independent licence declaration of a distribution."""
    meta = dist.metadata
    found: list[str] = []
    for key in ("License-Expression", "License"):
        value = (meta.get(key) or "").strip()
        if value and value.upper() not in {"UNKNOWN", "NONE"}:
            found.append(value)
    for classifier in meta.get_all("Classifier") or []:
        if not classifier.startswith("License ::"):
            continue
        parts = [p.strip() for p in classifier.split("::")]
        # "License :: OSI Approved" alone says nothing about the licence.
        if len(parts) > 2 or (len(parts) == 2 and parts[1] != "OSI Approved"):
            found.append(parts[-1])
    return found


def check_distributions(dists) -> list[str]:
    """Return one problem line per failing package."""
    problems = []
    for dist in dists:
        name = dist.metadata.get("Name") or ""
        if not name or name.lower() in IGNORED:
            continue
        version = dist.version or ""
        label = f"{name} {version}"
        if (name.lower(), version) in REVIEWED_PACKAGES:
            continue
        decls = declarations(dist)
        if not decls:
            problems.append(f"{label}: no usable licence metadata")
            continue
        for decl in decls:
            if is_denied(decl):
                problems.append(f"{label}: GPL or unparsable licence declaration ({decl[:80]!r})")
    return sorted(set(problems))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fail when an installed Python package declares a GPL or AGPL "
            "licence, or has no usable licence metadata. LGPL is allowed. "
            "This does not inspect files bundled inside wheels or programs "
            "such as ffmpeg."
        ),
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.parse_args(argv)
    problems = check_distributions(metadata.distributions())
    for line in problems:
        print(line)
    if problems:
        print("Remove the package, or review it and add it to REVIEWED_PACKAGES.")
        return 1
    print("No GPL or AGPL packages found in Python package metadata.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
