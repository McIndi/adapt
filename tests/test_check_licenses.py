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
    "GNU Library or Lesser General Public License (LGPL)",
    "GNU Lesser General Public License v2 or later (LGPLv2+)",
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
    # Slash, comma and semicolon forms, spaced and compact.
    "LGPL-2.1-only / GPL-3.0-only",
    "LGPL-2.1/GPL-3.0",
    "LGPL/GPL",
    "LGPL / GPL",
    "LGPL /GPL",
    "LGPL/ GPL",
    "LGPL-2.1,GPL-3.0",
    "LGPL-2.1 , GPL-3.0",
    "LGPL-2.1;GPL-3.0",
    "MIT / GPL-2.0-only",
    "MIT/GPL-2.0-only",
    "GPL or LGPL",
    # An OR inside an AND does not rescue the GPL part.
    "MIT AND (GPL-2.0-only OR AGPL-3.0-only)",
    # Malformed expressions fail closed.
    "MIT OR (GPL-2.0-only",
    "MIT OR GPL-2.0-only)",
    "MIT AND",
    "OR MIT",
    "MIT OR OR GPL-3.0-only",
    "MIT //GPL-3.0-only",
    "MIT AND ()",
    "(LGPL-2.1-only OR",
])
def test_denied(text):
    assert check.is_denied(text)


def test_gcc_exception_has_no_exception():
    # No package is exempt. The GCC runtime in NumPy wheels is not in the
    # package metadata (see THIRD_PARTY_NOTICES.md), so no allowlist exists.
    text = "GPL-3.0-or-later WITH GCC-exception-3.1"
    assert check.is_denied(text)
    assert not hasattr(check, "REVIEWED_GCC_EXCEPTION")
    assert check.is_denied("BSD-3-Clause AND GPL-2.0-only")


# --- Installed-metadata fixtures -------------------------------------------

from importlib import metadata  # noqa: E402


def _make_dist(root, name, version="1.0", **fields):
    """Write a fake .dist-info with the given metadata and return the root."""
    info = root / f"{name}-{version}.dist-info"
    info.mkdir(parents=True)
    lines = ["Metadata-Version: 2.4", f"Name: {name}", f"Version: {version}"]
    for key, values in fields.items():
        key = key.replace("_", "-")
        for value in values if isinstance(values, list) else [values]:
            lines.append(f"{key}: {value}")
    (info / "METADATA").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


def _problems(root):
    return check.check_distributions(metadata.distributions(path=[str(root)]))


def test_permissive_expression_passes(tmp_path):
    _make_dist(tmp_path, "good", License_Expression="MIT")
    assert _problems(tmp_path) == []


def test_gpl_classifier_fails_next_to_permissive_expression(tmp_path):
    # The flattened pip-licenses string hid this case.
    _make_dist(
        tmp_path, "mixed",
        License_Expression="MIT OR Apache-2.0",
        Classifier=["License :: OSI Approved :: GNU General Public License v3 (GPLv3)"],
    )
    assert len(_problems(tmp_path)) == 1


def test_gpl_license_field_fails_next_to_permissive_classifier(tmp_path):
    _make_dist(
        tmp_path, "mixed2", License="GPL-2.0-only",
        Classifier=["License :: OSI Approved :: MIT License"],
    )
    assert len(_problems(tmp_path)) == 1


def test_lgpl_classifier_passes(tmp_path):
    _make_dist(
        tmp_path, "lgpl",
        Classifier=["License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)"],
    )
    assert _problems(tmp_path) == []


def test_each_declaration_is_checked_on_its_own(tmp_path):
    _make_dist(
        tmp_path, "dual", License_Expression="MIT OR GPL-3.0-only",
        Classifier=["License :: OSI Approved :: MIT License"],
    )
    assert _problems(tmp_path) == []


@pytest.mark.parametrize("fields", [
    {},
    {"License": "UNKNOWN"},
    {"License": ""},
    {"Classifier": ["License :: OSI Approved"]},
    {"Classifier": ["Programming Language :: Python :: 3"]},
])
def test_missing_or_unknown_metadata_fails(tmp_path, fields):
    _make_dist(tmp_path, "nolicence", **fields)
    assert _problems(tmp_path) == ["nolicence 1.0: no usable licence metadata"]


def test_unknown_is_not_a_permitted_alternative(tmp_path):
    _make_dist(tmp_path, "u", License="UNKNOWN OR GPL-3.0-only")
    assert len(_problems(tmp_path)) == 1


def test_reviewed_package_allowlist_needs_exact_name_and_version(tmp_path, monkeypatch):
    _make_dist(tmp_path, "reviewed", version="2.0")
    monkeypatch.setattr(
        check, "REVIEWED_PACKAGES", {("reviewed", "2.0"): "checked on PyPI page"}
    )
    assert _problems(tmp_path) == []
    monkeypatch.setattr(
        check, "REVIEWED_PACKAGES", {("reviewed", "1.9"): "older version only"}
    )
    assert len(_problems(tmp_path)) == 1


def test_reviewed_allowlist_does_not_cover_gpl_in_other_versions(tmp_path, monkeypatch):
    _make_dist(tmp_path, "pkg", version="3.0", License="GPL-3.0-only")
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("pkg", "2.0"): "old"})
    assert len(_problems(tmp_path)) == 1


def test_full_licence_text_field(tmp_path):
    _make_dist(tmp_path, "texty", License="BSD 3-Clause License\n Copyright (c) 2008, Someone, Inc.\n All rights reserved.")
    assert _problems(tmp_path) == []
    _make_dist(tmp_path, "gpltexty", License="Some text\n This is licensed under the GNU General Public License v2.")
    assert len(_problems(tmp_path)) == 1
