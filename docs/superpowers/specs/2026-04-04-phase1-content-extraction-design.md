# Phase 1: Content Extraction Layer — Design Spec

## Context

LiveStream Recorder is a Tauri 2.x desktop app for capturing screen regions. The user's goal is to automate monitoring, recording, and analyzing livestream content — primarily e-commerce streams (product showcases, pricing) and educational streams (lectures, courses).

Currently implemented: screen region capture, video/audio recording, recording history with playback. This spec covers Phase 1: extracting structured data from recordings.

## Phased Roadmap (Overview)

- **Phase 1 (this spec):** Content extraction — ASR, keyframe OCR, danmaku OCR, structured storage
- **Phase 2:** Content analysis — AI summarization, key info extraction, timeline events
- **Phase 3:** Display & export — timeline view with video sync, search, Markdown/PDF reports
- **Phase 4:** Long-running enhancements — reconnection, disk management, background analysis queue

## Goals

- Extract all potentially valuable information from livestream recordings: spoken words, on-screen text, danmaku/comments
- All extracted data carries timestamps aligned to video timeline (seconds from recording start)
- Support three degradation tiers: real-time (cloud API) → near-real-time (local engines) → post-recording batch
- Each extraction pipeline is independent — one failing does not block others

## Architecture

### Pipeline Architecture

```
Recording Session
├── Audio stream ──→ AudioTranscriber   ──→ transcripts table
├── Video frames ──→ FrameExtractor     ──→ keyframes table
├── Video frames ──→ DanmakuExtractor   ──→ danmaku table
│
├── PipelineOrchestrator (lifecycle & degradation management)
└── SQLite session.db (per-session structured storage)
```

Each pipeline runs in its own thread, writes to the shared SQLite database. The orchestrator manages start/stop lifecycle and degradation decisions.

### Degradation Strategy

On session start, the orchestrator probes engine availability:

1. **Cloud API available** → real-time mode (lowest latency, highest accuracy)
2. **Local engines installed** (Whisper, PaddleOCR) → near-real-time mode (may lag behind recording)
3. **Neither available** → all segments marked `pending`, processed after recording stops

Degradation is per-pipeline: audio can use cloud while video falls back to local.

## Module 1: Audio Transcriber

**File:** `sidecar/analysis/audio_transcriber.py`

**Responsibility:** Continuously extract timestamped text from the recording's audio stream.

**Data flow:** audio.wav → 30-second segments → ASR engine → `transcripts` table

**ASR engine tiers:**
1. Cloud API — third-party speech recognition (low latency, high accuracy, Chinese support)
2. Local `faster-whisper` — offline, CoreML acceleration on Apple Silicon
3. Post-recording batch — segments marked pending, processed after stop

**Segmentation:**
- 30-second segments by default
- VAD (Voice Activity Detection) adjusts cut points to avoid splitting mid-sentence
- Each result carries `start_time`, `end_time` (seconds from recording start)

## Module 2: Frame Extractor

**File:** `sidecar/analysis/frame_extractor.py`

**Responsibility:** Detect scene changes in the video stream, save keyframes, and OCR on-screen text.

**Data flow:** video frames → sample every 2 seconds → scene change detection → save changed frame + OCR → `keyframes` table

**Scene change detection:**
- Compare adjacent sampled frames using histogram comparison (`cv2.compareHist`)
- Difference exceeding configurable threshold → scene change (product switch, slide change, etc.)
- Threshold is tunable to avoid false triggers from camera shake

**OCR engine tiers:**
1. Cloud vision API — can do OCR + scene understanding simultaneously
2. Local `PaddleOCR` or `easyocr` — good Chinese text recognition
3. Save screenshot only — defer OCR to Phase 2 analysis

**Output:**
- Keyframe images saved to `{session_dir}/keyframes/` directory
- Each record: timestamp, image path, OCR text, scene change score, engine source

## Module 3: Danmaku Extractor

**File:** `sidecar/analysis/danmaku_extractor.py`

**Responsibility:** Extract comment/danmaku text from a designated screen region.

**Data flow:** video frames → crop danmaku region → OCR every 1-2 seconds → deduplicate → `danmaku` table

**Region configuration (three-tier):**
1. **User manual selection** — via RegionSelector component, user draws a danmaku sub-region before recording starts
2. **AI auto-detection** — if user skips, capture one frame and send to cloud vision API with prompt: "Identify the comment/danmaku area coordinates in this livestream screenshot." Result cached for the session. User can override at any time.
3. **Skip** — if AI detection also fails, danmaku pipeline does not start

**Deduplication:**
- Compare consecutive OCR results using text similarity (edit distance)
- Similarity > 80% → duplicate, skip
- Only new content written to database

