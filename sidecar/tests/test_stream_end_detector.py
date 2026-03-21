"""Tests for StreamEndDetector — visual + OCR stream-end detection with confirmation window."""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ai.stream_end.detector import StreamEndDetector


def _black_frame(h: int = 100, w: int = 100) -> np.ndarray:
    """Create an all-black BGRA frame."""
    return np.zeros((h, w, 4), dtype=np.uint8)


def _white_frame(h: int = 100, w: int = 100) -> np.ndarray:
    """Create an all-white BGRA frame."""
    return np.full((h, w, 4), 255, dtype=np.uint8)


def _random_frame(h: int = 100, w: int = 100, seed: int = 42) -> np.ndarray:
    """Create a random content BGRA frame."""
    rng = np.random.default_rng(seed)
    return rng.integers(50, 220, size=(h, w, 4), dtype=np.uint8)


def _random_frame_different(h: int = 100, w: int = 100) -> np.ndarray:
    """Create a different random content BGRA frame."""
    return _random_frame(h, w, seed=99)


# ---------------------------------------------------------------------------
# Test 1: Single black frame does not trigger end detection
# ---------------------------------------------------------------------------
def test_single_black_frame_no_trigger() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    result = detector.check_frame(_black_frame(), timestamp=0.0)
    assert result is False
    callback.assert_not_called()


# ---------------------------------------------------------------------------
# Test 2: 2 minutes of continuous black frames triggers end detection
# ---------------------------------------------------------------------------
def test_continuous_black_frames_trigger() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    # Feed black frames over 121 seconds (1 per second)
    for t in range(122):
        result = detector.check_frame(_black_frame(), timestamp=float(t))
    assert result is True
    callback.assert_called_once_with("s1")


# ---------------------------------------------------------------------------
# Test 3: Black frames for 90s then normal frame resets confirmation
# ---------------------------------------------------------------------------
def test_normal_frame_resets_confirmation() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    # 90 seconds of black frames
    for t in range(91):
        detector.check_frame(_black_frame(), timestamp=float(t))
    # Normal frame at t=91 — must alternate random frames to avoid static detection
    detector.check_frame(_random_frame(), timestamp=91.0)
    detector.check_frame(_random_frame_different(), timestamp=92.0)
    # Continue with black frames for another 30 seconds (total <120 from new start)
    for t in range(93, 123):
        result = detector.check_frame(_black_frame(), timestamp=float(t))
    assert result is False
    callback.assert_not_called()


# ---------------------------------------------------------------------------
# Test 4: Static frame (no pixel change) for 2 minutes triggers detection
# ---------------------------------------------------------------------------
def test_static_frame_triggers() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    static = _white_frame()
    for t in range(122):
        result = detector.check_frame(static.copy(), timestamp=float(t))
    assert result is True
    callback.assert_called_once_with("s1")


# ---------------------------------------------------------------------------
# Test 5: OCR detecting "直播已结束" starts confirmation window
# ---------------------------------------------------------------------------
@patch("ai.stream_end.detector._get_ocr")
def test_ocr_zhibo_yijieshu(mock_get_ocr: MagicMock) -> None:
    mock_ocr_instance = MagicMock()
    mock_ocr_instance.ocr.return_value = [
        [
            [[[0, 0], [100, 0], [100, 30], [0, 30]], ("直播已结束", 0.95)],
        ]
    ]
    mock_get_ocr.return_value = mock_ocr_instance

    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=5.0
    )
    # Feed random frames with OCR match — need alternating frames to avoid static
    for i in range(8):
        t = float(i)
        frame = _random_frame(seed=i + 10)
        detector.check_frame(frame, timestamp=t)
    assert callback.call_count == 1


# ---------------------------------------------------------------------------
# Test 6: OCR detecting "主播已离开" starts confirmation window
# ---------------------------------------------------------------------------
@patch("ai.stream_end.detector._get_ocr")
def test_ocr_zhubo_yilikai(mock_get_ocr: MagicMock) -> None:
    mock_ocr_instance = MagicMock()
    mock_ocr_instance.ocr.return_value = [
        [
            [[[0, 0], [100, 0], [100, 30], [0, 30]], ("主播已离开", 0.90)],
        ]
    ]
    mock_get_ocr.return_value = mock_ocr_instance

    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=5.0
    )
    for i in range(8):
        frame = _random_frame(seed=i + 20)
        detector.check_frame(frame, timestamp=float(i))
    assert callback.call_count == 1


# ---------------------------------------------------------------------------
# Test 7: Mixed signal — black 1 min then OCR 1 min — triggers detection
# ---------------------------------------------------------------------------
@patch("ai.stream_end.detector._get_ocr")
def test_mixed_signal_cumulative(mock_get_ocr: MagicMock) -> None:
    # First 60s: black frames (visual signal, no OCR match)
    mock_ocr_instance = MagicMock()
    mock_ocr_instance.ocr.return_value = [[]]
    mock_get_ocr.return_value = mock_ocr_instance

    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    for t in range(60):
        detector.check_frame(_black_frame(), timestamp=float(t))

    # Switch OCR mock to return match BEFORE feeding any non-black frames
    # so the OCR check at t=60 picks up the new result
    mock_ocr_instance.ocr.return_value = [
        [
            [[[0, 0], [100, 0], [100, 30], [0, 30]], ("直播已结束", 0.95)],
        ]
    ]
    # Next 61s: random frames with OCR match — OCR carries signal between checks
    # Signal is continuous: black(0-59) -> OCR(60-121)
    for t in range(60, 122):
        frame = _random_frame(seed=t)
        result = detector.check_frame(frame, timestamp=float(t))
    assert result is True
    callback.assert_called_once_with("s1")


# ---------------------------------------------------------------------------
# Test 8: Normal content frames never trigger detection
# ---------------------------------------------------------------------------
def test_normal_frames_never_trigger() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=120.0
    )
    # Feed 300 seconds of varied normal frames
    for t in range(300):
        frame = _random_frame(seed=t)
        detector.check_frame(frame, timestamp=float(t))
    callback.assert_not_called()


# ---------------------------------------------------------------------------
# Test 9: Callback is called exactly once when detection triggers
# ---------------------------------------------------------------------------
def test_callback_called_exactly_once() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=5.0
    )
    # Black frames for 10 seconds
    for t in range(11):
        detector.check_frame(_black_frame(), timestamp=float(t))
    assert callback.call_count == 1


# ---------------------------------------------------------------------------
# Test 10: After triggering, subsequent frames do not call callback again
# ---------------------------------------------------------------------------
def test_no_repeat_callback_after_trigger() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=5.0
    )
    # Trigger with black frames
    for t in range(10):
        detector.check_frame(_black_frame(), timestamp=float(t))
    # Continue feeding frames
    for t in range(10, 50):
        detector.check_frame(_black_frame(), timestamp=float(t))
    assert callback.call_count == 1


# ---------------------------------------------------------------------------
# Test: reset() clears state
# ---------------------------------------------------------------------------
def test_reset_clears_state() -> None:
    callback = MagicMock()
    detector = StreamEndDetector(
        on_stream_end=callback, session_id="s1", confirmation_seconds=5.0
    )
    # Build up confirmation window
    for t in range(4):
        detector.check_frame(_black_frame(), timestamp=float(t))
    # Reset before triggering
    detector.reset()
    # Must need full window again
    for t in range(4, 8):
        detector.check_frame(_black_frame(), timestamp=float(t))
    callback.assert_not_called()
