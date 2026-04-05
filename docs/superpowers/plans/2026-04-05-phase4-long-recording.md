# Phase 4: Long Recording Enhancements — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make multi-hour recordings reliable with segmented video capture, crash recovery, parallel AI analysis, configurable storage paths, and disk space monitoring.

**Architecture:** FFmpegWriter switches to `-f segment` mode (5-minute segments). A lock file tracks active recordings for crash detection. ContentAnalyzer uses ThreadPoolExecutor for parallel AI calls. Storage path is configurable via a settings API. A DiskMonitor thread watches disk space during recording and triggers safe stop at critical thresholds. VideoPlayer handles multi-segment playlist playback.

**Tech Stack:** Python 3, FFmpeg segment mode, ThreadPoolExecutor, shutil.disk_usage(), React 19, HTML5 Video API

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/capture/ffmpeg_writer.py` | Modify | Segment mode output |
| `sidecar/capture/session_manager.py` | Modify | Lock file create/delete, resume support |
| `sidecar/capture/disk_monitor.py` | Create | Background disk space monitoring thread |
| `sidecar/analysis/content_analyzer.py` | Modify | Parallel analysis with ThreadPoolExecutor |
| `sidecar/storage/file_store.py` | Modify | Configurable base dir, segment counting |
| `sidecar/storage/settings.py` | Create | Persistent settings (storage path) |
| `sidecar/api/recordings.py` | Modify | Interrupted/resume/dismiss endpoints |
| `sidecar/api/settings.py` | Create | Storage path get/set endpoints |
| `sidecar/main.py` | Modify | Register settings router |
| `sidecar/models/session.py` | Modify | Add segment_count, disk_free to models |
| `sidecar/tests/test_segmented_writer.py` | Create | Segment mode tests |
| `sidecar/tests/test_disk_monitor.py` | Create | Disk monitoring tests |
| `sidecar/tests/test_parallel_analysis.py` | Create | Parallel analysis tests |
| `src/stores/sessionStore.ts` | Modify | Add storagePath, interrupted state |
| `src/lib/api.ts` | Modify | Add settings, interrupted, resume API functions |
| `src/components/SessionDetail/VideoPlayer.tsx` | Modify | Multi-segment playlist |
| `src/components/StreamPanel/StreamPanel.tsx` | Modify | Recovery banner |
| `src/components/StreamPanel/StatsStrip.tsx` | Modify | Show disk space |
| `src/components/StreamPanel/CaptureControls.tsx` | Modify | Storage path config |

---

### Task 1: Segmented FFmpeg Writer

**Files:**
- Modify: `sidecar/capture/ffmpeg_writer.py`
- Create: `sidecar/tests/test_segmented_writer.py`

- [ ] **Step 1: Write failing test**

Create `sidecar/tests/test_segmented_writer.py`:

```python
"""Tests for segmented video writer."""
import os, time, tempfile, glob
import numpy as np
import pytest
from capture.ffmpeg_writer import FFmpegWriter

