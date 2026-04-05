# Phase 3B: Search & Filter — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add global search across all recordings and in-timeline search within a recording, with keyword highlighting, match navigation, and click-to-jump-to-timestamp.

**Architecture:** Backend adds a `GET /recordings/search?q=keyword` endpoint that scans all session.db files. Frontend adds a search bar to RecordingHistory (global) and Timeline (in-detail). Global search results show grouped matches; clicking jumps to the detail page at the matched timestamp. In-timeline search is pure client-side with highlight and arrow navigation.

**Tech Stack:** Python FastAPI + sqlite3 (backend), React 19 + Zustand + TanStack Query (frontend)

---

## File Map

| File | Action | Responsibility |
|------|--------|---------------|
| `sidecar/api/recordings.py` | Modify | Add search endpoint |
| `sidecar/tests/test_search.py` | Create | Search API tests |
| `src/stores/sessionStore.ts` | Modify | Add `seekTo` to navigation state |
| `src/lib/api.ts` | Modify | Add search API types and function |
| `src/components/SessionDetail/TimelineItem.tsx` | Modify | Add `searchQuery` prop for text highlighting |
| `src/components/SessionDetail/Timeline.tsx` | Modify | Add search bar with match count and arrow nav |
| `src/components/SessionDetail/SessionDetail.tsx` | Modify | Handle `seekTo` from navigation on mount |
| `src/components/RecordingHistory/SearchResults.tsx` | Create | Global search result display |
| `src/components/RecordingHistory/RecordingHistory.tsx` | Modify | Add global search bar, show SearchResults |

---

### Task 1: Backend Search API

**Files:**
- Modify: `sidecar/api/recordings.py`
- Create: `sidecar/tests/test_search.py`

- [ ] **Step 1: Write failing test**

Create `sidecar/tests/test_search.py`:

```python
"""Tests for the search API."""

import os
import tempfile

import pytest
from httpx import AsyncClient, ASGITransport

from analysis.storage import ExtractionDB


@pytest.fixture
def populated_sessions():
    """Create temp session dirs with searchable data."""
    with tempfile.TemporaryDirectory() as base:
        # Session 1
        s1 = os.path.join(base, "2026-04-04_test1")
        os.makedirs(s1)
        db1 = ExtractionDB(os.path.join(s1, "session.db"))
        db1.insert_transcript(0.0, 30.0, "这个牛仔裤今天特价69元", 0.9, "local")
        db1.insert_keyframe(15.0, "/tmp/f.png", "牛仔裤 ¥69", 0.8, "cloud")
        db1.close()

        # Session 2
        s2 = os.path.join(base, "2026-04-04_test2")
        os.makedirs(s2)
        db2 = ExtractionDB(os.path.join(s2, "session.db"))
        db2.insert_transcript(0.0, 60.0, "今天讲解机器学习基础知识", 0.9, "local")
        db2.close()

        yield base


def test_search_finds_matching_transcript(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "牛仔裤")
    assert len(results) == 1
    assert results[0]["dir_name"] == "2026-04-04_test1"
    assert any(m["source"] == "transcript" for m in results[0]["matches"])


def test_search_finds_ocr_text(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "¥69")
    assert len(results) == 1
    assert any(m["source"] == "ocr" for m in results[0]["matches"])


def test_search_no_results(populated_sessions):
    from api.recordings import _search_sessions
    results = _search_sessions(populated_sessions, "不存在的词")
    assert len(results) == 0


def test_search_multiple_sessions(populated_sessions):
    from api.recordings import _search_sessions
    # "今天" appears in both sessions
    results = _search_sessions(populated_sessions, "今天")
    assert len(results) == 2
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd sidecar && python3 -m pytest tests/test_search.py -v`
Expected: FAIL — `_search_sessions` not found

- [ ] **Step 3: Implement search**

Add to `sidecar/api/recordings.py`:

