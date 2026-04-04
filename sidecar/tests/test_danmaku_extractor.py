"""Tests for the danmaku/comment extraction pipeline."""

import os
import tempfile

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from analysis.danmaku_extractor import DanmakuExtractor, text_similarity
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        yield {"db": db, "tmpdir": tmpdir}
        db.close()


def test_text_similarity_identical():
    assert text_similarity("hello world", "hello world") == 1.0


def test_text_similarity_different():
    assert text_similarity("hello", "world") < 0.5


def test_text_similarity_empty():
    assert text_similarity("", "") == 1.0
    assert text_similarity("hello", "") == 0.0


def test_danmaku_extractor_extracts_text(env):
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "user1: great product!\nuser2: how much?"

    region = {"left": 10, "top": 10, "width": 50, "height": 80}
    extractor = DanmakuExtractor(
        db=env["db"], cloud_client=mock_client, danmaku_region=region,
    )
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=5.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 1
    assert "great product" in rows[0]["text"]


def test_danmaku_extractor_deduplicates(env):
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "same comment"

    region = {"left": 0, "top": 0, "width": 100, "height": 100}
    extractor = DanmakuExtractor(
        db=env["db"], cloud_client=mock_client, danmaku_region=region,
    )
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)
    extractor.process_frame(frame, timestamp=3.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 1


def test_danmaku_extractor_no_region_skips(env):
    mock_client = MagicMock()
    extractor = DanmakuExtractor(
        db=env["db"], cloud_client=mock_client, danmaku_region=None,
    )
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)

    rows = env["db"].query_danmaku(0.0, 10.0)
    assert len(rows) == 0
