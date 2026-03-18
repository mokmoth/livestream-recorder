"""Tests for OcrScanner and DanmakuManager — OCR scanning loop with deduplication."""

import json
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ai.danmaku.ocr_scanner import OcrScanner
from ai.danmaku.danmaku_manager import DanmakuManager


def make_bgra_frame(h: int = 100, w: int = 100) -> np.ndarray:
    """Create a synthetic BGRA frame."""
    rng = np.random.default_rng(7)
    return rng.integers(0, 255, size=(h, w, 4), dtype=np.uint8)


# ---------------------------------------------------------------------------
# OcrScanner tests
# ---------------------------------------------------------------------------

class TestOcrScanner:
    """Tests for OcrScanner — PaddleOCR wrapper with confidence filtering."""

    def test_scan_frame_returns_list_of_strings(self) -> None:
        """scan_frame() returns a list of detected text strings."""
        mock_ocr = MagicMock()
        # PaddleOCR returns: [[ [bbox, [text, confidence]], ... ]]
        # Each element in result[0] is a 2-element list: [bbox, [text, confidence]]
        mock_ocr.ocr.return_value = [
            [
                [[[0, 0], [10, 0], [10, 10], [0, 10]], ["欢迎来到直播间", 0.95]],
                [[[0, 20], [10, 20], [10, 30], [0, 30]], ["大家好", 0.88]],
            ]
        ]

        scanner = OcrScanner()
        with patch("ai.danmaku.ocr_scanner._get_ocr", return_value=mock_ocr):
            result = scanner.scan_frame(make_bgra_frame())

        assert isinstance(result, list)
        assert "欢迎来到直播间" in result
        assert "大家好" in result

    def test_scan_frame_converts_bgra_to_rgb(self) -> None:
        """scan_frame() converts BGRA to RGB before passing to PaddleOCR."""
        import cv2

        mock_ocr = MagicMock()
        mock_ocr.ocr.return_value = [[]]

        scanner = OcrScanner()
        captured_frames = []

        def capture_call(frame, cls):  # noqa: ANN001
            captured_frames.append(frame.copy())
            return [[]]

        mock_ocr.ocr.side_effect = capture_call
        frame_bgra = make_bgra_frame()

        with patch("ai.danmaku.ocr_scanner._get_ocr", return_value=mock_ocr):
            scanner.scan_frame(frame_bgra)

        assert len(captured_frames) == 1
        # Verify conversion: BGRA B channel != RGB R channel (unless coincidence)
        # Simpler check: shape should be 3-channel (RGB), not 4
        assert captured_frames[0].shape[2] == 3, "Expected 3-channel RGB frame"

    def test_scan_frame_filters_below_confidence_threshold(self) -> None:
        """scan_frame() filters results with confidence <= 0.7."""
        mock_ocr = MagicMock()
        mock_ocr.ocr.return_value = [
            [
                [[[0, 0], [10, 0], [10, 10], [0, 10]], ["高置信度文字", 0.95]],
                [[[0, 20], [10, 20], [10, 30], [0, 30]], ["低置信度", 0.65]],
                [[[0, 40], [10, 40], [10, 50], [0, 40]], ["边界值", 0.70]],
            ]
        ]

        scanner = OcrScanner()
        with patch("ai.danmaku.ocr_scanner._get_ocr", return_value=mock_ocr):
            result = scanner.scan_frame(make_bgra_frame())

        assert "高置信度文字" in result
        assert "低置信度" not in result, "Confidence 0.65 should be filtered out"
        # boundary: > 0.7 means exactly 0.70 is excluded
        assert "边界值" not in result, "Confidence exactly 0.70 should be filtered out"

    def test_scan_frame_handles_empty_ocr_result(self) -> None:
        """scan_frame() returns empty list when OCR finds nothing."""
        mock_ocr = MagicMock()
        mock_ocr.ocr.return_value = [[]]

        scanner = OcrScanner()
        with patch("ai.danmaku.ocr_scanner._get_ocr", return_value=mock_ocr):
            result = scanner.scan_frame(make_bgra_frame())

        assert result == []

    def test_scan_frame_handles_none_ocr_result(self) -> None:
        """scan_frame() returns empty list when OCR returns None."""
        mock_ocr = MagicMock()
        mock_ocr.ocr.return_value = None

        scanner = OcrScanner()
        with patch("ai.danmaku.ocr_scanner._get_ocr", return_value=mock_ocr):
            result = scanner.scan_frame(make_bgra_frame())

        assert result == []


# ---------------------------------------------------------------------------
# DanmakuManager tests
# ---------------------------------------------------------------------------

