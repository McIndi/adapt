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