def test_segment_mode_creates_segments():
    """Writer in segment mode creates segment files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        output_pattern = os.path.join(tmpdir, "segment_%03d.mp4")
        writer = FFmpegWriter(
            output_path=output_pattern, fps=15, width=200, height=200,
            segment_duration=2,  # 2 seconds per segment for testing
        )
        frame = np.random.randint(0, 255, (200, 200, 4), dtype=np.uint8)
        # Write 5 seconds worth of frames (should produce at least 2 segments)
        for _ in range(75):  # 5 sec * 15 fps
            writer.write_frame(frame)
        writer.close()

        segments = sorted(glob.glob(os.path.join(tmpdir, "segment_*.mp4")))
        assert len(segments) >= 2
        for seg in segments:
            assert os.path.getsize(seg) > 0

def test_single_file_mode_still_works():
    """Default mode (no segment_duration) creates single file."""
    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = os.path.join(tmpdir, "screen.mp4")
        writer = FFmpegWriter(output_path=output_path, fps=15, width=200, height=200)
        frame = np.random.randint(0, 255, (200, 200, 4), dtype=np.uint8)
        for _ in range(30):
            writer.write_frame(frame)
        writer.close()
        assert os.path.exists(output_path)
        assert os.path.getsize(output_path) > 0
```

- [ ] **Step 2: Implement segmented writer**

Modify `sidecar/capture/ffmpeg_writer.py`:

Add `segment_duration: int = 0` parameter to `__init__`. When `segment_duration > 0`, change the ffmpeg_args to use segment mode:

Replace the output_path handling and ffmpeg_args construction. When `segment_duration > 0`:
```python
        if segment_duration > 0:
            ffmpeg_args = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-s", f"{width}x{height}", "-pix_fmt", "bgra",
                "-r", str(fps), "-i", "pipe:0",
                *(["-vf", f"pad={pad_w}:{pad_h}:0:0:black"] if needs_pad else []),
                "-vcodec", "libx264", "-pix_fmt", "yuv420p",
                "-preset", "ultrafast", "-crf", "23",
                "-f", "segment", "-segment_time", str(segment_duration),
                "-reset_timestamps", "1",
                output_path,  # must contain %03d pattern
            ]
        else:
            # existing single-file args (unchanged)
```

- [ ] **Step 3: Run tests**

Run: `cd sidecar && python3 -m pytest tests/test_segmented_writer.py -v`
Expected: Both tests PASS

- [ ] **Step 4: Wire segment mode into session_manager**

In `sidecar/capture/session_manager.py`, change how the video path and writer are created in `start_session()`:

```python
        # Use segmented recording (5-minute segments)
        video_pattern = str(session_dir / "segment_%03d.mp4")
        video_path = video_pattern  # Store pattern for reference

        writer = FFmpegWriter(
            output_path=video_pattern,
            fps=config.fps,
            width=region["width"],
            height=region["height"],
            segment_duration=300,  # 5 minutes
        )
```

Also create and delete the lock file:
```python
        # Create lock file for crash recovery
        lock_path = str(session_dir / "recording.lock")
        import json
        from datetime import datetime, timezone
        with open(lock_path, "w") as f:
            json.dump({
                "config": config.model_dump(),
                "started_at": datetime.now(timezone.utc).isoformat(),
            }, f)
```

In `stop_session()`, after transitioning to idle, delete the lock file:
```python
        # Remove lock file (recording ended normally)
        lock_path = os.path.join(record.session_dir, "recording.lock")
        if os.path.exists(lock_path):
            os.unlink(lock_path)
```

- [ ] **Step 5: Run all tests**

Run: `cd sidecar && python3 -m pytest tests/ -v`
Expected: All pass

- [ ] **Step 6: Commit**

```bash
git add sidecar/capture/ffmpeg_writer.py sidecar/capture/session_manager.py sidecar/tests/test_segmented_writer.py
git commit -m "feat(phase4): segmented video recording with lock file for crash recovery"
```

---

### Task 2: Parallel Analysis

**Files:**
- Modify: `sidecar/analysis/content_analyzer.py`
- Create: `sidecar/tests/test_parallel_analysis.py`

- [ ] **Step 1: Write failing test**

Create `sidecar/tests/test_parallel_analysis.py`:

```python
"""Tests for parallel content analysis."""
import json, os, tempfile, time
import pytest
from unittest.mock import MagicMock, patch
from analysis.content_analyzer import ContentAnalyzer
from analysis.storage import ExtractionDB

@pytest.fixture
def env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db = ExtractionDB(os.path.join(tmpdir, "session.db"))
        # Insert 6 transcript segments spanning 30 minutes
        for i in range(6):
            db.insert_transcript(i*300.0, (i+1)*300.0, f"Content segment {i}", 0.9, "local")
        yield {"db": db, "session_dir": tmpdir}
        db.close()

def test_parallel_analysis_completes(env):
    """Parallel analysis produces results for all segments."""
    mock_response = json.dumps({"summary": "test summary", "key_info": [], "events": []})
    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True),
        content_type="ecommerce", max_workers=3,
    )
    with patch.object(analyzer, "_call_ai", return_value=mock_response):
        analyzer.analyze()
    segs = env["db"].query_analysis_segments(0.0, 999999.0)
    assert len(segs) == 6
    meta = env["db"].get_analysis_meta()
    assert meta["status"] == "done"

def test_parallel_analysis_handles_partial_failure(env):
    """Some segments failing doesn't stop others."""
    call_count = [0]
    def mock_ai(prompt):
        call_count[0] += 1
        if call_count[0] == 3:
            raise Exception("API timeout")
        return json.dumps({"summary": "ok", "key_info": [], "events": []})

    analyzer = ContentAnalyzer(
        db=env["db"], session_dir=env["session_dir"],
        cloud_client=MagicMock(available=True),
        content_type="ecommerce", max_workers=2,
    )
    with patch.object(analyzer, "_call_ai", side_effect=mock_ai):
        analyzer.analyze()
    segs = env["db"].query_analysis_segments(0.0, 999999.0)
    done_count = sum(1 for s in segs if s["status"] == "done")
    error_count = sum(1 for s in segs if s["status"] == "error")
    assert done_count >= 4  # At least some succeeded
    assert error_count >= 1  # At least one failed
