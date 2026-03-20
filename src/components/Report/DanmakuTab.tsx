import type { TimelineEvent } from '../../lib/api'
import { formatTimestamp } from './TimelineItem'

interface DanmakuTabProps {
  events: TimelineEvent[]
}

interface DanmakuEntry {
  timestamp_sec: number
  text: string
}

function extractDanmakuEntries(events: TimelineEvent[]): DanmakuEntry[] {
  const entries: DanmakuEntry[] = []

  for (const event of events) {
    if (event.event_type === 'danmaku') {
      entries.push({
        timestamp_sec: event.content.timestamp_sec as number,
        text: event.content.text as string,
      })
    } else if (event.event_type === 'danmaku_group') {
      const samples = event.content.samples as string[]
      const windowStart = event.content.window_start as number
      for (const text of samples) {
        entries.push({
          timestamp_sec: windowStart,
          text,
        })
      }
    }
  }

  return entries
}

export default function DanmakuTab({ events }: DanmakuTabProps) {
  const entries = extractDanmakuEntries(events)

  if (entries.length === 0) {
    return (
      <div className="py-12 text-center text-gray-500">
        No danmaku messages.
      </div>
    )
  }

  return (
    <div className="space-y-0 max-h-[70vh] overflow-y-auto">
      {entries.map((entry, i) => (
        <div
          key={i}
          className="flex gap-4 py-2 border-b border-gray-800/30 last:border-b-0"
        >
          <span className="w-16 flex-shrink-0 text-right text-xs text-gray-500">
            {formatTimestamp(entry.timestamp_sec)}
          </span>
          <span className="text-sm text-gray-300">{entry.text}</span>
        </div>
      ))}
    </div>
  )
}
