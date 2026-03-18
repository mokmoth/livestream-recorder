"""Content classifier — classifies screenshot frames as PPT, product, or scene change."""

import numpy as np


def classify_frame(frame_bgra: np.ndarray) -> str:
    """Classify a candidate frame into content category.

    Args:
        frame_bgra: BGRA numpy array from ScreenCaptureLoop.

    Returns:
        Category string: 'ppt_change' | 'product_show' | 'scene_change'.

    Raises:
        NotImplementedError: Stub — MobileNetV3/CLIP classifier in Plan 03.
    """
    raise NotImplementedError("classify_frame implemented in Plan 03")
