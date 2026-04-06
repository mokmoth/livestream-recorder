"""Tests for CLI helpers."""
from cli_helpers import format_bytes, format_duration, format_time

def test_format_bytes():
    assert format_bytes(0) == "0 B"
    assert "KB" in format_bytes(2048)
    assert "MB" in format_bytes(1048576)

def test_format_duration():
    assert format_duration(65) == "1m 5s"
    assert format_duration(3665) == "1h 1m 5s"

def test_format_time():
    assert format_time(65) == "01:05"
    assert format_time(0) == "00:00"