class TestDanmakuManager:
    """Tests for DanmakuManager — scanning thread with dedup and JSONL storage."""

    def test_start_begins_scanning_thread(self, tmp_path: Path) -> None:
        """start() spawns a scanning thread."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame = make_bgra_frame()
        frame_source = lambda: frame  # noqa: E731

        # Patch the already-created scanner instance's scan_frame method
        mock_scan = MagicMock(return_value=[])
        dm._ocr_scanner.scan_frame = mock_scan

        dm.start(frame_source)
        time.sleep(0.15)  # Allow a few scan cycles
        dm.stop()

        assert mock_scan.call_count >= 1, "scan_frame should have been called"

    def test_stop_terminates_scanning_thread(self, tmp_path: Path) -> None:
        """stop() stops the scanning thread cleanly."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame_source = lambda: make_bgra_frame()  # noqa: E731

        mock_scan = MagicMock(return_value=[])
        dm._ocr_scanner.scan_frame = mock_scan

        dm.start(frame_source)
        time.sleep(0.1)
        dm.stop()

        count_after_stop = mock_scan.call_count
        time.sleep(0.1)  # Wait to see if more calls happen
        count_after_wait = mock_scan.call_count

        assert count_after_stop == count_after_wait, "No more calls after stop()"

    def test_deduplicates_ocr_results_via_text_deduper(self, tmp_path: Path) -> None:
        """DanmakuManager deduplicates OCR results before storing."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame = make_bgra_frame()
        frame_source = lambda: frame  # noqa: E731

        call_count = 0

        def ocr_side_effect(f):  # noqa: ANN001
            nonlocal call_count
            call_count += 1
            return ["重复弹幕", "重复弹幕"]  # same text twice in same scan

        dm._ocr_scanner.scan_frame = ocr_side_effect

        dm.start(frame_source)
        time.sleep(0.2)
        dm.stop()

        # Verify only unique entries are stored
        jsonl_path = tmp_path / "danmaku.jsonl"
        if jsonl_path.exists():
            with open(jsonl_path) as f:
                entries = [json.loads(ln) for ln in f if ln.strip()]
            texts = [e["text"] for e in entries]
            # "重复弹幕" should appear at most once in the deduped output
            assert texts.count("重复弹幕") <= 1, "Duplicate texts should be deduped"

    def test_entries_written_to_danmaku_jsonl(self, tmp_path: Path) -> None:
        """New danmaku entries are written to danmaku.jsonl."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame = make_bgra_frame()
        frame_source = lambda: frame  # noqa: E731

        scan_num = 0

        def ocr_side_effect(f):  # noqa: ANN001
            nonlocal scan_num
            scan_num += 1
            # Return unique text each scan
            return [f"弹幕消息{scan_num}"]

        dm._ocr_scanner.scan_frame = ocr_side_effect

        dm.start(frame_source)
        time.sleep(0.25)
        dm.stop()

        jsonl_path = tmp_path / "danmaku.jsonl"
        assert jsonl_path.exists(), "danmaku.jsonl should be created"

        with open(jsonl_path) as f:
            entries = [json.loads(ln) for ln in f if ln.strip()]

        assert len(entries) >= 1, "At least one entry should be written"
        # Each entry should have text and timestamp_sec
        for entry in entries:
            assert "text" in entry
            assert "timestamp_sec" in entry

    def test_get_count_returns_unique_entries_count(self, tmp_path: Path) -> None:
        """get_count() returns the number of unique danmaku entries recorded."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame = make_bgra_frame()
        frame_source = lambda: frame  # noqa: E731

        scan_num = 0

        def ocr_side_effect(f):  # noqa: ANN001
            nonlocal scan_num
            scan_num += 1
            if scan_num <= 3:
                return [f"消息{scan_num}"]
            return ["消息1"]  # repeat — should be deduped

        dm._ocr_scanner.scan_frame = ocr_side_effect

        assert dm.get_count() == 0

        dm.start(frame_source)
        time.sleep(0.35)
        dm.stop()

        count = dm.get_count()
        assert count >= 3, f"Expected at least 3 unique entries, got {count}"

    def test_frame_source_returning_none_does_not_crash(self, tmp_path: Path) -> None:
        """DanmakuManager handles frame_source returning None gracefully."""
        dm = DanmakuManager(str(tmp_path), session_start=0.0, scan_interval=0.05)
        frame_source = lambda: None  # noqa: E731

        scan_calls = []

        def ocr_side_effect(f):  # noqa: ANN001
            scan_calls.append(f)
            return []

        dm._ocr_scanner.scan_frame = ocr_side_effect

        dm.start(frame_source)
        time.sleep(0.15)
        dm.stop()

        # scan_frame should NOT have been called (None frames are skipped)
        assert len(scan_calls) == 0, "scan_frame should not be called when frame_source returns None"

    def test_timestamps_use_session_relative_monotonic_clock(self, tmp_path: Path) -> None:
        """Danmaku entries use session-relative monotonic timestamps."""
        session_start = time.monotonic()
        dm = DanmakuManager(str(tmp_path), session_start=session_start, scan_interval=0.05)
        frame = make_bgra_frame()
        frame_source = lambda: frame  # noqa: E731

        dm._ocr_scanner.scan_frame = MagicMock(return_value=["时间测试弹幕"])

        dm.start(frame_source)
        time.sleep(0.15)
        dm.stop()

        jsonl_path = tmp_path / "danmaku.jsonl"
        assert jsonl_path.exists()

        with open(jsonl_path) as f:
            entries = [json.loads(ln) for ln in f if ln.strip()]

        assert len(entries) >= 1
        ts = entries[0]["timestamp_sec"]
        # Session-relative: should be small (< 1 second since session just started)
        assert 0.0 <= ts < 2.0, f"Expected session-relative timestamp, got {ts}"
