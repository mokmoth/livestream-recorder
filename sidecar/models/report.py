"""Pydantic data models for reports and session history."""

from typing import Literal

from pydantic import BaseModel


class TimelineEvent(BaseModel):
    """A single event in the session timeline.

    event_type discriminates between transcript segments, screenshots,
    individual danmaku entries, and collapsed danmaku groups.

    timestamp_sec is session-relative monotonic seconds.
    content holds event-type-specific data as an arbitrary dict.
    """

    timestamp_sec: float
    event_type: Literal["transcript", "screenshot", "danmaku", "danmaku_group"]
    content: dict


class SessionSummaryInfo(BaseModel):
    """Summary metadata for a past recording session, used in the history list."""

    dir_name: str
    alias: str
    date: str        # "YYYY-MM-DD"
    start_time: str  # "HH:mm"
    duration_seconds: float | None
    has_transcript: bool
    has_summary: bool
    summary_status: str   # "none" | "processing" | "complete" | "error"
    transcript_count: int
    screenshot_count: int
    danmaku_count: int
    thumbnail_path: str | None


class SearchResult(BaseModel):
    """A single search result from the FTS5 index."""

    session_id: str
    event_type: str
    text: str
    timestamp_sec: float


class ReportResponse(BaseModel):
    """Full report for a single session: merged timeline + optional LLM summary."""

    session_dir: str
    events: list[TimelineEvent]
    summary: dict | None
