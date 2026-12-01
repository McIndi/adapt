"""
adapt.utils.query
Utility functions for applying query parameters to data.
"""
from typing import List, Dict, Any, Optional
import logging

import regex

logger = logging.getLogger(__name__)


class InvalidQueryError(ValueError):
    """A filter in the request is not valid. The API returns 400."""


def apply_filter(rows: List[Dict[str, Any]], filter_dict: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Apply filter conditions to a list of row dictionaries."""
    if not filter_dict:
        return rows

    filtered = []
    for row in rows:
        if _matches_all_conditions(row, filter_dict):
            filtered.append(row)
    return filtered


def _matches_all_conditions(row: Dict[str, Any], conditions: Dict[str, Any]) -> bool:
    """Check if row matches all filter conditions."""
    for key, condition in conditions.items():
        if key == "$and":
            # Handle $and operator for multiple conditions
            if isinstance(condition, list):
                for sub_condition in condition:
                    if isinstance(sub_condition, dict):
                        if not _matches_all_conditions(row, sub_condition):
                            return False
                    else:
                        return False  # Invalid $and format
            else:
                return False  # $and must be a list
        elif key not in row:
            return False
        elif isinstance(condition, dict):
            # Advanced conditions: {"$gt": 100}, {"$contains": "text"}
            if not _matches_condition(row[key], condition):
                return False
        else:
            # Simple equality
            if row[key] != condition:
                return False
    return True


MAX_REGEX_LENGTH = 200
# One slow match ends the request with a 400, so a request spends at most
# this long on a pattern that backtracks badly.
REGEX_TIMEOUT_SECONDS = 0.1


def _regex_search(pattern: Any, value: Any) -> bool:
    """Run a $regex filter. The pattern comes from the caller by design.

    It uses the regex package, which accepts the same syntax as re and can
    stop a match after a timeout. A pattern that is too long, not valid or
    too slow raises InvalidQueryError, which the API returns as a 400.
    """
    if not isinstance(pattern, str) or len(pattern) > MAX_REGEX_LENGTH:
        raise InvalidQueryError(f"$regex must be a string of at most {MAX_REGEX_LENGTH} characters")
    try:
        return regex.search(pattern, str(value), timeout=REGEX_TIMEOUT_SECONDS) is not None
    except regex.error as exc:
        raise InvalidQueryError(f"Invalid $regex pattern: {exc}") from exc
    except TimeoutError as exc:
        raise InvalidQueryError("$regex pattern took too long to match") from exc


def _matches_condition(value: Any, condition: Dict[str, Any]) -> bool:
    """Check if value matches a condition dict."""
    for op, val in condition.items():
        if op == "$gt" and not (value > val if value is not None else False):
            return False
        elif op == "$gte" and not (value >= val if value is not None else False):
            return False
        elif op == "$lt" and not (value < val if value is not None else False):
            return False
        elif op == "$lte" and not (value <= val if value is not None else False):
            return False
        elif op == "$contains" and (val not in str(value) if value is not None else True):
            return False
        elif op == "$startswith" and (not str(value).startswith(val) if value is not None else True):
            return False
        elif op == "$regex" and (not _regex_search(val, value) if value is not None else True):
            return False
        elif op == "$eq" and value != val:
            return False
        elif op == "$ne" and value == val:
            return False
    return True


def apply_sort(rows: List[Dict[str, Any]], sort_key: str, order: str = "asc") -> List[Dict[str, Any]]:
    """Sort rows by a key."""
    if not sort_key:
        return rows
    reverse = order.lower() == "desc"
    try:
        return sorted(rows, key=lambda x: x.get(sort_key, ""), reverse=reverse)
    except TypeError:
        # Handle mixed types by converting to strings for sorting
        return sorted(rows, key=lambda x: str(x.get(sort_key, "")), reverse=reverse)


def apply_pagination(rows: List[Dict[str, Any]], offset: int = 0, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    """Apply offset and limit to rows."""
    start = offset or 0
    end = start + limit if limit else None
    return rows[start:end]