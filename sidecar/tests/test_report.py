"""Unit tests for build_timeline and danmaku collapsing logic."""

import json
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Helpers to write JSONL files in tmp_path
# ---------------------------------------------------------------------------

def _write_jsonl(path: Path, records: list[dict]) -> None:
    """Write a list of dicts to a JSONL file."""
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")


# ---------------------------------------------------------------------------
# build_timeline tests
# ---------------------------------------------------------------------------

def test_build_timeline_empty_dir(tmp_path):
    """build_timeline with an empty directory returns an empty list."""
    from storage.file_store import build_timeline

    result = build_timeline(str(tmp_path))
    assert result == []


def test_build_timeline_transcript_only(tmp_path):
    """build_timeline with only transcript.jsonl returns transcript events sorted by timestamp."""
    from storage.file_store import build_timeline

    _write_jsonl(
        tmp_path / "transcript.jsonl",
        [
            {"start": 5.0, "end": 7.0, "text": "Hello world"},
            {"start": 1.0, "end": 3.0, "text": "First words"},
        ],
    )

    result = build_timeline(str(tmp_path))
    assert len(result) == 2
    assert result[0].timestamp_sec == 1.0
    assert result[0].event_type == "transcript"
    assert result[0].content["text"] == "First words"
    assert result[1].timestamp_sec == 5.0
    assert result[1].event_type == "transcript"


def test_build_timeline_screenshot_only(tmp_path):
    """build_timeline with only screenshots.jsonl returns screenshot events."""
    from storage.file_store import build_timeline

    _write_jsonl(
        tmp_path / "screenshots.jsonl",
        [
            {"timestamp_sec": 10.0, "trigger_reason": "ppt_change", "file_path": "/a.png"},
            {"timestamp_sec": 2.0, "trigger_reason": "scene_change", "file_path": "/b.png"},
        ],
    )

    result = build_timeline(str(tmp_path))
    assert len(result) == 2
    assert result[0].timestamp_sec == 2.0
    assert result[0].event_type == "screenshot"
    assert result[1].timestamp_sec == 10.0


def test_build_timeline_merges_and_sorts(tmp_path):
    """build_timeline merges transcript, screenshot, and danmaku events sorted by timestamp."""
    from storage.file_store import build_timeline

    _write_jsonl(
        tmp_path / "transcript.jsonl",
        [{"start": 3.0, "end": 4.0, "text": "Mid transcript"}],
    )
    _write_jsonl(
        tmp_path / "screenshots.jsonl",
        [{"timestamp_sec": 1.0, "trigger_reason": "ppt_change", "file_path": "/a.png"}],
    )
    _write_jsonl(
        tmp_path / "danmaku.jsonl",
        [{"text": "Nice!", "timestamp_sec": 2.0}],
    )

    result = build_timeline(str(tmp_path))
    assert len(result) == 3
    assert result[0].event_type == "screenshot"
    assert result[0].timestamp_sec == 1.0
    assert result[1].event_type == "danmaku"
    assert result[1].timestamp_sec == 2.0
    assert result[2].event_type == "transcript"
    assert result[2].timestamp_sec == 3.0


def test_build_timeline_danmaku_collapse_dense_section(tmp_path):
    """Dense danmaku (>10 entries within 30s) is collapsed to a danmaku_group event."""
    from storage.file_store import build_timeline

    # Create 15 danmaku entries within a 20-second window
    entries = [{"text": f"comment {i}", "timestamp_sec": float(i)} for i in range(15)]
    _write_jsonl(tmp_path / "danmaku.jsonl", entries)

    result = build_timeline(str(tmp_path))

    # All 15 entries within 30s window — should produce a danmaku_group
    group_events = [e for e in result if e.event_type == "danmaku_group"]
    assert len(group_events) >= 1, "Expected at least one danmaku_group event"

    group = group_events[0]
    assert group.content["count"] > 0
    assert "samples" in group.content
    assert isinstance(group.content["samples"], list)


def test_build_timeline_danmaku_no_collapse_sparse(tmp_path):
    """Sparse danmaku (<=10 in 30s) is NOT collapsed — individual events are preserved."""
    from storage.file_store import build_timeline

    # Only 5 danmaku entries spread over 60 seconds
    entries = [{"text": f"comment {i}", "timestamp_sec": float(i * 15)} for i in range(5)]
    _write_jsonl(tmp_path / "danmaku.jsonl", entries)

    result = build_timeline(str(tmp_path))

    group_events = [e for e in result if e.event_type == "danmaku_group"]
    assert len(group_events) == 0, "No collapsing expected for sparse danmaku"

    danmaku_events = [e for e in result if e.event_type == "danmaku"]
    assert len(danmaku_events) == 5


def test_build_timeline_danmaku_samples_capped_at_three(tmp_path):
    """Danmaku group sample texts include at most 3 entries."""
    from storage.file_store import build_timeline

    entries = [{"text": f"msg{i}", "timestamp_sec": float(i)} for i in range(20)]
    _write_jsonl(tmp_path / "danmaku.jsonl", entries)

    result = build_timeline(str(tmp_path))

    for event in result:
        if event.event_type == "danmaku_group":
            assert len(event.content["samples"]) <= 3


def test_build_timeline_danmaku_group_count_accurate(tmp_path):
    """Danmaku group count reflects the total number of collapsed entries."""
    from storage.file_store import build_timeline

    entries = [{"text": f"msg{i}", "timestamp_sec": float(i)} for i in range(12)]
    _write_jsonl(tmp_path / "danmaku.jsonl", entries)

    result = build_timeline(str(tmp_path))

    total_danmaku = sum(
        e.content["count"] if e.event_type == "danmaku_group" else 1
        for e in result
        if e.event_type in ("danmaku", "danmaku_group")
    )
    assert total_danmaku == 12, f"Expected 12 total danmaku, got {total_danmaku}"


def test_build_timeline_event_types_are_valid(tmp_path):
    """All returned events have valid event_type values."""
    from storage.file_store import build_timeline

    _write_jsonl(
        tmp_path / "transcript.jsonl",
        [{"start": 1.0, "end": 2.0, "text": "hi"}],
    )
    _write_jsonl(
        tmp_path / "screenshots.jsonl",
        [{"timestamp_sec": 3.0, "trigger_reason": "scene_change", "file_path": "/x.png"}],
    )
    _write_jsonl(
        tmp_path / "danmaku.jsonl",
        [{"text": "wow", "timestamp_sec": 5.0}],
    )

    result = build_timeline(str(tmp_path))
    valid_types = {"transcript", "screenshot", "danmaku", "danmaku_group"}
    for event in result:
        assert event.event_type in valid_types
