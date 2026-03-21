"""Stream-end detection via visual stasis, black screen, and OCR text signals.

Combines three signals to determine when a live stream has ended:
1. Black screen — mean grayscale intensity < 10
2. Static frame — mean absolute diff from previous frame < 2.0
3. OCR keywords — "直播已结束", "主播已离开", etc.

A configurable confirmation window (default 120s) prevents false positives
from brief pauses. The detector fires a callback exactly once when stream
end is confirmed.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

import cv2
import numpy as np

# Thresholds
BLACK_MEAN_THRESHOLD: Final[float] = 10.0
STATIC_DIFF_THRESHOLD: Final[float] = 2.0
OCR_CONFIDENCE_THRESHOLD: Final[float] = 0.7

# OCR check interval in seconds (too expensive to run every frame)
OCR_CHECK_INTERVAL: Final[float] = 10.0

# Keywords indicating stream has ended
END_KEYWORDS: Final[tuple[str, ...]] = (
    "直播已结束",
    "主播已离开",
    "直播结束",
    "已下播",
    "感谢观看",
)


def _get_ocr():  # noqa: ANN201
    """Import and return the shared PaddleOCR singleton from danmaku module."""
    from ai.danmaku.ocr_scanner import _get_ocr as _danmaku_get_ocr

    return _danmaku_get_ocr()


class StreamEndDetector:
    """Detects stream end via visual + OCR signals with confirmation window.

    Does NOT directly stop recording — fires ``on_stream_end`` callback once
    when stream end is confirmed after the confirmation window elapses.

    Args:
        on_stream_end: Callback receiving session_id when stream end is confirmed.
        session_id: Identifier for the current recording session.
        confirmation_seconds: Duration of continuous end signals required (default 120s).
    """

    def __init__(
        self,
        on_stream_end: Callable[[str], None],
        session_id: str = "",
        confirmation_seconds: float = 120.0,
    ) -> None:
        self._on_stream_end = on_stream_end
        self._session_id = session_id
        self._confirmation_seconds = confirmation_seconds

        self._end_signal_start: float | None = None
        self._triggered: bool = False
        self._prev_gray: np.ndarray | None = None
        self._last_ocr_ts: float = -OCR_CHECK_INTERVAL  # allow first OCR immediately
        self._last_ocr_match: bool = False  # carry OCR result between checks

    def check_frame(self, frame_bgra: np.ndarray, timestamp: float) -> bool:
        """Analyze a single frame for stream-end signals.

        Args:
            frame_bgra: BGRA numpy array from capture loop.
            timestamp: Session-relative monotonic seconds.

        Returns:
            True if stream end has been confirmed (for caller awareness), False otherwise.
        """
        if self._triggered:
            return True

        gray = cv2.cvtColor(frame_bgra, cv2.COLOR_BGRA2GRAY)

        is_end_signal = self._check_black(gray) or self._check_static(gray)

        # OCR check (throttled — expensive, run every OCR_CHECK_INTERVAL seconds)
        if timestamp - self._last_ocr_ts >= OCR_CHECK_INTERVAL:
            self._last_ocr_ts = timestamp
            self._last_ocr_match = self._check_ocr(frame_bgra)

        # Combine: visual signal OR last OCR result (carried between checks)
        is_end_signal = is_end_signal or self._last_ocr_match

        # Update previous frame for next static check
        self._prev_gray = gray

        # Signal accumulation
        if is_end_signal:
            if self._end_signal_start is None:
                self._end_signal_start = timestamp
            # Check confirmation window
            if timestamp - self._end_signal_start >= self._confirmation_seconds:
                self._triggered = True
                self._on_stream_end(self._session_id)
                return True
        else:
            self._end_signal_start = None

        return False

    def reset(self) -> None:
        """Clear detection state. Used for undo/restart features."""
        self._end_signal_start = None
        self._triggered = False
        self._prev_gray = None
        self._last_ocr_ts = -OCR_CHECK_INTERVAL
        self._last_ocr_match = False

    def _check_black(self, gray: np.ndarray) -> bool:
        """Return True if frame is essentially black."""
        return float(np.mean(gray)) < BLACK_MEAN_THRESHOLD

    def _check_static(self, gray: np.ndarray) -> bool:
        """Return True if frame is static (nearly identical to previous)."""
        if self._prev_gray is None:
            return False
        diff = float(np.mean(np.abs(gray.astype(np.float32) - self._prev_gray.astype(np.float32))))
        return diff < STATIC_DIFF_THRESHOLD

    def _check_ocr(self, frame_bgra: np.ndarray) -> bool:
        """Run OCR and check for end-of-stream keywords."""
        try:
            ocr = _get_ocr()
        except Exception:
            return False

        frame_rgb = cv2.cvtColor(frame_bgra, cv2.COLOR_BGRA2RGB)
        result = ocr.ocr(frame_rgb, cls=True)

        if not result or not result[0]:
            return False

        for line in result[0]:
            if len(line) < 2:
                continue
            text_conf = line[1]
            if not isinstance(text_conf, (list, tuple)) or len(text_conf) < 2:
                continue
            text, confidence = text_conf[0], text_conf[1]
            if confidence > OCR_CONFIDENCE_THRESHOLD:
                for keyword in END_KEYWORDS:
                    if keyword in text:
                        return True

        return False
