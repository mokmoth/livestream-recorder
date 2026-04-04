import { useQuery } from '@tanstack/react-query'
import { openUrl, revealItemInDir } from '@tauri-apps/plugin-opener'
import { fetchRecordings } from '../../lib/api'
import { useSessionStore } from '../../stores/sessionStore'
import type { RecordingEntry } from '../../stores/sessionStore'

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  const value = bytes / Math.pow(1024, i)
  return `${value.toFixed(i === 0 ? 0 : 1)} ${units[i]}`
}

function formatTime(isoString: string): string {
  const date = new Date(isoString)
  return date.toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function RecordingRow({ entry }: { entry: RecordingEntry }) {
  const handleOpenDir = async () => {
    try {
      // revealItemInDir highlights the item in Finder
      const target = entry.video_path || entry.audio_path || entry.dir_path
      await revealItemInDir(target)
    } catch (e) {
      console.error('Failed to open directory:', e)
    }
  }

  const handlePlayVideo = async () => {
    if (!entry.video_path) return
    try {
      const fileUrl = 'file://' + encodeURI(entry.video_path)
      await openUrl(fileUrl)
    } catch (e) {
      console.error('Failed to open video:', e)
    }
  }

  return (
    <div className="flex items-center justify-between py-2.5 px-3 rounded-lg hover:bg-gray-800/50 transition-colors">
      <div className="flex flex-col gap-0.5 min-w-0">
        <span className="text-sm text-gray-200 truncate">{entry.dir_name}</span>
        <div className="flex gap-3 text-xs text-gray-500">
          <span>{formatTime(entry.created_at)}</span>
          {entry.video_size_bytes > 0 && (
            <span>视频 {formatBytes(entry.video_size_bytes)}</span>
          )}
          {entry.audio_size_bytes > 0 && (
            <span>音频 {formatBytes(entry.audio_size_bytes)}</span>
          )}
        </div>
      </div>

      <div className="flex gap-1.5 shrink-0 ml-3">
        {entry.video_path && (
          <button
            onClick={handlePlayVideo}
            className="px-2.5 py-1 text-xs bg-blue-600/80 hover:bg-blue-500 text-white rounded transition-colors"
            title="使用系统播放器打开视频"
          >
            播放
          </button>
        )}
        <button
          onClick={handleOpenDir}
          className="px-2.5 py-1 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
          title="在 Finder 中打开目录"
        >
          目录
        </button>
      </div>
    </div>
  )
}

export default function RecordingHistory() {
  const sessionId = useSessionStore((s) => s.sessionId)

  const { data: recordings, isLoading, error, refetch } = useQuery({
    queryKey: ['recordings', sessionId],
    queryFn: fetchRecordings,
    // Refetch when sessionId changes (null = recording stopped, triggers refresh)
    refetchOnWindowFocus: true,
    staleTime: 5000,
    retry: 3,
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 5000),
  })

  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900 p-6 shadow-lg">
      <h2 className="text-base font-semibold text-gray-100 mb-3">录制历史</h2>

      {isLoading && (
        <p className="text-sm text-gray-500">加载中...</p>
      )}

      {error && (
        <div className="flex items-center gap-2">
          <p className="text-sm text-red-400">加载失败</p>
          <button
            onClick={() => refetch()}
            className="px-2 py-0.5 text-xs bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
          >
            重试
          </button>
        </div>
      )}

      {recordings && recordings.length === 0 && (
        <p className="text-sm text-gray-500">暂无录制记录</p>
      )}

      {recordings && recordings.length > 0 && (
        <div className="flex flex-col gap-0.5">
          {recordings.map((entry) => (
            <RecordingRow key={entry.dir_name} entry={entry} />
          ))}
        </div>
      )}
    </div>
  )
}
