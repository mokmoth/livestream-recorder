"""Tests for FTS5-based search index."""

import json
from pathlib import Path

import pytest

from search.search_index import SearchIndex


def _write_jsonl(path: Path, records: list[dict]) -> None:
    """Helper: write a list of dicts as JSONL."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


@pytest.fixture()
def sessions_dir(tmp_path: Path) -> Path:
    """Create a sample sessions directory with transcript and danmaku data."""
    # Session 1: 2026-03-15
    s1 = tmp_path / "2026-03-15_14-30_demo"
    s1.mkdir()
    _write_jsonl(s1 / "transcript.jsonl", [
        {"start": 10.0, "end": 15.0, "text": "Hello everyone welcome to the stream"},
        {"start": 20.0, "end": 25.0, "text": "Today we discuss Python programming"},
    ])
    _write_jsonl(s1 / "danmaku.jsonl", [
        {"timestamp_sec": 12.0, "text": "Hi streamer!"},
        {"timestamp_sec": 22.0, "text": "Love Python!"},
    ])

    # Session 2: 2026-03-18 with Chinese text
    s2 = tmp_path / "2026-03-18_10-00"
    s2.mkdir()
    _write_jsonl(s2 / "transcript.jsonl", [
        {"start": 5.0, "end": 10.0, "text": "Welcome back to the channel"},
    ])
    _write_jsonl(s2 / "danmaku.jsonl", [
        {"timestamp_sec": 6.0, "text": "主播好厉害"},
        {"timestamp_sec": 8.0, "text": "这个产品看起来不错"},
    ])

    return tmp_path


class TestSearchIndexBuild:
    """Tests for building the FTS5 index."""

    def test_build_creates_index(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        # After build, search should work (not raise)
        results = idx.search("Python")
        assert isinstance(results, list)

    def test_build_indexes_transcript_entries(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("Python")
        assert len(results) >= 1
        match = results[0]
        assert match["event_type"] == "transcript"
        assert "Python" in match["text"]
        assert match["session_id"] == "2026-03-15_14-30_demo"

    def test_build_indexes_danmaku_entries(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("streamer")
        assert len(results) >= 1
        assert results[0]["event_type"] == "danmaku"


class TestSearchIndexSearch:
    """Tests for querying the FTS5 index."""

    def test_search_returns_matching_entries(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("welcome")
        # Both sessions have "welcome" in transcript
        assert len(results) == 2

    def test_search_empty_for_no_match(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("nonexistent_term_xyz")
        assert results == []

    def test_search_chinese_characters(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("主播")
        assert len(results) >= 1
        assert "主播" in results[0]["text"]

    def test_search_result_has_required_fields(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("Python")
        assert len(results) >= 1
        entry = results[0]
        assert "session_id" in entry
        assert "event_type" in entry
        assert "text" in entry
        assert "timestamp_sec" in entry

    def test_search_with_date_from_filter(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        # Only session from 2026-03-18 should match
        results = idx.search("welcome", date_from="2026-03-18")
        assert len(results) == 1
        assert results[0]["session_id"] == "2026-03-18_10-00"

    def test_search_with_date_to_filter(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        # Only session from 2026-03-15 should match
        results = idx.search("welcome", date_to="2026-03-15")
        assert len(results) == 1
        assert results[0]["session_id"] == "2026-03-15_14-30_demo"

    def test_search_with_date_range_filter(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()
        results = idx.search("welcome", date_from="2026-03-14", date_to="2026-03-19")
        assert len(results) == 2


class TestSearchIndexRebuild:
    """Tests for rebuilding the index."""

    def test_rebuild_refreshes_data(self, sessions_dir: Path) -> None:
        idx = SearchIndex(str(sessions_dir))
        idx.build()

        # Add a new session
        s3 = sessions_dir / "2026-03-20_09-00"
        s3.mkdir()
        _write_jsonl(s3 / "transcript.jsonl", [
            {"start": 0.0, "end": 5.0, "text": "Brand new session content"},
        ])

        # Before rebuild, not found
        results_before = idx.search("Brand new")
        assert len(results_before) == 0

        # After rebuild, found
        idx.rebuild()
        results_after = idx.search("Brand")
        assert len(results_after) >= 1


class TestSearchIndexThreadSafety:
    """Tests for thread-safe access."""

    def test_concurrent_search(self, sessions_dir: Path) -> None:
        import concurrent.futures

        idx = SearchIndex(str(sessions_dir))
        idx.build()

        def do_search(query: str) -> list[dict]:
            return idx.search(query)

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futures = [
                pool.submit(do_search, q)
                for q in ["Python", "welcome", "主播", "streamer"]
            ]
            for f in concurrent.futures.as_completed(futures):
                result = f.result()
                assert isinstance(result, list)
