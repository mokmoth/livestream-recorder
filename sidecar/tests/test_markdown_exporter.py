"""Tests for sidecar/export/markdown_exporter.py — Markdown report generation."""

import json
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

    # screenshots.jsonl + a tiny PNG
    png_path = session / "frame_001.png"
    png_path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50)  # minimal stub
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
            ],
            "overall_tone": "积极",
        }),
        encoding="utf-8",
    )

    return session


class TestMarkdownExporterBasic:
    """Markdown export creates report.md."""

    def test_creates_report_md(self, tmp_path: Path) -> None:
        from export.markdown_exporter import export_markdown

        session = _make_session_dir(tmp_path)
        out_dir = tmp_path / "md_output"
        export_markdown(str(session), str(out_dir), sections=["summary"])
        assert (out_dir / "report.md").exists()

    def test_report_md_is_not_empty(self, tmp_path: Path) -> None:
        from export.markdown_exporter import export_markdown

        session = _make_session_dir(tmp_path)
        out_dir = tmp_path / "md_output"
        export_markdown(str(session), str(out_dir), sections=["summary", "timeline"])
        content = (out_dir / "report.md").read_text(encoding="utf-8")
        assert len(content) > 50


class TestMarkdownExporterScreenshots:
    """Markdown export copies images and uses relative paths."""

    def test_creates_images_dir_and_copies_pngs(self, tmp_path: Path) -> None:
        from export.markdown_exporter import export_markdown

        session = _make_session_dir(tmp_path)
        out_dir = tmp_path / "md_output"
        export_markdown(str(session), str(out_dir), sections=["screenshots"])
        images_dir = out_dir / "images"
        assert images_dir.exists()
        assert any(images_dir.iterdir())

    def test_uses_relative_image_paths(self, tmp_path: Path) -> None:
        from export.markdown_exporter import export_markdown

        session = _make_session_dir(tmp_path)
        out_dir = tmp_path / "md_output"
        export_markdown(str(session), str(out_dir), sections=["screenshots"])
        content = (out_dir / "report.md").read_text(encoding="utf-8")
        assert "./images/" in content


class TestMarkdownExporterSectionSelection:
    """Section selection is respected."""

    def test_only_summary_omits_timeline_and_screenshots(self, tmp_path: Path) -> None:
        from export.markdown_exporter import export_markdown

        session = _make_session_dir(tmp_path)
        out_dir = tmp_path / "md_output"
        export_markdown(str(session), str(out_dir), sections=["summary"])
        content = (out_dir / "report.md").read_text(encoding="utf-8")
        # Should have summary content but not timeline or screenshot headings
        assert "开场介绍" in content
        # images dir should NOT exist
        assert not (out_dir / "images").exists()
