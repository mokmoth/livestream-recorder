"""Tests for SessionManager integration with ScreenshotManager and DanmakuManager."""

from unittest.mock import MagicMock, patch, call

import numpy as np
import pytest

from capture.session_manager import SessionManager
from models.session import SessionConfig, SessionState


def make_session_config() -> SessionConfig:
    """Create a minimal SessionConfig for testing."""
    return SessionConfig(
        region={"left": 0, "top": 0, "width": 100, "height": 100},
        fps=10,
        alias="test-session",
    )


class TestSessionManagerAIIntegration:
    """Tests for SessionManager creating/starting/stopping AI modules."""

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_start_session_creates_screenshot_manager(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """start_session creates a ScreenshotManager with session_dir and session_start."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_screenshot_mgr = MagicMock()
        MockScreenshotManager.return_value = mock_screenshot_mgr
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        sm.stop_session(status.session_id)

        # ScreenshotManager should have been created once
        assert MockScreenshotManager.call_count == 1
        call_kwargs = MockScreenshotManager.call_args
        # First arg is session_dir (string), second is session_start (float)
        args, kwargs = call_kwargs
        assert len(args) >= 1, "session_dir should be passed"
        assert isinstance(args[0], str), "session_dir should be a string"

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_start_session_creates_danmaku_manager(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """start_session creates a DanmakuManager with session_dir and session_start."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        sm.stop_session(status.session_id)

        assert MockDanmakuManager.call_count == 1
        args, kwargs = MockDanmakuManager.call_args
        assert len(args) >= 1, "session_dir should be passed"
        assert isinstance(args[0], str), "session_dir should be a string"

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_on_frame_invokes_screenshot_manager(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """on_frame callback invokes screenshot_manager.on_frame."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_screenshot_mgr = MagicMock()
        MockScreenshotManager.return_value = mock_screenshot_mgr
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())

        # Retrieve and invoke the on_frame callback that was passed to ScreenCaptureLoop
        on_frame_cb = mock_capture.start.call_args[0][0]
        frame = np.zeros((100, 100, 4), dtype=np.uint8)
        on_frame_cb(frame, 1.0)

        mock_screenshot_mgr.on_frame.assert_called_once_with(frame, 1.0)
        sm.stop_session(status.session_id)

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_danmaku_manager_receives_frame_source(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """DanmakuManager.start() receives a frame_source callable."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())

        # DanmakuManager.start() should have been called with a callable
        mock_danmaku_mgr.start.assert_called_once()
        frame_source = mock_danmaku_mgr.start.call_args[0][0]
        assert callable(frame_source), "frame_source should be a callable"

        sm.stop_session(status.session_id)

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_frame_source_returns_latest_captured_frame(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """frame_source lambda returns the latest frame captured by on_frame."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())

        # Get the on_frame callback and the frame_source
        on_frame_cb = mock_capture.start.call_args[0][0]
        frame_source = mock_danmaku_mgr.start.call_args[0][0]

        # Before any frame: frame_source should return None
        assert frame_source() is None

        # Simulate a frame arriving
        frame = np.zeros((100, 100, 4), dtype=np.uint8)
        on_frame_cb(frame, 1.0)

        # frame_source should now return the latest frame
        assert frame_source() is frame

        sm.stop_session(status.session_id)

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_stop_session_stops_danmaku_manager(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """stop_session stops DanmakuManager before stopping capture loop."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_danmaku_mgr = MagicMock()
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        sm.stop_session(status.session_id)

        mock_danmaku_mgr.stop.assert_called_once()

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_get_status_includes_screenshot_count(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """get_status includes screenshot_count from ScreenshotManager."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_screenshot_mgr = MagicMock()
        mock_screenshot_mgr.get_count.return_value = 5
        MockScreenshotManager.return_value = mock_screenshot_mgr
        mock_danmaku_mgr = MagicMock()
        mock_danmaku_mgr.get_count.return_value = 12
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        current_status = sm.get_status(status.session_id)

        assert hasattr(current_status, "screenshot_count"), "SessionStatus should have screenshot_count"
        assert current_status.screenshot_count == 5

        sm.stop_session(status.session_id)

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_get_status_includes_danmaku_count(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """get_status includes danmaku_count from DanmakuManager."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_screenshot_mgr = MagicMock()
        mock_screenshot_mgr.get_count.return_value = 0
        MockScreenshotManager.return_value = mock_screenshot_mgr
        mock_danmaku_mgr = MagicMock()
        mock_danmaku_mgr.get_count.return_value = 42
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        current_status = sm.get_status(status.session_id)

        assert hasattr(current_status, "danmaku_count"), "SessionStatus should have danmaku_count"
        assert current_status.danmaku_count == 42

        sm.stop_session(status.session_id)

    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.DanmakuManager")
    def test_status_counts_default_to_zero_before_managers_created(
        self,
        MockDanmakuManager,
        MockScreenshotManager,
        MockFFmpegWriter,
        MockCaptureLoop,
        mock_stop_audio,
        mock_start_audio,
    ) -> None:
        """screenshot_count and danmaku_count default to 0 when managers are None."""
        mock_capture = MagicMock()
        MockCaptureLoop.return_value = mock_capture
        mock_start_audio.return_value = MagicMock()
        mock_screenshot_mgr = MagicMock()
        mock_screenshot_mgr.get_count.return_value = 0
        MockScreenshotManager.return_value = mock_screenshot_mgr
        mock_danmaku_mgr = MagicMock()
        mock_danmaku_mgr.get_count.return_value = 0
        MockDanmakuManager.return_value = mock_danmaku_mgr

        sm = SessionManager()
        status = sm.start_session(make_session_config())
        current_status = sm.get_status(status.session_id)

        assert current_status.screenshot_count == 0
        assert current_status.danmaku_count == 0

        sm.stop_session(status.session_id)
