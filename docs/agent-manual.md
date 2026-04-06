# LiveStream Recorder -- AI Agent Reference Manual

This document is the complete reference for AI agents operating the LiveStream Recorder tool. It covers the CLI, the HTTP API, configuration, workflows, and troubleshooting. No other document is required.

---

## 1. Overview

LiveStream Recorder is a macOS desktop application that records a screen region with audio, then extracts transcripts (ASR), keyframes (with OCR), and optionally runs AI-powered content analysis. It consists of:

- **Tauri GUI** -- a desktop frontend (React + Rust)
- **Python FastAPI sidecar** -- runs on `http://127.0.0.1:8008`, handles all recording, extraction, and analysis logic
- **CLI** (`livestream-recorder`) -- a `click`-based Python CLI that wraps the sidecar HTTP API

The CLI is the primary interface for AI agents. It auto-starts the sidecar if it is not already running.

### Key concepts

| Concept | Description |
|---|---|
| **Session** | A single recording session. Identified by `session_id` (UUID). |
| **dir_name** | Directory name on disk for a recording (e.g., `2026-04-04_14-30-00`). Used to reference recordings after they stop. |
| **Extraction** | Post-recording pipeline: audio transcription (ASR) and video keyframe extraction (OCR). Runs in background after `stop`. |
| **Analysis** | AI-powered content analysis of extracted data. Optional. Produces structured summaries and a markdown report. |
| **Sidecar** | The Python FastAPI backend process. Listens on port 8008. |

---

## 2. Prerequisites

1. **The application is installed.** Either:
   - The `.app` bundle is in `/Applications/`
   - Or `pip install -e ./sidecar` was run in the project directory
2. **The CLI is on PATH.** Either via the shell wrapper at `/usr/local/bin/livestream-recorder` or via pip console script.
3. **ffmpeg is installed** and on PATH (required for audio/video capture). Verify: `which ffmpeg`.
4. **For AI analysis:** An OpenAI-compatible API key must be configured (see Section 6).
5. **For cloud ASR:** Volcengine ASR credentials must be configured (see Section 6). Alternatively, use local Whisper (`asr_mode=local`).
6. **macOS screen recording permission** must be granted to the terminal or application running the CLI.
7. **Port 8008** must be available.

---

## 3. CLI Reference

### Global options

| Option | Type | Default | Description |
|---|---|---|---|
| `--json` | flag | `false` | Output JSON to stdout instead of human-readable text. **Always use this flag for programmatic access.** |

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Error (invalid input, not found, API failure, no active recording, etc.) |
| `2` | Timeout (only from `wait` command) |

### Error output

Errors are always written to **stderr**. JSON output goes to **stdout**. When `--json` is used, error details are included in the JSON object on stdout as well.

---

### 3.1 `health`

Check if the sidecar is running. Starts it automatically if not.

```
livestream-recorder health [--json]
```

**Options:** None.

**Example:**

```bash
livestream-recorder health --json
```

**Success output (exit 0):**

```json
{
  "status": "ok"
}
```

**Failure output (exit 1):**

```json
{
  "status": "unavailable",
  "error": "Sidecar failed to start within 30s"
}
```

---

### 3.2 `start`

Start a recording session.

```
livestream-recorder start --region LEFT,TOP,WIDTH,HEIGHT [options] [--json]
```

**Options:**

| Option | Type | Default | Required | Description |
|---|---|---|---|---|
| `--region` | `string` (comma-separated ints) | -- | **yes** | Capture region: `LEFT,TOP,WIDTH,HEIGHT` in screen pixels. |
| `--fps` | `int` | `15` | no | Frames per second for video capture. |
| `--device` | `int` | `0` | no | Audio device index (from `devices` command). |
| `--analysis` / `--no-analysis` | flag | `--no-analysis` | no | Enable content extraction + analysis pipeline. |
| `--asr-mode` | `cloud\|local\|auto` | `auto` | no | ASR engine. `auto` tries cloud first, falls back to local Whisper. |
| `--content-type` | `auto\|ecommerce\|education\|custom` | `auto` | no | Content type hint for analysis. |
| `--custom-prompt` | `string` | `""` | no | Custom instructions for the AI analysis. |
| `--auto-analyze` / `--no-auto-analyze` | flag | `--auto-analyze` | no | Automatically trigger analysis after extraction completes. |

