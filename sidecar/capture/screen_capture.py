"""Screen capture loop using mss for frame-by-frame screen region capture."""

from __future__ import annotations

import threading
import time
from typing import Callable, Optional

import mss
import numpy as np
from loguru import logger


class ScreenCaptureLoop:
    """
    Background thread that captures frames from a screen region at a fixed FPS.

    Usage:
        loop = ScreenCaptureLoop(region={"left": 0, "top": 0, "width": 800, "height": 600},
                                  fps=30, session_start=time.monotonic())
        loop.start(on_frame)
        # ... record ...
        loop.stop()

    Notes:
        - Each mss.mss() instance is created INSIDE the capture thread because
          mss is not thread-safe when shared across threads.
        - Timestamps passed to on_frame are time.monotonic() - session_start
          (never time.time() or datetime.now()).
    """

    def __init__(self, region: dict, fps: int, session_start: float) -> None:
        """
        Initialize the capture loop.

        Args:
            region: Screen region dict with keys: left, top, width, height.
            fps: Target frames per second.
            session_start: Monotonic clock anchor (time.monotonic() at session start).
        """
        self._region = region
        self._fps = fps
        self._session_start = session_start
        self._interval = 1.0 / fps
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[str] = None
        self._on_error: Optional[Callable[[str], None]] = None

    def start(
        self,
        on_frame: Callable[[np.ndarray, float], None],
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        """
        Start the capture thread.

        Args:
            on_frame: Callback invoked with (frame, timestamp) for each captured frame.
                      frame: BGRA numpy array with shape (height, width, 4).
                      timestamp: Seconds since session_start (monotonic).
            on_error: Optional callback invoked with error message if capture fails.
        """
        self._running = True
        self._on_error = on_error
        self._thread = threading.Thread(
            target=self._capture_loop,
            args=(on_frame,),
            daemon=True,
            name="ScreenCaptureLoop",
        )
        self._thread.start()

    def stop(self) -> None:
        """Stop the capture thread and wait for it to finish."""
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    @property
    def error(self) -> Optional[str]:
        """Return the error message if the capture thread failed, else None."""
        return self._error

    def _capture_loop(self, on_frame: Callable[[np.ndarray, float], None]) -> None:
        """Inner loop running in the capture thread."""
        try:
            # mss must be instantiated inside the thread it will be used from
            with mss.mss() as sct:
                while self._running:
                    frame_start = time.monotonic()
                    screenshot = sct.grab(self._region)
                    # Convert to numpy array — mss returns BGRA pixels
                    frame = np.array(screenshot, dtype=np.uint8)
                    timestamp = time.monotonic() - self._session_start
                    on_frame(frame, timestamp)

                    elapsed = time.monotonic() - frame_start
                    sleep_time = max(0.0, self._interval - elapsed)
                    if sleep_time > 0:
                        time.sleep(sleep_time)
        except Exception as exc:
            self._running = False
            self._error = str(exc)
            logger.error("Screen capture loop crashed: {}", exc)
            if self._on_error:
                try:
                    self._on_error(str(exc))
                except Exception:
                    pass
