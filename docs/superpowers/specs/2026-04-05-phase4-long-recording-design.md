# Phase 4: Long Recording Enhancements — Design Spec

## Context

The app currently records screen regions with video/audio capture, extracts content (ASR, OCR), analyzes with AI, and provides timeline review with search. However, recordings have only been tested for 1-2 minutes. For real-world use, recordings need to last 3-8 hours reliably.

Two key issues for long recordings:
1. **Crash resilience**: A crash during a multi-hour recording loses everything (MP4 not finalized = corrupted file)
2. **Analysis speed**: Serial AI analysis of hours of content takes too long (96 segments × 30s = ~48 min)

## Goals

- Survive crashes gracefully — lose at most 5 minutes of recording, auto-recover on restart
- Speed up analysis with parallel AI calls
- Support seamless playback of segmented recordings in the timeline detail view

## Module 1: Segmented Recording with Crash Recovery

### Segmented Video Recording

Instead of one large MP4 file, record in 5-minute segments:
- `segment_000.mp4`, `segment_001.mp4`, `segment_002.mp4`, ...
- Each segment is a complete, finalized MP4 file
- On crash, only the current (unfinished) segment is lost

**Implementation:** Use FFmpeg's `-f segment` mode:
```
ffmpeg -f rawvideo ... -f segment -segment_time 300 -reset_timestamps 1
  -vcodec libx264 ... segment_%03d.mp4
```

This replaces the current single-file FFmpegWriter. The writer still receives frames via stdin pipe, but FFmpeg internally splits output.

### Audio Segmentation

Audio continues as a single WAV file (append mode). WAV format tolerates truncation — a truncated WAV is still partially playable. No change needed for audio.

### Lock File for Crash Detection

On recording start:
- Create `{session_dir}/recording.lock` containing JSON:
  ```json
  {
    "region": {"left": 0, "top": 0, "width": 800, "height": 600},
    "fps": 15,
    "config": { ...full SessionConfig... },
    "started_at": "2026-04-05T09:30:00Z"
  }
  ```

On normal stop:
- Delete `recording.lock`

On app startup:
- Scan all session directories for `recording.lock` files
- If found → this session was interrupted

### Recovery Flow

1. App starts → detects `recording.lock` in `2026-04-05_09-30/`
2. Frontend shows recovery prompt
3. User clicks "恢复录制":
   - Load config from lock file
   - Start new recording in the SAME session directory
   - Video segments continue numbering from where it left off (e.g., segment_005.mp4)
   - Audio appends to existing audio.wav
   - Extraction pipelines resume
4. User clicks "忽略":
   - Delete lock file
   - Existing segments are kept as a normal (partial) recording

### Video Player Changes

The timeline detail view's video player needs to handle multiple segments:
- Load all `segment_*.mp4` files from the session directory
- Play them sequentially as a continuous stream
- Timeline timestamps are relative to the start of the first segment
- Seeking across segment boundaries switches to the correct segment file

**Implementation:** Build a playlist from segment files. Use the `<video>` element's `ended` event to advance to the next segment. For seeking, calculate which segment contains the target time and set the correct source + offset.

## Module 2: Parallel Analysis

### Concurrent Analysis Pool

Replace serial segment analysis with a thread pool:
- Default concurrency: 3 (configurable)
- Each thread takes a segment, calls AI API, writes result to DB
- Thread-safe via ExtractionDB's existing lock mechanism

**Implementation in ContentAnalyzer:**
```python
from concurrent.futures import ThreadPoolExecutor, as_completed

with ThreadPoolExecutor(max_workers=3) as pool:
    futures = {
        pool.submit(self._analyze_segment, seg, template): seg
        for seg in segments
    }
    for future in as_completed(futures):
        seg = futures[future]
        result = future.result()
        # store result...
```

### Progress Tracking

- `analysis_meta.progress` field: `completed_segments / total_segments`
- Frontend polls and displays percentage: "分析中 15/96 (16%)"
- Updated after each segment completes (thread-safe via DB lock)

### Error Handling

- Individual segment failures don't stop other segments
- Failed segments marked as `status: "error"` in DB
- After all segments complete, if any failed: `analysis_meta.status = "partial"`
- User can retry failed segments only (new endpoint: `POST /recordings/{dir_name}/retry-analysis`)

## Module 3: Recovery UI

### Backend API

- `GET /recordings/interrupted` — returns list of sessions with `recording.lock` files:
  ```json
  [{"dir_name": "2026-04-05_09-30", "config": {...}, "started_at": "...", "segments_recorded": 5}]
  ```