**Preconditions:** No recording is currently active. Returns exit 1 if a recording is already in progress (HTTP 409).

**Example:**

```bash
livestream-recorder start --region 100,200,1280,720 --fps 15 --device 0 --analysis --asr-mode auto --json
```

**Success output (exit 0):**

```json
{
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "state": "recording",
  "started_at": 1743782400.0,
  "duration_seconds": 0.0,
  "file_size_bytes": 0,
  "cpu_percent": 0.0,
  "error_message": null
}
```

---

### 3.3 `stop`

Stop the current recording. Extraction (ASR + keyframes) continues in the background.

```
livestream-recorder stop [--json]
```

**Options:** None.

**Preconditions:** A recording must be active. Exit 1 if idle.

**Example:**

```bash
livestream-recorder stop --json
```

**Success output (exit 0):**

```json
{
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "state": "stopping",
  "started_at": 1743782400.0,
  "duration_seconds": 3612.5,
  "file_size_bytes": 524288000,
  "cpu_percent": 12.3,
  "error_message": null
}
```

---

### 3.4 `status`

Show current recording status.

```
livestream-recorder status [--json]
```

**Options:** None.

**Example:**

```bash
livestream-recorder status --json
```

**When recording (exit 0):**

```json
{
  "recording": true,
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "state": "recording",
  "duration_seconds": 1823.4,
  "file_size_bytes": 262144000,
  "cpu_percent": 8.7
}
```

**When idle (exit 0):**

```json
{
  "recording": false
}
```

---

### 3.5 `wait`

Block until background processing (extraction + analysis) completes for a recording.

