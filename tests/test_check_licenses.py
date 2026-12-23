"""Rule tests for tools/check_licenses.py (allow-list gate)."""
import importlib
import importlib.util
from importlib import metadata
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "check_licenses", Path(__file__).parent.parent / "tools" / "check_licenses.py"
)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


@pytest.mark.parametrize("text", [
    "MIT", "mit", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Apache-2.0",
    "PSF-2.0", "Zlib", "Unlicense", "0BSD", "Python-2.0", "HPND",
    "CC0-1.0", "CNRI-Python", "Apache-2.0 AND CNRI-Python",
    # Grant, 2026-12-23: TCL (ujson) and BlueOak-1.0.0 (sax) are permissive.
    "TCL", "BlueOak-1.0.0", "BSD-3-Clause AND TCL", "tcl", "MIT OR BlueOak-1.0.0",
    "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0",
    "MIT License", "BSD License", "Apache Software License", "ISC License (ISCL)",
    "Apache-2.0 OR BSD-3-Clause",
    "MIT OR Apache-2.0 OR ISC",
    "(MIT AND BSD-3-Clause) OR ISC",
    "Apache-2.0 OR (BSD-2-Clause AND Zlib)",
    "BSD-3-Clause AND 0BSD AND MIT AND Zlib",
    # Ids ending in -AND or -OR are single tokens.
    # Folded (multi-line) expressions parse.
    "MIT OR\n    Apache-2.0",
    "Apache-2.0\n AND\n  MIT",
])
def test_accepted(text):
    assert check.accepted(text)


@pytest.mark.parametrize("text", [
    "",
    "   ",
    "GPL-2.0-or-later",
    "GPL-3.0-only",
    "AGPL-3.0-only",
    "GNU General Public License v3 (GPLv3)",
    "MIT AND GPL-3.0-only",
    "LGPL-2.1-only AND GPL-3.0-only",
    # LGPL and MPL-2.0 are reviewed-only: never accepted by metadata alone.
    "MPL-2.0", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only",
    "LGPL-3.0-or-later", "LGPL-2.1-only OR GPL-3.0-only",
    # A dual licence with any option outside the allow list needs a review entry.
    "MIT OR GPL-3.0-only",
    "MIT OR LGPL-3.0-only",
    "MPL-2.0 OR MIT",
    "Apache-2.0 OR MPL-2.0",
    "GPL-2.0-only OR (MIT AND BSD-3-Clause)",
    "(GPL-2.0-only OR MIT) AND BSD-3-Clause",
    "GPL-3.0-only OR LicenseRef-x OR MIT",
    "MIT OR Foo-AND",
    "Foo-OR OR MIT",
    "GPL-3.0-only OR Foo-AND OR MIT",
    "(Foo-OR AND Foo-AND) OR MIT",
    "MIT OR\r\n GPL-3.0-only",

    "(GPL-2.0-only OR LGPL-2.1-or-later) AND MIT",
    "MIT AND MPL-2.0", "MIT AND LGPL-3.0-only",
    "MPL 2.0", "Mozilla Public License 2.0 (MPL 2.0)", "LGPL", "LGPLv3+",
    "GNU Lesser General Public License v3 (LGPLv3)",
    "GNU Library or Lesser General Public License (LGPL)",
    "GPL-2.0-only OR GPL-3.0-only",
    "GPL-2.0-only OR AGPL-3.0-only",
    "(MIT OR BSD-3-Clause) AND GPL-2.0-only",
    "MIT AND (GPL-2.0-only OR AGPL-3.0-only)",
    # Semicolons, slashes, commas, adjacency: not in the allow list.
    "MIT; GPL-2.0-or-later",
    "MIT OR Apache-2.0; GPL-3.0-only",
    "MIT OR Apache-2.0;GPL-3.0-only",
    "LGPL-2.1-only / GPL-3.0-only",
    "LGPL-2.1/GPL-3.0",
    "LGPL/GPL",
    "LGPL-2.1,GPL-3.0",
    "MIT MIT",
    "GPL or LGPL",
    # Unresolved or unknown identifiers never count as an alternative.
    "LicenseRef-Custom",
    "LicenseRef-Custom OR GPL-3.0-only",
    "GPL-3.0-only OR LicenseRef-Custom",
    "UNKNOWN",
    "UNKNOWN OR GPL-3.0-only",
    "SomethingNew-1.0",
    "GPL-3.0-or-later WITH GCC-exception-3.1",
    "MIT WITH Classpath-exception-2.0",
    "Foo-AND OR Foo-OR",
    "Foo-AND AND MIT",
    "MIT and GPL-3.0-only",
    # Malformed expressions.
    "MIT OR (GPL-2.0-only",
    "MIT OR GPL-2.0-only)",
    "MIT AND",
    "OR MIT",
    "MIT OR OR GPL-3.0-only",
    "MIT AND ()",
    "(LGPL-2.1-only OR",
])
def test_rejected(text):
    assert not check.accepted(text)


