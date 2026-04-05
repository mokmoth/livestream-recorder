import { useQuery } from '@tanstack/react-query'
import { useSessionStore } from '../../stores/sessionStore'
import { useSessionStatus } from '../../hooks/useSessionStatus'
import { fetchInterrupted, dismissInterrupted } from '../../lib/api'
import StatusBadge from './StatusBadge'
import CaptureControls from './CaptureControls'
import StatsStrip from './StatsStrip'

type SessionState = 'idle' | 'recording' | 'stopping' | 'error'

export default function StreamPanel() {
  const { region, sessionId } = useSessionStore()
  const { data: statusData } = useSessionStatus(sessionId)

  const status: SessionState = statusData?.state ?? 'idle'
  const isRecording = status === 'recording'

  const { data: interrupted, refetch: refetchInterrupted } = useQuery({
    queryKey: ['interrupted'],
    queryFn: fetchInterrupted,
    retry: 1,
    staleTime: 30000,
  })

  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900 p-6 shadow-lg">
      {/* Recovery banner */}
      {interrupted && interrupted.length > 0 && (
        <div className="mb-4 p-3 bg-yellow-900/30 border border-yellow-700 rounded-lg flex items-center justify-between">
          <span className="text-sm text-yellow-300">
            检测到中断的录制 ({interrupted[0].dir_name}, 已录制 {interrupted[0].segments_recorded} 个片段)
          </span>
          <button
            onClick={async () => {
              await dismissInterrupted(interrupted[0].dir_name)
              refetchInterrupted()
            }}
            className="px-3 py-1 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
          >
            忽略
          </button>
        </div>
      )}

      {/* Header row */}
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold text-gray-100">录制控制</h2>
        <StatusBadge status={status} />
      </div>

      {/* Selected region info */}
      {region && (
        <p className="text-xs text-gray-400 mb-3">
          区域: {region.width}x{region.height} (偏移 {region.x}, {region.y})
        </p>
      )}

      {/* Capture controls */}
      <CaptureControls isRecording={isRecording} />

      {/* Stats strip — only visible during recording */}
      {isRecording && statusData && (
        <div className="mt-4">
          <StatsStrip
            duration={statusData.duration_seconds}
            fileSize={statusData.file_size_bytes}
            cpuPercent={statusData.cpu_percent}
          />
        </div>
      )}

      {/* Error message from status */}
      {status === 'error' && statusData?.error_message && (
        <p className="mt-3 text-xs text-red-400">{statusData.error_message}</p>
      )}
    </div>
  )
}