```

- [ ] **Step 2: Implement parallel analysis**

In `sidecar/analysis/content_analyzer.py`:

Add `max_workers: int = 3` parameter to `__init__`.

Replace the serial for-loop in `analyze()` with ThreadPoolExecutor:

```python
            from concurrent.futures import ThreadPoolExecutor, as_completed

            segment_summaries = [""] * len(segments)
            completed = 0

            def analyze_one(idx_seg):
                idx, seg = idx_seg
                logger.info("Analyzing segment {}/{} [{}-{}]", idx+1, len(segments),
                            format_time_display(seg["start_time"]), format_time_display(seg["end_time"]))
                try:
                    result = self._analyze_segment(seg, template)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"], end_time=seg["end_time"],
                        summary=result.get("summary", ""),
                        key_info=json.dumps(result.get("key_info", []), ensure_ascii=False),
                        events=json.dumps(result.get("events", []), ensure_ascii=False),
                        content_type=resolved_type,
                    )
                    return idx, result.get("summary", ""), None
                except Exception as exc:
                    logger.error("Segment {} analysis failed: {}", idx+1, exc)
                    self._db.insert_analysis_segment(
                        start_time=seg["start_time"], end_time=seg["end_time"],
                        summary=f"分析失败: {exc}", key_info="[]", events="[]",
                        content_type=resolved_type, status="error",
                    )
                    return idx, "", exc

            with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
                futures = [pool.submit(analyze_one, (i, seg)) for i, seg in enumerate(segments)]
                for future in as_completed(futures):
                    idx, summary, error = future.result()
                    segment_summaries[idx] = summary
                    completed += 1
                    self._db.set_analysis_meta(
                        content_type=resolved_type, full_summary=None,
                        prompt_template=template, status="running",
                    )
```

After the pool completes, check for errors and set final status:
```python
            has_errors = any(s.startswith("分析失败") or s == "" for s in segment_summaries if not s)
            valid_summaries = [s for s in segment_summaries if s and "分析失败" not in s]
            full_summary = self._generate_full_summary(valid_summaries)

            final_status = "done"
            error_segs = self._db.query_analysis_segments(0.0, 999999.0)
            if any(s["status"] == "error" for s in error_segs):
                final_status = "partial"

            self._db.set_analysis_meta(
                content_type=resolved_type, full_summary=full_summary,
                prompt_template=template, status=final_status,
            )
```

- [ ] **Step 3: Run tests**

Run: `cd sidecar && python3 -m pytest tests/test_parallel_analysis.py -v`
Expected: Both tests PASS

- [ ] **Step 4: Commit**

```bash
git add sidecar/analysis/content_analyzer.py sidecar/tests/test_parallel_analysis.py
git commit -m "feat(phase4): parallel AI analysis with ThreadPoolExecutor"
```

---

### Task 3: Storage Path Configuration + Disk Monitoring

**Files:**
- Create: `sidecar/storage/settings.py`
- Create: `sidecar/api/settings.py`
- Create: `sidecar/capture/disk_monitor.py`
- Modify: `sidecar/storage/file_store.py`
- Modify: `sidecar/main.py`
- Modify: `sidecar/models/session.py`

- [ ] **Step 1: Create persistent settings module**

Create `sidecar/storage/settings.py`:

```python
"""Persistent application settings."""
import json
import os
import sys
from pathlib import Path
from loguru import logger

_SETTINGS_PATH = None

def _get_settings_path() -> Path:
    global _SETTINGS_PATH
    if _SETTINGS_PATH:
        return Path(_SETTINGS_PATH)
    if sys.platform == "darwin":
        base = Path.home() / ".config"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = base / "LivestreamRecorder" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

