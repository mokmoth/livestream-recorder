"""Tests for the extraction SQLite storage layer."""

import os
import tempfile

import pytest

from analysis.storage import ExtractionDB


@pytest.fixture
def db():
    """Create a temporary ExtractionDB for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "session.db")
        database = ExtractionDB(db_path)
        yield database
        database.close()


def test_create_tables(db: ExtractionDB):
    tables = db.list_tables()
    assert "transcripts" in tables
    assert "keyframes" in tables
    assert "danmaku" in tables
    assert "extraction_status" in tables


def test_insert_and_query_transcript(db: ExtractionDB):
    db.insert_transcript(start_time=0.0, end_time=30.0, text="hello world", confidence=0.95, source="cloud")
    rows = db.query_transcripts(from_time=0.0, to_time=60.0)
    assert len(rows) == 1
    assert rows[0]["text"] == "hello world"
    assert rows[0]["start_time"] == 0.0
    assert rows[0]["source"] == "cloud"


def test_insert_and_query_keyframe(db: ExtractionDB):
    db.insert_keyframe(timestamp=5.0, image_path="/tmp/frame.png", ocr_text="price: 99", scene_score=0.8, source="local")
    rows = db.query_keyframes(from_time=0.0, to_time=10.0)
    assert len(rows) == 1
    assert rows[0]["ocr_text"] == "price: 99"


def test_insert_and_query_danmaku(db: ExtractionDB):
    db.insert_danmaku(timestamp=12.5, text="nice product!", source="cloud")
    rows = db.query_danmaku(from_time=10.0, to_time=20.0)
    assert len(rows) == 1
    assert rows[0]["text"] == "nice product!"


def test_extraction_status_lifecycle(db: ExtractionDB):
    db.set_status("audio", "running")
    status = db.get_status("audio")
    assert status["status"] == "running"
    assert status["progress"] == 0.0
    db.set_status("audio", "done", progress=1.0)
    status = db.get_status("audio")
    assert status["status"] == "done"
    assert status["progress"] == 1.0


def test_extraction_status_error(db: ExtractionDB):
    db.set_status("video", "error", error_msg="OCR engine crashed")
    status = db.get_status("video")
    assert status["status"] == "error"
    assert status["error_msg"] == "OCR engine crashed"


def test_query_transcripts_time_range_filter(db: ExtractionDB):
    db.insert_transcript(0.0, 30.0, "first", 0.9, "cloud")
    db.insert_transcript(30.0, 60.0, "second", 0.9, "cloud")
    db.insert_transcript(60.0, 90.0, "third", 0.9, "cloud")
    rows = db.query_transcripts(from_time=25.0, to_time=65.0)
    assert len(rows) == 2
    texts = [r["text"] for r in rows]
    assert "first" in texts
    assert "second" in texts


def test_thread_safety(db: ExtractionDB):
    import threading
    def writer(pipeline: str):
        for i in range(20):
            db.insert_danmaku(timestamp=float(i), text=f"{pipeline}-{i}", source="test")
    threads = [threading.Thread(target=writer, args=(f"t{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rows = db.query_danmaku(from_time=0.0, to_time=100.0)
    assert len(rows) == 80
