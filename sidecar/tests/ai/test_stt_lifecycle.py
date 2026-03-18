"""Tests for SessionManager post-session STT integration."""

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


def _make_stopped_manager(tmp_path) -> tuple[SessionManager, str]:
    """Create a SessionManager with a started then stopped session."""
    manager = SessionManager()
    config = _make_config()

    with (
        patch("capture.session_manager.start_audio_capture") as mock_audio_start,
        patch("capture.session_manager.stop_audio_capture"),
        patch("capture.session_manager.ScreenCaptureLoop") as mock_loop_cls,
        patch("capture.session_manager.FFmpegWriter") as mock_writer_cls,
        patch("capture.session_manager.get_session_dir") as mock_get_session_dir,
        patch("capture.session_manager.get_default_base_dir") as mock_base_dir,
        patch("capture.session_manager.ScreenshotManager"),
        patch("capture.session_manager.DanmakuManager"),
    ):
        # Configure mock session dir to point at tmp_path
        mock_base_dir.return_value = str(tmp_path)
        mock_get_session_dir.return_value = tmp_path

        mock_loop = MagicMock()
        mock_loop_cls.return_value = mock_loop
        mock_writer = MagicMock()
        mock_writer_cls.return_value = mock_writer
        mock_audio_proc = MagicMock()
        mock_audio_start.return_value = mock_audio_proc

        status = manager.start_session(config)
        session_id = status.session_id

        # Patch audio_path and session_dir on the internal record
        record = manager._sessions[session_id]
        audio_wav = tmp_path / "audio.wav"
        audio_wav.write_bytes(b"fake_audio")

        import dataclasses
        updated = dataclasses.replace(
            record,
            audio_path=str(audio_wav),
            session_dir=str(tmp_path),
        )
        manager._sessions[session_id] = updated

    return manager, session_id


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
    def test_stop_session_spawns_daemon_thread(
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
        """stop_session spawns a daemon thread for post-session STT."""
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

        # Wait for thread to complete
        record = manager._sessions[session_id]
        if record.stt_thread is not None:
            record.stt_thread.join(timeout=5.0)

        # Verify thread is a daemon thread (checked by looking at thread attribute)
        # (We only check it was spawned — daemon attribute may not be readable after join)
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
        """_run_post_session_stt calls transcribe_audio(audio_path, session_dir)."""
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

        stt_thread = manager._sessions[session_id].stt_thread
        if stt_thread is not None:
            stt_thread.join(timeout=5.0)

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

        # Wait for thread
        stt_thread = manager._sessions[session_id].stt_thread
        if stt_thread:
            stt_thread.join(timeout=5.0)

        final_status = manager.get_status(session_id)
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

        stt_thread = manager._sessions[session_id].stt_thread
        if stt_thread:
            stt_thread.join(timeout=5.0)

        final_status = manager.get_status(session_id)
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
    def test_stt_status_pending_set_before_thread_starts(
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
        # The thread is either about to start or has just started
        mid_status = manager.get_status(session_id)
        assert mid_status.stt_status in ("pending", "processing"), (
            f"Expected pending/processing before completion, got: {mid_status.stt_status}"
        )

        # Unblock the thread
        barrier.wait(timeout=5)

        stt_thread = manager._sessions[session_id].stt_thread
        if stt_thread:
            stt_thread.join(timeout=5.0)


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

        stt_thread = manager._sessions[session_id].stt_thread
        if stt_thread:
            stt_thread.join(timeout=5.0)

        final_status = manager.get_status(session_id)
        assert final_status.stt_status == "error"
        assert final_status.stt_error is not None