- `POST /recordings/{dir_name}/resume` — starts recording in the existing session directory with the saved config
- `POST /recordings/{dir_name}/dismiss` — deletes the lock file, keeps existing data

### Frontend

- On app mount, call `GET /recordings/interrupted`
- If results exist, show a banner at the top of the main page:
  ```
  [!] 检测到中断的录制 (2026-04-05_09-30, 已录制25分钟)
  [恢复录制]  [忽略]
  ```
- "恢复录制" calls resume API, sets sessionId, shows recording state
- "忽略" calls dismiss API, banner disappears

### RecordingEntry Changes

- Add `segment_count: int` to RecordingEntry — number of video segments
- Recording history shows segment info for segmented recordings: "5 个片段, 共 25 分钟"

## File Changes

### Backend
| File | Action | Change |
|------|--------|--------|
| `sidecar/capture/ffmpeg_writer.py` | Modify | Switch to segment mode output |
| `sidecar/capture/session_manager.py` | Modify | Create/delete lock file, support resume |
| `sidecar/analysis/content_analyzer.py` | Modify | Parallel analysis with ThreadPoolExecutor |
| `sidecar/api/recordings.py` | Modify | Add interrupted/resume/dismiss/retry endpoints |
| `sidecar/storage/file_store.py` | Modify | Count segments, detect lock files |
| `sidecar/models/session.py` | Modify | Add segment_count to RecordingEntry |

### Frontend
| File | Action | Change |
|------|--------|--------|
| `src/components/SessionDetail/VideoPlayer.tsx` | Modify | Multi-segment playlist playback |
| `src/components/StreamPanel/StreamPanel.tsx` | Modify | Show recovery banner |
| `src/lib/api.ts` | Modify | Add interrupted/resume/dismiss API functions |
| `src/stores/sessionStore.ts` | Modify | Add interrupted session state |

## Module 4: Storage Path Configuration & Disk Space Monitoring

### Configurable Storage Path

Currently recordings are saved to `~/Library/Application Support/LivestreamRecorder/sessions/` (system disk). For multi-hour recordings (50-100GB), users need to save to external drives.

**Backend:**
- `get_default_base_dir()` in `file_store.py` becomes configurable: reads from a config file or accepts an override
- New endpoint `GET /settings/storage-path` — returns current storage path
- New endpoint `POST /settings/storage-path` — sets custom storage path, validates the directory exists and is writable
- Storage path persisted to `~/.config/LivestreamRecorder/settings.json` (separate from session data, survives path changes)

**Frontend:**
- Settings area (in CaptureControls or a new settings section) with a path input + "选择目录" button
- Persisted in localStorage and sent to backend on change
- Displays current path and available space

### Disk Space Monitoring

During recording, monitor available disk space on the target volume:

- **Check interval:** Every 30 seconds (using `shutil.disk_usage()`)
- **Warning threshold (1GB):** Log warning, set `extraction_status` to show warning in UI, show yellow banner: "磁盘空间不足 (剩余 800MB)，建议尽快停止录制"
- **Critical threshold (500MB):** Automatically trigger safe stop — finalize current video segment, close audio, stop capture loop, transition session to idle. Log the reason.
- **Frontend:** During recording, StatsStrip shows remaining disk space alongside CPU/duration/file size

**Implementation:**
- Add a `DiskMonitor` thread in the orchestrator that checks space periodically
- On warning: update a shared status that the frontend polls
- On critical: call `session_manager.stop_session()` programmatically

### File Changes (additional)

| File | Action | Change |
|------|--------|--------|
| `sidecar/storage/file_store.py` | Modify | Configurable base dir, disk space check |
| `sidecar/api/settings.py` | Create | Storage path get/set endpoints |
| `sidecar/main.py` | Modify | Register settings router |
| `src/stores/sessionStore.ts` | Modify | Add storagePath setting |
| `src/components/StreamPanel/StatsStrip.tsx` | Modify | Show remaining disk space |
| `src/components/StreamPanel/CaptureControls.tsx` | Modify | Storage path selector |

## Error Handling

- FFmpeg segment mode crash: current segment lost, previous segments intact
- Lock file corruption: treat as no lock (don't crash on startup)
- Resume with changed screen resolution: warn user, allow override
- Parallel analysis API rate limiting: exponential backoff per thread
- Segment file missing during playback: skip to next segment, show warning
- Disk full during recording: safe stop with finalized segments, no data corruption
- Custom storage path removed/unmounted: fall back to default path, warn user

## Out of Scope

- Real-time streaming to cloud storage
- Automatic recording scheduling (start at specific times)
- Multi-monitor / multi-region simultaneous recording
