"""Tests for parallel content analysis."""
import json, os, tempfile
import pytest
from unittest.mock import MagicMock, patch
from analysis.content_analyzer import ContentAnalyzer
from analysis.storage import ExtractionDB

@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        for i in range(6):
            db.insert_transcript(i*300.0, (i+1)*300.0, f"Content segment {i}", 0.9, "local")
        yield {"db": db, "session_dir": tmpdir}
        db.close()

def test_parallel_analysis_completes(env):
    mock_response = json.dumps({"summary": "test summary", "key_info": [], "events": []})
    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True),
        content_type="ecommerce", max_workers=3,
    )
    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()
    segs = env["db"].query_analysis_segments(0.0, 999999.0)
    assert len(segs) == 6
    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "done"

def test_parallel_handles_partial_failure(env):
    call_count = [0]
    def mock_ai(prompt):
        call_count[0] += 1
        if "segment 2" in prompt.lower() or call_count[0] == 3:
            raise Exception("API timeout")
        return json.dumps({"summary": "ok", "key_info": [], "events": []})

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True),
        content_type="ecommerce", max_workers=2,
    )
    with patch.object(analyzer, "_call_ai", side_effect=mock_ai):
        analyzer.analyze()
    segs = env["db"].query_analysis_segments(0.0, 999999.0)
    done_count = sum(1 for s in segs if s["status"] == "done")
    error_count = sum(1 for s in segs if s["status"] == "error")
    assert done_count >= 4
    assert error_count >= 1
    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "partial"
