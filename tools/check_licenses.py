"""Fail when an installed package is under a GPL or AGPL licence.

Run it inside an environment where Adapt is installed:

    python -m pip install pip-licenses
    python tools/check_licenses.py

It checks every installed distribution, direct and transitive. LGPL is
allowed: Adapt imports LGPL libraries without modifying or bundling them, and
a user can replace them. GPL and AGPL are not allowed, because linking them
into the server could impose their terms on Adapt.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

# "GPL" or "AGPL" not preceded by a letter, so "LGPL" and "Lesser General
# Public" do not match. "GNU General Public" and "GNU Affero" do.
DENIED = re.compile(
    r"(?<![A-Za-z])A?GPL|GNU General Public|GNU Affero",
    re.IGNORECASE,
)
ALLOWED_OVERRIDE = re.compile(r"Lesser|LGPL", re.IGNORECASE)
# pip-licenses is a build-time checker, not something Adapt imports.
IGNORED = {"pip-licenses", "prettytable", "wcwidth"}


def is_denied(license_text: str) -> bool:
    # An expression such as "MIT OR GPL-2.0" is still flagged: the reviewer
    # decides, because the choice may not be ours.
    for part in re.split(r";|\bAND\b|\bOR\b", license_text):
        part = part.strip()
        if DENIED.search(part) and not ALLOWED_OVERRIDE.search(part):
            return True
    return False


def main() -> int:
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
    print("No GPL or AGPL packages found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
