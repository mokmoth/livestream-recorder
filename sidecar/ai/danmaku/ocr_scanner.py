"""PaddleOCR danmaku scanner — full-frame OCR at 1-2 fps."""

import numpy as np


def scan_frame(frame_bgra: np.ndarray) -> list[str]:
    """Run OCR on the full frame and return detected text strings.

    Uses PaddleOCR PP-OCRv5 (CPU-only on macOS, singleton loaded at startup).
    Filters results by confidence threshold (>0.7).

    Args:
        frame_bgra: BGRA numpy array from ScreenCaptureLoop.

    Returns:
        List of detected text strings with confidence > 0.7.

    Raises:
        NotImplementedError: Stub — implemented in Plan 04.
    """
    raise NotImplementedError("scan_frame implemented in Plan 04")
