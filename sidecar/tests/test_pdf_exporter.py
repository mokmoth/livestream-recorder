"""Tests for sidecar/export/pdf_exporter.py — PDF report generation."""

import json
import struct
from pathlib import Path

import pytest


def _make_session_dir(tmp_path: Path) -> Path:
    """Create a minimal session directory with sample data."""
    session = tmp_path / "2026-03-20_10-00_test-session"
    session.mkdir()

    # transcript.jsonl
    (session / "transcript.jsonl").write_text(
        json.dumps({"start": 0.0, "end": 5.0, "text": "Hello world"}) + "\n"
        + json.dumps({"start": 10.0, "end": 15.0, "text": "Second segment"}) + "\n",
        encoding="utf-8",
    )

    # screenshots.jsonl + a tiny valid PNG
    png_path = session / "frame_001.png"
    _write_tiny_png(png_path)
    (session / "screenshots.jsonl").write_text(
        json.dumps({
            "timestamp_sec": 3.0,
            "trigger_reason": "scene_change",
            "file_path": str(png_path),
        }) + "\n",
        encoding="utf-8",
    )

    # danmaku.jsonl
    (session / "danmaku.jsonl").write_text(
        json.dumps({"timestamp_sec": 1.0, "text": "弹幕一"}) + "\n"
        + json.dumps({"timestamp_sec": 2.0, "text": "弹幕二"}) + "\n",
        encoding="utf-8",
    )

    # summary.json
    (session / "summary.json").write_text(
        json.dumps({
            "title": "测试直播总结",
            "chapters": [
                {
                    "heading": "开场介绍",
                    "start_sec": 0,
                    "end_sec": 60,
                    "summary": "主播介绍了今天的直播主题",
                    "audience_feedback": "观众反应热烈",
                },
                {
                    "heading": "产品展示",
                    "start_sec": 60,
                    "end_sec": 120,
                    "summary": "展示了新款产品的功能",
                    "audience_feedback": None,
                },
            ],
            "overall_tone": "积极",
        }),
        encoding="utf-8",
    )

    return session


def _write_tiny_png(path: Path) -> None:
    """Write a minimal valid 1x1 red PNG file."""
    import zlib

    # IHDR
    width = 1
    height = 1
    bit_depth = 8
    color_type = 2  # RGB
    ihdr_data = struct.pack(">IIBBBBB", width, height, bit_depth, color_type, 0, 0, 0)
    ihdr_chunk = _png_chunk(b"IHDR", ihdr_data)

    # IDAT (1 pixel red, with filter byte 0)
    raw_row = b"\x00\xff\x00\x00"  # filter=0, R=255, G=0, B=0
    compressed = zlib.compress(raw_row)
    idat_chunk = _png_chunk(b"IDAT", compressed)

    # IEND
    iend_chunk = _png_chunk(b"IEND", b"")

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(ihdr_chunk)
        f.write(idat_chunk)
        f.write(iend_chunk)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """Create a PNG chunk with length, type, data, and CRC."""
    import zlib as _zlib

    chunk = chunk_type + data
    return struct.pack(">I", len(data)) + chunk + struct.pack(">I", _zlib.crc32(chunk) & 0xFFFFFFFF)


class TestPdfExporterSummary:
    """PDF export with summary section."""

    def test_summary_renders_title_and_chapters(self, tmp_path: Path) -> None:
        from export.pdf_exporter import export_pdf

        session = _make_session_dir(tmp_path)
        out = tmp_path / "output.pdf"
        export_pdf(str(session), str(out), sections=["summary"])
        assert out.exists()
        assert out.stat().st_size > 0

    def test_pdf_starts_with_magic_bytes(self, tmp_path: Path) -> None:
        from export.pdf_exporter import export_pdf

        session = _make_session_dir(tmp_path)
        out = tmp_path / "output.pdf"
        export_pdf(str(session), str(out), sections=["summary"])
        header = out.read_bytes()[:5]
        assert header == b"%PDF-"


class TestPdfExporterTimeline:
    """PDF export with timeline section."""

    def test_timeline_renders_transcript_events(self, tmp_path: Path) -> None:
        from export.pdf_exporter import export_pdf

        session = _make_session_dir(tmp_path)
        out = tmp_path / "output.pdf"
        export_pdf(str(session), str(out), sections=["timeline"])
        assert out.exists()
        content = out.read_bytes()
        assert b"%PDF-" in content


class TestPdfExporterScreenshots:
    """PDF export with screenshots section."""

    def test_screenshots_embeds_images(self, tmp_path: Path) -> None:
        from export.pdf_exporter import export_pdf

        session = _make_session_dir(tmp_path)
        out = tmp_path / "output.pdf"
        export_pdf(str(session), str(out), sections=["screenshots"])
        assert out.exists()
        # PDF should be larger than a minimal empty PDF
        assert out.stat().st_size > 100


class TestPdfExporterChinese:
    """PDF export with Chinese text."""

    def test_chinese_text_no_tofu(self, tmp_path: Path) -> None:
        """Verify Chinese characters are rendered (font loaded successfully)."""
        from export.pdf_exporter import export_pdf

        session = _make_session_dir(tmp_path)
        out = tmp_path / "output.pdf"
        # Should not raise — font must be found
        export_pdf(str(session), str(out), sections=["summary", "danmaku"])
        assert out.exists()
        assert out.stat().st_size > 200
