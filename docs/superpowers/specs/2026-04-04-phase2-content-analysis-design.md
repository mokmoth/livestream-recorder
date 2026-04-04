# Phase 2: Content Analysis Layer — Design Spec

## Context

Phase 1 (content extraction) is complete: the app captures screen regions, records video/audio, extracts text via OCR (cloud), and transcribes speech via ASR (cloud Volcano Engine or local Whisper). All extracted data is stored in per-session SQLite databases with timestamps.

Phase 2 adds AI-powered analysis on top of the extracted data: summarization, key information extraction, timeline event annotation, and report generation.

## Goals

- Analyze extracted content (transcripts + OCR text) using AI to produce structured insights
- Support content-type-aware analysis (e-commerce, education, auto-detect)
- Allow user-customizable prompt templates and analysis focus
- Generate both structured data (DB) and human-readable reports (Markdown)
- Support automatic post-recording analysis and manual re-analysis
- Reuse existing OpenAI-compatible API configuration (Base URL + API Key + Model)

## Module 1: Analysis Prompt System

### Content Type Selection

User selects content type before recording:
- **自动识别** (default) — AI determines type from the first few transcript segments
- **电商直播** — focuses on products, prices, promotions, comparisons
- **知识教育** — focuses on key concepts, arguments, references, Q&A
- **自定义** — user provides entirely custom instructions

### Prompt Templates

Three built-in prompt templates stored in frontend localStorage:
- `ecommerce` — extract product names, prices, discounts, selling points, comparisons
- `education` — extract key concepts, core arguments, citations, Q&A pairs
- `general` — general-purpose extraction for any content type

Template management:
- Templates are editable by the user in the UI
- Changes persist across sessions (localStorage)
- "Reset to default" button restores the built-in template
- Templates are sent to the backend as part of the analysis request

### Custom Prompt

An optional free-text field where the user can add specific instructions (e.g., "focus on price changes and promotional timing"). This text is appended to the selected template.

### Auto-Detection Flow

When content type is "auto":
1. Take the first 2-3 transcript segments
2. Send to AI with a classification prompt
3. AI returns detected type (ecommerce/education/other)
4. Use the corresponding template for the rest of the analysis

## Module 2: Segmented Analysis Engine

**File:** `sidecar/analysis/content_analyzer.py`

### Input

From session.db:
- `transcripts` table — timestamped speech text
- `keyframes` table — timestamped OCR text from screenshots

### Processing Flow

1. Merge transcripts and OCR text into time-windowed segments (default: 5 minutes per segment)
2. For each segment, combine transcript text + OCR text into a unified context
3. Send context + prompt template + user custom prompt to the OpenAI-compatible API
4. Parse AI response into structured data

### AI Request Format

Each segment analysis request:
```
System: You are analyzing a livestream recording. {prompt_template}
User: 
Time window: {start_time} - {end_time}

Transcript:
{transcript_text}

On-screen text (OCR):
{ocr_text}

{custom_prompt}

Respond in JSON format:
{
  "summary": "段落摘要文本",
  "key_info": [{"type": "product|price|knowledge|event|other", "content": "具体内容", "timestamp": 秒数}],
  "events": [{"event": "事件名称", "timestamp": 秒数, "description": "描述"}]
}
```

### Full Summary

After all segments are analyzed, send a final request with all segment summaries to generate an overall summary of the entire recording.

### Trigger Modes

- **Auto:** After ASR processing completes in `orchestrator._run_audio_processing()`, automatically trigger analysis if `auto_analyze` is enabled
- **Manual:** Via `POST /session/{id}/analyze` API endpoint

### Degradation

- AI API available → analyze immediately
- AI API unavailable → mark analysis as `pending`, user can retry later via manual trigger

## Module 3: Structured Storage

New tables in session.db:

