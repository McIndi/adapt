"""Allow-list licence check for installed Python packages.

Scope: Python package metadata only. It does not inspect binaries bundled
inside wheels and does not see programs such as ffmpeg. Those are reviewed by
hand and recorded in THIRD_PARTY_NOTICES.md.

Run it where Adapt is installed (no other tool needed):

    python tools/check_licenses.py

Rules. A package passes only if it has at least one usable declaration and
every usable declaration is accepted.

* Declarations: License-Expression, a short License field, and each
  "License ::" classifier, read with importlib.metadata. Each is judged alone.
  A GPL classifier fails even if the License-Expression is permissive.
* Normalise first: whitespace and folded lines collapse to single spaces.
* Accepted: the whole declaration is one entry of ALLOWED (known permissive or
  LGPL identifiers and their usual PyPI spellings), or an SPDX expression
  where every AND operand is accepted and every OR has at least one accepted
  alternative. The other alternatives of an OR are ignored, so
  "MIT OR GPL-3.0-only" passes and "GPL-3.0-only OR LicenseRef-x" fails.
* In an expression, a leaf that is not allowed must still look like one plain
  SPDX id. A leaf with spaces, ";", "/" or "," fails the whole declaration,
  even inside an OR that has an allowed alternative.
* Everything else fails closed: GPL or AGPL outside an accepted OR, WITH
  exceptions, LicenseRef-*, UNKNOWN, semicolons, slashes, commas, unbalanced
  or empty expressions.
* Not usable, so ignored: UNKNOWN or empty fields, empty classifiers, the bare
  "License :: OSI Approved", and a License field that holds a full licence
  text (over 200 characters). That text still fails the package if it
  mentions GPL or AGPL. With no usable declaration the package fails.
* To accept a package after a manual check, add (lower-case name, exact
  version): "note on where the licence was checked" to REVIEWED_PACKAGES.
"""
from __future__ import annotations

import argparse
import re
import sys
from importlib import metadata

_SPDX = [
    "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Apache-2.0",
    "PSF-2.0", "MPL-2.0", "Zlib", "Unlicense", "0BSD", "Python-2.0", "HPND",
    "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later",
]
_LEGACY = [
    "MIT License", "BSD", "BSD License", "BSD 2-Clause", "BSD 3-Clause",
    "BSD 2-Clause License", "BSD 3-Clause License", "New BSD License",
    "Simplified BSD License", "Apache 2.0", "Apache License 2.0",
    "Apache License, Version 2.0", "Apache Software License", "Apache-2",
    "ISC License", "ISC License (ISCL)", "PSF", "Python Software Foundation License",
    "MPL 2.0", "Mozilla Public License 2.0 (MPL 2.0)", "zlib/libpng License",
    "The Unlicense (Unlicense)", "Public Domain", "Historical Permission Notice and Disclaimer (HPND)",
    "LGPL", "LGPLv2", "LGPLv2+", "LGPLv3", "LGPLv3+", "LGPL-2.1", "LGPL-3.0",
    "GNU Library or Lesser General Public License (LGPL)",
    "GNU Lesser General Public License v2 (LGPLv2)",
    "GNU Lesser General Public License v2 or later (LGPLv2+)",
    "GNU Lesser General Public License v3 (LGPLv3)",
    "GNU Lesser General Public License v3 or later (LGPLv3+)",
]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


ALLOWED = {_norm(x).casefold() for x in _SPDX + _LEGACY}

# Packages accepted after a manual check. Key: (lower-case name, exact
# version). Value: where the licence was checked.
REVIEWED_PACKAGES: dict[tuple[str, str], str] = {
    ("numpy", "2.5.5"): (
        "METADATA says BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0. "
        "Checked numpy-2.5.5.dist-info/licenses/LICENSE.txt: bundled parts are "
        "BSD-3-Clause, MIT, Zlib and CC0. CC0-1.0 is not in ALLOWED. The wheel "
        "also lists a GCC runtime under GPL with the GCC exception "
        "(see THIRD_PARTY_NOTICES.md)."
    ),
    ("regex", "2026.12.19"): (
        "METADATA says Apache-2.0 AND CNRI-Python. Checked "
        "regex-2026.12.19.dist-info/licenses/LICENSE.txt: additions are Apache "
        "2.0, derived code is under CNRI's Python 1.6 licence. CNRI-Python is "
        "not in ALLOWED."
    ),
}