# --- Installed-metadata fixtures ---------------------------------------------

def _make_dist(root, name, version="1.0", **fields):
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
    importlib.invalidate_caches()  # metadata caches directory listings by mtime
    return check.check_distributions(metadata.distributions(path=[str(root)]))


def test_permissive_expression_passes(tmp_path):
    _make_dist(tmp_path, "good", License_Expression="MIT")
    assert _problems(tmp_path) == []


def test_a_semicolon_in_license_field_does_not_absorb_gpl(tmp_path):
    _make_dist(tmp_path, "semi", License="MIT OR Apache-2.0; GPL-3.0-only")
    problems = _problems(tmp_path)
    assert len(problems) == 1 and problems[0].startswith("semi 1.0:")


def test_b_empty_classifier_is_not_a_declaration(tmp_path):
    _make_dist(tmp_path, "empty", Classifier=["License ::", "License :: OSI Approved ::"])
    assert [x.split(";")[0] for x in _problems(tmp_path)] == ["empty 1.0: no usable licence declaration"]


def test_b_empty_classifier_does_not_hide_a_bad_declaration(tmp_path):
    _make_dist(
        tmp_path, "empty2", License="GPL-3.0-only", Classifier=["License ::"],
    )
    assert len(_problems(tmp_path)) == 1


def test_c_unresolved_licenseref_does_not_let_gpl_choice_pass(tmp_path):
    _make_dist(tmp_path, "ref", License_Expression="LicenseRef-Custom OR GPL-3.0-only")
    assert len(_problems(tmp_path)) == 1


def test_d_folded_expression_is_accepted(tmp_path):
    _make_dist(tmp_path, "folded", License_Expression="MIT OR\n        Apache-2.0")
    assert _problems(tmp_path) == []


def test_gpl_classifier_fails_next_to_permissive_expression(tmp_path):
    _make_dist(
        tmp_path, "mixed", License_Expression="MIT OR Apache-2.0",
        Classifier=["License :: OSI Approved :: GNU General Public License v3 (GPLv3)"],
    )
    assert len(_problems(tmp_path)) == 1


def test_gpl_license_field_fails_next_to_permissive_classifier(tmp_path):
    _make_dist(
        tmp_path, "mixed2", License="GPL-2.0-only",
        Classifier=["License :: OSI Approved :: MIT License"],
    )
    assert len(_problems(tmp_path)) == 1


@pytest.mark.parametrize("fields", [
    {"Classifier": ["License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)"]},
    {"Classifier": ["License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)"]},
    {"License_Expression": "MPL-2.0"},
    {"License_Expression": "LGPL-2.1-or-later"},
    {"License_Expression": "MIT AND MPL-2.0"},
    {"License_Expression": "MIT", "Classifier": ["License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)"]},
])
def test_lgpl_and_mpl_fail_unless_reviewed(tmp_path, monkeypatch, fields):
    _make_dist(tmp_path, "copyleft", version="3.1", **fields)
    problems = _problems(tmp_path)
    assert len(problems) == 1 and problems[0].startswith("copyleft 3.1:")
    assert "need a review entry" in problems[0]
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("copyleft", "3.1"): "reason"})
    assert _problems(tmp_path) == []
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("copyleft", "3.0"): "older"})
    assert len(_problems(tmp_path)) == 1


def test_dual_licence_with_all_options_allowed_needs_no_entry(tmp_path):
    _make_dist(tmp_path, "dual", License_Expression="Apache-2.0 OR BSD-3-Clause")
    assert _problems(tmp_path) == []


@pytest.mark.parametrize("expression", [
    "MIT OR GPL-3.0-or-later",
    "MIT OR LGPL-3.0-only",
    "Apache-2.0 OR MPL-2.0",
    "MIT OR LicenseRef-Foo",
])
def test_dual_licence_with_a_disallowed_option_needs_a_named_entry(tmp_path, monkeypatch, expression):
    _make_dist(tmp_path, "dualbad", version="5.0", License_Expression=expression)
    problems = _problems(tmp_path)
    assert len(problems) == 1 and problems[0].startswith("dualbad 5.0:")
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("dualbad", "5.0"): "Chose MIT; checked upstream."})
    assert _problems(tmp_path) == []
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("dualbad", "4.0"): "older version"})
    assert len(_problems(tmp_path)) == 1


