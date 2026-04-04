# Phase 3A: Timeline Detail View — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an in-app timeline detail view that displays video playback synchronized with transcripts, keyframe thumbnails, OCR text, and analysis results for any recording session.

**Architecture:** A new backend endpoint `GET /recordings/{dir_name}/detail` returns all session data (transcripts, keyframes, analysis) in one call, plus serves keyframe images via `GET /recordings/{dir_name}/keyframes/{filename}`. Frontend adds a `SessionDetail` page with a `<video>` player and a scrollable timeline panel, navigated via Zustand view state from RecordingHistory.

**Tech Stack:** Python FastAPI (backend endpoint + static file serving), React 19, TanStack Query, HTML5 Video API, Tailwind CSS

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/api/recordings.py` | Modify | Add detail + keyframe image endpoints |
| `src/stores/sessionStore.ts` | Modify | Add `currentView` navigation state |
| `src/App.tsx` | Modify | Route to SessionDetail based on currentView |
| `src/lib/api.ts` | Modify | Add fetchRecordingDetail function |
| `src/components/SessionDetail/SessionDetail.tsx` | Create | Main detail page layout |
| `src/components/SessionDetail/VideoPlayer.tsx` | Create | HTML5 video player component |
| `src/components/SessionDetail/Timeline.tsx` | Create | Scrollable timeline panel |
| `src/components/SessionDetail/TimelineItem.tsx` | Create | Individual timeline entry rendering |
| `src/components/SessionDetail/KeyframeModal.tsx` | Create | Full-size keyframe overlay |
| `src/components/RecordingHistory/RecordingHistory.tsx` | Modify | Add click-to-navigate on recording rows |

---

### Task 1: Backend — Recording Detail + Keyframe Serving Endpoints

**Files:**
- Modify: `sidecar/api/recordings.py`

- [ ] **Step 1: Add detail endpoint and keyframe serving**

Add to `sidecar/api/recordings.py`:

```python
from fastapi.responses import FileResponse

@router.get("/recordings/{dir_name}/detail")
async def get_recording_detail(dir_name: str) -> dict:
    """Return all extraction and analysis data for a recording."""
    from storage.file_store import get_default_base_dir
    from analysis.storage import ExtractionDB
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    session_dir = base_dir / dir_name
    if not session_dir.exists():
        raise HTTPException(status_code=404, detail=f"Recording '{dir_name}' not found")

    video_path = session_dir / "screen.mp4"
    db_path = session_dir / "session.db"

    result = {
        "dir_name": dir_name,
        "dir_path": str(session_dir),
        "video_path": str(video_path) if video_path.exists() else None,
        "transcripts": [],
        "keyframes": [],
        "danmaku": [],
        "analysis_meta": None,
        "analysis_segments": [],
    }

    if db_path.exists():
        db = ExtractionDB(str(db_path))
        try:
            result["transcripts"] = db.query_transcripts(0.0, 999999.0)
            result["keyframes"] = db.query_keyframes(0.0, 999999.0)
            result["danmaku"] = db.query_danmaku(0.0, 999999.0)
            result["analysis_meta"] = db.get_analysis_meta()
            result["analysis_segments"] = db.query_analysis_segments(0.0, 999999.0)
        finally:
            db.close()

    return result


@router.get("/recordings/{dir_name}/keyframes/{filename}")
async def get_keyframe_image(dir_name: str, filename: str) -> FileResponse:
    """Serve a keyframe image file."""
    from storage.file_store import get_default_base_dir
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    image_path = base_dir / dir_name / "keyframes" / filename

    if not image_path.exists() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Keyframe not found")

    return FileResponse(str(image_path), media_type="image/png")


@router.get("/recordings/{dir_name}/video")
async def get_video_file(dir_name: str) -> FileResponse:
    """Serve the session video file."""
    from storage.file_store import get_default_base_dir
    from pathlib import Path

    base_dir = Path(get_default_base_dir())
    video_path = base_dir / dir_name / "screen.mp4"

    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video not found")

    return FileResponse(str(video_path), media_type="video/mp4")
