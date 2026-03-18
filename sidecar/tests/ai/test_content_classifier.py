"""Tests for content_classifier — heuristic frame classification for PPT/product/scene."""

import numpy as np
import pytest
from ai.screenshot.content_classifier import classify_frame

VALID_CATEGORIES = {"ppt_change", "product_show", "scene_change"}


def _make_ppt_frame(h: int = 480, w: int = 640) -> np.ndarray:
    """Synthetic PPT slide: white background with dark text-like blocks in center."""
    frame = np.full((h, w, 4), 255, dtype=np.uint8)  # white BGRA
    frame[:, :, 3] = 255  # alpha

    # Simulate text lines — dark horizontal bars in the central region
    block_color = (30, 30, 30, 255)
    for y_start in range(h // 4, 3 * h // 4, h // 10):
        y_end = min(y_start + h // 20, h)
        x_start = w // 5
        x_end = 4 * w // 5
        frame[y_start:y_end, x_start:x_end] = block_color

    return frame


def _make_product_frame(h: int = 480, w: int = 640) -> np.ndarray:
    """Synthetic product display: colorful scene with warm/saturated tones.

    Simulates a product showcase where the majority of the frame
    contains saturated colors (e.g., product photos, colorful backgrounds).
    """
    frame = np.zeros((h, w, 4), dtype=np.uint8)
    frame[:, :, 3] = 255

    # Fill ~60% of the frame with saturated warm colors (product + background)
    # Top portion: warm orange background
    mid_y = int(h * 0.6)
    frame[:mid_y, :, 0] = 40    # B low
    frame[:mid_y, :, 1] = 120   # G moderate
    frame[:mid_y, :, 2] = 230   # R high

    # Bottom portion: slightly different warm tone
    frame[mid_y:, :, 0] = 60
    frame[mid_y:, :, 1] = 80
    frame[mid_y:, :, 2] = 200

    # Neutral center product region (different from border)
    cy, cx = h // 2, w // 2
    rh, rw = h // 3, w // 3
    y0, y1 = cy - rh // 2, cy + rh // 2
    x0, x1 = cx - rw // 2, cx + rw // 2
    frame[y0:y1, x0:x1, 0] = 80
    frame[y0:y1, x0:x1, 1] = 160
    frame[y0:y1, x0:x1, 2] = 240

    return frame


def _make_generic_frame(h: int = 480, w: int = 640) -> np.ndarray:
    """Generic frame: uniform medium-gray noise (talking head / mixed content)."""
    rng = np.random.RandomState(42)
    # Medium gray with slight noise
    base = 128
    noise = rng.randint(-10, 11, size=(h, w, 3), dtype=np.int16)
    bgr = np.clip(base + noise, 0, 255).astype(np.uint8)
    frame = np.zeros((h, w, 4), dtype=np.uint8)
    frame[:, :, :3] = bgr
    frame[:, :, 3] = 255
    return frame


class TestPPTDetection:
    def test_ppt_slide_returns_ppt_change(self):
        """White background with dark text blocks should be classified as PPT."""
        frame = _make_ppt_frame()
        result = classify_frame(frame)
        assert result == "ppt_change"

    def test_high_edge_density_low_saturation_is_ppt(self):
        """Frame with low saturation and high edge density => ppt_change."""
        frame = _make_ppt_frame(720, 1280)
        result = classify_frame(frame)
        assert result == "ppt_change"


class TestProductDetection:
    def test_product_frame_returns_product_show(self):
        """Warm/diverse colors with focused subject should be classified as product."""
        frame = _make_product_frame()
        result = classify_frame(frame)
        assert result == "product_show"


class TestSceneChangeFallback:
    def test_generic_frame_returns_scene_change(self):
        """Uniform gray noise frame falls through to scene_change default."""
        frame = _make_generic_frame()
        result = classify_frame(frame)
        assert result == "scene_change"


class TestReturnValueContract:
    def test_returns_valid_category_string(self):
        """classify_frame always returns one of exactly three valid strings."""
        for make_fn in [_make_ppt_frame, _make_product_frame, _make_generic_frame]:
            result = classify_frame(make_fn())
            assert result in VALID_CATEGORIES, f"Got unexpected category: {result}"

    def test_accepts_bgra_array(self):
        """Function accepts a 4-channel BGRA numpy array without error."""
        frame = np.zeros((100, 200, 4), dtype=np.uint8)
        result = classify_frame(frame)
        assert isinstance(result, str)
        assert result in VALID_CATEGORIES


class TestEdgeCases:
    def test_very_small_frame_does_not_crash(self):
        """A 10x10 frame should not crash and should return a valid category."""
        frame = np.zeros((10, 10, 4), dtype=np.uint8)
        frame[:, :, 3] = 255
        result = classify_frame(frame)
        assert result in VALID_CATEGORIES
