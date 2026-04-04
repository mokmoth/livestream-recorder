"""Tests for Markdown report generation."""
import json, os, tempfile
import pytest
from analysis.report_generator import generate_report
from analysis.storage import ExtractionDB

@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        db.set_analysis_meta("ecommerce", "这是一场电商直播", "test", "done")
        db.insert_analysis_segment(0.0, 300.0, "主播推销牛仔裤特价69元",
            json.dumps([{"type":"product","content":"牛仔裤 ¥69","timestamp":15.0}]),
            json.dumps([{"event":"价格公布","timestamp":15.0,"description":"特价69"}]), "ecommerce")
        db.insert_analysis_segment(300.0, 600.0, "主播展示搭配方案",
            json.dumps([{"type":"product","content":"马甲 ¥89","timestamp":320.0}]),
            json.dumps([]), "ecommerce")
        yield {"db": db, "session_dir": tmpdir}
        db.close()

def test_creates_file(env):
    generate_report(env["db"], env["session_dir"])
    assert os.path.exists(os.path.join(env["session_dir"], "analysis_report.md"))

def test_contains_summary(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "电商直播" in content
    assert "这是一场电商直播" in content

def test_contains_segments(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "牛仔裤" in content
    assert "马甲" in content

def test_contains_key_info_table(env):
    generate_report(env["db"], env["session_dir"])
    content = open(os.path.join(env["session_dir"], "analysis_report.md")).read()
    assert "¥69" in content
    assert "¥89" in content
