"""THIRD_PARTY_NOTICES.md must list the direct dependencies in pyproject.toml."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def test_notices_table_matches_direct_dependencies():
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    wanted = {_norm(re.split(r"[<>=!~\[; ]", d, maxsplit=1)[0]) for d in deps}
    text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    section = text.split("## Direct Python dependencies", 1)[1].split("\n## ", 1)[0]
    listed = {_norm(m) for m in re.findall(r"^\| ([A-Za-z0-9_.-]+) \|", section, re.M)} - {"package"}
    assert listed == wanted


def test_reviewed_packages_are_explained_in_notices():
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_licenses", ROOT / "tools" / "check_licenses.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for name, version in mod.REVIEWED_PACKAGES:
        assert name in text and version in text
