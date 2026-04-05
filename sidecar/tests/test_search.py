"""Tests for the search API."""
import os, tempfile
import pytest
from analysis.storage import ExtractionDB

@pytest.fixture
def populated_sessions():
    with tempfile.TemporaryDirectory() as base:
        s1 = os.path.join(base, "2026-04-04_test1")
        os.makedirs(s1)
        db1 = ExtractionDB(os.path.join(s1, "session.db"))
        db1.insert_transcript(0.0, 30.0, "这个牛仔裤今天特价69元", 0.9, "local")
        db1.insert_keyframe(15.0, "/tmp/f.png", "牛仔裤 ¥69", 0.8, "cloud")
        db1.close()

        s2 = os.path.join(base, "2026-04-04_test2")
        os.makedirs(s2)
        db2 = ExtractionDB(os.path.join(s2, "session.db"))
        db2.insert_transcript(0.0, 60.0, "今天讲解机器学习基础知识", 0.9, "local")
        db2.close()
        yield base

def test_search_finds_transcript(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "牛仔裤")
    assert len(results) == 1
    assert results[0]["dir_name"] == "2026-04-04_test1"
    assert any(m["source"] == "transcript" for m in results[0]["matches"])

def test_search_finds_ocr(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "¥69")
    assert len(results) == 1
    assert any(m["source"] == "ocr" for m in results[0]["matches"])

def test_search_no_results(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "不存在的词")
    assert len(results) == 0

def test_search_multiple_sessions(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "今天")
    assert len(results) == 2
