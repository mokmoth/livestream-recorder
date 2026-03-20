import type { TimelineEvent } from '../../lib/api'
import TimelineItem, { formatTimestamp } from './TimelineItem'

interface TimelineTabProps {
  events: TimelineEvent[]
}

export default function TimelineTab({ events }: TimelineTabProps) {
  if (events.length === 0) {
    return (
      <div className="py-12 text-center text-gray-500">
        No timeline events.
      </div>
    )
  }

  return (
    <div className="space-y-0">
      {events.map((event, i) => (
        <div key={i} className="flex gap-4 py-3 border-b border-gray-800/50 last:border-b-0">
          <div className="w-16 flex-shrink-0 text-right text-xs text-gray-500 pt-0.5">
            {formatTimestamp(event.timestamp_sec)}
          </div>
          <div className="flex-1 min-w-0">
            <TimelineItem event={event} />
          </div>
        </div>
      ))}
    </div>
  )
}
