import { useSessionStore } from '../../stores/sessionStore'
import { useSessionStatus } from '../../hooks/useSessionStatus'
import { useAiStats } from '../../hooks/useAiStats'
import StatusBadge from './StatusBadge'
import CaptureControls from './CaptureControls'
import StatsStrip from './StatsStrip'

type SessionState = 'idle' | 'recording' | 'processing' | 'error'

export default function StreamPanel() {
  const { region, sessionId } = useSessionStore()
  const { data: statusData } = useSessionStatus(sessionId)
  const { data: aiStats } = useAiStats(sessionId)

  const status: SessionState = statusData?.state ?? 'idle'
  const isRecording = status === 'recording'

  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900 p-6 shadow-lg">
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
            screenshotCount={aiStats?.screenshot_count}
            danmakuCount={aiStats?.danmaku_count}
            sttStatus={aiStats?.stt_status}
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
