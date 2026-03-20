import { useState } from 'react'
import type { TimelineEvent } from '../../lib/api'
import { formatTimestamp, Lightbox, convertFileSrc } from './TimelineItem'

interface ScreenshotsTabProps {
  events: TimelineEvent[]
}

export default function ScreenshotsTab({ events }: ScreenshotsTabProps) {
  const [lightboxSrc, setLightboxSrc] = useState<string | null>(null)

  const screenshots = events.filter((e) => e.event_type === 'screenshot')

  if (screenshots.length === 0) {
    return (
      <div className="py-12 text-center text-gray-500">
        No screenshots captured.
      </div>
    )
  }

  return (
    <div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {screenshots.map((event, i) => {
          const filePath = event.content.file_path as string
          const triggerReason = event.content.trigger_reason as string | undefined
          const src = convertFileSrc(filePath)
          return (
            <div
              key={i}
              className="rounded-lg border border-gray-800 bg-gray-900 overflow-hidden cursor-pointer hover:border-gray-700 transition-colors"
              onClick={() => setLightboxSrc(src)}
            >
              <img
                src={src}
                alt={`Screenshot ${i + 1}`}
                className="w-full h-40 object-cover"
              />
              <div className="p-2 flex items-center justify-between">
                <span className="text-xs text-gray-500">
                  {formatTimestamp(event.timestamp_sec)}
                </span>
                {triggerReason ? (
                  <span className="rounded bg-gray-800 px-2 py-0.5 text-xs text-gray-400">
                    {triggerReason}
                  </span>
                ) : null}
              </div>
            </div>
          )
        })}
      </div>
      {lightboxSrc ? (
        <Lightbox src={lightboxSrc} onClose={() => setLightboxSrc(null)} />
      ) : null}
    </div>
  )
}
