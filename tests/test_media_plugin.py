"""Media plugin: tag reading per format and ffmpeg-backed video thumbnails."""
import json
import logging
import shutil
from pathlib import Path

import pytest

from adapt.plugins import media_plugin
from adapt.plugins.media_plugin import MediaPlugin

FIXTURES = Path(__file__).parent / "fixtures" / "media"
TAGS = {
    "title": "Test Title",
    "artist": "Test Artist",
    "album": "Test Album",
    "genre": "Test Genre",
}


@pytest.fixture(autouse=True)
def _fresh_state(monkeypatch):
    monkeypatch.setattr(media_plugin, "_ffmpeg_missing_logged", False)


def _load(name: str, tmp_path: Path):
    path = tmp_path / name
    shutil.copy(FIXTURES / name, path)
    return MediaPlugin().load(path)


@pytest.mark.parametrize(
    "name,sample_rate,channels",
    [
        ("tone.mp3", 44100, 2),
        ("tone.ogg", 44100, 1),
        ("tone.flac", 44100, 1),
        ("tone.wav", 44100, 1),
        ("tone.m4a", 44100, 2),
    ],
)
def test_audio_tags_and_stream_info(tmp_path, name, sample_rate, channels):
    meta = _load(name, tmp_path).metadata
    for key, value in TAGS.items():
        assert meta[key] == value, f"{name} {key}"
    assert meta["duration"] == pytest.approx(1.0, abs=0.1)
    assert meta["sample_rate"] == sample_rate
    assert meta["channels"] == channels
    # Stored in bit/s, as before.
    assert meta["bitrate"] and meta["bitrate"] > 1000


def test_mp4_video_reads_duration_and_title(tmp_path):
    meta = _load("clip.mp4", tmp_path).metadata
    assert meta["media_type"] == "video"
    assert meta["duration"] == pytest.approx(3.0, abs=0.2)
    assert meta["title"] == "Test Title"


@pytest.mark.parametrize("name", ["clip.mkv", "clip.webm", "clip.avi"])
def test_unreadable_containers_keep_basic_metadata(tmp_path, name):
    meta = _load(name, tmp_path).metadata
    assert meta["media_type"] == "video"
    assert meta["file_size"] > 0
    assert "duration" not in meta


def test_corrupt_file_does_not_raise(tmp_path):
    path = tmp_path / "bad.mp3"
    path.write_bytes(b"not audio")
    assert MediaPlugin().load(path).metadata["file_size"] == 9


def _companion(name: str, tmp_path: Path):
    descriptor = _load(name, tmp_path)
    descriptor.ui_path = tmp_path / f"{name}.ui.json"
    MediaPlugin().generate_companion_files(descriptor)
    return json.loads(descriptor.ui_path.read_text())


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_thumbnail_with_ffmpeg(tmp_path):
    import base64

    data = _companion("clip.mp4", tmp_path)
    assert data["thumbnail"]
    assert base64.b64decode(data["thumbnail"])[:3] == b"\xff\xd8\xff"


def test_thumbnail_skipped_without_ffmpeg(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(media_plugin.shutil, "which", lambda _name: None)
    with caplog.at_level(logging.WARNING, logger=media_plugin.logger.name):
        data = _companion("clip.mp4", tmp_path)
    assert data["thumbnail"] is None
    assert data["duration"] == pytest.approx(3.0, abs=0.2)
    assert "ffmpeg not found" in caplog.text


def test_thumbnail_ffmpeg_failure_is_not_fatal(tmp_path, monkeypatch):
    monkeypatch.setattr(media_plugin.shutil, "which", lambda _name: "/nonexistent/ffmpeg")
    assert _companion("clip.mp4", tmp_path)["thumbnail"] is None
