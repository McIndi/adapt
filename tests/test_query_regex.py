import pytest

from adapt.utils.query import MAX_REGEX_LENGTH, InvalidQueryError, apply_filter

ROWS = [{"name": "Alice"}, {"name": "Bob"}]


def test_regex_filter_matches():
    assert apply_filter(ROWS, {"name": {"$regex": "^A"}}) == [{"name": "Alice"}]


def test_regex_filter_rejects_invalid_pattern():
    with pytest.raises(InvalidQueryError):
        apply_filter(ROWS, {"name": {"$regex": "("}})


def test_regex_filter_rejects_long_pattern():
    with pytest.raises(InvalidQueryError):
        apply_filter(ROWS, {"name": {"$regex": "a" * (MAX_REGEX_LENGTH + 1)}})


def test_regex_filter_rejects_non_string():
    with pytest.raises(InvalidQueryError):
        apply_filter(ROWS, {"name": {"$regex": 5}})


def test_regex_filter_stops_slow_pattern():
    # Overlapping alternatives backtrack for a very long time on this input.
    rows = [{"name": "a" * 40 + "!"}]
    with pytest.raises(InvalidQueryError, match="too long"):
        apply_filter(rows, {"name": {"$regex": "^(a|aa)+$"}})


def test_regex_filter_keeps_re_syntax():
    # Lookarounds and backreferences still work, as they did with re.
    assert apply_filter(ROWS, {"name": {"$regex": "(?<=A)lice"}}) == [{"name": "Alice"}]
    assert apply_filter([{"name": "abab"}], {"name": {"$regex": r"^(ab)\1$"}}) == [{"name": "abab"}]
