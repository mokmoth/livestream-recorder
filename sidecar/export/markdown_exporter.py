"""Markdown report exporter with images folder."""

import json
import shutil
from pathlib import Path
from typing import Any

from loguru import logger


def _format_timestamp(seconds: float) -> str:
    """Format seconds into HH:MM:SS or MM:SS."""
    total = int(seconds)
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _load_summary(session_path: Path) -> dict[str, Any] | None:
    """Load summary.json from session directory if it exists."""
    summary_file = session_path / "summary.json"
    if not summary_file.exists():
        return None
    try:
        return json.loads(summary_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read summary.json: {}", exc)
        return None


def export_markdown(session_dir: str, output_dir: str, sections: list[str]) -> None:
    """Export a session report as Markdown with an images folder.

    Args:
        session_dir: Path to the session directory containing JSONL data files.
        output_dir: Destination directory for the generated report.
            Creates output_dir/report.md and optionally output_dir/images/.
        sections: List of sections to include. Valid values:
            "summary", "timeline", "screenshots", "danmaku".
    """
    session_path = Path(session_dir)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []

    # Title
    dir_name = session_path.name
    lines.append(f"# {dir_name}")
    lines.append("")

    # --- Summary section ---
    if "summary" in sections:
        summary = _load_summary(session_path)
        if summary:
            title = summary.get("title", "Summary")
            lines.append(f"## {title}")
            lines.append("")

            tone = summary.get("overall_tone")
            if tone:
                lines.append(f"**Overall tone:** {tone}")
                lines.append("")

            for chapter in summary.get("chapters", []):
                heading = chapter.get("heading", "")
                start = _format_timestamp(chapter.get("start_sec", 0))
                end = _format_timestamp(chapter.get("end_sec", 0))
                lines.append(f"### {heading} [{start} - {end}]")
                lines.append("")

                chapter_summary = chapter.get("summary", "")
                if chapter_summary:
                    lines.append(f"- {chapter_summary}")

                feedback = chapter.get("audience_feedback")
                if feedback:
                    lines.append(f"- *Audience: {feedback}*")

                lines.append("")

    # --- Timeline section ---
    if "timeline" in sections:
        events = _load_timeline_events(session_path)
        if events:
            lines.append("## Timeline")
            lines.append("")

            for event in events:
                ts = _format_timestamp(event["timestamp_sec"])
                etype = event["event_type"]

                if etype == "transcript":
                    lines.append(f"- {ts} -- {event.get('text', '')}")
                elif etype == "screenshot":
                    reason = event.get("trigger_reason", "")
                    lines.append(f"- {ts} -- [Screenshot: {reason}]")
                elif etype == "danmaku":
                    lines.append(f"- {ts} -- {event.get('text', '')}")
                elif etype == "danmaku_group":
                    count = event.get("count", 0)
                    lines.append(f"- {ts} -- [Danmaku burst: {count} messages]")

            lines.append("")

    # --- Screenshots section ---
    if "screenshots" in sections:
        screenshots_path = session_path / "screenshots.jsonl"
        if screenshots_path.exists():
            records = _read_jsonl(screenshots_path)
            if records:
                images_dir = out_path / "images"
                images_dir.mkdir(parents=True, exist_ok=True)

                lines.append("## Screenshots")
                lines.append("")

                for record in records:
                    src = Path(record["file_path"])
                    ts = _format_timestamp(record["timestamp_sec"])
                    reason = record.get("trigger_reason", "")

                    if src.exists():
                        dest = images_dir / src.name
                        shutil.copy2(str(src), str(dest))
                        lines.append(f"### {ts} - {reason}")
                        lines.append("")
                        lines.append(f"![{ts} {reason}](./images/{src.name})")
                        lines.append("")
                    else:
                        lines.append(f"### {ts} - {reason}")
                        lines.append("")
                        lines.append(f"*Image not available: {src.name}*")
                        lines.append("")

    # --- Danmaku section ---
    if "danmaku" in sections:
        danmaku_path = session_path / "danmaku.jsonl"
        if danmaku_path.exists():
            records = _read_jsonl(danmaku_path)
            if records:
                lines.append("## Danmaku")
                lines.append("")
                for record in records:
                    ts = _format_timestamp(record["timestamp_sec"])
                    text = record.get("text", "")
                    lines.append(f"- {ts} {text}")
                lines.append("")

    # Write report.md
    report_path = out_path / "report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    logger.info("Markdown report exported to {}", report_path)


def _read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL file and return a list of parsed dicts."""
    records = []
    for line in path.read_text(encoding="utf-8").strip().split("\n"):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return records


def _load_timeline_events(session_path: Path) -> list[dict]:
    """Load and merge timeline events from JSONL files."""
    events: list[dict] = []

    # Transcript
    transcript_path = session_path / "transcript.jsonl"
    if transcript_path.exists():
        for record in _read_jsonl(transcript_path):
            events.append({
                "timestamp_sec": record["start"],
                "event_type": "transcript",
                "text": record["text"],
            })

    # Screenshots
    screenshots_path = session_path / "screenshots.jsonl"
    if screenshots_path.exists():
        for record in _read_jsonl(screenshots_path):
            events.append({
                "timestamp_sec": record["timestamp_sec"],
                "event_type": "screenshot",
                "trigger_reason": record.get("trigger_reason", ""),
                "file_path": record["file_path"],
            })

    # Danmaku
    danmaku_path = session_path / "danmaku.jsonl"
    if danmaku_path.exists():
        for record in _read_jsonl(danmaku_path):
            events.append({
                "timestamp_sec": record["timestamp_sec"],
                "event_type": "danmaku",
                "text": record["text"],
            })

    events.sort(key=lambda e: e["timestamp_sec"])
    return events