```

- [ ] **Step 2: Test endpoints manually**

```bash
# After sidecar restart, test with an existing recording dir_name
curl -s http://127.0.0.1:8008/recordings/2026-04-04_21-37/detail | python3.11 -c "import sys,json; d=json.load(sys.stdin); print('transcripts:', len(d['transcripts']), 'keyframes:', len(d['keyframes']), 'analysis:', len(d['analysis_segments']))"
```

- [ ] **Step 3: Commit**

```bash
git add sidecar/api/recordings.py
git commit -m "feat(phase3a): recording detail and keyframe/video serving endpoints"
```

---

### Task 2: Navigation State + API Function

**Files:**
- Modify: `src/stores/sessionStore.ts`
- Modify: `src/lib/api.ts`

- [ ] **Step 1: Add navigation state to Zustand store**

In `src/stores/sessionStore.ts`, add to SessionStore interface:

```typescript
  currentView: 'main' | { type: 'session-detail'; dirName: string }
  navigateTo: (view: 'main' | { type: 'session-detail'; dirName: string }) => void
```

Add initial value and setter:
```typescript
  currentView: 'main' as 'main' | { type: 'session-detail'; dirName: string },
  navigateTo: (currentView) => set((state) => ({ ...state, currentView })),
```

Do NOT add `currentView` to `partialize` (it's transient navigation state).

- [ ] **Step 2: Add API types and fetch function**

In `src/lib/api.ts`, add types and function:

```typescript
export interface RecordingDetail {
  dir_name: string
  dir_path: string
  video_path: string | null
  transcripts: Array<{
    id: number
    start_time: number
    end_time: number
    text: string
    confidence: number
    source: string
  }>
  keyframes: Array<{
    id: number
    timestamp: number
    image_path: string
    ocr_text: string | null
    scene_score: number
    source: string
  }>
  danmaku: Array<{
    id: number
    timestamp: number
    text: string
    source: string
  }>
  analysis_meta: {
    content_type: string
    full_summary: string | null
    status: string
  } | null
  analysis_segments: Array<{
    id: number
    start_time: number
    end_time: number
    summary: string
    key_info: string
    events: string
    content_type: string
    status: string
  }>
}

export function getKeyframeUrl(dirName: string, imagePath: string): string {
  const filename = imagePath.split('/').pop() || ''
  return `${SIDECAR_URL}/recordings/${dirName}/keyframes/${filename}`
}

export function getVideoUrl(dirName: string): string {
  return `${SIDECAR_URL}/recordings/${dirName}/video`
}

export async function fetchRecordingDetail(dirName: string): Promise<RecordingDetail> {
  const response = await fetch(`${SIDECAR_URL}/recordings/${dirName}/detail`).catch(
    (err: unknown) => {
      throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
    }
  )
  return handleResponse<RecordingDetail>(response)
}
```

- [ ] **Step 3: Verify TypeScript compiles**

Run: `npx tsc --noEmit`

- [ ] **Step 4: Commit**

```bash
git add src/stores/sessionStore.ts src/lib/api.ts
git commit -m "feat(phase3a): navigation state and recording detail API"
```

---

### Task 3: VideoPlayer Component

**Files:**
- Create: `src/components/SessionDetail/VideoPlayer.tsx`

- [ ] **Step 1: Create VideoPlayer component**

```typescript
import { useRef, useEffect, useCallback, forwardRef, useImperativeHandle } from 'react'

export interface VideoPlayerHandle {
  seekTo: (seconds: number) => void
  getCurrentTime: () => number
}

interface VideoPlayerProps {
  videoUrl: string
  onTimeUpdate?: (currentTime: number) => void
}

const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  ({ videoUrl, onTimeUpdate }, ref) => {
    const videoRef = useRef<HTMLVideoElement>(null)

    useImperativeHandle(ref, () => ({
      seekTo: (seconds: number) => {
        if (videoRef.current) {
          videoRef.current.currentTime = seconds
        }
      },
      getCurrentTime: () => videoRef.current?.currentTime ?? 0,
    }))

    const handleTimeUpdate = useCallback(() => {
      if (videoRef.current && onTimeUpdate) {
        onTimeUpdate(videoRef.current.currentTime)
      }
    }, [onTimeUpdate])

    return (
      <div className="w-full bg-black rounded-lg overflow-hidden">
        <video
          ref={videoRef}
          src={videoUrl}
          controls
          onTimeUpdate={handleTimeUpdate}
          className="w-full max-h-[50vh] object-contain"
        >
          视频加载失败
        </video>
      </div>
    )
  }
)

