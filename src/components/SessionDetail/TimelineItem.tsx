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
  searchQuery?: string
}

function HighlightText({ text, query }: { text: string; query?: string }) {
  if (!query || !text) return <>{text}</>
  const lowerText = text.toLowerCase()
  const lowerQuery = query.toLowerCase()
  const parts: Array<{ text: string; highlight: boolean }> = []
  let lastIndex = 0
  let index = lowerText.indexOf(lowerQuery, lastIndex)
  while (index !== -1) {
    if (index > lastIndex) parts.push({ text: text.slice(lastIndex, index), highlight: false })
    parts.push({ text: text.slice(index, index + query.length), highlight: true })
    lastIndex = index + query.length
    index = lowerText.indexOf(lowerQuery, lastIndex)
  }
  if (lastIndex < text.length) parts.push({ text: text.slice(lastIndex), highlight: false })
  return <>{parts.map((p, i) => p.highlight ? <mark key={i} className="bg-yellow-500/40 text-yellow-100 rounded px-0.5">{p.text}</mark> : <span key={i}>{p.text}</span>)}</>
}

export default function TimelineItem({ entry, isActive, onSeek, searchQuery }: TimelineItemProps) {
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
        <p className="text-sm text-gray-200 mt-0.5"><HighlightText text={entry.text} query={searchQuery} /></p>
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
            <p className="text-xs text-gray-500 mt-1 whitespace-pre-wrap"><HighlightText text={entry.ocrText} query={searchQuery} /></p>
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
      <div className="pl-3 py-2 border-l-2 border-l-purple-500 bg-purple-900/10 rounded-r-md">
        <button
          onClick={() => onSeek(entry.timestamp)}
          className="text-xs text-purple-400 hover:text-purple-300 font-mono"
        >
          {formatTime(entry.timestamp)} - {formatTime(entry.endTime)} [AI 分析]
        </button>
        <p className="text-sm text-gray-200 mt-1"><HighlightText text={entry.summary} query={searchQuery} /></p>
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