```python
import sqlite3
from pathlib import Path


def _search_sessions(base_dir: str, query: str) -> list[dict]:
    """Search all session DBs for matching text. Returns grouped results."""
    base = Path(base_dir)
    if not base.exists():
        return []

    results = []
    query_lower = query.lower()

    for child in sorted(base.iterdir(), reverse=True):
        if not child.is_dir():
            continue
        db_path = child / "session.db"
        if not db_path.exists():
            continue

        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            matches = []

            # Search transcripts
            for row in conn.execute("SELECT start_time, end_time, text FROM transcripts WHERE text != ''"):
                if query_lower in row["text"].lower():
                    matches.append({
                        "source": "transcript",
                        "timestamp": row["start_time"],
                        "end_time": row["end_time"],
                        "text": row["text"],
                    })

            # Search keyframe OCR text
            for row in conn.execute("SELECT timestamp, ocr_text FROM keyframes WHERE ocr_text IS NOT NULL AND ocr_text != ''"):
                if query_lower in row["ocr_text"].lower():
                    matches.append({
                        "source": "ocr",
                        "timestamp": row["timestamp"],
                        "text": row["ocr_text"][:200],
                    })

            # Search analysis segments
            try:
                for row in conn.execute("SELECT start_time, end_time, summary, key_info FROM analysis_segments WHERE status='done'"):
                    searchable = (row["summary"] + " " + row["key_info"]).lower()
                    if query_lower in searchable:
                        matches.append({
                            "source": "analysis",
                            "timestamp": row["start_time"],
                            "end_time": row["end_time"],
                            "text": row["summary"][:200],
                        })
            except sqlite3.OperationalError:
                pass  # Table may not exist in old sessions

            conn.close()

            if matches:
                results.append({
                    "dir_name": child.name,
                    "matches": matches,
                })
        except Exception:
            continue

    return results


@router.get("/recordings/search")
async def search_recordings(q: str = "") -> dict:
    """Search across all recordings for matching text."""
    if not q.strip():
        return {"query": q, "results": []}

    from storage.file_store import get_default_base_dir
    base_dir = get_default_base_dir()
    results = _search_sessions(base_dir, q.strip())
    return {"query": q, "results": results}
```

**Important:** Place the `search_recordings` endpoint BEFORE the `/{dir_name}/detail` route in the file, otherwise FastAPI will try to match "search" as a dir_name. Actually, since the existing routes are `/recordings/{dir_name}/...` and the new one is `/recordings/search`, FastAPI matches literal paths first, so order shouldn't matter. But to be safe, place it right after the `get_recordings` endpoint.

- [ ] **Step 4: Run tests**

Run: `cd sidecar && python3 -m pytest tests/test_search.py -v`
Expected: All 4 PASS

- [ ] **Step 5: Commit**

```bash
git add sidecar/api/recordings.py sidecar/tests/test_search.py
git commit -m "feat(phase3b): backend search API across all recordings"
```

---

### Task 2: Navigation State + Search API Function

**Files:**
- Modify: `src/stores/sessionStore.ts`
- Modify: `src/lib/api.ts`

- [ ] **Step 1: Update navigation state to include seekTo**

In `src/stores/sessionStore.ts`, change the `currentView` type:

```typescript
  currentView: 'main' | { type: 'session-detail'; dirName: string; seekTo?: number }
  navigateTo: (view: 'main' | { type: 'session-detail'; dirName: string; seekTo?: number }) => void
```

- [ ] **Step 2: Add search types and API function**

In `src/lib/api.ts`, add:

```typescript
export interface SearchMatch {
  source: string  // 'transcript' | 'ocr' | 'analysis'
  timestamp: number
  end_time?: number
  text: string
}

export interface SearchResultGroup {
  dir_name: string
  matches: SearchMatch[]
}

export interface SearchResponse {
  query: string
  results: SearchResultGroup[]
}

export async function searchRecordings(query: string): Promise<SearchResponse> {
  const response = await fetch(
    `${SIDECAR_URL}/recordings/search?q=${encodeURIComponent(query)}`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<SearchResponse>(response)
}
```