```sql
CREATE TABLE analysis_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time REAL NOT NULL,
    end_time REAL NOT NULL,
    summary TEXT NOT NULL,
    key_info TEXT NOT NULL,        -- JSON array
    events TEXT NOT NULL,          -- JSON array
    content_type TEXT NOT NULL,
    status TEXT NOT NULL           -- 'done' | 'error'
);

CREATE TABLE analysis_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_type TEXT NOT NULL,    -- detected or user-selected
    full_summary TEXT,
    prompt_template TEXT,          -- actual prompt used
    analyzed_at TEXT,              -- ISO 8601
    status TEXT NOT NULL           -- 'running' | 'done' | 'error'
);
```

**Storage module:** `sidecar/analysis/storage.py` — extend ExtractionDB with methods for analysis tables:
- `insert_analysis_segment(start_time, end_time, summary, key_info, events, content_type)`
- `query_analysis_segments(from_time, to_time) -> list[dict]`
- `set_analysis_meta(content_type, full_summary, prompt_template, status)`
- `get_analysis_meta() -> dict`

## Module 4: Markdown Report Generation

**File:** `sidecar/analysis/report_generator.py`

After analysis completes, generate `{session_dir}/analysis_report.md`:

```markdown
# 直播内容分析报告

**录制时间：** 2026-04-04 19:43
**内容类型：** 电商直播
**总时长：** 15分30秒

## 总体摘要

{full_summary}

## 时间线详情

### [00:00 - 05:00]
**摘要：** {segment_summary}

**关键信息：**
- 商品：牛仔裤，¥69（原价 ¥200+）
- 卖点：不挑身材，H型/梨形都适合

**事件：**
- 00:32 商品展示开始
- 02:15 价格公布

### [05:00 - 10:00]
...

## 关键信息汇总

### 商品/价格
| 商品 | 价格 | 时间点 |
|------|------|--------|
| ... | ... | ... |

### 知识点/要点
- ...
```

## Module 5: API & Frontend Integration

### Backend API

- `POST /session/{session_id}/analyze` — trigger analysis (accepts `content_type`, `prompt_template`, `custom_prompt` in body)
- `GET /session/{session_id}/analysis` — query analysis results (segments + meta + report path)

### SessionConfig Extension

```python
content_type: str = "auto"          # "auto" | "ecommerce" | "education" | "custom"
custom_prompt: str = ""             # User's additional analysis instructions
```

### Frontend Changes

**Settings (persisted in localStorage):**
- `autoAnalyze: boolean` — toggle for auto-analysis after recording stops (default: true)
- `promptTemplates: Record<string, string>` — editable prompt templates per content type
- `contentType: string` — selected content type
- `customPrompt: string` — user's custom analysis prompt

**Recording Panel (CaptureControls):**
- Content type selector dropdown (auto/ecommerce/education/custom)
- Custom prompt text area (shown when analysis is enabled)
- "编辑模板" expandable section to view/edit prompt templates
- "录制结束后自动分析" toggle

**Recording History (RecordingHistory):**
- Analysis status per recording: 待分析 / 分析中 / 已完成 / 失败
- "分析" button — manually trigger analysis (or re-analyze)
- "报告" button — open analysis_report.md with system default app (shown when analysis is complete)

### Auto-Trigger Flow

```
stop_session()
  → orchestrator.stop()
    → ASR background thread starts
      → ASR completes
        → if auto_analyze: trigger content_analyzer
          → analysis completes → write DB + generate report
          → set analysis_meta status = "done"
```

## Error Handling

- AI API call failures are caught per-segment; failed segments get `status: "error"` in DB
- If all segments fail, analysis_meta status is set to "error"
- Partial results are preserved (some segments may succeed while others fail)
- User can manually re-trigger analysis at any time
- Analysis failures never affect recording or extraction

## Dependencies

No new dependencies. Reuses:
- `httpx` — for OpenAI-compatible API calls (via existing CloudAPIClient)
- `sqlite3` — structured storage (existing)

## Out of Scope (Deferred)

- Timeline UI with video playback sync (Phase 3)
- Search and filtering across analyses (Phase 3)
- PDF export (Phase 3)
- Real-time analysis during recording (future optimization)
