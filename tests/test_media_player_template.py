"""Media player template shows stored units as stored."""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

TEMPLATE_DIR = Path(__file__).parent.parent / "adapt" / "templates"


def _render(**extra):
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    context = {
        "filename": "clip.mp4",
        "media_url": "/media/clip.mp4",
        "media_type": "video",
        "extension": "mp4",
        "user": None,
    }
    context.update(extra)
    return env.get_template("media_player.html").render(**context)


def test_bitrate_uses_bits_per_second_like_other_stored_units():
    html = _render(bitrate=128000, duration=1.5, sample_rate=44100, channels=2)
    assert "128000 bit/s" in html
    assert "kbps" not in html
    assert "1.50 seconds" in html
    assert "44100 Hz" in html

    hidden = _render(bitrate=None)
    assert "Bitrate" not in hidden
