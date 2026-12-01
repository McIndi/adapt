"""Make values from requests safe to write to a log line."""
from __future__ import annotations

from typing import Any


def log_safe(value: Any) -> str:
    """Return value as text with line breaks and control characters escaped.

    A newline in a username or a path parameter could otherwise start a fake
    log line. Use it for any text that comes from a request.
    """
    text = str(value)
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    return "".join(ch if ch.isprintable() or ch == " " else repr(ch)[1:-1] for ch in text)
