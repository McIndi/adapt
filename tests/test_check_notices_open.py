"""Tests for tools/check_notices_open.py (closed-build gate)."""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "check_notices_open", Path(__file__).parent.parent / "tools" / "check_notices_open.py"
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


def _run(tmp_path, text):
    path = tmp_path / "N.md"
    path.write_text(text, encoding="utf-8")
    return mod.main([str(path)])


def test_no_open_lines_passes(tmp_path, capsys):
    assert _run(tmp_path, "# Notices\nAll known.\nAn OPEN: in the middle is prose.\n") == 0
    assert "No OPEN items" in capsys.readouterr().out


def test_open_line_fails_and_is_printed(tmp_path, capsys):
    assert _run(tmp_path, "# Notices\nOPEN: libfoo in bar 1.0: source version unproven.\n") == 1
    assert "N.md:2: OPEN: libfoo" in capsys.readouterr().out


def test_list_item_and_quote_markers_count(tmp_path):
    assert _run(tmp_path, "- OPEN: a\n") == 1
    assert _run(tmp_path, "> open: b\n") == 1
    assert _run(tmp_path, "  * OPEN: c\n") == 1


def test_open_inside_a_code_block_is_licence_text_not_a_marker(tmp_path):
    assert _run(tmp_path, "```\nOPEN: quoted licence text\n```\n") == 0


def test_missing_file(tmp_path):
    assert mod.main([str(tmp_path / "none.md")]) == 2


def test_real_open_lines_name_a_component_and_a_missing_fact():
    text = mod.DEFAULT.read_text(encoding="utf-8")
    for number, line in mod.open_items(text):
        assert len(line) > 60 and "," in line[:60], (number, line)
