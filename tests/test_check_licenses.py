"""Rule tests for tools/check_licenses.py."""
import importlib.util
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "check_licenses", Path(__file__).parent.parent / "tools" / "check_licenses.py"
)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


@pytest.mark.parametrize("text", [
    "MIT",
    "MIT; MIT License",
    "Apache-2.0 OR BSD-3-Clause",
    "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0",
    "LGPL-2.1-only",
    "GNU Lesser General Public License v3 (LGPLv3)",
    "MIT OR GPL-3.0-only",
    "LGPL-2.1-only OR GPL-3.0-only",
    "GPL-2.0-only OR (MIT AND BSD-3-Clause)",
    "(GPL-2.0-only OR LGPL-2.1-or-later) AND MIT",
    "BSD",
])
def test_allowed(text):
    assert not check.is_denied(text)


@pytest.mark.parametrize("text", [
    "GPL-2.0-or-later",
    "GPL-3.0-only",
    "AGPL-3.0-only",
    "GNU General Public License v3 (GPLv3)",
    "GNU Affero General Public License v3",
    "MIT AND GPL-3.0-only",
    "LGPL-2.1-only AND GPL-3.0-only",
    "GPL-2.0-only OR GPL-3.0-only",
    "GPL-2.0-only OR AGPL-3.0-only",
    "(MIT OR BSD-3-Clause) AND GPL-2.0-only",
    "MIT; GPL-2.0-or-later",
    # Legacy slash form is ambiguous, so it fails.
    "LGPL-2.1-only / GPL-3.0-only",
    "MIT / GPL-2.0-only",
    # Unparseable expressions fail closed.
    "MIT OR (GPL-2.0-only",
    "MIT AND",
])
def test_denied(text):
    assert check.is_denied(text)


def test_gcc_exception_needs_review():
    text = "GPL-3.0-or-later WITH GCC-exception-3.1"
    assert check.is_denied(text, "somepackage")
    assert not check.is_denied(text, "numpy")
