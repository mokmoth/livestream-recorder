"""ScreenshotManager — orchestrates frame analysis and screenshot saving."""

import json
import os
from pathlib import Path

import cv2
import numpy as np

from ai.screenshot.frame_analyzer import FrameAnalyzer
from models.ai_events import ScreenshotMeta


class ScreenshotManager:
    """Orchestrates frame analysis and screenshot saving during a recording session.

    On each call to on_frame(), the manager:
        1. Passes the frame to FrameAnalyzer for change detection.
        2. If a trigger reason is returned, saves the frame as a PNG.
        3. Appends ScreenshotMeta JSON to screenshots.jsonl.

    Screenshots are saved at original resolution (no compression or resize).
    Timestamps use session-relative monotonic clock (time.monotonic() - session_start).

    Args:
        session_dir: Path to the session directory where screenshots are stored.
        session_start: The time.monotonic() value at session start (used for timestamps).
    """

    def __init__(self, session_dir: str, session_start: float) -> None:
        self._session_dir = session_dir
        self._session_start = session_start
        self._frame_analyzer = FrameAnalyzer()
        self._count: int = 0
        self._screenshots: list[ScreenshotMeta] = []
        self._screenshots_dir = Path(session_dir) / "screenshots"
        self._jsonl_path = Path(session_dir) / "screenshots.jsonl"

    def on_frame(self, frame_bgra: np.ndarray, timestamp: float) -> None:
        """Process a new frame from the capture loop.

        Args:
            frame_bgra: BGRA numpy array from ScreenCaptureLoop.
            timestamp: Session-relative monotonic seconds.
        """
        trigger = self._frame_analyzer.analyze(frame_bgra, timestamp)
        if trigger is None:
            return

        self._count += 1
        self._screenshots_dir.mkdir(parents=True, exist_ok=True)

        # Save PNG at original resolution (no resize/compression)
        filename = f"shot_{self._count:04d}.png"
        file_path = str(self._screenshots_dir / filename)
        cv2.imwrite(file_path, frame_bgra)

        # Append metadata to JSONL
        meta = ScreenshotMeta(
            timestamp_sec=timestamp,
            trigger_reason=trigger,
            file_path=file_path,
        )
        self._screenshots.append(meta)

        with open(self._jsonl_path, "a", encoding="utf-8") as f:
            f.write(meta.model_dump_json() + "\n")

    def get_count(self) -> int:
        """Return the number of screenshots taken so far."""
        return self._count

    def get_screenshots(self) -> list[ScreenshotMeta]:
        """Return all screenshot metadata entries."""
        return list(self._screenshots)