VideoPlayer.displayName = 'VideoPlayer'
export default VideoPlayer
```

- [ ] **Step 2: Commit**

```bash
git add src/components/SessionDetail/VideoPlayer.tsx
git commit -m "feat(phase3a): VideoPlayer component with seek and time update"
```

---

### Task 4: TimelineItem + KeyframeModal Components

**Files:**
- Create: `src/components/SessionDetail/TimelineItem.tsx`
- Create: `src/components/SessionDetail/KeyframeModal.tsx`

- [ ] **Step 1: Create KeyframeModal**

```typescript
interface KeyframeModalProps {
  imageUrl: string
  onClose: () => void
}

export default function KeyframeModal({ imageUrl, onClose }: KeyframeModalProps) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80"
      onClick={onClose}
    >
      <div className="relative max-w-[90vw] max-h-[90vh]" onClick={(e) => e.stopPropagation()}>
        <img src={imageUrl} className="max-w-full max-h-[90vh] object-contain rounded-lg" />
        <button
          onClick={onClose}
          className="absolute top-2 right-2 px-3 py-1 bg-gray-800/80 text-white rounded-md text-sm hover:bg-gray-700"
        >
          关闭
        </button>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Create TimelineItem**

This component renders a single timeline entry. It receives a unified item type:

```typescript
import { useState } from 'react'
import KeyframeModal from './KeyframeModal'

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

export type TimelineEntry =
  | { type: 'transcript'; timestamp: number; endTime: number; text: string }
  | { type: 'keyframe'; timestamp: number; imageUrl: string; ocrText: string | null }
  | { type: 'analysis'; timestamp: number; endTime: number; summary: string; keyInfo: Array<{ type: string; content: string; timestamp?: number }>; events: Array<{ event: string; timestamp?: number; description: string }> }

interface TimelineItemProps {
  entry: TimelineEntry
  isActive: boolean
  onSeek: (seconds: number) => void
}

export default function TimelineItem({ entry, isActive, onSeek }: TimelineItemProps) {
  const [showModal, setShowModal] = useState(false)

  const activeClass = isActive ? 'border-l-blue-500 bg-gray-800/50' : 'border-l-transparent'

  if (entry.type === 'transcript') {
    return (
      <div className={`pl-3 py-2 border-l-2 ${activeClass} transition-colors`}>
        <button
          onClick={() => onSeek(entry.timestamp)}
          className="text-xs text-blue-400 hover:text-blue-300 font-mono"
        >
          {formatTime(entry.timestamp)} - {formatTime(entry.endTime)}
        </button>
        <p className="text-sm text-gray-200 mt-0.5">{entry.text}</p>
      </div>
    )
  }

  if (entry.type === 'keyframe') {
    return (
      <div className={`pl-3 py-2 border-l-2 ${activeClass} transition-colors`}>
        <button
          onClick={() => onSeek(entry.timestamp)}
          className="text-xs text-blue-400 hover:text-blue-300 font-mono"
        >
          {formatTime(entry.timestamp)}
        </button>
        <div className="mt-1">
          <img
            src={entry.imageUrl}
            onClick={() => setShowModal(true)}
            className="max-w-[240px] rounded cursor-pointer hover:opacity-80 transition-opacity"
            loading="lazy"
          />
          {entry.ocrText && (
            <p className="text-xs text-gray-500 mt-1 whitespace-pre-wrap">{entry.ocrText}</p>
          )}
        </div>
        {showModal && (
          <KeyframeModal imageUrl={entry.imageUrl} onClose={() => setShowModal(false)} />
        )}
      </div>
    )
  }

  if (entry.type === 'analysis') {
    return (
      <div className={`pl-3 py-2 border-l-2 border-l-purple-500 bg-purple-900/10 rounded-r-md`}>
        <button
          onClick={() => onSeek(entry.timestamp)}
          className="text-xs text-purple-400 hover:text-purple-300 font-mono"
        >
          {formatTime(entry.timestamp)} - {formatTime(entry.endTime)} [AI 分析]
        </button>
        <p className="text-sm text-gray-200 mt-1">{entry.summary}</p>
        {entry.keyInfo.length > 0 && (
          <div className="flex flex-wrap gap-1 mt-1">
            {entry.keyInfo.map((info, i) => (
              <span key={i} className="px-1.5 py-0.5 text-xs bg-purple-800/50 text-purple-300 rounded">
                {info.type}: {info.content}
              </span>
            ))}
          </div>
        )}
        {entry.events.length > 0 && (
          <div className="mt-1">
            {entry.events.map((evt, i) => (
              <p key={i} className="text-xs text-gray-400">
                {evt.timestamp != null ? formatTime(evt.timestamp) : ''} {evt.event} — {evt.description}
              </p>
            ))}
          </div>
        )}
      </div>
    )
  }

  return null
}
```