def load_settings() -> dict:
    path = _get_settings_path()
    if path.exists():
        try:
            return json.loads(path.read_text())
        except Exception:
            return {}
    return {}

def save_settings(settings: dict) -> None:
    path = _get_settings_path()
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False))

def get_storage_path() -> str:
    """Get configured storage path, or default."""
    settings = load_settings()
    custom = settings.get("storage_path", "")
    if custom and os.path.isdir(custom):
        return custom
    from storage.file_store import get_default_base_dir
    return get_default_base_dir()

def set_storage_path(path: str) -> None:
    settings = load_settings()
    settings["storage_path"] = path
    save_settings(settings)
```

- [ ] **Step 2: Create settings API**

Create `sidecar/api/settings.py`:

```python
"""FastAPI router for application settings."""
import os
import shutil
from fastapi import APIRouter, HTTPException
from storage.settings import get_storage_path, set_storage_path

router = APIRouter(prefix="/settings", tags=["settings"])

@router.get("/storage-path")
async def get_path() -> dict:
    path = get_storage_path()
    try:
        usage = shutil.disk_usage(path)
        free_gb = usage.free / (1024**3)
    except Exception:
        free_gb = -1
    return {"path": path, "free_gb": round(free_gb, 2)}

@router.post("/storage-path")
async def set_path(request: dict) -> dict:
    path = request.get("path", "")
    if not path or not os.path.isdir(path):
        raise HTTPException(status_code=400, detail="Directory does not exist")
    # Test write permission
    test_file = os.path.join(path, ".write_test")
    try:
        with open(test_file, "w") as f:
            f.write("test")
        os.unlink(test_file)
    except Exception:
        raise HTTPException(status_code=400, detail="Directory is not writable")
    set_storage_path(path)
    return {"path": path, "status": "ok"}
```

- [ ] **Step 3: Create disk monitor**

Create `sidecar/capture/disk_monitor.py`:

```python
"""Background disk space monitoring during recording."""
import os
import shutil
import threading
import time
from loguru import logger

WARNING_THRESHOLD_BYTES = 1024 * 1024 * 1024  # 1 GB
CRITICAL_THRESHOLD_BYTES = 500 * 1024 * 1024  # 500 MB
CHECK_INTERVAL = 30  # seconds

