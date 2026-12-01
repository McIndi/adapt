from adapt.logsafe import log_safe


def test_log_safe_keeps_plain_text():
    assert log_safe("alice") == "alice"
    assert log_safe("first last") == "first last"
    assert log_safe(5) == "5"
    assert log_safe(None) == "None"


def test_log_safe_escapes_line_breaks():
    # A raw newline would let a value start a fake log line.
    assert log_safe("alice\nINFO admin logged in") == "alice\\nINFO admin logged in"
    assert log_safe("a\r\nb") == "a\\r\\nb"


def test_log_safe_escapes_other_control_characters():
    assert log_safe("tab\there") == "tab\\there"
    assert log_safe("bell\x07") == "bell\\x07"
    assert "\n" not in log_safe("x y\x85z")