- [ ] **Step 3: Commit**

```bash
git add src/components/SessionDetail/TimelineItem.tsx src/components/SessionDetail/KeyframeModal.tsx
git commit -m "feat(phase3a): TimelineItem and KeyframeModal components"
```

---

### Task 5: Timeline Panel Component

**Files:**
- Create: `src/components/SessionDetail/Timeline.tsx`

- [ ] **Step 1: Create Timeline component**

This component merges all data sources into a sorted timeline and handles sync with video:

```typescript
import { useRef, useEffect, useMemo } from 'react'
import TimelineItem, { type TimelineEntry } from './TimelineItem'
import type { RecordingDetail } from '../../lib/api'
import { getKeyframeUrl } from '../../lib/api'

interface TimelineProps {
  detail: RecordingDetail
  currentTime: number
  onSeek: (seconds: number) => void
}

function buildTimeline(detail: RecordingDetail): TimelineEntry[] {
  const entries: TimelineEntry[] = []

  for (const t of detail.transcripts) {
    if (t.text) {
      entries.push({
        type: 'transcript',
        timestamp: t.start_time,
        endTime: t.end_time,
        text: t.text,
      })
    }
  }

  for (const k of detail.keyframes) {
    entries.push({
      type: 'keyframe',
      timestamp: k.timestamp,
      imageUrl: getKeyframeUrl(detail.dir_name, k.image_path),
      ocrText: k.ocr_text,
    })
  }

  for (const a of detail.analysis_segments) {
    if (a.status === 'done') {
      let keyInfo: Array<{ type: string; content: string; timestamp?: number }> = []
      let events: Array<{ event: string; timestamp?: number; description: string }> = []
      try { keyInfo = JSON.parse(a.key_info) } catch {}
      try { events = JSON.parse(a.events) } catch {}

      entries.push({
        type: 'analysis',
        timestamp: a.start_time,
        endTime: a.end_time,
        summary: a.summary,
        keyInfo,
        events,
      })
    }
  }

  entries.sort((a, b) => a.timestamp - b.timestamp)
  return entries
}

export default function Timeline({ detail, currentTime, onSeek }: TimelineProps) {
  const entries = useMemo(() => buildTimeline(detail), [detail])
  const containerRef = useRef<HTMLDivElement>(null)
  const activeIndexRef = useRef(-1)

  // Find active entry index
  const activeIndex = entries.findIndex((e, i) => {
    const next = entries[i + 1]
    const end = 'endTime' in e ? (e as { endTime: number }).endTime : (next?.timestamp ?? Infinity)
    return currentTime >= e.timestamp && currentTime < end
  })

  // Auto-scroll when active entry changes
  useEffect(() => {
    if (activeIndex >= 0 && activeIndex !== activeIndexRef.current) {
      activeIndexRef.current = activeIndex
      const container = containerRef.current
      if (container) {
        const items = container.querySelectorAll('[data-timeline-item]')
        items[activeIndex]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      }
    }
  }, [activeIndex])

  if (entries.length === 0) {
    return <p className="text-sm text-gray-500 p-4">暂无提取数据</p>
  }

  return (
    <div ref={containerRef} className="overflow-y-auto flex flex-col gap-1 p-4" style={{ maxHeight: '40vh' }}>
      {/* Full summary at top if available */}
      {detail.analysis_meta?.full_summary && (
        <div className="mb-3 p-3 bg-gray-800/50 rounded-lg border border-gray-700">
          <p className="text-xs text-gray-500 mb-1">AI 总体摘要</p>
          <p className="text-sm text-gray-200">{detail.analysis_meta.full_summary}</p>
        </div>
      )}

      {entries.map((entry, i) => (
        <div key={`${entry.type}-${i}`} data-timeline-item>
          <TimelineItem
            entry={entry}
            isActive={i === activeIndex}
            onSeek={onSeek}
          />
        </div>
      ))}
    </div>
  )
}
```

- [ ] **Step 2: Commit**

