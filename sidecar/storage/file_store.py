"""Session directory and file path helpers."""

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from models.report import SessionSummaryInfo, TimelineEvent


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


# ---------------------------------------------------------------------------
# JSONL helpers
# ---------------------------------------------------------------------------

def _count_jsonl_lines(path: Path) -> int:
    """Return the number of non-empty lines in a JSONL file, or 0 if absent."""
    if not path.exists():
        return 0
    count = 0
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                count += 1
    return count


def _read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file and return a list of parsed dicts. Returns [] if absent."""
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    pass  # skip malformed lines
    return records


# ---------------------------------------------------------------------------
# Timeline builder
# ---------------------------------------------------------------------------

# Danmaku collapsing thresholds
_DANMAKU_COLLAPSE_THRESHOLD = 10   # more than this many entries in window → collapse
_DANMAKU_COLLAPSE_WINDOW_SEC = 30.0  # sliding window size in seconds
_DANMAKU_SAMPLE_COUNT = 3          # max sample texts in a collapsed group


def build_timeline(session_dir: str) -> "list[TimelineEvent]":
    """Build a merged, sorted timeline from transcript, screenshot, and danmaku JSONL files.

    Danmaku collapsing:
      - Any run of danmaku entries where more than _DANMAKU_COLLAPSE_THRESHOLD
        entries fall within a _DANMAKU_COLLAPSE_WINDOW_SEC sliding window is
        collapsed into a single ``danmaku_group`` event.  The group records the
        count of original entries and up to _DANMAKU_SAMPLE_COUNT sample texts.
      - Sparse danmaku (≤ threshold per window) are kept as individual events.

    Returns:
        List of TimelineEvent sorted by timestamp_sec ascending.
    """
    from models.report import TimelineEvent  # local import to avoid circular deps

    base = Path(session_dir)
    events: list[TimelineEvent] = []

    # --- Transcript events ---
    for record in _read_jsonl(base / "transcript.jsonl"):
        events.append(TimelineEvent(
            timestamp_sec=record["start"],
            event_type="transcript",
            content={
                "start": record["start"],
                "end": record["end"],
                "text": record["text"],
            },
        ))

    # --- Screenshot events ---
    for record in _read_jsonl(base / "screenshots.jsonl"):
        events.append(TimelineEvent(
            timestamp_sec=record["timestamp_sec"],
            event_type="screenshot",
            content={
                "timestamp_sec": record["timestamp_sec"],
                "trigger_reason": record["trigger_reason"],
                "file_path": record["file_path"],
            },
        ))

    # --- Danmaku events (with collapsing) ---
    raw_danmaku = sorted(
        _read_jsonl(base / "danmaku.jsonl"),
        key=lambda r: r["timestamp_sec"],
    )
    danmaku_events = _collapse_danmaku(raw_danmaku)
    events.extend(danmaku_events)

    events.sort(key=lambda e: e.timestamp_sec)
    return events


def _collapse_danmaku(records: list[dict]) -> "list[TimelineEvent]":
    """Convert raw danmaku records into timeline events, collapsing dense windows.

    Algorithm:
      - Slide a window over the sorted records.
      - When more than _DANMAKU_COLLAPSE_THRESHOLD entries fit within
        _DANMAKU_COLLAPSE_WINDOW_SEC, collect them into a group.
      - Continue extending the group as long as new entries still fall within
        30s of the group's first entry.
      - Once the dense run ends, emit the group and resume individual events.
    """
    from models.report import TimelineEvent

    if not records:
        return []

    result: list[TimelineEvent] = []
    i = 0
    n = len(records)

    while i < n:
        # Count how many entries fall within a 30s window starting at records[i]
        window_start = records[i]["timestamp_sec"]
        window_end = window_start + _DANMAKU_COLLAPSE_WINDOW_SEC

        j = i
        while j < n and records[j]["timestamp_sec"] <= window_end:
            j += 1

        window_count = j - i

        if window_count > _DANMAKU_COLLAPSE_THRESHOLD:
            # Dense section: extend the group greedily as long as new entries
            # still fall within 30s of the group start.
            group_start = i
            group_end = j  # exclusive index

            # Try to extend the group: while the next entry is within 30s of the
            # current group's first entry, keep absorbing.
            while group_end < n:
                if records[group_end]["timestamp_sec"] <= window_start + _DANMAKU_COLLAPSE_WINDOW_SEC:
                    group_end += 1
                else:
                    break

            group_records = records[group_start:group_end]
            samples = [r["text"] for r in group_records[:_DANMAKU_SAMPLE_COUNT]]

            result.append(TimelineEvent(
                timestamp_sec=group_records[0]["timestamp_sec"],
                event_type="danmaku_group",
                content={
                    "count": len(group_records),
                    "samples": samples,
                    "start_sec": group_records[0]["timestamp_sec"],
                    "end_sec": group_records[-1]["timestamp_sec"],
                },
            ))
            i = group_end
        else:
            # Sparse: emit one individual danmaku event
            r = records[i]
            result.append(TimelineEvent(
                timestamp_sec=r["timestamp_sec"],
                event_type="danmaku",
                content={"text": r["text"], "timestamp_sec": r["timestamp_sec"]},
            ))
            i += 1

    return result


# ---------------------------------------------------------------------------
# Session list scanner
# ---------------------------------------------------------------------------

# Dir name pattern: YYYY-MM-DD_HH-mm[_alias...]
_SESSION_DIR_PATTERN = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})_(?P<time>\d{2}-\d{2})(?:_(?P<alias>.+))?$"
)


def list_sessions(base_dir: str) -> "list[SessionSummaryInfo]":
    """Scan base_dir and return metadata for all valid session directories.

    Each directory whose name matches ``YYYY-MM-DD_HH-mm[_alias]`` is
    returned as a SessionSummaryInfo.  Results are sorted newest first.

    Returns [] if base_dir does not exist.
    """
    from models.report import SessionSummaryInfo

    base = Path(base_dir)
    if not base.exists():
        return []

    infos: list[SessionSummaryInfo] = []

    for entry in base.iterdir():
        if not entry.is_dir():
            continue

        match = _SESSION_DIR_PATTERN.match(entry.name)
        if not match:
            continue

        date_str = match.group("date")
        time_raw = match.group("time")          # "HH-mm"
        alias = match.group("alias") or ""
        start_time = time_raw.replace("-", ":", 1)  # "HH:mm"

        # Duration from session_meta.json
        duration_seconds: float | None = None
        meta_path = entry / "session_meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                duration_seconds = float(meta.get("duration_seconds", 0)) or None
            except (json.JSONDecodeError, ValueError):
                pass

        # Summary status from summary.json
        has_summary = False
        summary_status = "none"
        summary_path = entry / "summary.json"
        if summary_path.exists():
            try:
                summary_data = json.loads(summary_path.read_text(encoding="utf-8"))
                has_summary = True
                summary_status = summary_data.get("status", "complete")
            except (json.JSONDecodeError, ValueError):
                pass

        # JSONL counts
        transcript_count = _count_jsonl_lines(entry / "transcript.jsonl")
        screenshot_count = _count_jsonl_lines(entry / "screenshots.jsonl")
        danmaku_count = _count_jsonl_lines(entry / "danmaku.jsonl")

        has_transcript = transcript_count > 0

        # Thumbnail: first screenshot's file_path
        thumbnail_path: str | None = None
        screenshots = _read_jsonl(entry / "screenshots.jsonl")
        if screenshots:
            thumbnail_path = screenshots[0].get("file_path")

        infos.append(SessionSummaryInfo(
            dir_name=entry.name,
            alias=alias,
            date=date_str,
            start_time=start_time,
            duration_seconds=duration_seconds,
            has_transcript=has_transcript,
            has_summary=has_summary,
            summary_status=summary_status,
            transcript_count=transcript_count,
            screenshot_count=screenshot_count,
            danmaku_count=danmaku_count,
            thumbnail_path=thumbnail_path,
        ))

    # Sort newest first (dir name is lexicographically sortable: YYYY-MM-DD_HH-mm)
    infos.sort(key=lambda x: x.dir_name, reverse=True)
    return infos
