import { useState, useEffect, useCallback } from 'react'
import { undoAutoStop } from '../../lib/api'

interface StreamEndNoticeProps {
  sessionId: string
  slotId: string
  onUndo: () => void
}

const UNDO_WINDOW_SECONDS = 10

export default function StreamEndNotice({
  sessionId,
  slotId,
  onUndo,
}: StreamEndNoticeProps) {
  const [countdown, setCountdown] = useState(UNDO_WINDOW_SECONDS)
  const [isUndoing, setIsUndoing] = useState(false)
  const [undoError, setUndoError] = useState<string | null>(null)

  const isExpired = countdown <= 0

  useEffect(() => {
    if (isExpired) return

    const timer = setInterval(() => {
      setCountdown((prev) => {
        const next = prev - 1
        return next < 0 ? 0 : next
      })
    }, 1000)

    return () => clearInterval(timer)
  }, [isExpired])

  const handleUndo = useCallback(async () => {
    if (isUndoing || isExpired) return

    setIsUndoing(true)
    setUndoError(null)

    try {
      await undoAutoStop(sessionId)
      onUndo()
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err)
      setUndoError(message)
      setIsUndoing(false)
    }
  }, [sessionId, isUndoing, isExpired, onUndo])

  return (
    <div
      className="mt-4 rounded-lg border border-amber-700 bg-amber-900/30 p-4"
      data-testid={`stream-end-notice-${slotId}`}
    >
      {isExpired ? (
        <div className="text-sm text-gray-300">
          <p className="font-medium">
            录制已完成，正在处理中...
          </p>
        </div>
      ) : (
        <div className="flex items-center justify-between">
          <div className="text-sm text-amber-200">
            <p className="font-medium">
              直播已结束 -- 已自动停止录制
            </p>
          </div>
          <button
            type="button"
            onClick={handleUndo}
            disabled={isUndoing}
            className="rounded-md bg-amber-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-amber-500 disabled:opacity-50 transition-colors"
          >
            {isUndoing ? '恢复中...' : `撤销 (${countdown}s)`}
          </button>
        </div>
      )}

      {undoError && (
        <p className="mt-2 text-xs text-red-400">{undoError}</p>
      )}
    </div>
  )
}
