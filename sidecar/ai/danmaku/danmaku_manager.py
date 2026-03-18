"""DanmakuManager — orchestrates OCR scanning, deduplication, and JSONL storage."""

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from ai.danmaku.ocr_scanner import OcrScanner
from ai.danmaku.text_deduper import TextDeduper
from models.ai_events import DanmakuEntry


class DanmakuManager:
    """Orchestrates danmaku OCR scanning in a background thread.

    Starts a daemon thread that:
        1. Calls frame_source() to get the latest frame.
        2. Runs OcrScanner.scan_frame() on it.
        3. Passes results through TextDeduper for deduplication.
        4. Appends new unique entries to danmaku.jsonl.

    Timestamps use session-relative monotonic clock (time.monotonic() - session_start).

    Args:
        session_dir: Path to the session directory.
        session_start: The time.monotonic() value at session start.
        scan_interval: Seconds between OCR scans (default 0.75 = ~1.3 fps).
    """

    def __init__(
        self,
        session_dir: str,
        session_start: float,
        scan_interval: float = 0.75,
    ) -> None:
        self._session_dir = session_dir
        self._session_start = session_start
        self._scan_interval = scan_interval
        self._ocr_scanner = OcrScanner()
        self._text_deduper = TextDeduper()
        self._entries: list[DanmakuEntry] = []
        self._count: int = 0
        self._running: bool = False
        self._thread: threading.Thread | None = None
        self._jsonl_path = Path(session_dir) / "danmaku.jsonl"

    def start(self, frame_source: Callable[[], np.ndarray | None]) -> None:
        """Start the danmaku scanning loop in a background daemon thread.

        Args:
            frame_source: Callable that returns the latest captured frame or None
                if no frame is available yet.
        """
        self._running = True
        self._thread = threading.Thread(
            target=self._scan_loop,
            args=(frame_source,),
            daemon=True,
            name="DanmakuScanner",
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the scanning thread, waiting up to 5 seconds for it to finish."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def get_count(self) -> int:
        """Return the number of unique danmaku entries recorded."""
        return self._count

    def get_entries(self) -> list[DanmakuEntry]:
        """Return all recorded danmaku entries."""
        return list(self._entries)

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _scan_loop(self, frame_source: Callable[[], np.ndarray | None]) -> None:
        """Main scanning loop — runs in a daemon thread until stop() is called."""
        while self._running:
            frame = frame_source()
            if frame is not None:
                self._process_frame(frame)
            time.sleep(self._scan_interval)

    def _process_frame(self, frame: np.ndarray) -> None:
        """Run OCR, dedup, and write new entries to JSONL."""
        timestamp = time.monotonic() - self._session_start

        try:
            raw_texts = self._ocr_scanner.scan_frame(frame)
        except Exception:
            # OCR errors must not crash the scanning thread
            return

        new_texts = self._text_deduper.process_scan(raw_texts, timestamp)

        for text in new_texts:
            entry = DanmakuEntry(text=text, timestamp_sec=timestamp)
            self._entries.append(entry)
            self._count += 1
            self._write_entry(entry)

    def _write_entry(self, entry: DanmakuEntry) -> None:
        """Append a single DanmakuEntry to danmaku.jsonl."""
        with open(self._jsonl_path, "a", encoding="utf-8") as f:
            f.write(entry.model_dump_json() + "\n")
