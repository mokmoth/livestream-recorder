"""PaddleOCR danmaku scanner — full-frame OCR at 1-2 fps.

Module-level singleton pattern: PaddleOCR is loaded once at startup via warmup()
to avoid 2-4s initialization latency on the first scan.

On macOS, only CPU inference is supported — do NOT use paddlepaddle-gpu.
"""

import numpy as np

# Module-level PaddleOCR singleton — None until warmup() or first lazy init
_ocr = None

CONFIDENCE_THRESHOLD = 0.7


def _get_ocr():  # noqa: ANN201
    """Return the PaddleOCR singleton, initializing lazily if needed.

    Separated into a function to enable patching in tests without importing PaddleOCR
    at test collection time (PaddleOCR is not installed in test environments).
    """
    global _ocr  # noqa: PLW0603
    if _ocr is None:
        from paddleocr import PaddleOCR  # type: ignore[import]

        _ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
    return _ocr


def warmup() -> None:
    """Pre-load the PaddleOCR model to avoid startup latency on first scan.

    Call this during sidecar lifespan startup handler.
    """
    _get_ocr()


class OcrScanner:
    """PaddleOCR wrapper for full-frame danmaku text extraction.

    Converts BGRA frames to RGB before OCR inference and filters results
    by confidence threshold (>0.7).
    """

    def scan_frame(self, frame_bgra: np.ndarray) -> list[str]:
        """Run OCR on the full frame and return detected text strings.

        Args:
            frame_bgra: BGRA numpy array from ScreenCaptureLoop.

        Returns:
            List of detected text strings with confidence > 0.7.
        """
        import cv2

        # Convert BGRA to RGB (PaddleOCR expects RGB input)
        frame_rgb = cv2.cvtColor(frame_bgra, cv2.COLOR_BGRA2RGB)

        ocr = _get_ocr()
        result = ocr.ocr(frame_rgb, cls=True)

        texts: list[str] = []
        if not result or not result[0]:
            return texts

        for line in result[0]:
            # PaddleOCR line format: [bbox, (text, confidence)]
            if len(line) < 2:
                continue
            text_conf = line[1]
            if not isinstance(text_conf, (list, tuple)) or len(text_conf) < 2:
                continue
            text, confidence = text_conf[0], text_conf[1]
            if confidence > CONFIDENCE_THRESHOLD:
                texts.append(text)

        return texts
