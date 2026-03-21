import { useState, useCallback } from 'react'
import { useMultiSessionStore } from '../../stores/multiSessionStore'
import { useSessionStatus } from '../../hooks/useSessionStatus'
import { useAiStats } from '../../hooks/useAiStats'
import StatusBadge from './StatusBadge'
import CaptureControls from './CaptureControls'
import StatsStrip from './StatsStrip'
import StreamEndNotice from './StreamEndNotice'

type SessionState = 'idle' | 'recording' | 'processing' | 'error'

interface StreamPanelProps {
  slotId: string
}

export default function StreamPanel({ slotId }: StreamPanelProps) {
  const slot = useMultiSessionStore((state) =>
    state.slots.find((s) => s.slotId === slotId)
  )
  const setLabel = useMultiSessionStore((state) => state.setLabel)

  const [isEditingLabel, setIsEditingLabel] = useState(false)
  const [editValue, setEditValue] = useState('')

  const sessionId = slot?.sessionId ?? null
  const region = slot?.region ?? null
  const label = slot?.label ?? ''

  const { data: statusData } = useSessionStatus(sessionId)
  const { data: aiStats } = useAiStats(sessionId)

  const status: SessionState = statusData?.state ?? 'idle'
  const isRecording = status === 'recording'
  const isAutoStopped = statusData?.auto_stopped === true && status === 'idle'

  const handleUndoAutoStop = useCallback(() => {
    // Session resumed — polling will pick up the new recording state automatically
  }, [])

  const handleLabelClick = useCallback(() => {
    setEditValue(label)
    setIsEditingLabel(true)
  }, [label])

  const handleLabelSave = useCallback(() => {
    const trimmed = editValue.trim()
    if (trimmed && trimmed !== label) {
      setLabel(slotId, trimmed)
    }
    setIsEditingLabel(false)
  }, [editValue, label, slotId, setLabel])

  const handleLabelKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (e.key === 'Enter') {
        handleLabelSave()
      } else if (e.key === 'Escape') {
        setIsEditingLabel(false)
      }
    },
    [handleLabelSave]
  )

  if (!slot) return null

  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900 p-6 shadow-lg">
      {/* Header row */}
      <div className="flex items-center justify-between mb-4">
        {isEditingLabel ? (
          <input
            type="text"
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onBlur={handleLabelSave}
            onKeyDown={handleLabelKeyDown}
            autoFocus
            className="text-base font-semibold text-gray-100 bg-gray-800 border border-gray-600 rounded px-2 py-0.5 focus:outline-none focus:border-blue-500"
          />
        ) : (
          <h2
            className="text-base font-semibold text-gray-100 cursor-pointer hover:text-blue-400 transition-colors"
            onClick={handleLabelClick}
            title="点击编辑名称"
          >
            {label}
          </h2>
        )}
        <StatusBadge status={status} />
      </div>

      {/* Selected region info */}
      {region && (
        <p className="text-xs text-gray-400 mb-3">
          区域: {region.width}x{region.height} (偏移 {region.x}, {region.y})
        </p>
      )}

      {/* Capture controls */}
      <CaptureControls slotId={slotId} isRecording={isRecording} />

      {/* Stats strip — only visible during recording */}
      {isRecording && statusData && (
        <div className="mt-4">
          <StatsStrip
            duration={statusData.duration_seconds}
            fileSize={statusData.file_size_bytes}
            cpuPercent={statusData.cpu_percent}
            screenshotCount={aiStats?.screenshot_count}
            danmakuCount={aiStats?.danmaku_count}
            sttStatus={aiStats?.stt_status}
          />
        </div>
      )}

      {/* Stream-end auto-stop notification with undo countdown */}
      {isAutoStopped && sessionId && (
        <StreamEndNotice
          sessionId={sessionId}
          slotId={slotId}
          onUndo={handleUndoAutoStop}
        />
      )}

      {/* Error message from status */}
      {status === 'error' && statusData?.error_message && (
        <p className="mt-3 text-xs text-red-400">{statusData.error_message}</p>
      )}
    </div>
  )
}
