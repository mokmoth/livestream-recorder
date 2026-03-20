"""PDF report exporter using fpdf2 with Chinese font support."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from fpdf import FPDF
from loguru import logger


# Font search paths (tried in order)
_FONT_CANDIDATES = [
    Path("/System/Library/Fonts/PingFang.ttc"),
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
    Path(__file__).parent / "fonts" / "NotoSansSC-Regular.ttf",
]

# Section icon prefixes for timeline events
_EVENT_ICONS = {
    "transcript": "[T]",
    "screenshot": "[S]",
    "danmaku": "[D]",
    "danmaku_group": "[DG]",
}


def _find_chinese_font() -> Path:
    """Find a Chinese-capable font file or raise FileNotFoundError."""
    for candidate in _FONT_CANDIDATES:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "No Chinese font found. Tried: "
        + ", ".join(str(p) for p in _FONT_CANDIDATES)
        + ". Please install PingFang (macOS) or place NotoSansSC-Regular.ttf in "
        + str(Path(__file__).parent / "fonts")
    )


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


def _load_timeline_events(session_path: Path) -> list[dict]:
    """Load and merge timeline events from JSONL files."""
    events: list[dict] = []

    # Transcript
    transcript_path = session_path / "transcript.jsonl"
    if transcript_path.exists():
        for line in transcript_path.read_text(encoding="utf-8").strip().split("\n"):
            if line.strip():
                try:
                    record = json.loads(line)
                    events.append({
                        "timestamp_sec": record["start"],
                        "event_type": "transcript",
                        "text": record["text"],
                    })
                except (json.JSONDecodeError, KeyError):
                    pass

    # Screenshots
    screenshots_path = session_path / "screenshots.jsonl"
    if screenshots_path.exists():
        for line in screenshots_path.read_text(encoding="utf-8").strip().split("\n"):
            if line.strip():
                try:
                    record = json.loads(line)
                    events.append({
                        "timestamp_sec": record["timestamp_sec"],
                        "event_type": "screenshot",
                        "file_path": record["file_path"],
                        "trigger_reason": record.get("trigger_reason", ""),
                    })
                except (json.JSONDecodeError, KeyError):
                    pass

    # Danmaku
    danmaku_path = session_path / "danmaku.jsonl"
    if danmaku_path.exists():
        for line in danmaku_path.read_text(encoding="utf-8").strip().split("\n"):
            if line.strip():
                try:
                    record = json.loads(line)
                    events.append({
                        "timestamp_sec": record["timestamp_sec"],
                        "event_type": "danmaku",
                        "text": record["text"],
                    })
                except (json.JSONDecodeError, KeyError):
                    pass

    events.sort(key=lambda e: e["timestamp_sec"])
    return events


def export_pdf(session_dir: str, output_path: str, sections: list[str]) -> None:
    """Export a session report as a PDF file.

    Args:
        session_dir: Path to the session directory containing JSONL data files.
        output_path: Destination path for the generated PDF file.
        sections: List of sections to include. Valid values:
            "summary", "timeline", "screenshots", "danmaku".
    """
    session_path = Path(session_dir)
    font_path = _find_chinese_font()

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)

    # Register Chinese font
    font_name = "ChineseFont"
    pdf.add_font(font_name, "", str(font_path))
    pdf.add_font(font_name, "B", str(font_path))
    pdf.add_font(font_name, "I", str(font_path))

    # --- Title page ---
    pdf.add_page()
    pdf.set_font(font_name, "B", 20)
    dir_name = session_path.name
    pdf.cell(0, 20, dir_name, new_x="LMARGIN", new_y="NEXT", align="C")

    pdf.set_font(font_name, "", 10)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pdf.cell(0, 10, f"Generated: {generated_at}", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(10)

    # --- Summary section ---
    if "summary" in sections:
        summary = _load_summary(session_path)
        if summary:
            pdf.set_font(font_name, "B", 16)
            title = summary.get("title", "Summary")
            pdf.multi_cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(5)

            for chapter in summary.get("chapters", []):
                # Chapter heading
                pdf.set_font(font_name, "B", 14)
                heading = chapter.get("heading", "")
                time_range = f"[{_format_timestamp(chapter.get('start_sec', 0))} - {_format_timestamp(chapter.get('end_sec', 0))}]"
                pdf.multi_cell(0, 8, f"{heading} {time_range}", new_x="LMARGIN", new_y="NEXT")

                # Chapter summary
                pdf.set_font(font_name, "", 11)
                chapter_summary = chapter.get("summary", "")
                if chapter_summary:
                    pdf.multi_cell(0, 7, chapter_summary, new_x="LMARGIN", new_y="NEXT")

                # Audience feedback
                feedback = chapter.get("audience_feedback")
                if feedback:
                    pdf.set_font(font_name, "I", 10)
                    pdf.multi_cell(0, 7, f"Audience: {feedback}", new_x="LMARGIN", new_y="NEXT")

                pdf.ln(3)

            # Overall tone
            tone = summary.get("overall_tone")
            if tone:
                pdf.set_font(font_name, "", 11)
                pdf.multi_cell(0, 7, f"Overall tone: {tone}", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(5)

    # --- Timeline section ---
    if "timeline" in sections:
        events = _load_timeline_events(session_path)
        if events:
            pdf.add_page()
            pdf.set_font(font_name, "B", 16)
            pdf.cell(0, 10, "Timeline", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(3)

            for event in events:
                ts = _format_timestamp(event["timestamp_sec"])
                icon = _EVENT_ICONS.get(event["event_type"], "[?]")
                pdf.set_font(font_name, "", 10)

                if event["event_type"] == "transcript":
                    text = event.get("text", "")
                    pdf.multi_cell(0, 6, f"{ts} {icon} {text}", new_x="LMARGIN", new_y="NEXT")
                elif event["event_type"] == "screenshot":
                    reason = event.get("trigger_reason", "")
                    pdf.multi_cell(0, 6, f"{ts} {icon} Screenshot ({reason})", new_x="LMARGIN", new_y="NEXT")
                elif event["event_type"] in ("danmaku", "danmaku_group"):
                    text = event.get("text", "")
                    pdf.multi_cell(0, 6, f"{ts} {icon} {text}", new_x="LMARGIN", new_y="NEXT")

    # --- Screenshots section ---
    if "screenshots" in sections:
        screenshots_path = session_path / "screenshots.jsonl"
        if screenshots_path.exists():
            records = []
            for line in screenshots_path.read_text(encoding="utf-8").strip().split("\n"):
                if line.strip():
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

            if records:
                pdf.add_page()
                pdf.set_font(font_name, "B", 16)
                pdf.cell(0, 10, "Screenshots", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(3)

                for record in records:
                    img_path = Path(record["file_path"])
                    ts = _format_timestamp(record["timestamp_sec"])

                    if img_path.exists():
                        try:
                            pdf.image(str(img_path), w=140)
                        except Exception as exc:
                            logger.warning("Could not embed image {}: {}", img_path, exc)
                            pdf.set_font(font_name, "", 10)
                            pdf.multi_cell(0, 6, f"[Image not available: {img_path.name}]", new_x="LMARGIN", new_y="NEXT")

                    pdf.set_font(font_name, "", 10)
                    reason = record.get("trigger_reason", "")
                    pdf.multi_cell(0, 6, f"{ts} - {reason}", new_x="LMARGIN", new_y="NEXT")
                    pdf.ln(3)

    # --- Danmaku section ---
    if "danmaku" in sections:
        danmaku_path = session_path / "danmaku.jsonl"
        if danmaku_path.exists():
            records = []
            for line in danmaku_path.read_text(encoding="utf-8").strip().split("\n"):
                if line.strip():
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass

            if records:
                pdf.add_page()
                pdf.set_font(font_name, "B", 16)
                pdf.cell(0, 10, "Danmaku", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(3)

                pdf.set_font(font_name, "", 10)
                for record in records:
                    ts = _format_timestamp(record["timestamp_sec"])
                    text = record.get("text", "")
                    pdf.multi_cell(0, 6, f"{ts} {text}", new_x="LMARGIN", new_y="NEXT")

    pdf.output(output_path)
    logger.info("PDF exported to {}", output_path)
