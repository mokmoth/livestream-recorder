import { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { openUrl, revealItemInDir } from '@tauri-apps/plugin-opener'
import { fetchRecordings, triggerRecordingAnalysis, searchRecordings } from '../../lib/api'
import type { SearchResponse } from '../../lib/api'
import { useSessionStore } from '../../stores/sessionStore'
import type { RecordingEntry } from '../../stores/sessionStore'
import SearchResults from './SearchResults'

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

const PIPELINE_LABELS: Record<string, string> = {
  audio: '语音',
  video: '画面',
  danmaku: '弹幕',
}

const STATUS_LABELS: Record<string, { text: string; className: string }> = {
  running: { text: '处理中', className: 'text-yellow-400 animate-pulse' },
  pending: { text: '待处理', className: 'text-gray-500' },
  done: { text: '完成', className: 'text-green-400' },
  error: { text: '失败', className: 'text-red-400' },
}

const ANALYSIS_LABELS: Record<string, { text: string; className: string }> = {
  running: { text: '分析中...', className: 'text-yellow-400 animate-pulse' },
  done: { text: '分析完成', className: 'text-green-400' },
  error: { text: '分析失败', className: 'text-red-400' },
}

function ExtractionProgress({ statuses }: { statuses: RecordingEntry['extraction_status'] }) {
  if (!statuses || statuses.length === 0) return null

  return (
    <div className="flex gap-2 flex-wrap mt-1">
      {statuses.map((s) => {
        const label = PIPELINE_LABELS[s.pipeline] || s.pipeline
        const statusInfo = STATUS_LABELS[s.status] || { text: s.status, className: 'text-gray-500' }
        return (
          <span key={s.pipeline} className={`text-xs ${statusInfo.className}`}>
            {label}: {statusInfo.text}
            {s.status === 'running' && s.progress > 0 && ` ${Math.round(s.progress * 100)}%`}
          </span>
        )
      })}
    </div>
  )
}

function RecordingRow({ entry }: { entry: RecordingEntry }) {
  const { apiBaseUrl, apiKey, apiModel, navigateTo } = useSessionStore()
  const [analysisPending, setAnalysisPending] = useState(false)

  // Reset pending when backend catches up
  useEffect(() => {
    if (analysisPending && entry.analysis_status && entry.analysis_status !== 'running') {
      setAnalysisPending(false)
    }
  }, [entry.analysis_status, analysisPending])

  const analysisDisplay = entry.analysis_status || (analysisPending ? 'running' : null)
  const analysisInfo = analysisDisplay ? ANALYSIS_LABELS[analysisDisplay] : null

  const handleOpenDir = async () => {
    try {
      const target = entry.video_path || entry.audio_path || entry.dir_path
      await revealItemInDir(target)
    } catch (e) {
      console.error('Failed to open directory:', e)
    }
  }

  const handlePlayVideo = async () => {
    if (!entry.video_path) return
    try {
      await openUrl('file://' + encodeURI(entry.video_path))
    } catch (e) {
      console.error('Failed to open video:', e)
    }
  }

  const handleOpenReport = async () => {
    if (!entry.report_path) return
    try {
      await openUrl('file://' + encodeURI(entry.report_path))
    } catch (e) {
      console.error('Failed to open report:', e)
    }
  }

  const handleAnalyze = async () => {
    if (analysisPending) return
    setAnalysisPending(true)
    try {
      await triggerRecordingAnalysis({
        dir_path: entry.dir_path,
        api_base_url: apiBaseUrl,
        api_key: apiKey,
        api_model: apiModel,
        content_type: 'auto',
      })
    } catch (e) {
      console.error('Failed to trigger analysis:', e)
      setAnalysisPending(false)
    }
  }

  // Determine which analysis buttons to show
  const canAnalyze = !analysisPending && (!entry.analysis_status || entry.analysis_status === 'error')
  const canReanalyze = !analysisPending && entry.analysis_status === 'done'
  const hasReport = entry.analysis_status === 'done' && entry.report_path

  return (
    <div className="flex items-center justify-between py-2.5 px-3 rounded-lg hover:bg-gray-800/50 transition-colors">
      {/* Left: info */}
      <div
        className="flex flex-col gap-0.5 min-w-0 cursor-pointer hover:opacity-80"
        onClick={() => navigateTo({ type: 'session-detail', dirName: entry.dir_name })}
      >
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
        <ExtractionProgress statuses={entry.extraction_status} />
        {analysisInfo && (
          <span className={`text-xs ${analysisInfo.className} mt-0.5`}>
            {analysisInfo.text}
          </span>
        )}
      </div>

      {/* Right: all action buttons unified */}
      <div className="flex gap-1.5 shrink-0 ml-3">
        {canAnalyze && (
          <button
            onClick={handleAnalyze}
            className="px-2.5 py-1 text-xs bg-purple-600/80 hover:bg-purple-500 text-white rounded transition-colors"
            title="触发 AI 内容分析"
          >
            分析
          </button>
        )}
        {canReanalyze && (
          <button
            onClick={handleAnalyze}
            className="px-2.5 py-1 text-xs bg-purple-600/80 hover:bg-purple-500 text-white rounded transition-colors"
            title="重新触发 AI 内容分析"
          >
            重新分析
          </button>
        )}
        {hasReport && (
          <button
            onClick={handleOpenReport}
            className="px-2.5 py-1 text-xs bg-green-600/80 hover:bg-green-500 text-white rounded transition-colors"
            title="打开分析报告"
          >
            报告
          </button>
        )}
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
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<SearchResponse | null>(null)
  const [isSearching, setIsSearching] = useState(false)

  const { data: recordings, isLoading, error, refetch } = useQuery({
    queryKey: ['recordings', sessionId],
    queryFn: fetchRecordings,
    refetchOnWindowFocus: true,
    staleTime: 3000,
    retry: 3,
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 5000),
    refetchInterval: 5000,
  })

  const handleSearch = async (query: string) => {
    if (!query.trim()) {
      setSearchResults(null)
      return
    }
    setIsSearching(true)
    try {
      const results = await searchRecordings(query.trim())
      setSearchResults(results)
    } catch (e) {
      console.error('Search failed:', e)
      setSearchResults(null)
    } finally {
      setIsSearching(false)
    }
  }

  return (
    <div className="rounded-xl border border-gray-800 bg-gray-900 p-6 shadow-lg">
      <h2 className="text-base font-semibold text-gray-100 mb-3">录制历史</h2>

      <div className="flex items-center gap-2 mb-3">
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => {
            setSearchQuery(e.target.value)
            if (!e.target.value.trim()) setSearchResults(null)
          }}
          onKeyDown={(e) => { if (e.key === 'Enter') handleSearch(searchQuery) }}
          placeholder="搜索所有录制内容..."
          className="flex-1 bg-gray-800 border border-gray-700 rounded px-3 py-1.5 text-sm text-gray-200 placeholder-gray-500 focus:outline-none focus:border-gray-500"
        />
        <button
          onClick={() => handleSearch(searchQuery)}
          disabled={isSearching}
          className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors disabled:opacity-50"
        >
          {isSearching ? '搜索中...' : '搜索'}
        </button>
        {searchResults && (
          <button
            onClick={() => { setSearchResults(null); setSearchQuery('') }}
            className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 text-gray-300 rounded transition-colors"
          >
            清除
          </button>
        )}
      </div>

      {searchResults && (
        <SearchResults results={searchResults.results} query={searchResults.query} />
      )}

      {!searchResults && (
        <>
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
        </>
      )}
    </div>
  )
}
