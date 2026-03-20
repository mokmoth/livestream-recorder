import { useCallback } from 'react'
import type { SessionSummaryInfo } from '../../lib/api'

function formatDuration(seconds: number | null): string {
  if (seconds === null) return '--:--:--'
  const h = Math.floor(seconds / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  const s = Math.floor(seconds % 60)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function statusBadge(status: string) {
  const map: Record<string, { label: string; cls: string }> = {
    complete: { label: 'Summary', cls: 'bg-green-900/50 text-green-400' },
    processing: { label: 'Processing', cls: 'bg-yellow-900/50 text-yellow-400' },
    error: { label: 'Error', cls: 'bg-red-900/50 text-red-400' },
  }
  const badge = map[status]
  if (!badge) return null
  return (
    <span className={`inline-block rounded px-2 py-0.5 text-xs ${badge.cls}`}>
      {badge.label}
    </span>
  )
}

interface SessionCardProps {
  session: SessionSummaryInfo
  thumbnailSrc: string | null
  onDelete: () => void
}

export default function SessionCard({
  session,
  thumbnailSrc,
  onDelete,
}: SessionCardProps) {
  const handleClick = useCallback(() => {
    window.location.href = `/history/${encodeURIComponent(session.dir_name)}`
  }, [session.dir_name])

  const handleDeleteClick = useCallback(
    (e: React.MouseEvent) => {
      e.stopPropagation()
      onDelete()
    },
    [onDelete]
  )

  return (
    <div
      data-testid="session-card"
      onClick={handleClick}
      className="relative cursor-pointer rounded-lg border border-gray-800 bg-gray-900 overflow-hidden hover:border-gray-700 transition-colors"
    >
      {/* Thumbnail */}
      <div className="h-36 bg-gray-800 flex items-center justify-center overflow-hidden">
        {thumbnailSrc ? (
          <img
            src={thumbnailSrc}
            alt={session.alias || session.date}
            className="w-full h-full object-cover"
          />
        ) : (
          <span className="text-gray-600 text-sm">No preview</span>
        )}
      </div>

      {/* Delete button */}
      <button
        data-testid="delete-btn"
        onClick={handleDeleteClick}
        className="absolute top-2 right-2 rounded-full bg-gray-900/80 p-1.5 text-gray-400 hover:text-red-400 hover:bg-gray-900"
        aria-label="Delete session"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 20 20"
          fill="currentColor"
          className="w-4 h-4"
        >
          <path
            fillRule="evenodd"
            d="M8.75 1A2.75 2.75 0 006 3.75v.443c-.795.077-1.584.176-2.365.298a.75.75 0 10.23 1.482l.149-.022.841 10.518A2.75 2.75 0 007.596 19h4.807a2.75 2.75 0 002.742-2.53l.841-10.519.149.023a.75.75 0 00.23-1.482A41.03 41.03 0 0014 4.193V3.75A2.75 2.75 0 0011.25 1h-2.5zM10 4c.84 0 1.673.025 2.5.075V3.75c0-.69-.56-1.25-1.25-1.25h-2.5c-.69 0-1.25.56-1.25 1.25v.325C8.327 4.025 9.16 4 10 4zM8.58 7.72a.75.75 0 00-1.5.06l.3 7.5a.75.75 0 101.5-.06l-.3-7.5zm4.34.06a.75.75 0 10-1.5-.06l-.3 7.5a.75.75 0 101.5.06l.3-7.5z"
            clipRule="evenodd"
          />
        </svg>
      </button>

      {/* Content */}
      <div className="p-3 space-y-2">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-medium text-gray-100 truncate">
            {session.alias || `${session.date} ${session.start_time}`}
          </h3>
          {statusBadge(session.summary_status)}
        </div>

        <div className="flex items-center gap-2 text-xs text-gray-400">
          <span>{session.date}</span>
          <span className="text-gray-600">|</span>
          <span>{formatDuration(session.duration_seconds)}</span>
        </div>

        {/* Stats row */}
        <div className="flex items-center gap-4 text-xs text-gray-500">
          <span title="Transcript segments">{session.transcript_count}</span>
          <span title="Screenshots">{session.screenshot_count}</span>
          <span title="Danmaku">{session.danmaku_count}</span>
        </div>
      </div>
    </div>
  )
}
