"""Tests for the prompt builder module."""

import pytest

from ai.summarizer.prompt_builder import build_summary_prompt


class TestBuildSummaryPromptConcise:
    def test_concise_mode_returns_string(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello world"}]
        danmaku = [{"text": "hi", "timestamp_sec": 1.0}]
        result = build_summary_prompt("concise", transcript, danmaku)
        assert isinstance(result, str)
        assert len(result) > 0

    def test_concise_mode_includes_bullet_point_instruction(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello world"}]
        danmaku = []
        result = build_summary_prompt("concise", transcript, danmaku)
        # Should mention bullet-point style
        assert any(
            kw in result.lower() for kw in ["bullet", "简洁", "简短", "要点"]
        ), f"Expected bullet-point instruction in concise mode, got: {result[:200]}"

    def test_concise_mode_truncates_transcript_to_8000_chars(self):
        # Create a transcript that would produce >8000 chars
        long_text = "A" * 200
        transcript = [{"start": float(i), "end": float(i + 1), "text": long_text} for i in range(50)]
        danmaku = []
        result = build_summary_prompt("concise", transcript, danmaku)
        # The transcript section should be truncated
        # Count how many times the long text appears
        full_transcript_len = sum(len(seg["text"]) for seg in transcript)
        assert full_transcript_len > 8000, "Test precondition: transcript must be > 8000 chars"
        # The prompt should not contain the full transcript
        assert result.count("A" * 200) < len(transcript), "Transcript should be truncated in concise mode"

    def test_concise_mode_includes_chapter_heading_instruction(self):
        transcript = [{"start": 0.0, "end": 30.0, "text": "Introduction to the topic"}]
        danmaku = []
        result = build_summary_prompt("concise", transcript, danmaku)
        # Should have instruction about chapter headings
        assert any(
            kw in result.lower() for kw in ["chapter", "heading", "标题", "章节", "段落"]
        ), f"Expected chapter heading instruction, got: {result[:300]}"

    def test_concise_mode_includes_json_schema_instruction(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello"}]
        danmaku = []
        result = build_summary_prompt("concise", transcript, danmaku)
        assert "json" in result.lower() or "JSON" in result, "Should include JSON format instruction"

    def test_concise_mode_includes_summary_result_fields(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello"}]
        danmaku = []
        result = build_summary_prompt("concise", transcript, danmaku)
        # Should mention the expected output fields
        assert "chapters" in result.lower() or "chapter" in result.lower()


class TestBuildSummaryPromptDetailed:
    def test_detailed_mode_returns_string(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello world"}]
        danmaku = [{"text": "nice", "timestamp_sec": 1.0}]
        result = build_summary_prompt("detailed", transcript, danmaku)
        assert isinstance(result, str)

    def test_detailed_mode_includes_meeting_notes_instruction(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello world"}]
        danmaku = []
        result = build_summary_prompt("detailed", transcript, danmaku)
        # Should mention narrative/meeting-notes style
        assert any(
            kw in result.lower()
            for kw in ["narrative", "detailed", "meeting", "详细", "叙述", "会议"]
        ), f"Expected meeting-notes instruction in detailed mode, got: {result[:200]}"

    def test_detailed_mode_does_not_truncate_transcript(self):
        """Detailed mode uses full transcript."""
        long_text = "B" * 200
        transcript = [{"start": float(i), "end": float(i + 1), "text": long_text} for i in range(10)]
        danmaku = []
        result = build_summary_prompt("detailed", transcript, danmaku)
        # All 10 segments should appear
        assert result.count("B" * 200) == 10, "Detailed mode should include full transcript"

    def test_detailed_includes_chapter_heading_instruction(self):
        transcript = [{"start": 0.0, "end": 30.0, "text": "Content"}]
        danmaku = []
        result = build_summary_prompt("detailed", transcript, danmaku)
        assert any(
            kw in result.lower() for kw in ["chapter", "heading", "标题", "章节", "段落"]
        )


class TestBuildSummaryPromptDanmaku:
    def test_danmaku_capped_at_200_entries(self):
        danmaku = [{"text": f"msg{i}", "timestamp_sec": float(i)} for i in range(300)]
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello"}]
        result = build_summary_prompt("concise", transcript, danmaku)
        # Count how many "msg" entries appear in the result
        # We should see at most 200 danmaku items mentioned
        msg_count = sum(1 for i in range(300) if f"msg{i}" in result)
        assert msg_count <= 200, f"Expected <=200 danmaku entries, found {msg_count}"

    def test_empty_danmaku_handled(self):
        transcript = [{"start": 0.0, "end": 5.0, "text": "Hello world"}]
        result = build_summary_prompt("concise", transcript, [])
        assert isinstance(result, str)

    def test_empty_transcript_handled(self):
        result = build_summary_prompt("concise", [], [])
        assert isinstance(result, str)
