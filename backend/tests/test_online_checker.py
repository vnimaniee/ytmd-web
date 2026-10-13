import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock, call

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_online_compatibility.py"
spec = importlib.util.spec_from_file_location("online_checker", SCRIPT)
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


@pytest.fixture
def online_mocks(monkeypatch):
    album = {
        "title": "Public Album", "tracks": [{"title": "First"}, {"title": "Second"}],
        "audioPlaylistId": "OLAK5uy_test",
    }
    mocks = {
        "search_albums": Mock(return_value=[{"browseId": "MPRE_test", "title": "Album"}]),
        "search_artists": Mock(return_value=[{"browseId": "UC_test", "artist": "Singer"}]),
        "resolve_album_browse_id": Mock(return_value="MPRE_test"),
        "get_album_details": Mock(return_value=album),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(checker.music, name, mock)
    mocks["extract"] = Mock(return_value=("https://media.test/audio?secret=signature", {}, {"codec": "opus", "bitrate": 160}))
    monkeypatch.setattr(checker, "_extract_stream", mocks["extract"])
    return mocks


def test_manual_checker_covers_languages_and_extracts_only_one_selected_track(tmp_path, online_mocks):
    report_path = tmp_path / "report.json"
    assert checker.main([
        "--query", "Singer", "--album-url", "MPRE_test", "--languages", "en,ko,en",
        "--track-index", "2", "--report", str(report_path),
    ]) == 0
    report = json.loads(report_path.read_text())
    assert report["ok"]
    assert report["scope"] == "full"
    assert len(report["checks"]) == 7
    assert all(item["status"] == "passed" for item in report["checks"])
    assert set(report["packages"]) == {"ytmusicapi", "yt-dlp", "requests"}
    online_mocks["search_albums"].assert_has_calls([call("Singer", "en"), call("Singer", "ko")])
    online_mocks["search_artists"].assert_has_calls([call("Singer", "en"), call("Singer", "ko")])
    online_mocks["extract"].assert_called_once_with("OLAK5uy_test", 2)
    assert "secret=signature" not in report_path.read_text()


def test_metadata_only_check_explicitly_skips_audio_extraction(tmp_path, online_mocks, capsys):
    online_mocks["extract"].side_effect = RuntimeError("Sign in to confirm you're not a bot")
    report_path = tmp_path / "report.json"
    assert checker.main(["--skip-audio-extraction", "--report", str(report_path)]) == 0
    report = json.loads(report_path.read_text())
    assert report["ok"]
    assert report["scope"] == "metadata-only"
    assert len(report["checks"]) == 7
    assert all(item["status"] == "passed" for item in report["checks"][:-1])
    skipped = report["checks"][-1]
    assert skipped["name"] == "audio URL extraction"
    assert skipped["status"] == "skipped"
    assert "--skip-audio-extraction" in skipped["reason"]
    assert "not checked" in skipped["reason"]
    assert "error" not in skipped
    assert "SKIP audio URL extraction" in capsys.readouterr().out
    online_mocks["extract"].assert_not_called()


@pytest.mark.parametrize("skip_audio", [False, True])
@pytest.mark.parametrize("search", ["search_albums", "search_artists"])
def test_empty_live_search_is_a_failure_not_a_successful_empty_result(online_mocks, search, skip_audio):
    online_mocks[search].return_value = []
    report = checker.run_checks("Singer", "MPRE_test", ["en"], 1, skip_audio_extraction=skip_audio)
    assert not report["ok"]
    assert sum(item["status"] == "failed" for item in report["checks"]) == 1
    if skip_audio:
        online_mocks["extract"].assert_not_called()
    else:
        online_mocks["extract"].assert_called_once()


@pytest.mark.parametrize("skip_audio", [False, True])
def test_failed_album_lookup_skips_extraction_and_returns_failure(online_mocks, tmp_path, skip_audio):
    online_mocks["get_album_details"].return_value = None
    report_path = tmp_path / "report.json"
    args = ["--report", str(report_path)]
    if skip_audio:
        args.append("--skip-audio-extraction")
    assert checker.main(args) == 1
    report = json.loads(report_path.read_text())
    assert report["checks"][-1]["status"] == "skipped"
    assert not report["ok"]
    online_mocks["extract"].assert_not_called()


@pytest.mark.parametrize("extracted", [("", {}, {"codec": "opus"}), ("https://media.test/audio", {}, {"codec": "none"})])
def test_unusable_extracted_stream_is_a_failure(online_mocks, extracted):
    online_mocks["extract"].return_value = extracted
    report = checker.run_checks("Singer", "MPRE_test", ["en"], 1)
    assert report["checks"][-1]["status"] == "failed"
    assert not report["ok"]


def test_upstream_exception_produces_diagnostics_without_signed_urls(online_mocks, capsys):
    online_mocks["extract"].side_effect = RuntimeError("Forbidden: https://media.test/audio?token=secret")
    report = checker.run_checks("Singer", "MPRE_test", ["en"], 1)
    assert report["checks"][-1]["error"] == "RuntimeError: Forbidden: [URL]"
    assert "token=secret" not in capsys.readouterr().out
    assert not report["ok"]


@pytest.mark.parametrize("args", [["--languages", "unsupported"], ["--languages", ""], ["--track-index", "0"]])
def test_invalid_inputs_are_rejected_before_contacting_youtube(online_mocks, args):
    with pytest.raises(SystemExit) as caught:
        checker.main(args)
    assert caught.value.code == 2
    for mock in online_mocks.values():
        mock.assert_not_called()
