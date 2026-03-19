"""Tests for list_sessions helper and sessions API endpoints."""

import json
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_session_dir(base: Path, dir_name: str) -> Path:
    """Create a session directory with minimal structure."""
    d = base / dir_name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_jsonl(path: Path, records: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")


def _write_meta(session_dir: Path, session_id: str, duration: float = 120.0) -> None:
    meta = {
        "session_id": session_id,
        "dir_name": session_dir.name,
        "duration_seconds": duration,
        "stopped_at": "2026-03-19T10:00:00Z",
    }
    (session_dir / "session_meta.json").write_text(json.dumps(meta))


# ---------------------------------------------------------------------------
# list_sessions tests
# ---------------------------------------------------------------------------

def test_list_sessions_empty_base_dir(tmp_path):
    """list_sessions with no session directories returns an empty list."""
    from storage.file_store import list_sessions

    result = list_sessions(str(tmp_path))
    assert result == []


def test_list_sessions_empty_base_dir_not_exists(tmp_path):
    """list_sessions with a non-existent base dir returns an empty list."""
    from storage.file_store import list_sessions

    result = list_sessions(str(tmp_path / "nonexistent"))
    assert result == []


def test_list_sessions_single_dir(tmp_path):
    """list_sessions returns one SessionSummaryInfo for a single session dir."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00")

    result = list_sessions(str(tmp_path))
    assert len(result) == 1
    assert result[0].dir_name == "2026-03-19_10-00"
    assert result[0].date == "2026-03-19"
    assert result[0].start_time == "10:00"
    assert result[0].alias == ""


def test_list_sessions_with_alias(tmp_path):
    """list_sessions parses alias from dir name."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00_my-stream")

    result = list_sessions(str(tmp_path))
    assert len(result) == 1
    assert result[0].alias == "my-stream"


def test_list_sessions_sorted_newest_first(tmp_path):
    """list_sessions returns sessions sorted newest first."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-17_08-00")
    _make_session_dir(tmp_path, "2026-03-19_10-00")
    _make_session_dir(tmp_path, "2026-03-18_15-30")

    result = list_sessions(str(tmp_path))
    assert len(result) == 3
    assert result[0].dir_name == "2026-03-19_10-00"
    assert result[1].dir_name == "2026-03-18_15-30"
    assert result[2].dir_name == "2026-03-17_08-00"


def test_list_sessions_counts_jsonl_lines(tmp_path):
    """list_sessions reads line counts from JSONL files."""
    from storage.file_store import list_sessions

    d = _make_session_dir(tmp_path, "2026-03-19_10-00")
    _write_jsonl(d / "transcript.jsonl", [{"start": 1.0, "end": 2.0, "text": "a"}, {"start": 3.0, "end": 4.0, "text": "b"}])
    _write_jsonl(d / "screenshots.jsonl", [{"timestamp_sec": 1.0, "trigger_reason": "ppt_change", "file_path": "/a.png"}])
    _write_jsonl(d / "danmaku.jsonl", [{"text": "x", "timestamp_sec": 1.0}, {"text": "y", "timestamp_sec": 2.0}, {"text": "z", "timestamp_sec": 3.0}])

    result = list_sessions(str(tmp_path))
    info = result[0]
    assert info.transcript_count == 2
    assert info.screenshot_count == 1
    assert info.danmaku_count == 3


def test_list_sessions_missing_jsonl_counts_zero(tmp_path):
    """list_sessions returns 0 counts if JSONL files are absent."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00")

    result = list_sessions(str(tmp_path))
    info = result[0]
    assert info.transcript_count == 0
    assert info.screenshot_count == 0
    assert info.danmaku_count == 0


def test_list_sessions_thumbnail_path_from_first_screenshot(tmp_path):
    """list_sessions uses the first screenshot's file_path as thumbnail_path."""
    from storage.file_store import list_sessions

    d = _make_session_dir(tmp_path, "2026-03-19_10-00")
    _write_jsonl(d / "screenshots.jsonl", [
        {"timestamp_sec": 5.0, "trigger_reason": "ppt_change", "file_path": "/first.png"},
        {"timestamp_sec": 10.0, "trigger_reason": "scene_change", "file_path": "/second.png"},
    ])

    result = list_sessions(str(tmp_path))
    assert result[0].thumbnail_path == "/first.png"


def test_list_sessions_thumbnail_none_when_no_screenshots(tmp_path):
    """list_sessions sets thumbnail_path to None when no screenshots exist."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00")

    result = list_sessions(str(tmp_path))
    assert result[0].thumbnail_path is None


def test_list_sessions_reads_duration_from_meta(tmp_path):
    """list_sessions reads duration_seconds from session_meta.json if present."""
    from storage.file_store import list_sessions

    d = _make_session_dir(tmp_path, "2026-03-19_10-00")
    _write_meta(d, "sess-abc", duration=300.5)

    result = list_sessions(str(tmp_path))
    assert result[0].duration_seconds == 300.5


def test_list_sessions_has_transcript_flag(tmp_path):
    """list_sessions sets has_transcript=True when transcript.jsonl has content."""
    from storage.file_store import list_sessions

    d = _make_session_dir(tmp_path, "2026-03-19_10-00")
    _write_jsonl(d / "transcript.jsonl", [{"start": 1.0, "end": 2.0, "text": "hi"}])

    result = list_sessions(str(tmp_path))
    assert result[0].has_transcript is True


def test_list_sessions_has_transcript_false_when_missing(tmp_path):
    """list_sessions sets has_transcript=False when no transcript.jsonl."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00")

    result = list_sessions(str(tmp_path))
    assert result[0].has_transcript is False


def test_list_sessions_has_summary_from_summary_json(tmp_path):
    """list_sessions sets has_summary=True and summary_status when summary.json present."""
    from storage.file_store import list_sessions

    d = _make_session_dir(tmp_path, "2026-03-19_10-00")
    (d / "summary.json").write_text(json.dumps({"status": "complete", "content": "nice stream"}))

    result = list_sessions(str(tmp_path))
    assert result[0].has_summary is True
    assert result[0].summary_status == "complete"


def test_list_sessions_ignores_non_dir_entries(tmp_path):
    """list_sessions ignores regular files in the base directory."""
    from storage.file_store import list_sessions

    _make_session_dir(tmp_path, "2026-03-19_10-00")
    (tmp_path / "some_file.txt").write_text("not a session")

    result = list_sessions(str(tmp_path))
    assert len(result) == 1