**OCR engine:** Shares the same tier strategy as Module 2.

## Module 4: Structured Storage

**File:** `sidecar/analysis/storage.py`

**Storage:** SQLite, one database file per session at `{session_dir}/session.db`

**Schema:**

```sql
CREATE TABLE transcripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time REAL NOT NULL,      -- seconds from recording start
    end_time REAL NOT NULL,
    text TEXT NOT NULL,
    confidence REAL,
    source TEXT NOT NULL            -- 'cloud' | 'local' | 'pending'
);

CREATE TABLE keyframes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,        -- seconds from recording start
    image_path TEXT NOT NULL,
    ocr_text TEXT,
    scene_score REAL,
    source TEXT NOT NULL
);

CREATE TABLE danmaku (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp REAL NOT NULL,
    text TEXT NOT NULL,
    source TEXT NOT NULL
);

CREATE TABLE extraction_status (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pipeline TEXT NOT NULL,         -- 'audio' | 'video' | 'danmaku'
    status TEXT NOT NULL,           -- 'running' | 'pending' | 'done' | 'error'
    progress REAL DEFAULT 0,       -- 0.0 to 1.0
    error_msg TEXT
);
```

**Design principles:**
- All timestamps are seconds relative to recording start (aligns with video timeline for Phase 3 playback sync)
- `source` field tracks which engine produced the result
- `extraction_status` supports resumable processing: failed real-time segments become `pending` for post-recording reprocessing

## Module 5: Pipeline Orchestrator

**File:** `sidecar/analysis/orchestrator.py`

**Responsibility:** Manage pipeline lifecycle, coordinate with SessionManager, handle degradation decisions.

**Lifecycle:**
1. `SessionManager.start_session()` → `PipelineOrchestrator.start(session_dir, config)`
2. Orchestrator probes cloud API availability (simple health check)
3. Selects engine tier per pipeline based on availability
4. Starts each pipeline in its own thread
5. `SessionManager.stop_session()` → `PipelineOrchestrator.stop()`
6. Stops all pipelines, marks incomplete segments as `pending`
7. Optionally triggers post-recording reprocessing for pending segments

**Configuration extension to SessionConfig:**

```python
class SessionConfig(BaseModel):
    region: dict
    fps: int
    alias: str = ""
    # New fields for Phase 1
    enable_analysis: bool = False
    danmaku_region: Optional[dict] = None    # {left, top, width, height} relative to capture region
    api_provider: str = ""                    # e.g. "doubao", "qwen", "openai"
    api_key: str = ""
```

**New API endpoints:**
- `GET /session/{session_id}/extractions?type=transcripts&from=0&to=60` — query extraction results with type filter and time range
- `POST /session/{session_id}/reprocess` — manually trigger post-recording reprocessing for pending segments

## Frontend Changes (Minimal for Phase 1)

- **CaptureControls:** Add "启用内容分析" toggle switch. When enabled, show API provider selector and API key input.
- **CaptureControls:** Add optional "选择弹幕区域" button (opens a second RegionSelector scoped within the capture region).
- **StatsStrip:** During recording with analysis enabled, show extraction progress indicators.

Phase 3 will add the full timeline view and search. For Phase 1, extraction results are queryable via API and stored in SQLite.

## Error Handling

- Each pipeline catches its own exceptions and logs via loguru. A pipeline crash transitions its `extraction_status` to `error` with the error message.
- Pipeline failure does NOT affect recording — recording always continues.
- Pipeline failure does NOT affect other pipelines — each is independent.
- Network failures in cloud API calls trigger per-pipeline degradation (cloud → local → pending).

## Testing Strategy

- **Unit tests:** Each pipeline module tested independently with fixture audio/video data
- **Integration test:** Start a short recording with analysis enabled, verify SQLite tables are populated
- **Degradation test:** Mock cloud API failure, verify fallback to local engine or pending status
- **Performance test:** Ensure extraction pipelines don't cause recording frame drops (CPU budget check)

## Dependencies (New)

**Python (sidecar):**
- `faster-whisper` — local ASR engine
- `opencv-python-headless` — frame comparison, image processing
- `paddleocr` or `easyocr` — local Chinese OCR
- `httpx` — cloud API calls (already installed)
- Standard library `sqlite3` — structured storage

**Note:** Local engines (whisper, paddleocr) are optional. If not installed, those tiers are skipped in the degradation chain.

## Out of Scope (Deferred to Later Phases)

- AI-powered content understanding and summarization (Phase 2)
- Timeline UI with video playback sync (Phase 3)
- Search and filtering UI (Phase 3)
- Markdown / PDF report export (Phase 3)
- Long-running stability: reconnection, disk management (Phase 4)