_TOKEN = re.compile(r"\(|\)|\bAND\b|\bOR\b|[^()]+?(?=[()]|\bAND\b|\bOR\b|$)")
_GPL = re.compile(r"(?<![A-Za-z])A?GPL|GNU General Public|GNU Affero", re.IGNORECASE)
_LGPL_NAMES = re.compile(
    r"GNU\s+(?:Library\s+or\s+)?(?:Lesser|Library)\s+General\s+Public"
    r"|(?:Library\s+or\s+)?Lesser\s+General\s+Public|LGPL[\w.+-]*",
    re.IGNORECASE,
)


class _Bad(ValueError):
    pass


_SPDX_ID = re.compile(r"[A-Za-z0-9.+-]+")


def _leaf(text: str) -> bool:
    """True for an allowed leaf. A leaf that is neither allowed nor shaped like
    a plain SPDX id (spaces, ";", "/", "," inside) is malformed: reject the
    whole declaration, even inside an OR."""
    text = text.strip()
    if text.casefold() in ALLOWED:
        return True
    if not _SPDX_ID.fullmatch(text):
        raise _Bad(f"malformed leaf {text!r}")
    return False


def _or(tokens, pos):
    ok, pos = _and(tokens, pos)
    while pos < len(tokens) and tokens[pos] == "OR":
        right, pos = _and(tokens, pos + 1)
        ok = ok or right
    return ok, pos


def _and(tokens, pos):
    ok, pos = _primary(tokens, pos)
    while pos < len(tokens) and tokens[pos] == "AND":
        right, pos = _primary(tokens, pos + 1)
        ok = ok and right
    return ok, pos


def _primary(tokens, pos):
    if pos >= len(tokens):
        raise _Bad("unexpected end")
    token = tokens[pos]
    if token == "(":
        ok, pos = _or(tokens, pos + 1)
        if pos >= len(tokens) or tokens[pos] != ")":
            raise _Bad("missing )")
        return ok, pos + 1
    if token in (")", "AND", "OR"):
        raise _Bad(f"unexpected {token}")
    return _leaf(token), pos + 1


def accepted(declaration: str) -> bool:
    """True when the declaration meets the allow rule in the module docstring."""
    text = _norm(declaration)
    if not text:
        return False
    if text.casefold() in ALLOWED:  # one known identifier or spelling
        return True
    tokens = [t.strip() for t in _TOKEN.findall(text) if t.strip()]
    try:
        ok, pos = _or(tokens, 0)
        if pos != len(tokens):
            raise _Bad("trailing tokens")
    except _Bad:
        return False
    return ok


def declarations(dist: metadata.Distribution) -> tuple[list[str], list[str]]:
    """Return (usable declarations, licence texts to scan for GPL)."""
    meta = dist.metadata
    usable: list[str] = []
    texts: list[str] = []
    for key in ("License-Expression", "License"):
        value = _norm(meta.get(key) or "")
        if not value or value.upper() in {"UNKNOWN", "NONE"}:
            continue
        if key == "License" and len(value) > 200:
            texts.append(value)
        else:
            usable.append(value)
    for classifier in meta.get_all("Classifier") or []:
        if not classifier.startswith("License ::"):
            continue
        parts = [p.strip() for p in classifier.split("::")]
        last = parts[-1]
        if not last or last in {"License", "OSI Approved"}:
            continue  # empty or generic: says nothing about the licence
        usable.append(last)
    return usable, texts


def check_distributions(dists) -> list[str]:
    """Return one problem line per failing package."""
    problems = []
    for dist in dists:
        name = dist.metadata.get("Name") or ""
        if not name:
            continue
        version = dist.version or ""
        if (name.lower(), version) in REVIEWED_PACKAGES:
            continue
        label = f"{name} {version}"
        usable, texts = declarations(dist)
        bad = [d for d in usable if not accepted(d)]
        bad += [t[:60] + "..." for t in texts if _GPL.search(_LGPL_NAMES.sub(" ", t))]
        if not usable:
            problems.append(f"{label}: no usable licence declaration")
        for decl in bad:
            problems.append(f"{label}: licence not accepted ({decl[:80]!r})")
    return sorted(set(problems))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Accept installed Python packages only if every licence declaration "
            "is a known permissive or LGPL licence. Fails closed. Does not "
            "inspect files bundled inside wheels or programs such as ffmpeg."
        ),
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.parse_args(argv)
    problems = check_distributions(metadata.distributions())
    for line in problems:
        print(line)
    if problems:
        print(
            "To review a package: check its licence, then add (name, version): "
            "note to REVIEWED_PACKAGES in tools/check_licenses.py."
        )
        return 1
    print("All installed packages have accepted licence declarations.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
