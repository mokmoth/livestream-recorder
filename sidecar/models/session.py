"""Pydantic models for session configuration and status."""

from enum import Enum

from pydantic import BaseModel


class SessionState(str, Enum):
    """Lifecycle states for a recording session."""

    idle = "idle"
    recording = "recording"
    stopping = "stopping"
    error = "error"


class SessionConfig(BaseModel):
    """Configuration provided by the user when starting a session."""

    region: dict  # Expected keys: left, top, width, height
    fps: int
    alias: str = ""
    slot_id: str = "slot-1"


class SessionStatus(BaseModel):
    """Current runtime status of a session."""

    session_id: str
    slot_id: str = "slot-1"
    state: SessionState
    started_at: float | None = None
    duration_seconds: float = 0.0
    file_size_bytes: int = 0
    cpu_percent: float = 0.0
    error_message: str | None = None
    stt_status: str = "none"  # none|pending|processing|complete|error
    stt_error: str | None = None
    summary_status: str = "none"  # none|pending|processing|complete|error
    summary_error: str | None = None
    screenshot_count: int = 0
    danmaku_count: int = 0
    auto_stopped: bool = False
    auto_stop_time: float | None = None
