"""Tests for FrameAnalyzer — ROI-masked SSIM-based screenshot trigger detection."""

import numpy as np
import pytest
from ai.screenshot.frame_analyzer import FrameAnalyzer


def _solid_bgra(h: int, w: int, color: tuple[int, int, int, int]) -> np.ndarray:
    """Create a solid-color BGRA frame for testing."""
    frame = np.zeros((h, w, 4), dtype=np.uint8)
    frame[:, :] = color
    return frame


def _make_changed_frame(base: np.ndarray, change_region: tuple[int, int, int, int], new_val: int) -> np.ndarray:
    """Return a copy of base with a rectangular region set to new_val (all channels)."""
    frame = base.copy()
    y0, y1, x0, x1 = change_region
    frame[y0:y1, x0:x1, :3] = new_val  # change BGR but keep alpha
    return frame


class TestFrameAnalyzerFirstFrame:
    def test_returns_none_on_first_frame(self):
        """First frame always returns None — no previous frame to compare against."""
        analyzer = FrameAnalyzer()
        frame = _solid_bgra(100, 200, (100, 100, 100, 255))
        result = analyzer.analyze(frame, timestamp=0.0)
        assert result is None


class TestFrameAnalyzerSmallDiff:
    def test_returns_none_on_similar_frames(self):
        """Small pixel changes (below MIN_DIFF_THRESHOLD) are ignored."""
        analyzer = FrameAnalyzer()
        frame1 = _solid_bgra(100, 200, (100, 100, 100, 255))
        frame2 = _solid_bgra(100, 200, (101, 101, 101, 255))  # diff = 1, well below threshold

        analyzer.analyze(frame1, timestamp=0.0)
        result = analyzer.analyze(frame2, timestamp=60.0)  # past cooldown
        assert result is None


class TestFrameAnalyzerLargeChange:
    def test_returns_trigger_reason_on_structural_change(self):
        """Large structural change (SSIM drop) returns a trigger reason string."""
        analyzer = FrameAnalyzer()
        h, w = 200, 400
        frame1 = _solid_bgra(h, w, (50, 50, 50, 255))
        # Create dramatically different frame — half black, half white in center ROI
        frame2 = frame1.copy()
        frame2[0:h, w // 4: 3 * w // 4, :3] = 200  # change central 50% pixels significantly

        analyzer.analyze(frame1, timestamp=0.0)
        result = analyzer.analyze(frame2, timestamp=60.0)  # past 30s cooldown
        assert result is not None
        assert isinstance(result, str)


class TestFrameAnalyzerCooldown:
    def test_returns_none_within_cooldown(self):
        """No screenshot within MIN_INTERVAL_SECONDS (30s) of last screenshot."""
        analyzer = FrameAnalyzer()
        h, w = 200, 400
        frame1 = _solid_bgra(h, w, (50, 50, 50, 255))
        frame2 = frame1.copy()
        frame2[:, w // 4: 3 * w // 4, :3] = 200

        # First frame — sets previous
        analyzer.analyze(frame1, timestamp=0.0)
        # Second frame at t=60s — should trigger (past cooldown)
        first_trigger = analyzer.analyze(frame2, timestamp=60.0)
        assert first_trigger is not None

        # Large change again but within 30s of last screenshot
        frame3 = _solid_bgra(h, w, (10, 10, 10, 255))
        result = analyzer.analyze(frame3, timestamp=75.0)  # only 15s since last trigger
        assert result is None

    def test_returns_trigger_after_cooldown_expires(self):
        """Screenshot allowed again after MIN_INTERVAL_SECONDS passes."""
        analyzer = FrameAnalyzer()
        h, w = 200, 400
        frame1 = _solid_bgra(h, w, (50, 50, 50, 255))
        frame2 = frame1.copy()
        frame2[:, w // 4: 3 * w // 4, :3] = 200

        analyzer.analyze(frame1, timestamp=0.0)
        analyzer.analyze(frame2, timestamp=60.0)  # first trigger at t=60

        # 31 seconds later — cooldown expired
        frame3 = _solid_bgra(h, w, (10, 10, 10, 255))
        result = analyzer.analyze(frame3, timestamp=91.0)
        assert result is not None


class TestFrameAnalyzerROI:
    def test_roi_excludes_edge_margins(self):
        """Changes only in left/right 10% margins should NOT trigger (danmaku zone)."""
        analyzer = FrameAnalyzer()
        h, w = 200, 400  # ROI_X_MARGIN = 0.10, so ROI is columns 40-360

        frame1 = _solid_bgra(h, w, (50, 50, 50, 255))
        analyzer.analyze(frame1, timestamp=0.0)

        # Change only the left margin (columns 0-39) — outside ROI
        frame2 = frame1.copy()
        frame2[:, 0:39, :3] = 200  # large change but in margin

        result = analyzer.analyze(frame2, timestamp=60.0)
        # The ROI-masked diff should be below threshold since only margin changed
        assert result is None

    def test_roi_central_region_analyzed(self):
        """Changes in the central 80% of width trigger detection."""
        analyzer = FrameAnalyzer()
        h, w = 200, 400

        frame1 = _solid_bgra(h, w, (50, 50, 50, 255))
        analyzer.analyze(frame1, timestamp=0.0)

        # Change the central 80% region significantly
        x0 = int(w * 0.10)
        x1 = int(w * 0.90)
        frame2 = frame1.copy()
        frame2[:, x0:x1, :3] = 200  # full ROI changed to bright

        result = analyzer.analyze(frame2, timestamp=60.0)
        assert result is not None
