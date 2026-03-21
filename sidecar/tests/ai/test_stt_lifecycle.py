"""Tests for SessionManager post-session STT integration.

STT now runs via PostProcessingQueue (serial FIFO) rather than direct thread spawn.
Tests wait for queue processing by polling stt_status or using short sleeps.
"""

import threading
import time
from unittest.mock import MagicMock, patch

import pytest

from capture.session_manager import SessionManager
from models.session import SessionConfig, SessionState

# Common patches for all tests that call start_session.
# ScreenshotManager and DanmakuManager are now created by start_session
# and must be mocked to prevent real file I/O and background threads.
_AI_MODULE_PATCHES = [
    "capture.session_manager.ScreenshotManager",
    "capture.session_manager.DanmakuManager",
]


def _make_config() -> SessionConfig:
    return SessionConfig(
        region={"left": 0, "top": 0, "width": 100, "height": 100},
        fps=10,
        alias="test_session",
    )


def _wait_for_stt(manager, session_id, timeout=5.0):
    """Poll stt_status until it leaves 'pending' state or timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = manager.get_status(session_id)
        if status.stt_status not in ("pending", "processing"):
            return status
        time.sleep(0.05)
    return manager.get_status(session_id)


class TestStopSessionSpawnsSttThread:
    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_stop_session_enqueues_stt(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """stop_session enqueues post-processing via PostProcessingQueue."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        # Patch audio file
        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # Wait for queue worker to process
        _wait_for_stt(manager, session_id)

        assert mock_transcribe.called, "transcribe_audio should have been called"

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_run_post_session_stt_calls_transcribe_with_correct_args(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """STT callback calls transcribe_audio(audio_path, session_dir)."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # Wait for queue worker to process
        _wait_for_stt(manager, session_id)

        mock_transcribe.assert_called_once_with(str(audio_wav), str(tmp_path))


class TestSttStatusTransitions:
    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_stt_status_complete_after_successful_transcription(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """stt_status becomes 'complete' after successful transcription."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # Wait for queue worker to process
        final_status = _wait_for_stt(manager, session_id)
        assert final_status.stt_status == "complete"

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_stt_status_error_on_transcription_failure(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """stt_status becomes 'error' if transcription raises an exception."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.side_effect = RuntimeError("STT model failed")

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # Wait for queue worker to process
        final_status = _wait_for_stt(manager, session_id)
        assert final_status.stt_status == "error"
        assert final_status.stt_error is not None
        assert "STT model failed" in final_status.stt_error

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_stt_status_pending_set_before_processing(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """stt_status is 'pending' after stop_session before STT completes."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()

        # Block transcription until we've checked status
        barrier = threading.Barrier(2)

        def slow_transcribe(*args, **kwargs):
            barrier.wait(timeout=5)
            return []

        mock_transcribe.side_effect = slow_transcribe

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # At this point stt_status should be "pending" or "processing" (not yet complete)
        mid_status = manager.get_status(session_id)
        assert mid_status.stt_status in ("pending", "processing"), (
            f"Expected pending/processing before completion, got: {mid_status.stt_status}"
        )

        # Unblock the thread
        barrier.wait(timeout=5)

        # Wait for completion
        _wait_for_stt(manager, session_id)


class TestGetStatusIncludesSttStatus:
    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_get_status_returns_stt_status(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """get_status includes stt_status field in the returned SessionStatus."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.return_value = []

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        # During recording, stt_status should be "none"
        live_status = manager.get_status(session_id)
        assert hasattr(live_status, "stt_status"), "SessionStatus should have stt_status field"
        assert live_status.stt_status == "none"

    @patch("capture.session_manager.DanmakuManager")
    @patch("capture.session_manager.ScreenshotManager")
    @patch("capture.session_manager.transcribe_audio")
    @patch("capture.session_manager.stop_audio_capture")
    @patch("capture.session_manager.ScreenCaptureLoop")
    @patch("capture.session_manager.FFmpegWriter")
    @patch("capture.session_manager.start_audio_capture")
    @patch("capture.session_manager.get_session_dir")
    @patch("capture.session_manager.get_default_base_dir")
    def test_get_status_includes_stt_error_on_failure(
        self,
        mock_base_dir,
        mock_get_session_dir,
        mock_audio_start,
        mock_writer_cls,
        mock_loop_cls,
        mock_audio_stop,
        mock_transcribe,
        mock_screenshot_mgr,
        mock_danmaku_mgr,
        tmp_path,
    ):
        """get_status includes stt_error message when transcription fails."""
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path
        mock_loop_cls.return_value = MagicMock()
        mock_writer_cls.return_value = MagicMock()
        mock_audio_start.return_value = MagicMock()
        mock_transcribe.side_effect = ValueError("model error")

        manager = SessionManager()
        status = manager.start_session(_make_config())
        session_id = status.session_id

        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake")
        import dataclasses
        record = manager._sessions[session_id]
        manager._sessions[session_id] = dataclasses.replace(
            record, audio_path=str(audio_wav), session_dir=str(tmp_path)
        )

        manager.stop_session(session_id)

        # Wait for queue worker to process
        final_status = _wait_for_stt(manager, session_id)
        assert final_status.stt_status == "error"
        assert final_status.stt_error is not None
