interface StatsStripProps {
  duration: number
  fileSize: number
  cpuPercent: number
  // AI stats — optional, shown only when provided
  screenshotCount?: number
  danmakuCount?: number
  sttStatus?: string
}

function formatDuration(seconds: number): string {
  const totalSeconds = Math.floor(seconds)
  const h = Math.floor(totalSeconds / 3600)
  const m = Math.floor((totalSeconds % 3600) / 60)
  const s = totalSeconds % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024)
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(1)} GB`
}

const STT_STATUS_LABELS: Record<string, string> = {
  none: '无',
  pending: '等待中',
  processing: '处理中',
  complete: '完成',
  error: '错误',
}

function formatSttStatus(status: string): string {
  return STT_STATUS_LABELS[status] ?? status
}

export default function StatsStrip({
  duration,
  fileSize,
  cpuPercent,
  screenshotCount,
  danmakuCount,
  sttStatus,
}: StatsStripProps) {
  return (
    <div
      data-testid="stats-strip"
      className="flex items-center gap-6 px-4 py-2 bg-gray-800 rounded-lg text-sm text-gray-300"
    >
      <div className="flex items-center gap-1.5">
        <span className="text-gray-500">时长</span>
        <span className="font-mono font-medium text-gray-100">
          {formatDuration(duration)}
        </span>
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-gray-500">大小</span>
        <span className="font-mono font-medium text-gray-100">
          {formatFileSize(fileSize)}
        </span>
      </div>
      <div className="flex items-center gap-1.5">
        <span className="text-gray-500">CPU</span>
        <span className="font-mono font-medium text-gray-100">
          {cpuPercent.toFixed(1)}%
        </span>
      </div>
      {screenshotCount !== undefined && (
        <div className="flex items-center gap-1.5">
          <span className="text-gray-500">截图</span>
          <span className="font-mono font-medium text-gray-100">
            {screenshotCount}
          </span>
        </div>
      )}
      {danmakuCount !== undefined && (
        <div className="flex items-center gap-1.5">
          <span className="text-gray-500">弹幕</span>
          <span className="font-mono font-medium text-gray-100">
            {danmakuCount}
          </span>
        </div>
      )}
      {sttStatus !== undefined && (
        <div className="flex items-center gap-1.5">
          <span className="text-gray-500">转写</span>
          <span className="font-mono font-medium text-gray-100">
            {formatSttStatus(sttStatus)}
          </span>
        </div>
      )}
    </div>
  )
}
