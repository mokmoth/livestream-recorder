"""Danmaku/comment extraction pipeline: crop region, OCR, deduplicate."""

from typing import Optional

import cv2
import numpy as np
from loguru import logger

from analysis.cloud_api import CloudAPIClient
from analysis.frame_extractor import _has_local_ocr, _ocr_local
from analysis.storage import ExtractionDB


def text_similarity(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    set_a = set(a)
    set_b = set(b)
    intersection = set_a & set_b
    union = set_a | set_b
    return len(intersection) / len(union)


class DanmakuExtractor:
    def __init__(self, db: ExtractionDB, cloud_client: CloudAPIClient,
                 danmaku_region: Optional[dict], similarity_threshold: float = 0.8) -> None:
        self._db = db
        self._cloud = cloud_client
        self._region = danmaku_region
        self._threshold = similarity_threshold
        self._prev_text: str = ""

    def process_frame(self, frame: np.ndarray, timestamp: float) -> None:
        if self._region is None:
            return

        left = self._region["left"]
        top = self._region["top"]
        width = self._region["width"]
        height = self._region["height"]

        h, w = frame.shape[:2]
        x1 = max(0, min(left, w))
        y1 = max(0, min(top, h))
        x2 = max(0, min(left + width, w))
        y2 = max(0, min(top + height, h))
        if x2 <= x1 or y2 <= y1:
            return

        cropped = frame[y1:y2, x1:x2]
        text, source = self._run_ocr(cropped)
        if not text:
            return

        similarity = text_similarity(text, self._prev_text)
        if similarity >= self._threshold:
            return

        self._prev_text = text
        self._db.insert_danmaku(timestamp=timestamp, text=text, source=source)

    def _run_ocr(self, cropped_bgra: np.ndarray) -> tuple[str, str]:
        bgr = cv2.cvtColor(cropped_bgra, cv2.COLOR_BGRA2BGR)
        if self._cloud.available:
            try:
                _, buf = cv2.imencode(".png", bgr)
                text = self._cloud.ocr_image(buf.tobytes())
                return text, "cloud"
            except Exception as exc:
                logger.warning("Cloud OCR failed for danmaku: {}", exc)
        if _has_local_ocr():
            try:
                text = _ocr_local(bgr)
                return text, "local"
            except Exception as exc:
                logger.warning("Local OCR failed for danmaku: {}", exc)
        return "", "pending"
