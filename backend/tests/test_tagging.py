import base64
from pathlib import Path
import shutil

import mutagen
from mutagen.flac import Picture
from mutagen.mp4 import MP4Cover
import pytest

from app.tagging import tag_audio


FIXTURES = Path(__file__).parent / "fixtures" / "audio"
TAGS = {
    "title": "테스트 노래", "artist": "Singer, Guest", "album": "Test Album",
    "album_artist": "Album Artist", "track_number": 3, "year": "2026",
}


def read_tags_and_cover(path):
    audio = mutagen.File(path, easy=False)
    assert audio.info.length > 0  # The file remains readable as actual audio.
    if path.suffix == ".mp3":
        values = {key: str(audio[frame]) for key, frame in {
            "title": "TIT2", "artist": "TPE1", "album": "TALB",
            "album_artist": "TPE2", "track_number": "TRCK", "year": "TDRC",
        }.items()}
        pictures = audio.tags.getall("APIC")
        assert len(pictures) == 1
        picture = pictures[0]
        assert picture.type == 3
        return values, picture.data, picture.mime
    if path.suffix == ".m4a":
        values = {key: audio[atom][0] for key, atom in {
            "title": "\u00a9nam", "artist": "\u00a9ART", "album": "\u00a9alb",
            "album_artist": "aART", "year": "\u00a9day",
        }.items()}
        values["track_number"] = str(audio["trkn"][0][0])
        assert len(audio["covr"]) == 1
        cover = audio["covr"][0]
        mime = "image/png" if cover.imageformat == MP4Cover.FORMAT_PNG else "image/jpeg"
        return values, bytes(cover), mime

    values = {key: audio[field][0] for key, field in {
        "title": "title", "artist": "artist", "album": "album",
        "album_artist": "albumartist", "track_number": "tracknumber", "year": "date",
    }.items()}
    if path.suffix == ".flac":
        assert len(audio.pictures) == 1
        picture = audio.pictures[0]
    else:
        assert len(audio["metadata_block_picture"]) == 1
        picture = Picture(base64.b64decode(audio["metadata_block_picture"][0]))
    assert picture.type == 3
    return values, picture.data, picture.mime


@pytest.mark.parametrize("extension", ["mp3", "flac", "m4a", "opus", "ogg"])
def test_metadata_and_artwork_survive_save_and_replace_existing_values(tmp_path, extension):
    audio = tmp_path / f"track.{extension}"
    shutil.copyfile(FIXTURES / f"silence.{extension}", audio)
    # Exercise creation of a new tag container, not just ffmpeg's existing tags.
    untagged = mutagen.File(audio)
    untagged.delete()

    tag_audio(audio, TAGS, FIXTURES / "cover.jpg")
    values, cover, mime = read_tags_and_cover(audio)
    assert values == {key: str(value) for key, value in TAGS.items()}
    assert cover == (FIXTURES / "cover.jpg").read_bytes()
    assert mime == "image/jpeg"

    replacement = {**TAGS, "title": "Replacement", "artist": "New Singer", "track_number": 8}
    tag_audio(audio, replacement, FIXTURES / "cover.png")
    values, cover, mime = read_tags_and_cover(audio)
    assert values == {key: str(value) for key, value in replacement.items()}
    assert cover == (FIXTURES / "cover.png").read_bytes()
    assert mime == "image/png"


def test_unsupported_wav_is_reported_without_changing_audio(tmp_path):
    audio = tmp_path / "track.wav"
    original = (FIXTURES / "silence.wav").read_bytes()
    audio.write_bytes(original)
    with pytest.raises(NotImplementedError, match="MIME type"):
        tag_audio(audio, TAGS, FIXTURES / "cover.jpg")
    assert audio.read_bytes() == original


def test_corrupt_audio_is_rejected(tmp_path):
    audio = tmp_path / "corrupt.bin"
    audio.write_bytes(b"This is not an audio file.")
    with pytest.raises(ValueError, match="Unsupported or corrupted"):
        tag_audio(audio, TAGS)
