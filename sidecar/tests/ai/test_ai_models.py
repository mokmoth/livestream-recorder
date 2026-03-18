"""Tests for AI event data models — TranscriptSegment, ScreenshotMeta, DanmakuEntry."""

import pytest
from pydantic import ValidationError
from models.ai_events import TranscriptSegment, ScreenshotMeta, DanmakuEntry


class TestTranscriptSegment:
    def test_valid_segment(self):
        seg = TranscriptSegment(start=0.0, end=2.5, text="你好世界")
        assert seg.start == 0.0
        assert seg.end == 2.5
        assert seg.text == "你好世界"

    def test_start_equals_end_allowed(self):
        """start == end edge case: model stores it (caller validates logical correctness)."""
        seg = TranscriptSegment(start=1.0, end=1.0, text="test")
        assert seg.start == seg.end

    def test_text_required(self):
        with pytest.raises(ValidationError):
            TranscriptSegment(start=0.0, end=1.0)

    def test_start_required(self):
        with pytest.raises(ValidationError):
            TranscriptSegment(end=1.0, text="hello")

    def test_end_required(self):
        with pytest.raises(ValidationError):
            TranscriptSegment(start=0.0, text="hello")


class TestScreenshotMeta:
    def test_valid_meta(self):
        meta = ScreenshotMeta(
            timestamp_sec=5.5,
            trigger_reason="ppt_change",
            file_path="/sessions/abc/screenshot_001.png"
        )
        assert meta.timestamp_sec == 5.5
        assert meta.trigger_reason == "ppt_change"
        assert meta.file_path == "/sessions/abc/screenshot_001.png"

    def test_all_trigger_reasons(self):
        for reason in ("ppt_change", "product_show", "scene_change"):
            meta = ScreenshotMeta(
                timestamp_sec=1.0,
                trigger_reason=reason,
                file_path="/tmp/test.png"
            )
            assert meta.trigger_reason == reason

    def test_timestamp_sec_required(self):
        with pytest.raises(ValidationError):
            ScreenshotMeta(trigger_reason="scene_change", file_path="/tmp/x.png")

    def test_file_path_required(self):
        with pytest.raises(ValidationError):
            ScreenshotMeta(timestamp_sec=1.0, trigger_reason="scene_change")


class TestDanmakuEntry:
    def test_valid_entry(self):
        entry = DanmakuEntry(text="欢迎来到直播间", timestamp_sec=12.3)
        assert entry.text == "欢迎来到直播间"
        assert entry.timestamp_sec == 12.3

    def test_text_required(self):
        with pytest.raises(ValidationError):
            DanmakuEntry(timestamp_sec=5.0)

    def test_timestamp_sec_required(self):
        with pytest.raises(ValidationError):
            DanmakuEntry(text="hello")
