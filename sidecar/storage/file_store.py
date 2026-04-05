"""Session directory and file path helpers."""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from models.session import ExtractionStatusEntry, RecordingEntry


def get_session_dir(base_dir: str, alias: str = "") -> Path:
    """
    Create and return a session directory under base_dir.

    Directory name format: YYYY-MM-DD_HH-mm[_alias]
    The directory is created if it does not already exist.
    """
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    dir_name = f"{timestamp}_{alias}" if alias else timestamp
    session_dir = Path(base_dir) / dir_name
    session_dir.mkdir(parents=True, exist_ok=True)
    return session_dir


def get_default_base_dir() -> str:
    """
    Return the OS-appropriate application data directory for session storage.

    - macOS:   ~/Library/Application Support/LivestreamRecorder/sessions
    - Windows: %APPDATA%/LivestreamRecorder/sessions
    - Linux:   ~/.local/share/LivestreamRecorder/sessions (fallback)
    """
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            base = Path(appdata)
        else:
            base = Path.home() / "AppData" / "Roaming"
    else:
        # Linux / other POSIX
        xdg_data = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"

    return str(base / "LivestreamRecorder" / "sessions")


def get_active_base_dir() -> str:
    """Get the active storage base dir (custom or default)."""
    from storage.settings import get_storage_path
    return get_storage_path()


def list_recordings() -> List[RecordingEntry]:
    """
    Scan the sessions directory and return metadata for each recording.

    Returns a list of RecordingEntry sorted by creation time (newest first).
    """
    base_dir = Path(get_active_base_dir())
    if not base_dir.exists():
        return []

    entries: List[RecordingEntry] = []
    for child in base_dir.iterdir():
        if not child.is_dir():
            continue

        video = child / "screen.mp4"
        audio = child / "audio.wav"

        video_size = video.stat().st_size if video.exists() else 0
        audio_size = audio.stat().st_size if audio.exists() else 0

        # Count video segments
        segment_count = len(list(child.glob("segment_*.mp4")))
        if segment_count == 0 and video.exists() and video_size > 0:
            segment_count = 1  # Legacy single-file recording

        # Use directory modification time as creation timestamp
        created_ts = datetime.fromtimestamp(child.stat().st_mtime, tz=timezone.utc)

        # Read extraction status from session.db if it exists
        extraction_status: list[ExtractionStatusEntry] = []
        analysis_status = None
        report_path_val = None
        session_db = child / "session.db"
        if session_db.exists():
            try:
                import sqlite3
                conn = sqlite3.connect(str(session_db))
                conn.row_factory = sqlite3.Row
                for row in conn.execute("SELECT pipeline, status, progress, error_msg FROM extraction_status"):
                    extraction_status.append(ExtractionStatusEntry(
                        pipeline=row["pipeline"],
                        status=row["status"],
                        progress=row["progress"],
                        error_msg=row["error_msg"],
                    ))
                try:
                    meta_row = conn.execute("SELECT status FROM analysis_meta LIMIT 1").fetchone()
                    if meta_row:
                        analysis_status = meta_row["status"]
                    report_file = child / "analysis_report.md"
                    if report_file.exists():
                        report_path_val = str(report_file)
                except Exception:
                    pass
                conn.close()
            except Exception:
                pass

        entries.append(
            RecordingEntry(
                dir_name=child.name,
                dir_path=str(child),
                video_path=str(video) if video.exists() and video_size > 0 else None,
                audio_path=str(audio) if audio.exists() and audio_size > 0 else None,
                video_size_bytes=video_size,
                audio_size_bytes=audio_size,
                created_at=created_ts.isoformat(),
                extraction_status=extraction_status,
                analysis_status=analysis_status,
                report_path=report_path_val,
                segment_count=segment_count,
            )
        )

    entries.sort(key=lambda e: e.created_at, reverse=True)
    return entries
