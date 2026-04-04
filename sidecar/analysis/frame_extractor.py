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


def detect_scene_change(frame_a: np.ndarray, frame_b: np.ndarray, threshold: float = 0.5) -> bool:
    gray_a = cv2.cvtColor(frame_a, cv2.COLOR_BGRA2GRAY)
    gray_b = cv2.cvtColor(frame_b, cv2.COLOR_BGRA2GRAY)
    hist_a = cv2.calcHist([gray_a], [0], None, [256], [0, 256])
    hist_b = cv2.calcHist([gray_b], [0], None, [256], [0, 256])
    cv2.normalize(hist_a, hist_a)
    cv2.normalize(hist_b, hist_b)
    correlation = cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
    return correlation < threshold


class FrameExtractor:
    def __init__(self, db: ExtractionDB, keyframes_dir: str,
                 cloud_client: CloudAPIClient, threshold: float = 0.5) -> None:
        self._db = db
        self._keyframes_dir = keyframes_dir
        self._cloud = cloud_client
        self._threshold = threshold
        self._prev_frame: Optional[np.ndarray] = None
        self._frame_count = 0

    def process_frame(self, frame: np.ndarray, timestamp: float) -> None:
        is_first = self._prev_frame is None
        changed = is_first or detect_scene_change(self._prev_frame, frame, self._threshold)
        self._prev_frame = frame.copy()
        if not changed:
            return

        self._frame_count += 1
        image_path = os.path.join(self._keyframes_dir, f"frame_{self._frame_count:04d}.png")
        bgr = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        cv2.imwrite(image_path, bgr)

        ocr_text, source = self._run_ocr(bgr, image_path)
        scene_score = 1.0 if is_first else self._compute_score(frame)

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

    def _compute_score(self, frame: np.ndarray) -> float:
        if self._prev_frame is None:
            return 1.0
        gray_a = cv2.cvtColor(self._prev_frame, cv2.COLOR_BGRA2GRAY)
        gray_b = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        hist_a = cv2.calcHist([gray_a], [0], None, [256], [0, 256])
        hist_b = cv2.calcHist([gray_b], [0], None, [256], [0, 256])
        cv2.normalize(hist_a, hist_a)
        cv2.normalize(hist_b, hist_b)
        corr = cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)
        return max(0.0, 1.0 - corr)
