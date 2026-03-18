"""Tests for text normalizer — Traditional to Simplified Chinese conversion."""

import pytest
from ai.stt.text_normalizer import normalize_chinese


def test_traditional_to_simplified():
    """normalize_chinese converts Traditional Chinese characters to Simplified."""
    assert normalize_chinese("我們") == "我们"


def test_already_simplified_unchanged():
    """normalize_chinese leaves already-Simplified text unchanged."""
    assert normalize_chinese("你好世界") == "你好世界"


def test_empty_string():
    """normalize_chinese handles empty string without error."""
    assert normalize_chinese("") == ""


def test_mixed_chinese_and_ascii():
    """normalize_chinese only converts Chinese characters, leaves ASCII intact."""
    result = normalize_chinese("Hello 世界")
    assert "Hello" in result
    assert "世界" in result


def test_punctuation_preserved():
    """normalize_chinese preserves punctuation."""
    result = normalize_chinese("你好，世界！")
    assert "，" in result or "," in result