- [ ] **Step 3: Verify TypeScript**

Run: `npx tsc --noEmit`

- [ ] **Step 4: Commit**

```bash
git add src/stores/sessionStore.ts src/lib/api.ts
git commit -m "feat(phase3b): search API types and seekTo navigation state"
```

---

### Task 3: In-Timeline Search with Highlighting

**Files:**
- Modify: `src/components/SessionDetail/TimelineItem.tsx`
- Modify: `src/components/SessionDetail/Timeline.tsx`
- Modify: `src/components/SessionDetail/SessionDetail.tsx`

- [ ] **Step 1: Add text highlighting to TimelineItem**

In `src/components/SessionDetail/TimelineItem.tsx`, add a `searchQuery` prop and a highlight helper:

Add `searchQuery?: string` to `TimelineItemProps`.

Add a helper function at the top of the file:

```typescript
function HighlightText({ text, query }: { text: string; query?: string }) {
  if (!query || !text) return <>{text}</>
  const lowerText = text.toLowerCase()
  const lowerQuery = query.toLowerCase()
  const parts: Array<{ text: string; highlight: boolean }> = []
  let lastIndex = 0
  let index = lowerText.indexOf(lowerQuery, lastIndex)
  while (index !== -1) {
    if (index > lastIndex) {
      parts.push({ text: text.slice(lastIndex, index), highlight: false })
    }
    parts.push({ text: text.slice(index, index + query.length), highlight: true })
    lastIndex = index + query.length
    index = lowerText.indexOf(lowerQuery, lastIndex)
  }
  if (lastIndex < text.length) {
    parts.push({ text: text.slice(lastIndex), highlight: false })
  }
  return (
    <>
      {parts.map((p, i) =>
        p.highlight ? (
          <mark key={i} className="bg-yellow-500/40 text-yellow-100 rounded px-0.5">{p.text}</mark>
        ) : (
          <span key={i}>{p.text}</span>
        )
      )}
    </>
  )
}
```

Then replace all rendered text (transcript text, OCR text, analysis summary) with `<HighlightText text={...} query={searchQuery} />`.

- [ ] **Step 2: Add search bar to Timeline**

In `src/components/SessionDetail/Timeline.tsx`, add a search input at the top, a `searchQuery` state, pass it to each TimelineItem, compute match count and current match index, and add up/down navigation buttons.

Add `searchQuery` state and match logic:
```typescript
const [searchQuery, setSearchQuery] = useState('')
const [currentMatchIndex, setCurrentMatchIndex] = useState(0)

// Find which entries contain the search query
const matchIndices = useMemo(() => {
  if (!searchQuery) return []
  const q = searchQuery.toLowerCase()
  return entries.reduce<number[]>((acc, entry, i) => {
    const text = getEntryText(entry).toLowerCase()
    if (text.includes(q)) acc.push(i)
    return acc
  }, [])
}, [entries, searchQuery])
```

Add a helper to extract searchable text from an entry:
```typescript
function getEntryText(entry: TimelineEntry): string {
  if (entry.type === 'transcript') return entry.text
  if (entry.type === 'keyframe') return entry.ocrText || ''
  if (entry.type === 'analysis') return entry.summary + ' ' + entry.keyInfo.map(k => k.content).join(' ')
  return ''
}
```

