import { useRef, useEffect, useMemo, useState } from 'react'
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

function getEntryText(entry: TimelineEntry): string {
  if (entry.type === 'transcript') return entry.text
  if (entry.type === 'keyframe') return entry.ocrText || ''
  if (entry.type === 'analysis') return entry.summary + ' ' + entry.keyInfo.map(k => k.content).join(' ')
  return ''
}

export default function Timeline({ detail, currentTime, onSeek }: TimelineProps) {
  const entries = useMemo(() => buildTimeline(detail), [detail])
  const containerRef = useRef<HTMLDivElement>(null)
  const activeIndexRef = useRef(-1)
  const [searchQuery, setSearchQuery] = useState('')
  const [currentMatchIndex, setCurrentMatchIndex] = useState(0)

  const activeIndex = entries.findIndex((e, i) => {
    const next = entries[i + 1]
    const end = 'endTime' in e ? (e as { endTime: number }).endTime : (next?.timestamp ?? Infinity)
    return currentTime >= e.timestamp && currentTime < end
  })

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

  const matchIndices = useMemo(() => {
    if (!searchQuery) return []
    const lowerQuery = searchQuery.toLowerCase()
    return entries.reduce<number[]>((acc, entry, i) => {
      if (getEntryText(entry).toLowerCase().includes(lowerQuery)) acc.push(i)
      return acc
    }, [])
  }, [entries, searchQuery])

  useEffect(() => {
    setCurrentMatchIndex(0)
  }, [searchQuery])

  useEffect(() => {
    if (matchIndices.length === 0) return
    const targetIndex = matchIndices[currentMatchIndex]
    if (targetIndex == null) return
    const container = containerRef.current
    if (container) {
      const items = container.querySelectorAll('[data-timeline-item]')
      items[targetIndex]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
    onSeek(entries[targetIndex].timestamp)
  }, [currentMatchIndex, matchIndices])

  if (entries.length === 0) {
    return <p className="text-sm text-gray-500 p-4">暂无提取数据</p>
  }

  return (
    <div className="flex flex-col">
      <div className="px-4 pt-3 pb-2 flex items-center gap-2">
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="在时间线中搜索..."
          className="flex-1 bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 placeholder-gray-500 focus:outline-none focus:border-gray-500"
        />
        {searchQuery && (
          <>
            <span className="text-xs text-gray-500 shrink-0">
              {matchIndices.length > 0 ? `${currentMatchIndex + 1}/${matchIndices.length}` : '无匹配'}
            </span>
            <button
              onClick={() => setCurrentMatchIndex(i => (i - 1 + matchIndices.length) % matchIndices.length)}
              disabled={matchIndices.length === 0}
              className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded disabled:opacity-40"
            >
              ↑
            </button>
            <button
              onClick={() => setCurrentMatchIndex(i => (i + 1) % matchIndices.length)}
              disabled={matchIndices.length === 0}
              className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded disabled:opacity-40"
            >
              ↓
            </button>
            <button
              onClick={() => setSearchQuery('')}
              className="px-2 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded"
            >
              ✕
            </button>
          </>
        )}
      </div>

      <div ref={containerRef} className="overflow-y-auto flex flex-col gap-1 px-4 pb-4" style={{ maxHeight: '40vh' }}>
        {detail.analysis_meta?.full_summary && (
          <div className="mb-3 p-3 bg-gray-800/50 rounded-lg border border-gray-700">
            <p className="text-xs text-gray-500 mb-1">AI 总体摘要</p>
            <p className="text-sm text-gray-200">{detail.analysis_meta.full_summary}</p>
          </div>
        )}

        {entries.map((entry, i) => (
          <div key={`${entry.type}-${i}`} data-timeline-item>
            <TimelineItem entry={entry} isActive={i === activeIndex} onSeek={onSeek} searchQuery={searchQuery || undefined} />
          </div>
        ))}
      </div>
    </div>
  )
}
