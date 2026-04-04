"""Tests for analysis storage extensions."""
import os, json, tempfile
import pytest
from analysis.storage import ExtractionDB

@pytest.fixture
def db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "session.db")
        database = ExtractionDB(db_path)
        yield database
        database.close()

def test_analysis_tables_created(db):
    tables = db.list_tables()
    assert "analysis_segments" in tables
    assert "analysis_meta" in tables

def test_insert_and_query_analysis_segment(db):
    key_info = json.dumps([{"type": "product", "content": "牛仔裤 ¥69", "timestamp": 15.0}])
    events = json.dumps([{"event": "价格公布", "timestamp": 15.0, "description": "主播公布特价"}])
    db.insert_analysis_segment(0.0, 300.0, "主播推销牛仔裤", key_info, events, "ecommerce")
    rows = db.query_analysis_segments(0.0, 300.0)
    assert len(rows) == 1
    assert rows[0]["summary"] == "主播推销牛仔裤"
    assert json.loads(rows[0]["key_info"])[0]["content"] == "牛仔裤 ¥69"

def test_analysis_meta_lifecycle(db):
    db.set_analysis_meta(content_type="ecommerce", full_summary=None, prompt_template="test", status="running")
    meta = db.get_analysis_meta()
    assert meta["status"] == "running"
    db.set_analysis_meta(content_type="ecommerce", full_summary="总结内容", prompt_template="test", status="done")
    meta = db.get_analysis_meta()
    assert meta["status"] == "done"
    assert meta["full_summary"] == "总结内容"

def test_clear_analysis(db):
    db.insert_analysis_segment(0.0, 60.0, "s1", "[]", "[]", "auto")
    db.insert_analysis_segment(60.0, 120.0, "s2", "[]", "[]", "auto")
    assert len(db.query_analysis_segments(0.0, 999.0)) == 2
    db.clear_analysis()
    assert len(db.query_analysis_segments(0.0, 999.0)) == 0
    assert db.get_analysis_meta() is None
