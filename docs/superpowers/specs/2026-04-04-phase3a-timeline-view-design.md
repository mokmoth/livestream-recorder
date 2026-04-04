# Phase 3A: Timeline Detail View — Design Spec

## Context

Phase 1 (extraction) and Phase 2 (analysis) are complete. Each recording session has a SQLite database containing transcripts, keyframes with OCR text, and AI analysis results (segments with summaries, key info, events). Markdown reports are also generated.

Phase 3A adds an in-app timeline detail view that lets users review all extracted and analyzed content alongside video playback.

## Goals

- View all extraction and analysis results for a recording in a single timeline
- Synchronize video playback with timeline content
- Click any point in the timeline to jump to that moment in the video
- Display transcripts, keyframe thumbnails, OCR text, and analysis results in chronological order

## Layout

From recording history, clicking a record navigates to a detail page with two sections:

### Top: Video Player
- HTML5 `<video>` element playing the local `screen.mp4` file
- Standard controls (play/pause, seek, time display)
- File loaded via `file://` protocol or converted to object URL from local path

### Bottom: Scrollable Timeline Panel
- Chronological list of all content, mixed by timestamp
- Auto-scrolls to highlight the current segment during playback
- Clicking any time label seeks the video to that position

## Timeline Content Items

Each item in the timeline has a time label (clickable, seeks video) and one or more of:

### Transcript Segments
- Source: `transcripts` table
- Display: time range `[MM:SS - MM:SS]` + speech text
- Style: primary text, white on dark

### Keyframe Thumbnails
- Source: `keyframes` table
- Display: inline thumbnail image (from `image_path`) at the corresponding timestamp
- Click thumbnail to view full-size in a modal/overlay
- Below thumbnail: OCR text in a secondary/muted style

### Analysis Results (if available)
- Source: `analysis_segments` table
- Display: summary text, key info tags (type + content), event markers
- Style: distinct from raw transcript — e.g., bordered card or different background
- Key info rendered as inline tags/badges

## Data Flow

1. User clicks a recording row → navigates to `/session/{dir_name}`
2. Frontend fetches from two endpoints:
   - `GET /session/{dir_name}/extractions?type=all` → transcripts, keyframes, danmaku
   - `GET /session/{dir_name}/analysis` → analysis segments, meta
3. Frontend merges all items into a single chronological list
4. Video element loads `screen.mp4` from the session directory

## API Changes

### New endpoint for detail data by dir_name

Current extraction/analysis endpoints use `session_id` (runtime, lost on restart). Need a new endpoint that works with `dir_name` (persistent):

`GET /recordings/{dir_name}/detail` — returns all data for a recording:
```json
{
  "dir_path": "/path/to/session",
  "video_path": "/path/to/screen.mp4",
  "transcripts": [...],
  "keyframes": [...],
  "danmaku": [...],
  "analysis_meta": {...},
  "analysis_segments": [...]
}
```

### Keyframe image serving

Keyframe images are local files. The frontend needs to display them. Options:
- Serve images via a new FastAPI static file endpoint: `GET /recordings/{dir_name}/keyframes/{filename}`
- This avoids `file://` protocol issues in the Tauri webview

## Frontend Components

### New files:
- `src/components/SessionDetail/SessionDetail.tsx` — main detail page
- `src/components/SessionDetail/VideoPlayer.tsx` — video player with ref for seeking
- `src/components/SessionDetail/Timeline.tsx` — scrollable timeline panel
- `src/components/SessionDetail/TimelineItem.tsx` — individual timeline entry (transcript/keyframe/analysis)
- `src/components/SessionDetail/KeyframeModal.tsx` — full-size keyframe viewer

### Routing

In `App.tsx`, add pathname check:
```
if (pathname.startsWith('/session/')) → <SessionDetail dirName={...} />
```

### Navigation

RecordingHistory: clicking a row navigates by setting `window.location.pathname` or using a simple state-based router. A "back" button in the detail page returns to the main view.

Since this is a Tauri app (not a browser), use a Zustand state for current view rather than URL-based routing:
```
currentView: 'main' | { type: 'session-detail', dirName: string }
```

## Video-Timeline Synchronization

- Video player exposes current time via `timeupdate` event
- Timeline highlights the segment containing the current playback time
- Auto-scroll: when playback crosses into a new segment, scroll it into view
- Click on time label: call `videoRef.current.currentTime = seconds`

## Error Handling

- If video file doesn't exist: show placeholder message
- If no extraction data: show "暂无提取数据" message
- If analysis not done: show extraction data only, with note "分析未完成"
- Image loading errors: show fallback placeholder for keyframe thumbnails

## Out of Scope

- Search and filtering across recordings (Phase 3B)
- PDF export (Phase 3C)
- Danmaku display in timeline (can add later if extraction is enabled)
- Video picture-in-picture or detached player
