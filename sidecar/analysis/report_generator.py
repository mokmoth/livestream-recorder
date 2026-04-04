"""Generate Markdown analysis reports from session data."""

import json
import os

from analysis.prompt_templates import format_time_display
from analysis.storage import ExtractionDB


def generate_report(db: ExtractionDB, session_dir: str) -> str:
    meta = db.get_analysis_meta()
    segments = db.query_analysis_segments(0.0, 999999.0)

    lines = []
    lines.append("# 直播内容分析报告\n")

    dir_name = os.path.basename(session_dir)
    ct_labels = {"ecommerce": "电商直播", "education": "知识教育", "general": "综合内容"}
    ct = meta["content_type"] if meta else "unknown"
    lines.append(f"**录制标识：** {dir_name}")
    lines.append(f"**内容类型：** {ct_labels.get(ct, ct)}")
    if segments:
        total_secs = segments[-1]["end_time"]
        lines.append(f"**总时长：** {int(total_secs)//60}分{int(total_secs)%60}秒")
    lines.append("")

    if meta and meta.get("full_summary"):
        lines.append("## 总体摘要\n")
        lines.append(meta["full_summary"])
        lines.append("")

    if segments:
        lines.append("## 时间线详情\n")
        for seg in segments:
            start = format_time_display(seg["start_time"])
            end = format_time_display(seg["end_time"])
            lines.append(f"### [{start} - {end}]\n")
            if seg.get("summary"):
                lines.append(f"**摘要：** {seg['summary']}\n")
            key_info = json.loads(seg.get("key_info", "[]"))
            if key_info:
                lines.append("**关键信息：**")
                for info in key_info:
                    ts = format_time_display(info.get("timestamp", 0)) if info.get("timestamp") else ""
                    lines.append(f"- [{info.get('type','')}] {info.get('content','')} {f'({ts})' if ts else ''}")
                lines.append("")
            events = json.loads(seg.get("events", "[]"))
            if events:
                lines.append("**事件：**")
                for evt in events:
                    ts = format_time_display(evt.get("timestamp", 0))
                    lines.append(f"- {ts} {evt.get('event','')} — {evt.get('description','')}")
                lines.append("")

    all_key_info = []
    for seg in segments:
        all_key_info.extend(json.loads(seg.get("key_info", "[]")))
    if all_key_info:
        lines.append("## 关键信息汇总\n")
        lines.append("| 类型 | 内容 | 时间点 |")
        lines.append("|------|------|--------|")
        for info in all_key_info:
            ts = format_time_display(info.get("timestamp", 0)) if info.get("timestamp") else "-"
            lines.append(f"| {info.get('type','')} | {info.get('content','')} | {ts} |")
        lines.append("")

    report_content = "\n".join(lines)
    report_path = os.path.join(session_dir, "analysis_report.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_content)
    return report_path