Render search bar above timeline entries:
```tsx
<div className="flex items-center gap-2 px-4 pt-3 pb-1">
  <input
    type="text"
    placeholder="搜索时间线..."
    value={searchQuery}
    onChange={(e) => { setSearchQuery(e.target.value); setCurrentMatchIndex(0) }}
    className="flex-1 px-3 py-1.5 text-sm bg-gray-800 text-gray-100 rounded-md border border-gray-700 placeholder-gray-500 focus:outline-none focus:border-blue-500"
  />
  {searchQuery && matchIndices.length > 0 && (
    <>
      <span className="text-xs text-gray-400">{currentMatchIndex + 1}/{matchIndices.length}</span>
      <button onClick={() => { const prev = (currentMatchIndex - 1 + matchIndices.length) % matchIndices.length; setCurrentMatchIndex(prev) }} className="px-1.5 py-0.5 text-xs bg-gray-700 text-gray-300 rounded">↑</button>
      <button onClick={() => { const next = (currentMatchIndex + 1) % matchIndices.length; setCurrentMatchIndex(next) }} className="px-1.5 py-0.5 text-xs bg-gray-700 text-gray-300 rounded">↓</button>
    </>
  )}
  {searchQuery && matchIndices.length === 0 && (
    <span className="text-xs text-gray-500">无匹配</span>
  )}
  {searchQuery && (
    <button onClick={() => setSearchQuery('')} className="text-xs text-gray-500 hover:text-gray-300">清除</button>
  )}
</div>
```

Auto-scroll to current match when navigating:
```typescript
useEffect(() => {
  if (matchIndices.length > 0 && containerRef.current) {
    const targetIdx = matchIndices[currentMatchIndex]
    const items = containerRef.current.querySelectorAll('[data-timeline-item]')
    items[targetIdx]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    // Also seek video to match time
    onSeek(entries[targetIdx].timestamp)
  }
}, [currentMatchIndex, matchIndices])
```

Pass `searchQuery` to each TimelineItem.

- [ ] **Step 3: Handle seekTo in SessionDetail**

In `src/components/SessionDetail/SessionDetail.tsx`, read `seekTo` from the navigation state and apply it on mount:

```typescript
export default function SessionDetail({ dirName, seekTo }: { dirName: string; seekTo?: number }) {
```

Add a `useEffect` to seek on mount:
```typescript
useEffect(() => {
  if (seekTo != null && playerRef.current) {
    playerRef.current.seekTo(seekTo)
  }
}, [seekTo, detail]) // Wait for detail to load before seeking
```

Update `App.tsx` to pass `seekTo`:
```typescript
if (typeof currentView === 'object' && currentView.type === 'session-detail') {
    return <SessionDetail dirName={currentView.dirName} seekTo={currentView.seekTo} />
}
```

- [ ] **Step 4: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`

- [ ] **Step 5: Commit**

```bash
git add src/components/SessionDetail/ src/App.tsx
git commit -m "feat(phase3b): in-timeline search with highlighting and match navigation"
```

---

### Task 4: Global Search UI

**Files:**
- Create: `src/components/RecordingHistory/SearchResults.tsx`
- Modify: `src/components/RecordingHistory/RecordingHistory.tsx`

- [ ] **Step 1: Create SearchResults component**

Create `src/components/RecordingHistory/SearchResults.tsx`:

```typescript
import { useSessionStore } from '../../stores/sessionStore'
import type { SearchResultGroup } from '../../lib/api'

function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
}

const SOURCE_LABELS: Record<string, string> = {
  transcript: '语音',
  ocr: '画面',
  analysis: '分析',
}

function HighlightSnippet({ text, query }: { text: string; query: string }) {
  const maxLen = 100
  const lowerText = text.toLowerCase()
  const lowerQuery = query.toLowerCase()
  const idx = lowerText.indexOf(lowerQuery)
  if (idx === -1) return <span className="text-gray-400">{text.slice(0, maxLen)}</span>

  // Show context around match
  const start = Math.max(0, idx - 30)
  const end = Math.min(text.length, idx + query.length + 50)
  const before = (start > 0 ? '...' : '') + text.slice(start, idx)
  const match = text.slice(idx, idx + query.length)
  const after = text.slice(idx + query.length, end) + (end < text.length ? '...' : '')

  return (
    <span className="text-gray-400">
      {before}
      <mark className="bg-yellow-500/40 text-yellow-100 rounded px-0.5">{match}</mark>
      {after}
    </span>
  )
}

interface SearchResultsProps {
  results: SearchResultGroup[]
  query: string
}

