import { useState, useCallback } from 'react'
import type { TimelineEvent } from '../../lib/api'

function formatTimestamp(seconds: number): string {
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  if (h > 0) {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function convertFileSrc(path: string): string {
  try {
    // Check for Tauri runtime via global
    if ('__TAURI_INTERNALS__' in window) {
      return `asset://localhost/${encodeURIComponent(path)}`
    }
  } catch {
    // fallback
  }
  return `asset://${path}`
}

// Icons as inline SVG
function MicrophoneIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-4 h-4 text-blue-400">
      <path d="M7 4a3 3 0 016 0v6a3 3 0 11-6 0V4z" />
      <path d="M5.5 9.643a.75.75 0 00-1.5 0V10c0 3.06 2.29 5.585 5.25 5.954V17.5h-1.5a.75.75 0 000 1.5h4.5a.75.75 0 000-1.5h-1.5v-1.546A6.001 6.001 0 0016 10v-.357a.75.75 0 00-1.5 0V10a4.5 4.5 0 01-9 0v-.357z" />
    </svg>
  )
}

function CameraIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-4 h-4 text-green-400">
      <path fillRule="evenodd" d="M1 8a2 2 0 012-2h.93a2 2 0 001.664-.89l.812-1.22A2 2 0 018.07 3h3.86a2 2 0 011.664.89l.812 1.22A2 2 0 0016.07 6H17a2 2 0 012 2v7a2 2 0 01-2 2H3a2 2 0 01-2-2V8zm13.5 3a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0zM10 14a3 3 0 100-6 3 3 0 000 6z" clipRule="evenodd" />
    </svg>
  )
}

function ChatIcon() {
  return (
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="currentColor" className="w-4 h-4 text-purple-400">
      <path fillRule="evenodd" d="M10 2c-2.236 0-4.43.18-6.57.524C1.993 2.755 1 4.014 1 5.426v5.148c0 1.413.993 2.67 2.43 2.902.848.137 1.705.248 2.57.331v3.443a.75.75 0 001.28.53l3.58-3.579a.783.783 0 01.534-.22 49.043 49.043 0 004.78-.277c.14-.023.277-.05.413-.08C17.007 13.472 18 12.215 18 10.802V5.426c0-1.413-.993-2.67-2.43-2.902A41.289 41.289 0 0010 2z" clipRule="evenodd" />
    </svg>
  )
}

function Lightbox({ src, onClose }: { src: string; onClose: () => void }) {
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/80"
      onClick={onClose}
    >
      <button
        onClick={onClose}
        className="absolute top-4 right-4 text-white text-2xl hover:text-gray-300"
      >
        &times;
      </button>
      <img
        src={src}
        alt="Full resolution"
        className="max-w-[90vw] max-h-[90vh] object-contain"
        onClick={(e) => e.stopPropagation()}
      />
    </div>
  )
}

interface TimelineItemProps {
  event: TimelineEvent
}

export default function TimelineItem({ event }: TimelineItemProps) {
  const [expanded, setExpanded] = useState(false)
  const [lightboxSrc, setLightboxSrc] = useState<string | null>(null)

  const toggleExpand = useCallback(() => {
    setExpanded((prev) => !prev)
  }, [])

  const content = event.content

  switch (event.event_type) {
    case 'transcript':
      return (
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex-shrink-0">
            <MicrophoneIcon />
          </div>
          <div className="text-sm text-gray-200">
            {content.text as string}
          </div>
          {lightboxSrc ? <Lightbox src={lightboxSrc} onClose={() => setLightboxSrc(null)} /> : null}
        </div>
      )

    case 'screenshot': {
      const filePath = content.file_path as string
      const triggerReason = content.trigger_reason as string
      const src = convertFileSrc(filePath)
      return (
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex-shrink-0">
            <CameraIcon />
          </div>
          <div>
            <img
              src={src}
              alt="Screenshot"
              className="w-[200px] rounded cursor-pointer hover:opacity-80"
              onClick={() => setLightboxSrc(src)}
            />
            {triggerReason ? (
              <span className="mt-1 inline-block rounded bg-gray-800 px-2 py-0.5 text-xs text-gray-400">
                {triggerReason}
              </span>
            ) : null}
          </div>
          {lightboxSrc ? <Lightbox src={lightboxSrc} onClose={() => setLightboxSrc(null)} /> : null}
        </div>
      )
    }

    case 'danmaku':
      return (
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex-shrink-0">
            <ChatIcon />
          </div>
          <div className="text-sm text-gray-300">
            {content.text as string}
          </div>
        </div>
      )

    case 'danmaku_group': {
      const count = content.count as number
      const samples = content.samples as string[]
      return (
        <div className="flex items-start gap-3">
          <div className="mt-0.5 flex-shrink-0 relative">
            <ChatIcon />
            <span className="absolute -top-1 -right-2 rounded-full bg-purple-600 px-1 text-[10px] text-white">
              {count}
            </span>
          </div>
          <div>
            <button
              onClick={toggleExpand}
              className="text-sm text-purple-400 hover:text-purple-300"
            >
              {expanded
                ? 'Collapse'
                : `${count} danmaku messages (click to expand)`}
            </button>
            {expanded ? (
              <ul className="mt-2 space-y-1 border-l border-gray-700 pl-3">
                {samples.map((text, i) => (
                  <li key={i} className="text-xs text-gray-400">
                    {text}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        </div>
      )
    }

    default:
      return null
  }
}

export { formatTimestamp, Lightbox, convertFileSrc }