def _make_record(root, name, files, version="1.0"):
    info = root / f"{name}-{version}.dist-info"
    (info / "RECORD").write_text("".join(f"{f},,\n" for f in files), encoding="utf-8")


def _libs_problems(root, notices):
    importlib.invalidate_caches()
    return check.check_distributions(metadata.distributions(path=[str(root)]), notices_text=notices)


def test_bundled_libs_folder_fails_when_not_in_notices(tmp_path):
    _make_dist(tmp_path, "numpyish", License_Expression="BSD-3-Clause")
    _make_record(tmp_path, "numpyish", ["numpyish/__init__.py", "numpyish.libs/libopenblas-abc.so"])
    problems = _libs_problems(tmp_path, "# Notices\nonly other packages here\n")
    assert len(problems) == 1
    assert problems[0].startswith("numpyish 1.0: bundles shared libraries (numpyish.libs)")


def test_bundled_libs_folder_passes_when_named_in_notices(tmp_path):
    _make_dist(tmp_path, "numpyish", License_Expression="BSD-3-Clause")
    _make_record(tmp_path, "numpyish", ["numpyish.libs/libopenblas-abc.so"])
    assert _libs_problems(tmp_path, "## numpyish wheel\nOpenBLAS, BSD-3-Clause\n") == []
    # Name match ignores case and - _ . differences, but not substrings.
    assert _libs_problems(tmp_path, "NumPyish bundles OpenBLAS") == []
    assert len(_libs_problems(tmp_path, "supernumpyish and numpyish2")) == 1


def test_dylibs_folder_counts(tmp_path):
    _make_dist(tmp_path, "macwheel", License_Expression="MIT")
    _make_record(tmp_path, "macwheel", ["macwheel/.dylibs/libfoo.dylib"])
    problems = _libs_problems(tmp_path, "")
    assert len(problems) == 1 and "(macwheel/.dylibs)" in problems[0]
    assert _libs_problems(tmp_path, "macwheel: libfoo") == []


def test_look_alike_folders_do_not_count(tmp_path):
    _make_dist(tmp_path, "lookalike", License_Expression="MIT")
    _make_record(tmp_path, "lookalike", [
        "lookalike/_libs/algos.so", "lookalike/libs/helper.py",
        "lookalike/dylibs/a.dylib", "lookalike.libs", "lookalike/mylibs/a.so",
    ])
    assert _libs_problems(tmp_path, "") == []


@pytest.mark.parametrize("entry, folder", [
    ("lookalike/vendor.libs/libfoo.so", "lookalike/vendor.libs"),
    ("lookalike/a/b/deep.libs/libfoo.so", "lookalike/a/b/deep.libs"),
    ("lookalike/a/.dylibs/libfoo.dylib", "lookalike/a/.dylibs"),
    ("lookalike\\vendor.libs\\libfoo.dll", "lookalike/vendor.libs"),
    (".dylibs/libfoo.dylib", ".dylibs"),
])
def test_libs_folder_nested_inside_the_package_counts(tmp_path, entry, folder):
    _make_dist(tmp_path, "lookalike", License_Expression="MIT")
    _make_record(tmp_path, "lookalike", ["lookalike/__init__.py", entry])
    problems = _libs_problems(tmp_path, "")
    assert len(problems) == 1 and f"({folder})" in problems[0]
    assert _libs_problems(tmp_path, "lookalike: libfoo, MIT") == []


def test_own_compiled_extension_needs_nothing(tmp_path):
    _make_dist(tmp_path, "ext", License_Expression="MIT")
    _make_record(tmp_path, "ext", ["ext/_core.cp314-win_amd64.pyd", "ext/_core.so", "ext/libs/helper.py"])
    assert _libs_problems(tmp_path, "") == []


def test_reviewed_package_still_needs_notices_for_bundled_libs(tmp_path, monkeypatch):
    _make_dist(tmp_path, "revlibs", License_Expression="MPL-2.0")
    _make_record(tmp_path, "revlibs", ["revlibs.libs/libx.so"])
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("revlibs", "1.0"): "reviewed"})
    assert len(_libs_problems(tmp_path, "")) == 1
    assert _libs_problems(tmp_path, "revlibs") == []



