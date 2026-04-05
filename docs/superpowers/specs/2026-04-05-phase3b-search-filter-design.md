# Phase 3B: Search & Filter — Design Spec

## Context

Phase 3A (timeline detail view) is complete. Users can view transcripts, keyframes, OCR text, and analysis results for any recording with synchronized video playback. Now we need search functionality to find specific content across and within recordings.

## Goals

- Search across all recordings for keywords (global search)
- Search within a single recording's timeline (detail page search)
- Search targets: transcripts, OCR text, analysis summaries and key info
- Click search results to jump directly to the matching time point in the detail view

## Module 1: Backend Search API

**Endpoint:** `GET /recordings/search?q=关键词`

Scans all session directories, opens each session.db, and performs case-insensitive text matching across:
- `transcripts.text`
- `keyframes.ocr_text`
- `analysis_segments.summary`
- `analysis_segments.key_info` (JSON string search)

**Response format:**
```json
{
  "query": "牛仔裤",
  "results": [
    {
      "dir_name": "2026-04-04_21-37",
      "matches": [
        {
          "source": "transcript",
          "timestamp": 15.0,
          "end_time": 30.0,
          "text": "这个牛仔裤今天特价69元",
          "context": "...这个牛仔裤今天特价69元，原价200多..."
        },
        {
          "source": "ocr",
          "timestamp": 15.0,
          "text": "牛仔裤 ¥69 原价¥239"
        },
        {
          "source": "analysis",
          "timestamp": 0.0,
          "end_time": 60.0,
          "text": "主播推销牛仔裤特价69元"
        }
      ]
    }
  ]
}
```

**Performance:** For a reasonable number of recordings (<100), sequential scanning is acceptable. No full-text index needed at this stage.

## Module 2: Detail Page Search (In-Timeline)

**Location:** Search input at the top of the timeline panel in SessionDetail.

**Behavior:**
- User types a keyword in the search box
- All timeline items containing the keyword have matching text highlighted (yellow background on matched substring)
- Match count displayed (e.g., "3/12 匹配")
- Up/down arrow buttons to navigate between matches, auto-scrolling to each
- Clear button to reset search

**Implementation:** Pure frontend filtering — no API call needed. The timeline data is already loaded. Use string matching on each TimelineEntry's text content.

## Module 3: Global Search

**Location:** Search input above the recording history list on the main page.

**Behavior:**
- User types a keyword and presses Enter (or debounced auto-search)
- Calls `GET /recordings/search?q=keyword`
- Results replace the normal recording list, grouped by recording
- Each result group shows: recording dir_name + match count
- Each match shows: source icon/label + timestamp + text snippet with keyword highlighted
- Click a match → navigate to detail page with `seekTo` time

**Navigation:** When clicking a search result, navigate to `{ type: 'session-detail', dirName, seekTo }`. The SessionDetail page reads `seekTo` and calls `playerRef.seekTo()` on mount.

## Frontend Components

### Modified files:
- `src/lib/api.ts` — add `searchRecordings(query)` API function
- `src/stores/sessionStore.ts` — add `seekTo` to navigation state
- `src/components/RecordingHistory/RecordingHistory.tsx` — add global search bar and results display
- `src/components/SessionDetail/Timeline.tsx` — add search box with highlight and navigation
- `src/components/SessionDetail/SessionDetail.tsx` — handle initial `seekTo` from navigation
- `src/components/SessionDetail/TimelineItem.tsx` — support text highlighting via `searchQuery` prop

### New files:
- `src/components/RecordingHistory/SearchResults.tsx` — search result display with grouped matches

## Error Handling

- Empty query returns empty results (no error)
- If a session.db is corrupted or unreadable, skip it and continue searching other recordings
- Network errors on search API show error message with retry button
- Search in timeline is client-side, no error handling needed

## Out of Scope

- Full-text search index (SQLite FTS5) — defer until performance becomes an issue
- Date range filtering — can add later
- Content type filtering — can add later
