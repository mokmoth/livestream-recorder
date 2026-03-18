"""Tests for TextDeduper — rolling window dedup with TTL and static element filtering."""

import pytest
from ai.danmaku.text_deduper import TextDeduper


class TestTextDeduperFirstScan:
    def test_returns_all_texts_on_first_scan(self):
        """First scan — all texts are new and returned."""
        deduper = TextDeduper()
        result = deduper.process_scan(["你好", "世界", "弹幕来了"], ts=0.0)
        assert result == ["你好", "世界", "弹幕来了"]


class TestTextDeduperTTL:
    def test_returns_empty_on_duplicate_within_ttl(self):
        """Same texts within TTL window are filtered (not returned again)."""
        deduper = TextDeduper(ttl_seconds=12.0)
        deduper.process_scan(["你好世界"], ts=0.0)
        result = deduper.process_scan(["你好世界"], ts=5.0)  # 5s < 12s TTL
        assert result == []

    def test_returns_text_after_ttl_expires(self):
        """Text reappears after TTL window expires."""
        deduper = TextDeduper(ttl_seconds=12.0)
        deduper.process_scan(["你好世界"], ts=0.0)
        result = deduper.process_scan(["你好世界"], ts=13.0)  # 13s > 12s TTL
        assert "你好世界" in result

    def test_partial_new_texts_in_second_scan(self):
        """Second scan with mix of seen and new texts returns only new ones."""
        deduper = TextDeduper(ttl_seconds=12.0)
        deduper.process_scan(["旧弹幕"], ts=0.0)
        result = deduper.process_scan(["旧弹幕", "新弹幕"], ts=5.0)
        assert result == ["新弹幕"]


class TestTextDeduperStaticFilter:
    def test_filters_static_elements_after_20_scans(self):
        """Text appearing in >80% of scans after 20 scans is treated as static UI."""
        deduper = TextDeduper(ttl_seconds=0.001, static_threshold=0.8)  # tiny TTL to avoid dedup interfering
        static_text = "主播昵称"
        dynamic_text = "新弹幕"

        # Simulate 25 scans — static_text appears in all, dynamic_text only in last
        for i in range(24):
            deduper.process_scan([static_text], ts=float(i * 0.01))

        # 25th scan: both static and a new dynamic text
        result = deduper.process_scan([static_text, dynamic_text], ts=float(24 * 0.01))
        # static_text should be filtered (appears in >80% of 25 scans)
        assert static_text not in result
        # dynamic_text is new and should appear
        assert dynamic_text in result

    def test_does_not_filter_before_20_scans(self):
        """Static filter does not activate before 20 scan threshold."""
        deduper = TextDeduper(ttl_seconds=0.001, static_threshold=0.8)
        static_text = "主播昵称"

        # Only 5 scans — not enough for static filter
        for i in range(4):
            deduper.process_scan([static_text], ts=float(i * 0.01))

        result = deduper.process_scan([static_text], ts=float(4 * 0.01))
        assert static_text in result


class TestTextDeduperShortStrings:
    def test_filters_strings_shorter_than_2_chars(self):
        """Strings with fewer than 2 characters are always filtered."""
        deduper = TextDeduper()
        result = deduper.process_scan(["a", "好", "ab", "两字"], ts=0.0)
        assert "a" not in result
        assert "好" not in result
        assert "ab" in result
        assert "两字" in result

    def test_filters_empty_strings(self):
        """Empty strings are filtered."""
        deduper = TextDeduper()
        result = deduper.process_scan(["", "   ", "有效内容"], ts=0.0)
        assert "" not in result
        assert "有效内容" in result

    def test_strips_whitespace_before_length_check(self):
        """Strings that are only whitespace are filtered."""
        deduper = TextDeduper()
        result = deduper.process_scan(["  ", "\t", "正常文字"], ts=0.0)
        for r in result:
            assert len(r.strip()) >= 2