def test_blocked_licence_fails_even_when_reviewed_name_differs(tmp_path):
    _make_dist(tmp_path, "blocked", License_Expression="AGPL-3.0-only")
    _make_dist(tmp_path, "nc", License="CC-BY-NC-4.0")
    assert len(_problems(tmp_path)) == 2


def test_unknown_classifier_fails(tmp_path):
    _make_dist(tmp_path, "prop", Classifier=["License :: Other/Proprietary License"])
    assert len(_problems(tmp_path)) == 1


@pytest.mark.parametrize("fields", [
    {},
    {"License": "UNKNOWN"},
    {"License": ""},
    {"Classifier": ["License :: OSI Approved"]},
    {"Classifier": ["Programming Language :: Python :: 3"]},
])
def test_missing_or_unknown_metadata_fails(tmp_path, fields):
    _make_dist(tmp_path, "nolicence", **fields)
    assert [x.split(";")[0] for x in _problems(tmp_path)] == ["nolicence 1.0: no usable licence declaration"]


def test_message_names_package_and_version(tmp_path):
    _make_dist(tmp_path, "badpkg", version="4.2", License="GPL-3.0-only")
    assert _problems(tmp_path)[0].startswith("badpkg 4.2: licence not accepted")


def test_reviewed_package_needs_exact_name_and_version(tmp_path, monkeypatch):
    _make_dist(tmp_path, "reviewed", version="2.0", License="Artistic-2.0")
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("reviewed", "2.0"): "checked"})
    assert _problems(tmp_path) == []
    monkeypatch.setattr(check, "REVIEWED_PACKAGES", {("reviewed", "1.9"): "older"})
    assert len(_problems(tmp_path)) == 1


def test_long_legacy_text_needs_another_accepted_declaration(tmp_path):
    body = "Permissive text. All rights reserved." + " x" * 120
    _make_dist(tmp_path, "onlytext", License=body)
    problems = _problems(tmp_path)
    assert len(problems) == 1
    assert problems[0].startswith("onlytext 1.0:") and "REVIEWED_PACKAGES" in problems[0]


def test_contradictory_long_legacy_notice_fails(tmp_path):
    body = (
        "Permission is hereby granted, free of charge, to any person obtaining a copy of this "
        "software and associated documentation files (the MIT License).\n\nSome files are licensed under the GNU General Public License v3."
    )
    assert len(body) > 200
    _make_dist(tmp_path, "contra", License=body.replace("\n", "\n        "))
    assert any(p.startswith("contra 1.0:") for p in _problems(tmp_path))
    _make_dist(tmp_path, "contra2", License=body.replace("\n", "\n        "), License_Expression="MIT")
    assert any(p.startswith("contra2") for p in _problems(tmp_path))


def test_expression_with_hyphenated_and_or_ids_in_metadata(tmp_path):
    _make_dist(tmp_path, "hy", License_Expression="MIT OR LicenseRef-Foo-AND")
    assert len(_problems(tmp_path)) == 1


def test_full_licence_text_field(tmp_path):
    body = "BSD 3-Clause License\n Copyright (c) 2008, Someone, Inc.\n All rights reserved." + " x" * 100
    _make_dist(tmp_path, "texty", License=body.replace("\n", "\n        "), License_Expression="BSD-3-Clause")
    assert _problems(tmp_path) == []


def test_full_licence_text_mentioning_gpl_fails(tmp_path):
    body = "Some text\n licensed under the GNU General Public License v2." + " x" * 100
    _make_dist(tmp_path, "gpltexty", License=body.replace("\n", "\n        "), License_Expression="MIT")
    assert len(_problems(tmp_path)) == 1


def test_reviewed_list_entries_are_exact_and_explained():
    assert set(check.REVIEWED_PACKAGES) == {("certifi", "2026.11.20")}
    for (name, version), reason in check.REVIEWED_PACKAGES.items():
        assert name == name.lower() and version
        assert len(reason) > 40


def test_reviewed_list_matches_the_licence_policy_for_certifi(tmp_path):
    _make_dist(
        tmp_path, "certifi", version="2026.11.20", License_Expression="MPL-2.0",
        Classifier=["License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)"],
    )
    assert _problems(tmp_path) == []
    other = tmp_path / "newer"
    other.mkdir()
    _make_dist(other, "certifi", version="2026.12.1", License_Expression="MPL-2.0")
    assert len(_problems(other)) == 1
