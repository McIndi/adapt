from adapt.security_urls import is_safe_next_path, normalize_next_path, login_redirect_url


def test_is_safe_next_path_accepts_relative_paths():
    assert is_safe_next_path("/") is True
    assert is_safe_next_path("/profile") is True
    assert is_safe_next_path("/admin/?tab=users") is True


def test_is_safe_next_path_rejects_external_and_protocol_relative():
    assert is_safe_next_path("https://evil.example") is False
    assert is_safe_next_path("//evil.example") is False
    assert is_safe_next_path("javascript:alert(1)") is False


def test_normalize_next_path_fallback():
    assert normalize_next_path("https://evil.example") == "/"
    assert normalize_next_path(None) == "/"


def test_login_redirect_url_encodes_safe_next():
    assert login_redirect_url("/admin/") == "/auth/login?next=/admin/"
    assert login_redirect_url("https://evil.example") == "/auth/login?next=/"


def test_is_safe_next_path_rejects_backslash_and_control_characters():
    # Browsers treat "\" as "/" and drop tabs and newlines, so each of
    # these would send the user to //evil.example.
    for value in ("/\\evil.example", "/%5Cevil.example", "/\t/evil.example",
                  "/%09/evil.example", "/\n/evil.example", "/%0A/evil.example"):
        assert is_safe_next_path(value) is False, value
        assert normalize_next_path(value) == "/", value


def test_normalize_next_path_keeps_safe_paths():
    assert normalize_next_path("/admin/") == "/admin/"
    assert normalize_next_path("/ui/data?page=2") == "/ui/data?page=2"
    assert normalize_next_path("%2Fadmin%2F") == "/admin/"
