"""Content classifier — classifies screenshot frames as PPT, product, or scene change.

Uses OpenCV heuristics (no ML model) for MVP classification:
- PPT detection: low saturation + high edge density in center
- Product detection: moderate-high saturation + focused foreground region
- Scene change: fallback for everything else
"""

import cv2
import numpy as np

# --- Tunable thresholds (module-level constants for easy adjustment) ---

# PPT detection: mean saturation below this → likely slide/document background
PPT_SATURATION_MAX = 40

# PPT detection: edge pixel ratio above this → text/diagram content
PPT_EDGE_DENSITY_MIN = 0.02

# Product detection: mean saturation above this → colorful subject
PRODUCT_SATURATION_MIN = 60

# Product detection: saturation std-dev above this → varied colorful content
PRODUCT_SATURATION_STD_MIN = 10

# Central region used for edge density analysis (60% of frame)
CENTER_CROP_RATIO = 0.2  # crop 20% from each side


def classify_frame(frame_bgra: np.ndarray) -> str:
    """Classify a candidate frame into content category.

    Args:
        frame_bgra: BGRA numpy array from ScreenCaptureLoop.

    Returns:
        Category string: 'ppt_change' | 'product_show' | 'scene_change'.
    """
    h, w = frame_bgra.shape[:2]

    # Guard against very small frames
    if h < 20 or w < 20:
        return "scene_change"

    # Convert BGRA to BGR, then to HSV and grayscale
    bgr = frame_bgra[:, :, :3]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    # --- Compute features ---

    # Mean saturation across entire frame
    saturation_mean = float(np.mean(hsv[:, :, 1]))

    # Edge density in the central 60% of the frame
    y0 = int(h * CENTER_CROP_RATIO)
    y1 = int(h * (1 - CENTER_CROP_RATIO))
    x0 = int(w * CENTER_CROP_RATIO)
    x1 = int(w * (1 - CENTER_CROP_RATIO))
    center_gray = gray[y0:y1, x0:x1]

    edges = cv2.Canny(center_gray, threshold1=50, threshold2=150)
    total_pixels = edges.shape[0] * edges.shape[1]
    edge_density = float(np.count_nonzero(edges)) / max(total_pixels, 1)

    # --- PPT detection ---
    if saturation_mean < PPT_SATURATION_MAX and edge_density > PPT_EDGE_DENSITY_MIN:
        return "ppt_change"

    # --- Product detection ---
    # High saturation = colorful content (product photos, vibrant displays)
    if saturation_mean > PRODUCT_SATURATION_MIN:
        return "product_show"

    # --- Fallback ---
    return "scene_change"
