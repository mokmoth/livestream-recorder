"""Tests for the video frame extraction pipeline."""

import os
import tempfile

import numpy as np
import pytest
from unittest.mock import MagicMock, patch

from analysis.frame_extractor import FrameExtractor, detect_scene_change, _MIN_CAPTURE_INTERVAL
from analysis.storage import ExtractionDB


@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        keyframes_dir = os.path.join(tmpdir, "keyframes")
        os.makedirs(keyframes_dir)
        yield {"db": db, "keyframes_dir": keyframes_dir, "tmpdir": tmpdir}
        db.close()


def test_detect_scene_change_identical_frames():
    """Identical frames should NOT trigger scene change."""
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    changed, score = detect_scene_change(frame, frame)
    assert changed is False
    assert score < 0.1


def test_detect_scene_change_different_frames():
    """Completely different frames SHOULD trigger scene change."""
    frame_a = np.zeros((100, 100, 4), dtype=np.uint8)
    frame_b = np.full((100, 100, 4), 255, dtype=np.uint8)
    changed, score = detect_scene_change(frame_a, frame_b)
    assert changed is True
    assert score > 0.5


def test_detect_scene_change_subtle_text_change():
    """Frames with local text changes (like new danmaku) should trigger via SSIM."""
    base = np.full((200, 200, 4), 128, dtype=np.uint8)
    modified = base.copy()
    # Add a white rectangle (simulating new text appearing)
    modified[80:120, 50:150] = 255
    changed, score = detect_scene_change(base, modified)
    assert changed is True


def test_frame_extractor_processes_first_frame(env):
    mock_client = MagicMock()
    mock_client.available = True
    mock_client.ocr_image.return_value = "Product: ABC, Price: 99"

    extractor = FrameExtractor(
        db=env["db"], keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client, threshold=0.0,
    )
    frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
    extractor.process_frame(frame, timestamp=5.0)

    rows = env["db"].query_keyframes(0.0, 10.0)
    assert len(rows) == 1
    assert rows[0]["ocr_text"] == "Product: ABC, Price: 99"
    assert os.path.exists(rows[0]["image_path"])


def test_frame_extractor_skips_similar_frame(env):
    """Identical frames within min interval should be skipped."""
    mock_client = MagicMock()
    mock_client.available = False

    extractor = FrameExtractor(
        db=env["db"], keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
    )
    frame = np.full((100, 100, 4), 128, dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)
    extractor.process_frame(frame, timestamp=3.0)  # Same frame, within 30s

    rows = env["db"].query_keyframes(0.0, 10.0)
    assert len(rows) == 1


def test_frame_extractor_min_interval_capture(env):
    """Even identical frames should be captured after min interval."""
    mock_client = MagicMock()
    mock_client.available = False

    extractor = FrameExtractor(
        db=env["db"], keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
    )
    frame = np.full((100, 100, 4), 128, dtype=np.uint8)
    extractor.process_frame(frame, timestamp=1.0)
    # Same frame but after min interval
    extractor.process_frame(frame, timestamp=1.0 + _MIN_CAPTURE_INTERVAL + 1)

    rows = env["db"].query_keyframes(0.0, 999.0)
    assert len(rows) == 2  # Both captured due to interval guarantee


def test_frame_extractor_pending_when_no_ocr(env):
    mock_client = MagicMock()
    mock_client.available = False

    extractor = FrameExtractor(
        db=env["db"], keyframes_dir=env["keyframes_dir"],
        cloud_client=mock_client,
    )
    with patch("analysis.frame_extractor._has_local_ocr", return_value=False):
        frame = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
        extractor.process_frame(frame, timestamp=2.0)

    rows = env["db"].query_keyframes(0.0, 10.0)
    assert len(rows) == 1
    assert rows[0]["source"] == "pending"
    assert rows[0]["ocr_text"] is None
