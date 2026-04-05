"""Pydantic models for session configuration and status."""

from __future__ import annotations

from enum import Enum
from typing import Optional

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
    # New fields for Phase 1
    enable_analysis: bool = False
    danmaku_region: Optional[dict] = None
    api_base_url: str = ""
    api_key: str = ""
    api_model: str = ""
    asr_app_key: str = ""
    asr_access_key: str = ""
    asr_resource_id: str = "volc.bigasr.sauc.duration"
    asr_mode: str = "auto"  # "cloud", "local", "auto"
    whisper_model: str = "base"  # "tiny", "base", "small", "medium", "large-v3"
    audio_device_index: int = 0
    content_type: str = "auto"
    custom_prompt: str = ""
    auto_analyze: bool = True


class SessionStatus(BaseModel):
    """Current runtime status of a session."""

    session_id: str
    state: SessionState
    started_at: Optional[float] = None
    duration_seconds: float = 0.0
    file_size_bytes: int = 0
    cpu_percent: float = 0.0
    error_message: Optional[str] = None


class ExtractionStatusEntry(BaseModel):
    """Status of a single extraction pipeline."""

    pipeline: str  # 'audio' | 'video' | 'danmaku'
    status: str  # 'running' | 'pending' | 'done' | 'error'
    progress: float = 0.0
    error_msg: Optional[str] = None


class RecordingEntry(BaseModel):
    """A completed recording on disk."""

    dir_name: str
    dir_path: str
    video_path: Optional[str] = None
    audio_path: Optional[str] = None
    video_size_bytes: int = 0
    audio_size_bytes: int = 0
    created_at: str  # ISO 8601 timestamp
    extraction_status: list[ExtractionStatusEntry] = []
    analysis_status: Optional[str] = None
    report_path: Optional[str] = None
    segment_count: int = 0