```
livestream-recorder wait [DIR_NAME] [--latest] [--timeout SECONDS] [--poll-interval SECONDS] [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `DIR_NAME` | `string` | no | Directory name of the recording. If omitted and `--latest` not set, uses the latest recording. |

**Options:**

| Option | Type | Default | Description |
|---|---|---|---|
| `--latest` | flag | `false` | Use the most recent recording. |
| `--timeout` | `int` | `600` | Maximum seconds to wait before exit code 2. |
| `--poll-interval` | `int` | `3` | Seconds between status checks. |

**Exit codes:** `0` = processing complete, `1` = recording not found, `2` = timeout.

**Example:**

```bash
livestream-recorder wait --latest --timeout 1200 --json
```

**Success output (exit 0):**

```json
{
  "status": "complete",
  "dir_name": "2026-04-04_14-30-00",
  "analysis": "done"
}
```

---

### 3.6 `list`

List all recordings.

```
livestream-recorder list [--json]
```

**Options:** None.

**Example:**

```bash
livestream-recorder list --json
```

**Output (exit 0):**

```json
[
  {
    "dir_name": "2026-04-04_14-30-00",
    "dir_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00",
    "video_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/screen.mp4",
    "audio_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/audio.wav",
    "video_size_bytes": 524288000,
    "audio_size_bytes": 45000000,
    "created_at": "2026-04-04T14:30:00",
    "extraction_status": [
      {"pipeline": "audio", "status": "done", "progress": 1.0, "error_msg": null},
      {"pipeline": "video", "status": "done", "progress": 1.0, "error_msg": null}
    ],
    "analysis_status": "done",
    "report_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/analysis_report.md",
    "segment_count": 12
  },
  {
    "dir_name": "2026-04-03_09-15-00",
    "dir_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-03_09-15-00",
    "video_path": null,
    "audio_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-03_09-15-00/audio.wav",
    "video_size_bytes": 0,
    "audio_size_bytes": 12000000,
    "created_at": "2026-04-03T09:15:00",
    "extraction_status": [
      {"pipeline": "audio", "status": "done", "progress": 1.0, "error_msg": null}
    ],
    "analysis_status": null,
    "report_path": null,
    "segment_count": 4
  }
]
```

---

### 3.7 `detail`

Show extraction and analysis data for a recording.

```
livestream-recorder detail [DIR_NAME] [--latest] [--type TYPE] [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `DIR_NAME` | `string` | no | Directory name. If omitted, uses latest. |

**Options:**

| Option | Type | Default | Description |
|---|---|---|---|
| `--latest` | flag | `false` | Use the most recent recording. |
| `--type` | `all\|transcripts\|keyframes\|analysis` | `all` | Filter which data types to return. |

**Example:**

```bash
livestream-recorder detail --latest --type all --json
```

**Output (exit 0):**

```json
{
  "dir_name": "2026-04-04_14-30-00",
  "dir_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00",
  "video_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/screen.mp4",
  "audio_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/audio.wav",
  "video_segments": ["segment_001.mp4", "segment_002.mp4"],
  "transcripts": [
    {"start_time": 0.0, "end_time": 5.2, "text": "Welcome to today's livestream."},
    {"start_time": 5.2, "end_time": 12.8, "text": "We are going to look at the new product lineup."}
  ],
  "keyframes": [
    {
      "timestamp": 3.0,
      "image_path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/keyframes/kf_003.png",
      "ocr_text": "LIVE  Product Launch Event  10:30 AM"
    }
  ],
  "danmaku": [],
  "analysis_meta": {
    "content_type": "ecommerce",
    "status": "done",
    "full_summary": "This livestream covers a product launch event featuring three new items..."
  },
  "analysis_segments": [
    {
      "start_time": 0.0,
      "end_time": 300.0,
      "summary": "Host introduces the event and previews today's products.",
      "key_info": "Event: Spring Product Launch 2026"
    }
  ]
}
```

---

### 3.8 `search`

Search across all recordings by keyword. Searches transcripts, OCR text, and analysis summaries.

```
livestream-recorder search KEYWORD [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `KEYWORD` | `string` | **yes** | Search term (case-insensitive substring match). |

**Example:**

```bash
livestream-recorder search "product launch" --json
```

**Output (exit 0):**

```json
{
  "query": "product launch",
  "results": [
    {
      "dir_name": "2026-04-04_14-30-00",
      "matches": [
        {
          "source": "transcript",
          "timestamp": 5.2,
          "end_time": 12.8,
          "text": "We are going to look at the new product launch lineup."
        },
        {
          "source": "ocr",
          "timestamp": 3.0,
          "text": "LIVE  Product Launch Event  10:30 AM"
        },
        {
          "source": "analysis",
          "timestamp": 0.0,
          "end_time": 300.0,
          "text": "Host introduces the product launch event and previews today's products."
        }
      ]
    }
  ]
}
```

**Empty results:**

```json
{
  "query": "nonexistent term",
  "results": []
}
```

---

### 3.9 `analyze`

Trigger AI content analysis for an existing recording. Requires extraction to be complete.

```
livestream-recorder analyze [DIR_NAME] [--latest] [--content-type TYPE] [--custom-prompt TEXT] [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `DIR_NAME` | `string` | no | Directory name. If omitted, uses latest. |

**Options:**

| Option | Type | Default | Description |
|---|---|---|---|
| `--latest` | flag | `false` | Use the most recent recording. |
| `--content-type` | `string` | `"auto"` | One of: `auto`, `ecommerce`, `education`, `custom`. |
| `--custom-prompt` | `string` | `""` | Custom analysis instructions for the AI. |

**Preconditions:** The recording must have completed extraction (transcripts/keyframes exist in `session.db`). An `api_key` must be configured. Returns HTTP 503 if the AI API is unreachable.

**Example:**

```bash
livestream-recorder analyze --latest --content-type ecommerce --json
```

**Output (exit 0):**

```json
{
  "status": "started"
}
```

Analysis runs asynchronously. Use `wait` to block until it completes.

---

### 3.10 `report`

Show or open the analysis report for a recording.

```
livestream-recorder report [DIR_NAME] [--latest] [--open] [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `DIR_NAME` | `string` | no | Directory name. If omitted, uses latest. |

**Options:**

| Option | Type | Default | Description |
|---|---|---|---|
| `--latest` | flag | `false` | Use the most recent recording. |
| `--open` | flag | `false` | Open with the system default application (macOS `open` command). |

**Preconditions:** Analysis must have completed and generated `analysis_report.md`. Exit 1 if no report exists.

**Without `--json` and without `--open`:** Prints the raw markdown report content to stdout.

**With `--json`:**

```json
{
  "path": "/Users/agent/LivestreamRecorder/sessions/2026-04-04_14-30-00/analysis_report.md",
  "content": "# Analysis Report\n\n## Summary\n\nThis livestream covered..."
}
```

---

### 3.11 `devices`

List available audio input devices.

```
livestream-recorder devices [--json]
```

**Options:** None.

**Example:**

```bash
livestream-recorder devices --json
```

**Output (exit 0):**

```json
[
  {"index": 0, "name": "MacBook Pro Microphone"},
  {"index": 1, "name": "BlackHole 2ch"},
  {"index": 2, "name": "Soundflower (2ch)"}
]
```

Note: Use `BlackHole` or `Soundflower` virtual audio devices to capture system audio (the livestream's sound) rather than the microphone. Device index `0` is typically the built-in microphone.

---

### 3.12 `config`

View or set configuration values.

```
livestream-recorder config get [KEY] [--json]
livestream-recorder config set KEY VALUE [--json]
```

**Subcommands:**

| Subcommand | Description |
|---|---|
| `config get` | Show all settings (sensitive values masked). |
| `config get KEY` | Show a specific setting value. |
| `config set KEY VALUE` | Set a configuration value. Use `VALUE` of `-` to read from stdin (for secrets). |

**Example -- get all:**

```bash
livestream-recorder config get --json
```

```json
{
  "storage_path": "/Users/agent/LivestreamRecorder/sessions",
  "api_base_url": "https://api.openai.com/v1",
  "api_key": "sk-p****",
  "api_model": "gpt-4o",
  "asr_app_key": "12345678",
  "asr_access_key": "tokn****",
  "asr_mode": "auto",
  "whisper_model": "base"
}
```

**Example -- set a secret via stdin:**

```bash
echo "sk-proj-abc123..." | livestream-recorder config set api_key -
```

**Example -- set a non-secret value:**

```bash
livestream-recorder config set api_model gpt-4o --json
```

```json
{
  "key": "api_model",
  "status": "set"
}
```

See Section 6 for the full list of configuration keys.

---

### 3.13 `delete`

Delete a recording and all its data (video, audio, database, keyframes, report).

```
livestream-recorder delete DIR_NAME [--confirm] [--json]
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `DIR_NAME` | `string` | **yes** | Directory name of the recording to delete. |

**Options:**

| Option | Type | Default | Description |
|---|---|---|---|
| `--confirm` | flag | `false` | Skip the interactive confirmation prompt. **Required for non-interactive / agent use.** |

**Important:** In non-TTY environments (agent usage), `--confirm` is mandatory. Without it, exit 1.

**Example:**

```bash
livestream-recorder delete 2026-04-03_09-15-00 --confirm --json
```

**Output (exit 0):**

```json
{
  "status": "deleted",
  "dir_name": "2026-04-03_09-15-00"
}
```

**Error -- not found (exit 1, HTTP 404):**

The CLI will print the error to stderr and exit 1.

---

### 3.14 `disk`

Show storage location and disk usage.

```
livestream-recorder disk [--json]
```

**Options:** None.

**Example:**

```bash
livestream-recorder disk --json
```

**Output (exit 0):**

```json
{
  "path": "/Users/agent/LivestreamRecorder/sessions",
  "total_gb": 494.38,
  "free_gb": 120.55,
  "used_percent": 75.6
}
```

---

## 4. Workflow Templates

### 4.1 Record a livestream (with computer use for region selection)

This is the primary end-to-end workflow.

```bash
# Step 1: Verify the tool is operational
livestream-recorder health --json
# Expected: {"status": "ok"}

# Step 2: Check available disk space
livestream-recorder disk --json
# Verify free_gb is sufficient (1 hour of recording ~ 0.5-2 GB)

# Step 3: List audio devices and pick the right one
livestream-recorder devices --json
# For system audio capture, use a virtual device like BlackHole
# Note the index value

# Step 4: Configure API keys if not already set (first-time only)
echo "sk-proj-xxxx" | livestream-recorder config set api_key -
livestream-recorder config set api_base_url "https://api.openai.com/v1"
livestream-recorder config set api_model "gpt-4o"

# Step 5: Use computer use to open the browser and navigate to the livestream
# Identify the video region coordinates (LEFT, TOP, WIDTH, HEIGHT)
# The agent must use screen coordinates from its computer use capability

# Step 6: Start recording
livestream-recorder start \
  --region 100,200,1280,720 \
  --fps 15 \
  --device 1 \
  --analysis \
  --asr-mode auto \
  --content-type auto \
  --json

# Step 7: Wait for the desired recording duration
sleep 3600  # 1 hour

# Step 8: Stop recording
livestream-recorder stop --json
# Extraction (ASR + keyframes) starts automatically in background

# Step 9: Wait for all processing to finish
livestream-recorder wait --latest --timeout 1200 --json
# Exit 0 means all extraction and analysis complete

# Step 10: Retrieve results
livestream-recorder detail --latest --json
livestream-recorder report --latest --json
```

### 4.2 Analyze an existing recording

```bash
# List recordings to find the target
livestream-recorder list --json

# Trigger analysis (extraction must be complete)
livestream-recorder analyze 2026-04-04_14-30-00 \
  --content-type ecommerce \
  --custom-prompt "Focus on product names, prices, and discount codes" \
  --json

# Wait for analysis to finish
livestream-recorder wait 2026-04-04_14-30-00 --timeout 600 --json

# Read the report
livestream-recorder report 2026-04-04_14-30-00 --json
```

### 4.3 Search for specific content across recordings

```bash
# Search by keyword
livestream-recorder search "discount code" --json

# The results include dir_name, timestamp, source, and matched text
# Use the timestamp to find the exact moment in the recording
# Use detail to get full context around that timestamp
livestream-recorder detail 2026-04-04_14-30-00 --type transcripts --json
```

### 4.4 Configure the tool for first use

```bash
# Check if sidecar starts successfully
livestream-recorder health --json

# Set AI API credentials (for analysis)
echo "sk-proj-xxxx" | livestream-recorder config set api_key -
livestream-recorder config set api_base_url "https://api.openai.com/v1"
livestream-recorder config set api_model "gpt-4o"

# Set ASR credentials (for cloud transcription)
livestream-recorder config set asr_app_key "12345678"
echo "token-xxxx" | livestream-recorder config set asr_access_key -

# Or use local Whisper instead (no cloud credentials needed)
livestream-recorder config set asr_mode "local"
livestream-recorder config set whisper_model "base"

# Optionally set a custom storage path
livestream-recorder config set storage_path "/Volumes/ExternalDrive/recordings"

# Verify configuration
livestream-recorder config get --json
```

### 4.5 Monitor a long recording session

```bash
# Start recording
livestream-recorder start --region 100,200,1280,720 --analysis --json

# Periodically check status
livestream-recorder status --json
# Repeat every 60 seconds. Check:
#   - "recording": true  (still active)
#   - duration_seconds    (elapsed time)
#   - file_size_bytes     (growing)
#   - cpu_percent         (not stuck at 0 or 100)

# Also check disk space periodically
livestream-recorder disk --json
# If free_gb drops below 5, consider stopping

# Stop when done
livestream-recorder stop --json
```

### 4.6 Clean up old recordings

```bash
# List all recordings
livestream-recorder list --json

# Parse the JSON array, identify old recordings by created_at
# Delete each one (--confirm is mandatory for non-interactive use)
livestream-recorder delete 2026-03-01_10-00-00 --confirm --json
livestream-recorder delete 2026-03-02_15-00-00 --confirm --json

# Verify disk space was reclaimed
livestream-recorder disk --json
```

---

## 5. API Endpoints (HTTP)

The sidecar runs at `http://127.0.0.1:8008`. All request/response bodies are JSON. Content-Type is `application/json` for POST requests.

### 5.1 Health

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |

**Response:**

```json
{"status": "ok"}
```

### 5.2 Session

| Method | Path | Description |
|---|---|---|
| `POST` | `/session/start` | Start a recording |
| `POST` | `/session/{session_id}/stop` | Stop a recording |
| `GET` | `/session/{session_id}/status` | Get session status |
| `GET` | `/session/current` | Get current recording status (no session_id needed) |
| `GET` | `/session/{session_id}/extractions` | Query extraction results |
| `POST` | `/session/{session_id}/analyze` | Trigger analysis for active session |
| `GET` | `/session/{session_id}/analysis` | Get analysis results for active session |

#### `POST /session/start`

**Request body:**

```json
{
  "region": {"left": 100, "top": 200, "width": 1280, "height": 720},
  "fps": 15,
  "audio_device_index": 0,
  "enable_analysis": true,
  "asr_mode": "auto",
  "content_type": "auto",
  "custom_prompt": "",
  "auto_analyze": true,
  "api_base_url": "https://api.openai.com/v1",
  "api_key": "sk-...",
  "api_model": "gpt-4o",
  "asr_app_key": "12345678",
  "asr_access_key": "token-...",
  "whisper_model": "base"
}
```

All fields except `region` and `fps` are optional with defaults.

**Response (200):**

```json
{
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "state": "recording",
  "started_at": 1743782400.0,
  "duration_seconds": 0.0,
  "file_size_bytes": 0,
  "cpu_percent": 0.0,
  "error_message": null
}
```

**Error (409):** Already recording.

#### `POST /session/{session_id}/stop`

**Request body:** None.

**Response (200):** Same schema as start (SessionStatus).

**Error (404):** Session not found.

#### `GET /session/current`

**Response (200) -- recording:**

```json
{
  "recording": true,
  "session_id": "a1b2c3d4-...",
  "state": "recording",
  "duration_seconds": 1823.4,
  "file_size_bytes": 262144000,
  "cpu_percent": 8.7
}
```

**Response (200) -- idle:**

```json
{"recording": false}
```

#### `GET /session/{session_id}/extractions`

**Query parameters:**

| Param | Type | Default | Description |
|---|---|---|---|
| `type` | `string` | `"all"` | `all`, `transcripts`, `keyframes`, `danmaku` |
| `from_time` | `float` | `0.0` | Start time in seconds |
| `to_time` | `float` | `999999.0` | End time in seconds |

**Response (200):**

```json
{
  "transcripts": [{"start_time": 0.0, "end_time": 5.2, "text": "..."}],
  "keyframes": [{"timestamp": 3.0, "image_path": "...", "ocr_text": "..."}],
  "danmaku": [],
  "status": [{"pipeline": "audio", "status": "done", "progress": 1.0, "error_msg": null}]
}
```

### 5.3 Recordings

| Method | Path | Description |
|---|---|---|
| `GET` | `/recordings` | List all recordings |
| `GET` | `/recordings/search?q=KEYWORD` | Search across recordings |
| `GET` | `/recordings/interrupted` | List interrupted recordings (with lock files) |
| `POST` | `/recordings/analyze` | Trigger analysis by dir_path |
| `GET` | `/recordings/{dir_name}/detail` | Full extraction + analysis data |
| `DELETE` | `/recordings/{dir_name}` | Delete a recording |
| `POST` | `/recordings/{dir_name}/dismiss` | Remove lock file from interrupted recording |
| `GET` | `/recordings/{dir_name}/keyframes/{filename}` | Serve keyframe image |
| `GET` | `/recordings/{dir_name}/video/{filename}` | Serve video file |
| `GET` | `/recordings/{dir_name}/video` | Serve default video (screen.mp4) |
| `GET` | `/recordings/{dir_name}/audio` | Serve audio file (audio.wav) |

#### `GET /recordings`

**Response (200):** Array of `RecordingEntry`:

```json
[
  {
    "dir_name": "2026-04-04_14-30-00",
    "dir_path": "/Users/agent/.../sessions/2026-04-04_14-30-00",
    "video_path": "...",
    "audio_path": "...",
    "video_size_bytes": 524288000,
    "audio_size_bytes": 45000000,
    "created_at": "2026-04-04T14:30:00",
    "extraction_status": [
      {"pipeline": "audio", "status": "done", "progress": 1.0, "error_msg": null},
      {"pipeline": "video", "status": "done", "progress": 1.0, "error_msg": null}
    ],
    "analysis_status": "done",
    "report_path": ".../analysis_report.md",
    "segment_count": 12
  }
]
```

Sorted newest first.

#### `POST /recordings/analyze`

**Request body:**

```json
{
  "dir_path": "/Users/agent/.../sessions/2026-04-04_14-30-00",
  "api_base_url": "https://api.openai.com/v1",
  "api_key": "sk-...",
  "api_model": "gpt-4o",
  "content_type": "auto",
  "custom_prompt": ""
}
```

**Response (200):** `{"status": "started"}`

**Error (400):** No extraction data. **Error (503):** AI API not available.

#### `GET /recordings/search?q=KEYWORD`

**Response (200):**

```json
{
  "query": "product",
  "results": [
    {
      "dir_name": "2026-04-04_14-30-00",
      "matches": [
        {"source": "transcript", "timestamp": 5.2, "end_time": 12.8, "text": "..."},
        {"source": "ocr", "timestamp": 3.0, "text": "..."},
        {"source": "analysis", "timestamp": 0.0, "end_time": 300.0, "text": "..."}
      ]
    }
  ]
}
```

#### `DELETE /recordings/{dir_name}`

**Response (200):** `{"status": "deleted", "dir_name": "2026-04-04_14-30-00"}`

**Error (404):** Recording not found.

#### `GET /recordings/{dir_name}/detail`

**Response (200):**

```json
{
  "dir_name": "...",
  "dir_path": "...",
  "video_path": "...",
  "audio_path": "...",
  "video_segments": ["segment_001.mp4", "segment_002.mp4"],
  "transcripts": [{"start_time": 0.0, "end_time": 5.2, "text": "..."}],
  "keyframes": [{"timestamp": 3.0, "image_path": "...", "ocr_text": "..."}],
  "danmaku": [],
  "analysis_meta": {"content_type": "auto", "status": "done", "full_summary": "..."},
  "analysis_segments": [{"start_time": 0.0, "end_time": 300.0, "summary": "...", "key_info": "..."}]
}
```

### 5.4 Settings

| Method | Path | Description |
|---|---|---|
| `GET` | `/settings/storage-path` | Get current storage path and free space |
| `POST` | `/settings/storage-path` | Set storage path |

#### `GET /settings/storage-path`

**Response (200):**

```json
{"path": "/Users/agent/LivestreamRecorder/sessions", "free_gb": 120.55}
```

#### `POST /settings/storage-path`

**Request body:** `{"path": "/Volumes/External/recordings"}` (empty string resets to default).

**Response (200):** `{"path": "/Volumes/External/recordings", "status": "ok"}`

**Error (400):** Directory does not exist or is not writable.

### 5.5 Devices

| Method | Path | Description |
|---|---|---|
| `GET` | `/devices/audio` | List audio input devices |

**Response (200):**

```json
[
  {"index": 0, "name": "MacBook Pro Microphone"},
  {"index": 1, "name": "BlackHole 2ch"}
]
```

---

## 6. Configuration Keys

Settings are stored at `~/.config/LivestreamRecorder/settings.json` on macOS.

| Key | Type | Description | Example |
|---|---|---|---|
| `storage_path` | `string` | Custom directory for storing recordings. Empty = default. | `"/Volumes/External/recordings"` |
| `api_base_url` | `string` | OpenAI-compatible API base URL for content analysis. | `"https://api.openai.com/v1"` |
| `api_key` | `string` | API key for the AI service. **Secret -- use stdin to set.** | `"sk-proj-abc123..."` |
| `api_model` | `string` | Model name for analysis. | `"gpt-4o"` |
| `asr_app_key` | `string` | Volcengine ASR application key (for cloud ASR). | `"12345678"` |
| `asr_access_key` | `string` | Volcengine ASR access token. **Secret -- use stdin to set.** | `"token-xxxx"` |
| `asr_mode` | `string` | ASR mode: `"cloud"`, `"local"`, or `"auto"`. | `"auto"` |
| `whisper_model` | `string` | Local Whisper model size: `"tiny"`, `"base"`, `"small"`, `"medium"`, `"large-v3"`. | `"base"` |

### Setting secrets safely

To avoid secrets appearing in shell history:

```bash
echo "sk-proj-abc123" | livestream-recorder config set api_key -
echo "token-xxxx" | livestream-recorder config set asr_access_key -
```

The `-` value tells the CLI to read from stdin.

---

## 7. Troubleshooting

### Sidecar fails to start

**Symptom:** `health` returns `{"status": "unavailable", "error": "Sidecar failed to start within 30s"}`

**Causes and fixes:**
- Port 8008 is occupied: `lsof -i :8008` -- kill the conflicting process or wait for it to exit.
- Python dependencies missing: run `pip install -e ./sidecar` in the project directory.
- Permission denied: ensure the terminal has screen recording permission in System Settings > Privacy & Security > Screen Recording.

### "No active recording" on stop

**Symptom:** `stop` exits with code 1 and message "No active recording".

**Cause:** No recording is in progress. The sidecar may have restarted (losing in-memory session state), or the recording already stopped.

**Fix:** Check `status --json` first. If idle, there is nothing to stop.

### "Recording already active" on start

**Symptom:** `start` returns HTTP 409.

**Cause:** A recording is already in progress.

**Fix:** Run `stop --json` first, then `start`.

### wait times out (exit code 2)

**Symptom:** `wait` exits with code 2.

**Cause:** Extraction or analysis is taking longer than the timeout.

**Fix:** Increase `--timeout`. For long recordings (over 2 hours), use `--timeout 3600`. Check `list --json` to see the current extraction status -- if a pipeline has `"status": "error"`, it will never complete and `wait` will return immediately.

### Analysis fails with 503

**Symptom:** `analyze` returns HTTP 503 "AI API not available".

**Cause:** The configured `api_base_url` + `api_key` cannot reach the AI service.

**Fix:** Verify `config get api_base_url` and `config get api_key`. Test the API endpoint independently. Check network connectivity.

### Delete fails without --confirm

**Symptom:** `delete` exits with code 1 and message "Use --confirm for non-interactive deletion".

**Cause:** The CLI detected a non-TTY stdin (typical for agent usage) and requires explicit confirmation.

**Fix:** Always pass `--confirm` when calling from an agent.

### No transcripts after extraction

**Cause:** ASR credentials are missing or invalid (cloud mode), or Whisper failed to load (local mode).

**Fix:** Check `config get asr_mode`. If `cloud`, verify `asr_app_key` and `asr_access_key`. If `local`, try a smaller `whisper_model` (e.g., `tiny`). Check sidecar logs for errors.

### Recording has 0 bytes video

**Cause:** The screen region coordinates are invalid, or screen recording permission was not granted.

**Fix:** Verify the `--region` coordinates are within screen bounds. Grant screen recording permission in System Settings.

---

## 8. Best Practices

1. **Always use `--json` flag.** Parse stdout as JSON. Ignore stderr (it contains progress messages and human-readable errors).

2. **Always use `--confirm` with `delete`.** Non-interactive environments require it.

3. **Check `health` before any workflow.** This ensures the sidecar is running and ready.

4. **Use `--latest` instead of tracking `dir_name`.** For simple workflows where you only care about the most recent recording, `--latest` avoids the need to parse session IDs.

5. **Use `wait` after `stop`.** The `stop` command returns immediately, but extraction continues in the background. Always `wait` before reading results with `detail` or `report`.

6. **Set secrets via stdin.** Use `echo "value" | livestream-recorder config set KEY -` to avoid secrets in shell history.

7. **Monitor disk space.** For long recordings, periodically check `disk --json` and stop if free space drops below 5 GB.

8. **Use appropriate timeouts for `wait`.** Rule of thumb: extraction takes roughly 0.5x-1x the recording duration. Analysis adds 1-5 minutes. Set timeout accordingly.

9. **Prefer `search` for cross-recording queries.** It searches transcripts, OCR, and analysis in one call.

10. **Handle exit codes programmatically.** Check `$?` after each command: 0 = success, 1 = error (parse stderr), 2 = timeout (for `wait` only).

11. **Region coordinates.** The `--region` format is `LEFT,TOP,WIDTH,HEIGHT` in screen pixels. LEFT and TOP are the coordinates of the top-left corner. WIDTH and HEIGHT are the dimensions. On Retina displays, these are logical pixels, not physical pixels.

12. **Audio device selection.** Device index `0` is usually the built-in microphone. To capture the livestream's audio output, use a virtual audio device (BlackHole, Soundflower). The agent should run `devices --json` to discover available devices.

13. **Idempotent configuration.** Running `config set` multiple times with the same value is safe. Settings persist across sidecar restarts.

14. **Sidecar lifecycle.** The sidecar stays running after CLI commands. It does not auto-shutdown. If the GUI app is running, the CLI connects to the same sidecar instance. Do not attempt to start the sidecar manually -- the CLI handles this automatically.
