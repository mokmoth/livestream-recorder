"""AI event data models for transcript segments, screenshots, and danmaku entries."""

from pydantic import BaseModel
from typing import Literal


class TranscriptSegment(BaseModel):
    """A single sentence segment from speech-to-text transcription.

    Timestamps are session-relative monotonic seconds (time.monotonic() - session_start).
    """

    start: float
    end: float
    text: str


class ScreenshotMeta(BaseModel):
    """Metadata for a captured screenshot frame.

    Timestamps are session-relative monotonic seconds.
    trigger_reason classifies why the screenshot was taken.
    """

    timestamp_sec: float
    trigger_reason: Literal["ppt_change", "product_show", "scene_change"]
    file_path: str


class DanmakuEntry(BaseModel):
    """A single danmaku (live stream comment) entry captured via OCR.

    Timestamps are session-relative monotonic seconds.
    """

    text: str
    timestamp_sec: float
