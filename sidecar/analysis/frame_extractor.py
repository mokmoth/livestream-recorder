"""Video frame extraction pipeline: scene detection + OCR."""

import os
from typing import Optional

import cv2
import numpy as np
from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.storage import ExtractionDB


def _has_local_ocr() -> bool:
    try:
        import paddleocr  # noqa: F401
        return True
    except ImportError:
        pass
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def _ocr_local(image_bgr: np.ndarray) -> str:
    try:
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
        results = ocr.ocr(image_bgr, cls=True)
        texts = []
        for line_group in (results or []):
            for item in (line_group or []):
                if item and len(item) >= 2:
                    texts.append(item[1][0])
        return "\n".join(texts)
    except ImportError:
        pass
    try:
        import easyocr
        reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
        results = reader.readtext(image_bgr)
        return "\n".join(item[1] for item in results)
    except ImportError:
        return ""


def _histogram_diff(gray_a: np.ndarray, gray_b: np.ndarray) -> float:
    """Compare histograms. Returns 0.0 (identical) to 1.0 (completely different)."""
    hist_a = cv2.calcHist([gray_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([gray_b], [0], None, [256], [0, 256])
    cv2.normalize(hist_a, hist_a)
    cv2.normalize(hist_b, hist_b)
    corr = cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
    return max(0.0, 1.0 - corr)


def _ssim_diff(gray_a: np.ndarray, gray_b: np.ndarray) -> float:
    """Structural similarity diff. Returns 0.0 (identical) to 1.0 (completely different).
    Detects local content changes like text appearing/disappearing, slide changes."""
    # Resize to speed up computation
    h, w = gray_a.shape[:2]
    scale = min(1.0, 300.0 / max(h, w))
    if scale < 1.0:
        size = (int(w * scale), int(h * scale))
        gray_a = cv2.resize(gray_a, size)
        gray_b = cv2.resize(gray_b, size)

    c1 = 6.5025  # (0.01 * 255)^2
    c2 = 58.5225  # (0.03 * 255)^2

    a = gray_a.astype(np.float64)
    b = gray_b.astype(np.float64)

    mu_a = cv2.GaussianBlur(a, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b, (11, 11), 1.5)

    sigma_a2 = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu_a * mu_a
    sigma_b2 = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu_b * mu_b
    sigma_ab = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu_a * mu_b

    num = (2 * mu_a * mu_b + c1) * (2 * sigma_ab + c2)
    den = (mu_a * mu_a + mu_b * mu_b + c1) * (sigma_a2 + sigma_b2 + c2)
    ssim_map = num / den
    ssim_val = float(ssim_map.mean())
    return max(0.0, 1.0 - ssim_val)


def _edge_diff(gray_a: np.ndarray, gray_b: np.ndarray) -> float:
    """Compare edge maps. Detects object/shape changes (product switches, new graphics)."""
    edges_a = cv2.Canny(gray_a, 50, 150)
    edges_b = cv2.Canny(gray_b, 50, 150)
    # Count pixels where edges differ
    diff = cv2.absdiff(edges_a, edges_b)
    changed_pixels = np.count_nonzero(diff)
    total_pixels = diff.size
    return changed_pixels / total_pixels if total_pixels > 0 else 0.0


def detect_scene_change(
    frame_a: np.ndarray, frame_b: np.ndarray,
    hist_threshold: float = 0.3,
    ssim_threshold: float = 0.06,
    edge_threshold: float = 0.03,
) -> tuple[bool, float]:
    """
    Multi-dimensional scene change detection.

    Returns (changed: bool, max_score: float).
    Triggers if ANY dimension exceeds its threshold.
    """
    gray_a = cv2.cvtColor(frame_a, cv2.COLOR_BGRA2GRAY)
    gray_b = cv2.cvtColor(frame_b, cv2.COLOR_BGRA2GRAY)

    hist = _histogram_diff(gray_a, gray_b)
    ssim = _ssim_diff(gray_a, gray_b)
    edge = _edge_diff(gray_a, gray_b)

    changed = hist > hist_threshold or ssim > ssim_threshold or edge > edge_threshold
    max_score = max(hist, ssim, edge)
    return changed, max_score


# Minimum interval between keyframes regardless of scene change
_MIN_CAPTURE_INTERVAL = 30.0  # seconds


class FrameExtractor:
    def __init__(self, db: ExtractionDB, keyframes_dir: str,
                 cloud_client: CloudAPIClient, threshold: float = 0.5) -> None:
        self._db = db
        self._keyframes_dir = keyframes_dir
        self._cloud = cloud_client
        self._threshold = threshold
        self._prev_frame: Optional[np.ndarray] = None
        self._frame_count = 0
        self._last_capture_time: float = -_MIN_CAPTURE_INTERVAL  # Ensure first frame is captured

    def process_frame(self, frame: np.ndarray, timestamp: float) -> None:
        is_first = self._prev_frame is None

        # Multi-dimensional scene change detection
        changed = False
        scene_score = 1.0
        if not is_first:
            changed, scene_score = detect_scene_change(self._prev_frame, frame)

        # Minimum interval guarantee: capture at least every 30 seconds
        interval_triggered = (timestamp - self._last_capture_time) >= _MIN_CAPTURE_INTERVAL

        should_capture = is_first or changed or interval_triggered
        self._prev_frame = frame.copy()
        if not should_capture:
            return
        self._last_capture_time = timestamp

        self._frame_count += 1
        image_path = os.path.join(self._keyframes_dir, f"frame_{self._frame_count:04d}.png")
        bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        cv2.imwrite(image_path, bgr)

        ocr_text, source = self._run_ocr(bgr, image_path)

        self._db.insert_keyframe(
            timestamp=timestamp, image_path=image_path,
            ocr_text=ocr_text, scene_score=scene_score, source=source,
        )

    def _run_ocr(self, image_bgr: np.ndarray, image_path: str) -> tuple[Optional[str], str]:
        if self._cloud.available:
            try:
                _, buf = cv2.imencode(".png", image_bgr)
                text = self._cloud.ocr_image(buf.tobytes())
                return text, "cloud"
            except Exception as exc:
                logger.warning("Cloud OCR failed: {}", exc)
        if _has_local_ocr():
            try:
                text = _ocr_local(image_bgr)
                return text, "local"
            except Exception as exc:
                logger.warning("Local OCR failed: {}", exc)
        return None, "pending"