class DiskMonitor:
    def __init__(self, path: str, on_warning=None, on_critical=None):
        self._path = path
        self._on_warning = on_warning
        self._on_critical = on_critical
        self._running = False
        self._thread = None
        self._warning_sent = False
        self.free_bytes = 0

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._monitor_loop, daemon=True, name="DiskMonitor")
        self._thread.start()

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _monitor_loop(self):
        while self._running:
            try:
                usage = shutil.disk_usage(self._path)
                self.free_bytes = usage.free

                if usage.free < CRITICAL_THRESHOLD_BYTES:
                    logger.error("Disk space critical: {} MB remaining", usage.free // (1024*1024))
                    if self._on_critical:
                        self._on_critical(usage.free)
                    return  # Stop monitoring after critical

                if usage.free < WARNING_THRESHOLD_BYTES and not self._warning_sent:
                    logger.warning("Disk space low: {} MB remaining", usage.free // (1024*1024))
                    self._warning_sent = True
                    if self._on_warning:
                        self._on_warning(usage.free)

            except Exception as exc:
                logger.debug("Disk check failed: {}", exc)

            time.sleep(CHECK_INTERVAL)
```

- [ ] **Step 4: Update file_store to use configurable path**

In `sidecar/storage/file_store.py`, modify `get_default_base_dir()` or add a wrapper. The simplest: when the session_manager calls it, check settings first.

Actually, keep `get_default_base_dir()` as-is (it returns the OS default). Add a new function:

```python
def get_active_base_dir() -> str:
    """Get the active storage base dir (custom or default)."""
    from storage.settings import get_storage_path
    return get_storage_path()
```

Then in `session_manager.py`, use `get_active_base_dir()` instead of `get_default_base_dir()`.

Also add segment counting to `list_recordings()`:
```python
        # Count video segments
        segment_count = len(list(child.glob("segment_*.mp4")))
        # Fall back to single file
        if segment_count == 0 and video.exists() and video_size > 0:
            segment_count = 1
```

Add `segment_count` to RecordingEntry model and constructor.

- [ ] **Step 5: Register settings router + update models**

In `sidecar/main.py`, add:
```python
from api.settings import router as settings_router
app.include_router(settings_router)
```

In `sidecar/models/session.py`, add to RecordingEntry:
```python
    segment_count: int = 0
```

Add to SessionStatus:
```python
    disk_free_bytes: int = 0
```

- [ ] **Step 6: Wire disk monitor into orchestrator**

In `sidecar/analysis/orchestrator.py`, start DiskMonitor in `start()` and stop in `stop()`. On critical, call a callback that stops the session.

- [ ] **Step 7: Run all tests**

Run: `cd sidecar && python3 -m pytest tests/ -v`

- [ ] **Step 8: Commit**

```bash
git add sidecar/storage/settings.py sidecar/api/settings.py sidecar/capture/disk_monitor.py sidecar/storage/file_store.py sidecar/main.py sidecar/models/session.py sidecar/analysis/orchestrator.py sidecar/capture/session_manager.py
git commit -m "feat(phase4): configurable storage path and disk space monitoring"
```

---

### Task 4: Recovery API Endpoints

**Files:**
- Modify: `sidecar/api/recordings.py`

- [ ] **Step 1: Add interrupted/resume/dismiss endpoints**

```python
@router.get("/recordings/interrupted")
async def get_interrupted() -> list[dict]:
    """List sessions with recording.lock files (interrupted recordings)."""
    from storage.file_store import get_active_base_dir
    from pathlib import Path
    import json

    base = Path(get_active_base_dir())
    if not base.exists():
        return []

    interrupted = []
    for child in base.iterdir():
        if not child.is_dir():
            continue
        lock = child / "recording.lock"
        if lock.exists():
            try:
                data = json.loads(lock.read_text())
                segments = len(list(child.glob("segment_*.mp4")))
                interrupted.append({
                    "dir_name": child.name,
                    "config": data.get("config", {}),
                    "started_at": data.get("started_at", ""),
                    "segments_recorded": segments,
                })
            except Exception:
                continue
    return interrupted


@router.post("/recordings/{dir_name}/dismiss")
async def dismiss_interrupted(dir_name: str) -> dict:
    """Remove lock file, keep existing data."""
    from storage.file_store import get_active_base_dir
    from pathlib import Path

    base = Path(get_active_base_dir())
    lock = base / dir_name / "recording.lock"
    if lock.exists():
        lock.unlink()
    return {"status": "dismissed"}
```

Resume endpoint is complex (needs to start recording in existing dir). For now, dismiss is sufficient — user can start a new recording. Resume can be added later.

- [ ] **Step 2: Run tests, commit**

```bash
git add sidecar/api/recordings.py
git commit -m "feat(phase4): interrupted recording detection and dismiss endpoints"
```

---

### Task 5: Frontend — Multi-Segment Video Player

**Files:**
- Modify: `src/components/SessionDetail/VideoPlayer.tsx`
- Modify: `src/components/SessionDetail/SessionDetail.tsx`
- Modify: `src/lib/api.ts`

- [ ] **Step 1: Update VideoPlayer for multi-segment playback**

Modify VideoPlayer to accept `videoUrls: string[]` instead of single `videoUrl`:

```typescript
interface VideoPlayerProps {
  videoUrls: string[]  // Array of segment URLs
  audioUrl?: string
  onTimeUpdate?: (currentTime: number) => void
}
```

Track `currentSegmentIndex` and `segmentStartTimes` (cumulative durations). On video `ended` event, advance to next segment. For seeking, calculate which segment contains the target time.

The `seekTo` imperative handle calculates:
```typescript
seekTo: (globalSeconds: number) => {
  // Find which segment contains this time
  let accumulated = 0
  for (let i = 0; i < segmentDurations.length; i++) {
    if (globalSeconds < accumulated + segmentDurations[i]) {
      setCurrentSegment(i)
      videoRef.current.src = videoUrls[i]
      videoRef.current.currentTime = globalSeconds - accumulated
      break
    }
    accumulated += segmentDurations[i]
  }
}
```

For `onTimeUpdate`, report global time (accumulated previous segments + current position).

- [ ] **Step 2: Update detail API to return segment URLs**

In `sidecar/api/recordings.py`, update `get_recording_detail` to return `video_segments` (list of filenames) instead of single `video_path`:

```python
        # List video segments
        segments = sorted(session_dir.glob("segment_*.mp4"))
        if segments:
            result["video_segments"] = [s.name for s in segments]
        elif video_path.exists():
            result["video_segments"] = ["screen.mp4"]  # Legacy single file
```

Add `video_segments` to RecordingDetail type in `api.ts`:
```typescript
  video_segments: string[]
```

Add helper:
```typescript
export function getSegmentUrls(dirName: string, segments: string[]): string[] {
  return segments.map(s => `${SIDECAR_URL}/recordings/${dirName}/video/${s}`)
}
```

Update the video serving endpoint to handle segment filenames:
```python
@router.get("/recordings/{dir_name}/video/{filename}")
async def get_video_segment(dir_name: str, filename: str) -> FileResponse:
    ...
```

- [ ] **Step 3: Update SessionDetail to pass segment URLs**

```typescript
const videoUrls = detail.video_segments
  ? getSegmentUrls(dirName, detail.video_segments)
  : detail.video_path ? [getVideoUrl(dirName)] : []
```

- [ ] **Step 4: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`

- [ ] **Step 5: Commit**

```bash
git add src/components/SessionDetail/VideoPlayer.tsx src/components/SessionDetail/SessionDetail.tsx src/lib/api.ts sidecar/api/recordings.py
git commit -m "feat(phase4): multi-segment video player with playlist playback"
```

---

### Task 6: Frontend — Recovery Banner + Storage Config + Disk Space

**Files:**
- Modify: `src/stores/sessionStore.ts`
- Modify: `src/lib/api.ts`
- Modify: `src/components/StreamPanel/StreamPanel.tsx`
- Modify: `src/components/StreamPanel/StatsStrip.tsx`
- Modify: `src/components/StreamPanel/CaptureControls.tsx`

- [ ] **Step 1: Add store state and API functions**

In `sessionStore.ts`, add `storagePath: string` to store + partialize.

In `api.ts`, add:
```typescript
export async function fetchInterrupted(): Promise<Array<{dir_name: string; started_at: string; segments_recorded: number}>> { ... }
export async function dismissInterrupted(dirName: string): Promise<{status: string}> { ... }
export async function fetchStoragePath(): Promise<{path: string; free_gb: number}> { ... }
export async function setStoragePath(path: string): Promise<{status: string}> { ... }
```

- [ ] **Step 2: Recovery banner in StreamPanel**

In StreamPanel, query `fetchInterrupted` on mount. If results exist, show a warning banner:
```tsx
{interrupted.length > 0 && (
  <div className="p-3 bg-yellow-900/30 border border-yellow-700 rounded-lg flex items-center justify-between">
    <span className="text-sm text-yellow-300">
      检测到中断的录制 ({interrupted[0].dir_name}, 已录制 {interrupted[0].segments_recorded} 个片段)
    </span>
    <button onClick={handleDismiss} className="...">忽略</button>
  </div>
)}
```

- [ ] **Step 3: Storage path in CaptureControls**

Add a storage path input section in the analysis config area.

- [ ] **Step 4: Disk space in StatsStrip**

Add `diskFree` prop to StatsStrip. Show remaining space: "磁盘 12.5 GB"

- [ ] **Step 5: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`

- [ ] **Step 6: Commit**

```bash
git add src/
git commit -m "feat(phase4): recovery banner, storage path config, disk space display"
```

---

### Task 7: Integration Test

- [ ] **Step 1: Run all tests**

```bash
cd sidecar && python3 -m pytest tests/ -v
cd .. && npx tsc --noEmit && npx vitest run
```

- [ ] **Step 2: Restart and smoke test**

```bash
lsof -ti :1420 | xargs kill -9; lsof -ti :8008 | xargs kill -9; sleep 1
pnpm tauri dev
```

Manual tests:
1. Start recording → check session dir has `recording.lock` + `segment_000.mp4` appearing
2. Stop recording → lock file deleted, segments preserved
3. Detail page → multi-segment video plays sequentially with audio
4. Settings → change storage path, verify new recordings go there
5. Force-kill app during recording → restart → recovery banner appears → dismiss works

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat(phase4): long recording enhancements complete"
```
