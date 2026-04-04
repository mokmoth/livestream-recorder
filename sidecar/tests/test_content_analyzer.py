"""Tests for the content analysis engine."""
import json, os, tempfile
import pytest
from unittest.mock import MagicMock, patch
from analysis.content_analyzer import ContentAnalyzer
from analysis.storage import ExtractionDB

@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        db.insert_transcript(0.0, 30.0, "这个牛仔裤今天特价69元", 0.95, "local")
        db.insert_transcript(30.0, 60.0, "原价200多，限时优惠", 0.95, "local")
        db.insert_keyframe(15.0, "/tmp/frame.png", "牛仔裤 ¥69 原价¥239", 0.8, "cloud")
        yield {"db": db, "session_dir": tmpdir}
        db.close()

def test_build_segments(env):
    analyzer = ContentAnalyzer(db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=False), content_type="ecommerce", custom_prompt="")
    segments = analyzer._build_segments(window_seconds=300.0)
    assert len(segments) == 1
    assert "牛仔裤今天特价69元" in segments[0]["transcript_text"]
    assert "¥69" in segments[0]["ocr_text"]

def test_analyze_stores_results(env):
    mock_response = json.dumps({"summary": "主播推销牛仔裤", "key_info": [{"type":"product","content":"牛仔裤 ¥69","timestamp":15.0}], "events": []})
    analyzer = ContentAnalyzer(db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True), content_type="ecommerce", custom_prompt="")
    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()
    segs = env["db"].query_analysis_segments(0.0, 999.0)
    assert len(segs) >= 1
    assert "牛仔裤" in segs[0]["summary"]
    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "done"

def test_auto_detect_type(env):
    analyzer = ContentAnalyzer(db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True), content_type="auto", custom_prompt="")
    with patch.object(analyzer, "_call_ai", side_effect=["ecommerce",
        json.dumps({"summary":"test","key_info":[],"events":[]}), "总结"]):
        analyzer.analyze()
    meta = env["db"].get_analysis_meta()
    assert meta["content_type"] == "ecommerce"

def test_generates_report(env):
    mock_response = json.dumps({"summary": "测试摘要", "key_info": [], "events": []})
    analyzer = ContentAnalyzer(db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True), content_type="ecommerce", custom_prompt="")
    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()
    report_path = os.path.join(env["session_dir"], "analysis_report.md")
    assert os.path.exists(report_path)
    assert "分析报告" in open(report_path).read()

def test_handles_api_failure(env):
    analyzer = ContentAnalyzer(db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True), content_type="ecommerce", custom_prompt="")
    with patch.object(analyzer, "_call_ai", side_effect=Exception("API error")):
        analyzer.analyze()
    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "error"
