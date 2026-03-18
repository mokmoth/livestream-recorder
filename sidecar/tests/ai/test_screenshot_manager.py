"""Tests for ScreenshotManager — screenshot saving with frame-change detection."""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ai.screenshot.screenshot_manager import ScreenshotManager


def make_frame(h: int = 100, w: int = 100) -> np.ndarray:
    """Create a synthetic BGRA frame filled with random pixels."""
    rng = np.random.default_rng(42)
    return rng.integers(0, 255, size=(h, w, 4), dtype=np.uint8)


class TestScreenshotManagerSaving:
    """Tests for screenshot saving logic when FrameAnalyzer signals a trigger."""

    def test_saves_screenshot_when_trigger_returned(self, tmp_path: Path) -> None:
        """on_frame saves a PNG when FrameAnalyzer returns a non-None trigger."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)

        screenshots_dir = tmp_path / "screenshots"
        png_files = list(screenshots_dir.glob("*.png"))
        assert len(png_files) == 1, "Expected one PNG to be saved"

    def test_does_not_save_when_no_trigger(self, tmp_path: Path) -> None:
        """on_frame does NOT save when FrameAnalyzer returns None."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value=None):
            sm.on_frame(make_frame(), timestamp=5.0)

        screenshots_dir = tmp_path / "screenshots"
        assert not screenshots_dir.exists() or len(list(screenshots_dir.glob("*.png"))) == 0

    def test_saved_screenshot_is_png_at_original_resolution(self, tmp_path: Path) -> None:
        """Saved screenshot is a PNG file at original resolution (no resize/compression)."""
        import cv2

        frame = make_frame(h=240, w=320)
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(frame, timestamp=5.0)

        png_files = list((tmp_path / "screenshots").glob("*.png"))
        assert len(png_files) == 1
        saved = cv2.imread(str(png_files[0]))
        assert saved is not None
        # cv2 reads BGR (3 channels) — height and width should match
        assert saved.shape[0] == 240
        assert saved.shape[1] == 320

    def test_screenshot_metadata_appended_to_jsonl(self, tmp_path: Path) -> None:
        """ScreenshotMeta JSON is appended to screenshots.jsonl."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)

        jsonl_path = tmp_path / "screenshots.jsonl"
        assert jsonl_path.exists(), "screenshots.jsonl should be created"

        with open(jsonl_path) as f:
            lines = [ln.strip() for ln in f if ln.strip()]

        assert len(lines) == 1
        meta = json.loads(lines[0])
        assert meta["timestamp_sec"] == 5.0
        assert meta["trigger_reason"] == "scene_change"
        assert "file_path" in meta

    def test_metadata_contains_file_path_in_screenshots_subdir(self, tmp_path: Path) -> None:
        """ScreenshotMeta file_path points to file in screenshots/ subdirectory."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)

        jsonl_path = tmp_path / "screenshots.jsonl"
        with open(jsonl_path) as f:
            meta = json.loads(f.readline())

        assert "screenshots" in meta["file_path"]

    def test_get_count_returns_number_of_screenshots(self, tmp_path: Path) -> None:
        """get_count() returns the number of screenshots taken."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        assert sm.get_count() == 0

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)
            sm.on_frame(make_frame(), timestamp=10.0)

        assert sm.get_count() == 2

    def test_get_count_does_not_count_non_trigger_frames(self, tmp_path: Path) -> None:
        """get_count() does not increment when analyzer returns None."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value=None):
            sm.on_frame(make_frame(), timestamp=5.0)

        assert sm.get_count() == 0

    def test_screenshots_named_with_zero_padded_index(self, tmp_path: Path) -> None:
        """Screenshots are saved as shot_0001.png, shot_0002.png, etc."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)
            sm.on_frame(make_frame(), timestamp=10.0)

        screenshots_dir = tmp_path / "screenshots"
        names = sorted(p.name for p in screenshots_dir.glob("*.png"))
        assert names == ["shot_0001.png", "shot_0002.png"]

    def test_get_screenshots_returns_all_metadata(self, tmp_path: Path) -> None:
        """get_screenshots() returns list of all ScreenshotMeta entries."""
        sm = ScreenshotManager(str(tmp_path), session_start=0.0)

        with patch.object(sm._frame_analyzer, "analyze", return_value="scene_change"):
            sm.on_frame(make_frame(), timestamp=5.0)
            sm.on_frame(make_frame(), timestamp=40.0)

        entries = sm.get_screenshots()
        assert len(entries) == 2
        assert entries[0].timestamp_sec == 5.0
        assert entries[1].timestamp_sec == 40.0
        assert all(e.trigger_reason == "scene_change" for e in entries)
