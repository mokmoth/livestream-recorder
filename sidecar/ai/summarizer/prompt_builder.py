"""Build LLM prompts from session transcript and danmaku data."""

from __future__ import annotations

import json
from typing import Literal

_TRANSCRIPT_CONCISE_LIMIT = 8000
_DANMAKU_SAMPLE_LIMIT = 200

_JSON_SCHEMA = """{
  "title": "直播标题（一句话概括）",
  "chapters": [
    {
      "heading": "章节标题（自动生成，描述该段主题）",
      "start_sec": 0,
      "end_sec": 120,
      "summary": "章节内容摘要",
      "audience_feedback": "弹幕观众反馈（可选）"
    }
  ],
  "overall_tone": "整体氛围描述"
}"""


def build_summary_prompt(
    mode: Literal["concise", "detailed"],
    transcript: list[dict],
    danmaku: list[dict],
) -> str:
    """
    Build a prompt for the LLM to generate a structured summary.

    Args:
        mode: "concise" for bullet-point style with truncated transcript,
              "detailed" for meeting-notes narrative style with full transcript.
        transcript: List of TranscriptSegment dicts with start, end, text keys.
        danmaku: List of DanmakuEntry dicts with text, timestamp_sec keys.

    Returns:
        Prompt string to send to the LLM.
    """
    transcript_text = _build_transcript_section(transcript, mode)
    danmaku_text = _build_danmaku_section(danmaku)
    style_instruction = _get_style_instruction(mode)

    prompt = f"""你是一位专业的直播内容分析师。请根据以下直播内容生成结构化总结报告。

## 直播转录内容

{transcript_text}

## 观众弹幕样本

{danmaku_text}

## 输出要求

{style_instruction}

请将直播内容分成若干章节（chapters），每个章节需要：
1. **自动生成章节标题**（heading）：用简洁的词语描述该段内容主题
2. 起始时间（start_sec）和结束时间（end_sec），单位为秒
3. 章节内容摘要（summary）
4. 弹幕观众反馈（audience_feedback，如有相关弹幕则填写，否则可省略）

请以 JSON 格式输出，严格遵循以下结构：

```json
{_JSON_SCHEMA}
```

只输出 JSON 内容，不要有其他文字说明。"""

    return prompt


def _build_transcript_section(transcript: list[dict], mode: str) -> str:
    """Build the transcript text section, truncating for concise mode."""
    if not transcript:
        return "（无转录内容）"

    lines = []
    total_chars = 0

    for seg in transcript:
        start = seg.get("start", 0)
        end = seg.get("end", 0)
        text = seg.get("text", "").strip()
        if not text:
            continue

        line = f"[{_fmt_time(start)} - {_fmt_time(end)}] {text}"

        if mode == "concise":
            if total_chars + len(line) > _TRANSCRIPT_CONCISE_LIMIT:
                break
            total_chars += len(line)

        lines.append(line)

    result = "\n".join(lines)
    if mode == "concise" and total_chars >= _TRANSCRIPT_CONCISE_LIMIT:
        result += "\n（内容已截断）"
    return result if result else "（无转录内容）"


def _build_danmaku_section(danmaku: list[dict]) -> str:
    """Build the danmaku section, capping at 200 entries."""
    if not danmaku:
        return "（无弹幕数据）"

    sampled = danmaku[:_DANMAKU_SAMPLE_LIMIT]
    lines = []
    for entry in sampled:
        ts = entry.get("timestamp_sec", 0)
        text = entry.get("text", "").strip()
        if text:
            lines.append(f"[{_fmt_time(ts)}] {text}")

    return "\n".join(lines) if lines else "（无弹幕数据）"


def _get_style_instruction(mode: str) -> str:
    """Return mode-specific style instructions."""
    if mode == "concise":
        return (
            "请使用**简洁要点（bullet-point）风格**：\n"
            "- 每个章节的摘要使用 2-4 个要点，简明扼要\n"
            "- 突出最重要的信息\n"
            "- 总标题应一句话概括直播核心内容"
        )
    else:
        return (
            "请使用**详细叙述（meeting-notes narrative）风格**：\n"
            "- 每个章节的摘要使用连贯的叙述性段落\n"
            "- 完整记录讨论的细节和重要观点\n"
            "- 保留直播的时序脉络，便于回顾"
        )


def _fmt_time(seconds: float) -> str:
    """Format seconds as MM:SS."""
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"
