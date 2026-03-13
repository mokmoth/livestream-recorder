"""Tests for screen capture loop: mss frame capture with monotonic timestamps."""

import time
import threading
import numpy as np
import pytest

from capture.screen_capture import ScreenCaptureLoop


def _small_region() -> dict:
    """Return a small 100x100 screen region starting at top-left."""
    return {"left": 0, "top": 0, "width": 100, "height": 100}


def test_region_capture_not_black():
    """At least one captured frame must be non-zero (screen is not blank)."""
    session_start = time.monotonic()
    loop = ScreenCaptureLoop(region=_small_region(), fps=5, session_start=session_start)

    frames: list[np.ndarray] = []
    lock = threading.Lock()

    def on_frame(frame: np.ndarray, timestamp: float) -> None:
        with lock:
            frames.append(frame.copy())

    loop.start(on_frame)
    time.sleep(0.6)  # Enough for ~3 frames at 5 FPS
    loop.stop()

    assert len(frames) >= 1, "No frames captured"
    has_non_black = any(frame.max() > 0 for frame in frames)
    assert has_non_black, "All captured frames are black (all zeros)"


def test_capture_uses_monotonic():
    """Timestamps delivered to on_frame must be monotonically increasing floats."""
    session_start = time.monotonic()
    loop = ScreenCaptureLoop(region=_small_region(), fps=10, session_start=session_start)

    timestamps: list[float] = []
    lock = threading.Lock()

    def on_frame(frame: np.ndarray, timestamp: float) -> None:
        with lock:
            timestamps.append(timestamp)

    loop.start(on_frame)
    time.sleep(0.5)  # ~5 frames at 10 FPS
    loop.stop()

    assert len(timestamps) >= 2, f"Need at least 2 timestamps, got {len(timestamps)}"
    # All timestamps must be non-negative floats
    assert all(isinstance(t, float) for t in timestamps), "Timestamps must be floats"
    assert all(t >= 0.0 for t in timestamps), "Timestamps must be non-negative"
    # Timestamps must be monotonically increasing
    for i in range(1, len(timestamps)):
        assert timestamps[i] > timestamps[i - 1], (
            f"Timestamps not monotonic: {timestamps[i - 1]} >= {timestamps[i]}"
        )


def test_capture_stop():
    """ScreenCaptureLoop.stop() must cleanly terminate the capture thread."""
    session_start = time.monotonic()
    loop = ScreenCaptureLoop(region=_small_region(), fps=5, session_start=session_start)

    frames_after_stop: list[np.ndarray] = []
    lock = threading.Lock()
    stopped = threading.Event()

    def on_frame(frame: np.ndarray, timestamp: float) -> None:
        with lock:
            if stopped.is_set():
                frames_after_stop.append(frame.copy())

    loop.start(on_frame)
    time.sleep(0.1)
    loop.stop()
    stopped.set()

    # Wait a bit more; no additional frames should arrive after stop
    time.sleep(0.3)
    with lock:
        count = len(frames_after_stop)

    assert count == 0, f"Got {count} frames after stop() was called"
