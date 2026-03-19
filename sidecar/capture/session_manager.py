"""Session lifecycle manager: per-session state machine with capture orchestration."""

import json
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import numpy as np
import psutil

from ai.danmaku.danmaku_manager import DanmakuManager
from ai.screenshot.screenshot_manager import ScreenshotManager
from ai.stt.transcriber import transcribe_audio
from ai.summarizer.llm_client import generate_summary
from capture.audio_capture import start_audio_capture, stop_audio_capture
from capture.ffmpeg_writer import FFmpegWriter
from capture.screen_capture import ScreenCaptureLoop
from config import get_config
from models.session import SessionConfig, SessionState, SessionStatus
from storage.file_store import get_default_base_dir, get_session_dir

logger = logging.getLogger(__name__)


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
    error_message: Optional[str] = None
    stt_status: str = "none"  # none|pending|processing|complete|error
    stt_error: Optional[str] = None
    stt_thread: Optional[threading.Thread] = None
    summary_status: str = "none"  # none|pending|processing|complete|error
    summary_error: Optional[str] = None
    summary_thread: Optional[threading.Thread] = None
    screenshot_manager: Optional[ScreenshotManager] = None
    danmaku_manager: Optional[DanmakuManager] = None
    # Intentional mutable shared reference: zero-copy latest frame for danmaku scanner.
    # The capture thread writes _latest_frame; the danmaku daemon thread reads it.
    # This is a deliberate exception to the immutability rule — using a lock or queue
    # would add latency to the hot capture path. Worst case: stale frame read by OCR,
    # which is acceptable for 1-2 fps scanning.
    _latest_frame: Optional[np.ndarray] = None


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

        # Create AI modules
        screenshot_manager = ScreenshotManager(session_dir_str, session_start)
        danmaku_manager = DanmakuManager(session_dir_str, session_start)

        # Build record before defining on_frame closure so the closure captures it
        record = _SessionRecord(
            session_id=session_id,
            state=SessionState.recording,
            config=config,
            session_dir=session_dir_str,
            video_path=video_path,
            audio_path=audio_path,
            session_start=session_start,
            capture_loop=capture_loop,
            video_writer=writer,
            screenshot_manager=screenshot_manager,
            danmaku_manager=danmaku_manager,
        )
        self._sessions[session_id] = record

        def on_frame(frame: np.ndarray, timestamp: float) -> None:
            writer.write_frame(frame)
            screenshot_manager.on_frame(frame, timestamp)
            # Update shared frame reference for danmaku scanner (intentional mutation)
            record._latest_frame = frame  # noqa: SLF001

        audio_proc = start_audio_capture(audio_path)
        record.audio_proc = audio_proc  # mutation: set after audio starts (intentional)
        capture_loop.start(on_frame)

        # Start danmaku scanning after capture loop is running
        danmaku_manager.start(lambda: record._latest_frame)  # noqa: SLF001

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
            screenshot_manager=record.screenshot_manager,
            danmaku_manager=record.danmaku_manager,
        )
        self._sessions[session_id] = updated

        # Stop danmaku scanner before capture loop (danmaku needs frames to be available)
        if updated.danmaku_manager is not None:
            updated.danmaku_manager.stop()

        # Stop capture components
        if updated.capture_loop is not None:
            updated.capture_loop.stop()

        if updated.audio_proc is not None:
            stop_audio_capture(updated.audio_proc)

        if updated.video_writer is not None:
            updated.video_writer.close()

        # ScreenshotManager has no background thread — it only processes frames
        # through on_frame callbacks, which stop naturally when capture_loop stops.

        # Transition to idle with STT pending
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
            screenshot_manager=record.screenshot_manager,
            danmaku_manager=record.danmaku_manager,
            stt_status="pending",
        )
        self._sessions[session_id] = idle

        # Write session_meta.json to session directory for history browser.
        # Use immutable pattern: read existing data (if any), create new dict, write.
        self._write_session_meta(record, idle)

        # Spawn background daemon thread for post-session STT.
        # IMPORTANT: store thread reference BEFORE calling start() to avoid the race
        # where the thread finishes and updates stt_status before we do the final
        # dict write that would overwrite it with "pending".
        stt_thread = threading.Thread(
            target=self._run_post_session_stt,
            args=(session_id, idle.audio_path, idle.session_dir),
            daemon=True,
            name=f"STT-{session_id}",
        )

        import dataclasses as _dc
        with_thread = _dc.replace(idle, stt_thread=stt_thread)
        self._sessions[session_id] = with_thread

        # Start thread AFTER storing the record — thread will overwrite stt_status
        # to "processing" then "complete"/"error" via _run_post_session_stt.
        stt_thread.start()

        return self._to_status(with_thread)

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

    def _run_post_session_stt(self, session_id: str, audio_path: str, session_dir: str) -> None:
        """Background thread: run STT transcription after session stops.

        Status transitions (immutable record replacements):
          pending → processing → complete (on success)
          pending → processing → error (on failure)
        """
        import dataclasses

        # Transition to processing
        record = self._get_record(session_id)
        self._sessions[session_id] = dataclasses.replace(record, stt_status="processing")
        logger.info("STT processing started for session %s", session_id)

        try:
            transcribe_audio(audio_path, session_dir)
            record = self._get_record(session_id)
            self._sessions[session_id] = dataclasses.replace(record, stt_status="complete")
            logger.info("STT complete for session %s", session_id)

            # Auto-trigger summary if API key is configured
            cfg = get_config()
            if cfg.llm_api_key:
                record = self._get_record(session_id)
                summary_thread = threading.Thread(
                    target=self._run_post_session_summary,
                    args=(session_id, session_dir),
                    daemon=True,
                    name=f"Summary-{session_id}",
                )
                # Store thread reference BEFORE start() — same thread-before-start pattern
                self._sessions[session_id] = dataclasses.replace(
                    record, summary_status="pending", summary_thread=summary_thread
                )
                summary_thread.start()

        except Exception as exc:
            record = self._get_record(session_id)
            self._sessions[session_id] = dataclasses.replace(
                record, stt_status="error", stt_error=str(exc)
            )
            logger.error("STT failed for session %s: %s", session_id, exc)

    def _run_post_session_summary(self, session_id: str, session_dir: str) -> None:
        """Background thread: run LLM summary after STT completes.

        Status transitions (immutable record replacements):
          pending → processing → complete (on success)
          pending → processing → error (on failure)
        """
        import dataclasses

        record = self._get_record(session_id)
        self._sessions[session_id] = dataclasses.replace(record, summary_status="processing")
        logger.info("Summary processing started for session %s", session_id)

        try:
            result = generate_summary(session_dir)

            # Write summary.json to session directory
            summary_path = Path(session_dir) / "summary.json"
            summary_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            logger.info("Summary written to %s", summary_path)

            record = self._get_record(session_id)
            self._sessions[session_id] = dataclasses.replace(record, summary_status="complete")
            logger.info("Summary complete for session %s", session_id)

        except Exception as exc:
            record = self._get_record(session_id)
            self._sessions[session_id] = dataclasses.replace(
                record, summary_status="error", summary_error=str(exc)
            )
            logger.error("Summary failed for session %s: %s", session_id, exc)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _write_session_meta(
        self, original: "_SessionRecord", idle: "_SessionRecord"
    ) -> None:
        """Write session_meta.json to the session directory on stop.

        Immutable pattern: read existing meta (if any), create new dict, write file.
        """
        session_dir = Path(idle.session_dir)
        meta_path = session_dir / "session_meta.json"

        # Read existing data (if present) as base, then overlay with current values
        existing: dict = {}
        if meta_path.exists():
            try:
                existing = json.loads(meta_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                pass

        duration = time.monotonic() - idle.session_start
        stopped_at = datetime.now(timezone.utc).isoformat()

        new_meta = {
            **existing,
            "session_id": idle.session_id,
            "dir_name": session_dir.name,
            "duration_seconds": round(duration, 3),
            "stopped_at": stopped_at,
        }

        try:
            meta_path.write_text(json.dumps(new_meta, indent=2), encoding="utf-8")
            logger.debug("Wrote session_meta.json for session %s", idle.session_id)
        except OSError as exc:
            logger.error("Failed to write session_meta.json for %s: %s", idle.session_id, exc)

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

        screenshot_count = (
            record.screenshot_manager.get_count()
            if record.screenshot_manager is not None
            else 0
        )
        danmaku_count = (
            record.danmaku_manager.get_count()
            if record.danmaku_manager is not None
            else 0
        )

        return SessionStatus(
            session_id=record.session_id,
            state=record.state,
            started_at=record.session_start,
            duration_seconds=duration,
            file_size_bytes=file_size,
            cpu_percent=cpu,
            error_message=record.error_message,
            stt_status=record.stt_status,
            stt_error=record.stt_error,
            summary_status=record.summary_status,
            summary_error=record.summary_error,
            screenshot_count=screenshot_count,
            danmaku_count=danmaku_count,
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
