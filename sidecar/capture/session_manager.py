"""Session lifecycle manager: per-session state machine with capture orchestration."""

import os
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

import psutil
from loguru import logger

from analysis.orchestrator import PipelineOrchestrator
from capture.audio_capture import start_audio_capture, stop_audio_capture
from capture.ffmpeg_writer import FFmpegWriter
from capture.screen_capture import ScreenCaptureLoop
from models.session import SessionConfig, SessionState, SessionStatus
from storage.file_store import get_default_base_dir, get_session_dir


@dataclass
class _SessionRecord:
    """Internal record for an active or completed session."""

    session_id: str
    state: SessionState
    config: SessionConfig
    session_dir: str
    video_path: str
    audio_path: str
    session_start: float = field(default_factory=time.monotonic)
    capture_loop: Optional[ScreenCaptureLoop] = None
    audio_proc: Optional[object] = None
    video_writer: Optional[FFmpegWriter] = None
    orchestrator: Optional[PipelineOrchestrator] = None
    error_message: Optional[str] = None


class SessionManager:
    """
    Manages the lifecycle of recording sessions.

    State transitions:
        idle -> recording -> stopping -> idle
        any -> error

    Immutable pattern: produces new SessionStatus objects on each query,
    never mutates existing ones.
    """

    def __init__(self) -> None:
        self._sessions: dict[str, _SessionRecord] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def start_session(self, config: SessionConfig) -> SessionStatus:
        """
        Start a new recording session.

        Args:
            config: SessionConfig with region, fps, and optional alias.

        Returns:
            SessionStatus with state=recording.

        Raises:
            RuntimeError: If a session is already in the RECORDING state.
        """
        self._assert_no_active_recording()

        session_id = self._generate_session_id()
        base_dir = get_default_base_dir()
        session_dir = get_session_dir(base_dir, alias=config.alias)
        session_dir_str = str(session_dir)

        video_path = str(session_dir / "screen.mp4")
        audio_path = str(session_dir / "audio.wav")

        session_start = time.monotonic()

        # Start capture components
        region = config.region
        capture_loop = ScreenCaptureLoop(
            region=region, fps=config.fps, session_start=session_start
        )
        writer = FFmpegWriter(
            output_path=video_path,
            fps=config.fps,
            width=region["width"],
            height=region["height"],
        )

        def on_capture_error(error_msg: str) -> None:
            self._transition_to_error(session_id, error_msg)

        # Audio capture is non-fatal — may return None if device unavailable
        audio_proc = start_audio_capture(audio_path, audio_device_index=config.audio_device_index)

        orchestrator = PipelineOrchestrator()
        orchestrator.start(
            session_dir=session_dir_str,
            audio_path=audio_path,
            config={
                "enable_analysis": config.enable_analysis,
                "api_base_url": config.api_base_url,
                "api_key": config.api_key,
                "api_model": config.api_model,
                "danmaku_region": config.danmaku_region,
                "asr_app_key": config.asr_app_key,
                "asr_access_key": config.asr_access_key,
                "asr_resource_id": config.asr_resource_id,
                "asr_mode": config.asr_mode,
                "whisper_model": config.whisper_model,
                "content_type": config.content_type,
                "custom_prompt": config.custom_prompt,
                "auto_analyze": config.auto_analyze,
            },
            session_start=session_start,
        )

        def on_frame(frame, timestamp):  # noqa: ANN001
            writer.write_frame(frame)
            try:
                orchestrator.on_frame(frame, timestamp)
            except Exception:
                pass  # Never let analysis errors kill the recording

        capture_loop.start(on_frame, on_error=on_capture_error)

        record = _SessionRecord(
            session_id=session_id,
            state=SessionState.recording,
            config=config,
            session_dir=session_dir_str,
            video_path=video_path,
            audio_path=audio_path,
            session_start=session_start,
            capture_loop=capture_loop,
            audio_proc=audio_proc,
            video_writer=writer,
            orchestrator=orchestrator,
        )
        self._sessions[session_id] = record
        return self._to_status(record)

    def stop_session(self, session_id: str) -> SessionStatus:
        """
        Stop a recording session.

        Args:
            session_id: The session identifier returned by start_session.

        Returns:
            SessionStatus with state=idle.

        Raises:
            KeyError: If the session_id is not found.
        """
        record = self._get_record(session_id)

        # Transition to stopping
        updated = _SessionRecord(
            session_id=record.session_id,
            state=SessionState.stopping,
            config=record.config,
            session_dir=record.session_dir,
            video_path=record.video_path,
            audio_path=record.audio_path,
            session_start=record.session_start,
            capture_loop=record.capture_loop,
            audio_proc=record.audio_proc,
            video_writer=record.video_writer,
            orchestrator=record.orchestrator,
        )
        self._sessions[session_id] = updated

        # Stop capture components
        if updated.capture_loop is not None:
            updated.capture_loop.stop()

        if updated.audio_proc is not None:
            stop_audio_capture(updated.audio_proc)

        if updated.video_writer is not None:
            updated.video_writer.close()

        if updated.orchestrator is not None:
            updated.orchestrator.stop()

        # Merge video + audio into a single file (background, non-blocking)
        self._merge_av(record.video_path, record.audio_path)

        # Transition to idle
        idle = _SessionRecord(
            session_id=record.session_id,
            state=SessionState.idle,
            config=record.config,
            session_dir=record.session_dir,
            video_path=record.video_path,
            audio_path=record.audio_path,
            session_start=record.session_start,
            capture_loop=None,
            audio_proc=None,
            video_writer=None,
            orchestrator=None,
        )
        self._sessions[session_id] = idle
        return self._to_status(idle)

    def get_status(self, session_id: str) -> SessionStatus:
        """
        Return current status of a session.

        Args:
            session_id: The session identifier.

        Returns:
            SessionStatus with live metrics.

        Raises:
            KeyError: If the session_id is not found.
        """
        record = self._get_record(session_id)
        return self._to_status(record)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _transition_to_error(self, session_id: str, error_msg: str) -> None:
        """Transition a session to the error state (called from background threads)."""
        record = self._sessions.get(session_id)
        if record is None or record.state != SessionState.recording:
            return

        logger.error("Session {} transitioning to error: {}", session_id, error_msg)

        # Stop components gracefully
        if record.video_writer is not None:
            try:
                record.video_writer.close()
            except Exception:
                pass

        if record.audio_proc is not None:
            try:
                stop_audio_capture(record.audio_proc)
            except Exception:
                pass

        if record.orchestrator is not None:
            try:
                record.orchestrator.stop()
            except Exception:
                pass

        error_record = _SessionRecord(
            session_id=record.session_id,
            state=SessionState.error,
            config=record.config,
            session_dir=record.session_dir,
            video_path=record.video_path,
            audio_path=record.audio_path,
            session_start=record.session_start,
            error_message=error_msg,
        )
        self._sessions[session_id] = error_record

    @staticmethod
    def _merge_av(video_path: str, audio_path: str) -> None:
        """Merge video + audio into a single file in background thread."""
        if not os.path.exists(video_path) or not os.path.exists(audio_path):
            return
        if os.path.getsize(video_path) == 0 or os.path.getsize(audio_path) == 0:
            return

        merged_path = video_path.replace(".mp4", "_merged.mp4")

        def merge() -> None:
            try:
                result = subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error",
                     "-i", video_path, "-i", audio_path,
                     "-c:v", "copy", "-c:a", "aac", "-shortest",
                     merged_path],
                    capture_output=True, text=True, timeout=300,
                )
                if result.returncode == 0 and os.path.exists(merged_path):
                    # Replace original with merged version
                    os.replace(merged_path, video_path)
                    logger.info("Video+audio merged: {}", video_path)
                else:
                    logger.warning("AV merge failed (code {}): {}", result.returncode, result.stderr[-200:])
                    if os.path.exists(merged_path):
                        os.unlink(merged_path)
            except Exception as exc:
                logger.warning("AV merge error: {}", exc)
                if os.path.exists(merged_path):
                    try:
                        os.unlink(merged_path)
                    except OSError:
                        pass

        threading.Thread(target=merge, daemon=True, name="AVMerge").start()

    def _generate_session_id(self) -> str:
        """Generate a unique session ID using timestamp + UUID fragment."""
        ts = int(time.time())
        uid = uuid.uuid4().hex[:8]
        return f"{ts}-{uid}"

    def _assert_no_active_recording(self) -> None:
        """Raise RuntimeError if any session is currently recording."""
        for record in self._sessions.values():
            if record.state == SessionState.recording:
                raise RuntimeError(
                    f"Session {record.session_id} is already recording"
                )

    def _get_record(self, session_id: str) -> _SessionRecord:
        """Return the record or raise KeyError."""
        try:
            return self._sessions[session_id]
        except KeyError:
            raise KeyError(f"Session {session_id!r} not found")

    def _to_status(self, record: _SessionRecord) -> SessionStatus:
        """Convert an internal record to an immutable SessionStatus."""
        duration = time.monotonic() - record.session_start
        file_size = self._get_file_size(record.video_path)
        cpu = psutil.cpu_percent(interval=None)

        return SessionStatus(
            session_id=record.session_id,
            state=record.state,
            started_at=record.session_start,
            duration_seconds=duration,
            file_size_bytes=file_size,
            cpu_percent=cpu,
            error_message=record.error_message,
        )

    @staticmethod
    def _get_file_size(path: str) -> int:
        """Return file size in bytes, or 0 if the file does not exist."""
        try:
            return os.path.getsize(path)
        except OSError:
            return 0


# Module-level singleton — shared by the FastAPI app
_session_manager = SessionManager()