```bash
git add src/components/SessionDetail/Timeline.tsx
git commit -m "feat(phase3a): Timeline panel with merged chronological entries"
```

---

### Task 6: SessionDetail Page + App Routing

**Files:**
- Create: `src/components/SessionDetail/SessionDetail.tsx`
- Modify: `src/App.tsx`
- Modify: `src/components/RecordingHistory/RecordingHistory.tsx`

- [ ] **Step 1: Create SessionDetail page**

```typescript
import { useState, useRef, useCallback } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSessionStore } from '../../stores/sessionStore'
import { fetchRecordingDetail, getVideoUrl } from '../../lib/api'
import VideoPlayer, { type VideoPlayerHandle } from './VideoPlayer'
import Timeline from './Timeline'

export default function SessionDetail({ dirName }: { dirName: string }) {
  const navigateTo = useSessionStore((s) => s.navigateTo)
  const playerRef = useRef<VideoPlayerHandle>(null)
  const [currentTime, setCurrentTime] = useState(0)

  const { data: detail, isLoading, error } = useQuery({
    queryKey: ['recording-detail', dirName],
    queryFn: () => fetchRecordingDetail(dirName),
  })

  const handleSeek = useCallback((seconds: number) => {
    playerRef.current?.seekTo(seconds)
  }, [])

  const handleTimeUpdate = useCallback((time: number) => {
    setCurrentTime(time)
  }, [])

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-3 flex items-center gap-3">
        <button
          onClick={() => navigateTo('main')}
          className="px-3 py-1 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
        >
          返回
        </button>
        <h1 className="text-base font-semibold tracking-tight">{dirName}</h1>
      </header>

      {isLoading && <p className="p-6 text-gray-500">加载中...</p>}
      {error && <p className="p-6 text-red-400">加载失败: {error.message}</p>}

      {detail && (
        <div className="flex flex-col">
          {/* Video player */}
          <div className="p-4 pb-0">
            {detail.video_path ? (
              <VideoPlayer
                ref={playerRef}
                videoUrl={getVideoUrl(dirName)}
                onTimeUpdate={handleTimeUpdate}
              />
            ) : (
              <div className="w-full h-48 bg-gray-800 rounded-lg flex items-center justify-center">
                <p className="text-gray-500">视频文件不存在</p>
              </div>
            )}
          </div>

          {/* Timeline */}
          <Timeline
            detail={detail}
            currentTime={currentTime}
            onSeek={handleSeek}
          />
        </div>
      )}
    </main>
  )
}
```

- [ ] **Step 2: Update App.tsx routing**

In `src/App.tsx`, add import and routing:

```typescript
import SessionDetail from './components/SessionDetail/SessionDetail'
import { useSessionStore } from './stores/sessionStore'
```

Replace the `AppContent` function body — after the pathname checks for region-selector and recording-border, replace the main return with:

```typescript
  const currentView = useSessionStore((s) => s.currentView)

  if (typeof currentView === 'object' && currentView.type === 'session-detail') {
    return <SessionDetail dirName={currentView.dirName} />
  }

  return (
    <main className="min-h-screen bg-gray-950 text-gray-100">
      ...existing main content...
    </main>
  )
```

- [ ] **Step 3: Add navigation trigger in RecordingHistory**

In `RecordingRow`, add navigation on row click. Destructure `navigateTo` from store. Add click handler to the row's left info section:

```tsx
const navigateTo = useSessionStore((s) => s.navigateTo)

// Make the info section clickable
<div
  className="flex flex-col gap-0.5 min-w-0 cursor-pointer"
  onClick={() => navigateTo({ type: 'session-detail', dirName: entry.dir_name })}
>
```

- [ ] **Step 4: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`

- [ ] **Step 5: Commit**

```bash
git add src/components/SessionDetail/SessionDetail.tsx src/App.tsx src/components/RecordingHistory/RecordingHistory.tsx
git commit -m "feat(phase3a): SessionDetail page with video-timeline sync and navigation"
```

---

### Task 7: Integration Test + Sidecar Restart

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

Manual test:
1. In recording history, click on a recording row's name/info area
2. Should navigate to detail page with video player and timeline
3. Click play — timeline should highlight current segment
4. Click a time label in timeline — video should jump to that time
5. Keyframe thumbnails visible inline, click to enlarge
6. "返回" button goes back to main view

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat(phase3a): timeline detail view complete with video sync"
```