export default function SearchResults({ results, query }: SearchResultsProps) {
  const navigateTo = useSessionStore((s) => s.navigateTo)

  if (results.length === 0) {
    return <p className="text-sm text-gray-500 py-2">未找到匹配结果</p>
  }

  return (
    <div className="flex flex-col gap-3">
      {results.map((group) => (
        <div key={group.dir_name} className="rounded-lg bg-gray-800/30 p-3">
          <p className="text-sm text-gray-300 font-medium mb-1">
            {group.dir_name}
            <span className="ml-2 text-xs text-gray-500">{group.matches.length} 处匹配</span>
          </p>
          <div className="flex flex-col gap-1">
            {group.matches.slice(0, 10).map((match, i) => (
              <button
                key={i}
                onClick={() => navigateTo({
                  type: 'session-detail',
                  dirName: group.dir_name,
                  seekTo: match.timestamp,
                })}
                className="flex items-start gap-2 text-left px-2 py-1 rounded hover:bg-gray-700/50 transition-colors"
              >
                <span className="text-xs text-gray-500 font-mono shrink-0 mt-0.5">
                  {formatTime(match.timestamp)}
                </span>
                <span className="text-xs text-purple-400 shrink-0 mt-0.5">
                  [{SOURCE_LABELS[match.source] || match.source}]
                </span>
                <span className="text-xs">
                  <HighlightSnippet text={match.text} query={query} />
                </span>
              </button>
            ))}
            {group.matches.length > 10 && (
              <p className="text-xs text-gray-500 px-2">...还有 {group.matches.length - 10} 处匹配</p>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
```

- [ ] **Step 2: Add global search bar to RecordingHistory**

In `src/components/RecordingHistory/RecordingHistory.tsx`:

Add imports:
```typescript
import { searchRecordings } from '../../lib/api'
import SearchResults from './SearchResults'
import type { SearchResponse } from '../../lib/api'
```

Add search state inside RecordingHistory component:
```typescript
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null)
  const [isSearching, setIsSearching] = useState(false)

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      setSearchResults(null)
      return
    }
    setIsSearching(true)
    try {
      const results = await searchRecordings(searchQuery.trim())
      setSearchResults(results)
    } catch (e) {
      console.error('Search failed:', e)
    } finally {
      setIsSearching(false)
    }
  }
```

Add search bar UI after the h2 header and before the recording list:
```tsx
      {/* Search bar */}
      <div className="flex gap-2 mb-3">
        <input
          type="text"
          placeholder="搜索所有录制内容..."
          value={searchQuery}
          onChange={(e) => { setSearchQuery(e.target.value); if (!e.target.value) setSearchResults(null) }}
          onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
          className="flex-1 px-3 py-1.5 text-sm bg-gray-800 text-gray-100 rounded-md border border-gray-700 placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
        <button
          onClick={handleSearch}
          disabled={isSearching}
          className="px-3 py-1.5 text-sm bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors"
        >
          {isSearching ? '搜索中...' : '搜索'}
        </button>
      </div>

      {/* Search results (replace recording list when active) */}
      {searchResults && (
        <SearchResults results={searchResults.results} query={searchResults.query} />
      )}
```

When search results are active, hide the normal recording list. Wrap the existing recordings list in:
```tsx
      {!searchResults && recordings && recordings.length > 0 && (
        ...existing recording list...
      )}
```

- [ ] **Step 3: Verify TypeScript + tests**

Run: `npx tsc --noEmit && npx vitest run`

- [ ] **Step 4: Commit**

```bash
git add src/components/RecordingHistory/SearchResults.tsx src/components/RecordingHistory/RecordingHistory.tsx
git commit -m "feat(phase3b): global search with grouped results and click-to-jump"
```

---

### Task 5: Integration Test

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
1. Main page: type "牛仔裤" in search bar → results appear grouped by recording
2. Click a result → jumps to detail page at the matching timestamp
3. Detail page: type keyword in timeline search → matches highlighted, count shown
4. Use ↑/↓ arrows to navigate between matches
5. Clear search → highlights removed
6. "返回" button → back to main page with search results preserved

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat(phase3b): search and filter complete"
```
