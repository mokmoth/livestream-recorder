"""ROI-masked frame diff + SSIM pipeline for intelligent screenshot detection."""

import numpy as np


class FrameAnalyzer:
    """Detects significant visual changes in livestream frames for screenshot capture.

    Pipeline:
        1. ROI mask — exclude 10% left/right margins (danmaku zone)
        2. Cheap mean absolute diff gate — skip SSIM on similar frames
        3. SSIM check — confirm structural change, not just pixel noise
        4. Cooldown — enforce minimum 30s gap between screenshots

    Stub — full implementation in Phase 2 Plan 01 Task 2.
    """

    def analyze(self, frame_bgra: np.ndarray, timestamp: float) -> str | None:
        """Analyze a frame for significant visual changes.

        Args:
            frame_bgra: BGRA numpy array from ScreenCaptureLoop.
            timestamp: Session-relative monotonic seconds (time.monotonic() - session_start).

        Returns:
            Trigger reason string ('ppt_change'|'product_show'|'scene_change') or None.

        Raises:
            NotImplementedError: Stub — implemented in Task 2.
        """
        raise NotImplementedError("FrameAnalyzer.analyze implemented in Task 2")
