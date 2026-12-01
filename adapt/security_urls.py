from __future__ import annotations

from urllib.parse import quote, unquote, urlsplit


def is_safe_next_path(value: str | None) -> bool:
    if not value:
        return False

    candidate = unquote(value).strip()
    if not candidate:
        return False

    if candidate.startswith("//"):
        return False

    # Browsers read a backslash as a slash and drop tabs and newlines, so
    # "/\evil.example", or a tab inside the path, would leave the site.
    if "\\" in candidate or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in candidate):
        return False

    parsed = urlsplit(candidate)
    if parsed.scheme or parsed.netloc:
        return False

    return candidate.startswith("/")


def normalize_next_path(value: str | None, fallback: str = "/") -> str:
    if not is_safe_next_path(value):
        return fallback
    # Build the path from our own leading slash. Even if a check above
    # missed a case, the result cannot start with "//" and leave the site.
    return "/" + unquote(value).strip().lstrip("/")


def login_redirect_url(next_path: str | None = None, fallback: str = "/") -> str:
    safe_next = normalize_next_path(next_path, fallback=fallback)
    return f"/auth/login?next={quote(safe_next, safe='/')}"
