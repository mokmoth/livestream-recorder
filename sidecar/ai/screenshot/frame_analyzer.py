"""ROI-masked frame diff + SSIM pipeline for intelligent screenshot detection."""

import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim

# Exclude 10% from each horizontal edge — danmaku tends to fly across full width
ROI_X_MARGIN = 0.10

# Mean absolute pixel difference to trigger SSIM check (cheap gate)
MIN_DIFF_THRESHOLD = 8.0

# SSIM below this value = significant structural change detected
SSIM_CHANGE_THRESHOLD = 0.85

# Minimum gap between screenshot captures (session-relative seconds)
MIN_INTERVAL_SECONDS = 30.0


class FrameAnalyzer:
    """Detects significant visual changes in livestream frames for screenshot capture.

    Pipeline:
        1. ROI mask — exclude 10% left/right margins (danmaku zone)
        2. Cheap mean absolute diff gate — skip SSIM on similar frames
        3. SSIM check — confirm structural change, not just pixel noise
        4. Cooldown — enforce minimum 30s gap between screenshots

    Uses session-relative monotonic timestamps (time.monotonic() - session_start).
    """

    def __init__(self) -> None:
        self._prev_roi_gray: np.ndarray | None = None
        self._last_screenshot_ts: float = -MIN_INTERVAL_SECONDS  # allow first trigger immediately

    def analyze(self, frame_bgra: np.ndarray, timestamp: float) -> str | None:
        """Analyze a frame for significant visual changes.

        Args:
            frame_bgra: BGRA numpy array from ScreenCaptureLoop.
            timestamp: Session-relative monotonic seconds (time.monotonic() - session_start).

        Returns:
            Trigger reason string ('ppt_change'|'product_show'|'scene_change') or None.
        """
        # Convert to grayscale for analysis
        gray = cv2.cvtColor(frame_bgra, cv2.COLOR_BGRA2GRAY)
        h, w = gray.shape

        # Apply ROI mask — exclude horizontal margins
        x0 = int(w * ROI_X_MARGIN)
        x1 = int(w * (1 - ROI_X_MARGIN))
        roi = gray[:, x0:x1]

        # First frame — no comparison possible
        if self._prev_roi_gray is None:
            self._prev_roi_gray = roi
            return None

        # Cheap mean absolute diff gate
        diff = np.mean(
            np.abs(roi.astype(np.float32) - self._prev_roi_gray.astype(np.float32))
        )

        # Always update previous frame (track continuous changes)
        prev_roi = self._prev_roi_gray
        self._prev_roi_gray = roi

        if diff < MIN_DIFF_THRESHOLD:
            return None  # frames too similar — no change

        # Cooldown check — enforce minimum interval between screenshots
        if timestamp - self._last_screenshot_ts < MIN_INTERVAL_SECONDS:
            return None

        # Expensive SSIM check — confirm structural change
        score = ssim(roi, prev_roi, data_range=255)
        if score > SSIM_CHANGE_THRESHOLD:
            return None  # still structurally similar despite pixel diff

        # Real structural change detected — record timestamp and classify
        self._last_screenshot_ts = timestamp
        return self._classify(frame_bgra)

    def _classify(self, frame_bgra: np.ndarray) -> str:
        """Classify the type of change detected.

        Phase 2 MVP: returns 'scene_change' for all detected changes.
        MobileNetV3/CLIP classifier added in Plan 03 to distinguish PPT vs product.
        """
        return "scene_change"
