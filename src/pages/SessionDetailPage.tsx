import { useState, useCallback } from 'react'
import { useSessionReport } from '../hooks/useSessionReport'
import { useHistoryStore } from '../stores/historyStore'
import { exportPdf, exportMarkdown } from '../lib/api'
import SummaryTab from '../components/Report/SummaryTab'
import TimelineTab from '../components/Report/TimelineTab'
import ScreenshotsTab from '../components/Report/ScreenshotsTab'
import DanmakuTab from '../components/Report/DanmakuTab'

const TABS = ['summary', 'timeline', 'screenshots', 'danmaku'] as const
type TabName = (typeof TABS)[number]

const TAB_LABELS: Record<TabName, string> = {
  summary: 'Summary',
  timeline: 'Timeline',
  screenshots: 'Screenshots',
  danmaku: 'Danmaku',
}

interface SessionDetailPageProps {
  sessionId: string
}

export default function SessionDetailPage({ sessionId }: SessionDetailPageProps) {
  const { report, isLoading, error } = useSessionReport(sessionId)
  const { activeTab, setActiveTab } = useHistoryStore()
  const [exportOpen, setExportOpen] = useState(false)

  const handleExport = useCallback(
    async (format: 'pdf' | 'markdown') => {
      setExportOpen(false)
      try {
        // Try Tauri dialog for path selection
        const dialog = await import('@tauri-apps/plugin-dialog').catch(() => null)
        if (!dialog) return

        if (format === 'pdf') {
          const path = await dialog.save({
            defaultPath: `${sessionId}-report.pdf`,
            filters: [{ name: 'PDF', extensions: ['pdf'] }],
          })
          if (path) {
            await exportPdf(sessionId, path, ['summary', 'timeline', 'screenshots', 'danmaku'])
          }
        } else {
          const path = await dialog.save({
            defaultPath: `${sessionId}-report.md`,
            filters: [{ name: 'Markdown', extensions: ['md'] }],
          })
          if (path) {
            await exportMarkdown(sessionId, path, ['summary', 'timeline', 'screenshots', 'danmaku'])
          }
        }
      } catch (err) {
        console.error('Export failed:', err)
      }
    },
    [sessionId]
  )

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-gray-600 border-t-blue-500" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="py-12 text-center">
        <p className="text-red-400 mb-4">Failed to load report: {error.message}</p>
        <button
          onClick={() => window.location.reload()}
          className="rounded-md bg-gray-800 px-4 py-2 text-sm text-gray-300 hover:bg-gray-700"
        >
          Retry
        </button>
      </div>
    )
  }

  if (!report) {
    return (
      <div className="py-12 text-center text-gray-500">
        No report data available.
      </div>
    )
  }

  return (
    <div>
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <h2 className="text-lg font-semibold text-gray-100">
          {report.session_dir}
        </h2>
        <div className="relative">
          <button
            onClick={() => setExportOpen((prev) => !prev)}
            className="rounded-md border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-gray-300 hover:bg-gray-700"
          >
            Export
          </button>
          {exportOpen ? (
            <div className="absolute right-0 mt-1 w-40 rounded-md border border-gray-700 bg-gray-900 shadow-lg z-10">
              <button
                onClick={() => handleExport('pdf')}
                className="block w-full px-4 py-2 text-left text-sm text-gray-300 hover:bg-gray-800"
              >
                Export PDF
              </button>
              <button
                onClick={() => handleExport('markdown')}
                className="block w-full px-4 py-2 text-left text-sm text-gray-300 hover:bg-gray-800"
              >
                Export Markdown
              </button>
            </div>
          ) : null}
        </div>
      </div>

      {/* Tab bar */}
      <div className="flex border-b border-gray-800 mb-6">
        {TABS.map((tab) => (
          <button
            key={tab}
            onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              activeTab === tab
                ? 'border-blue-500 text-blue-400'
                : 'border-transparent text-gray-500 hover:text-gray-300'
            }`}
          >
            {TAB_LABELS[tab]}
          </button>
        ))}
      </div>

      {/* Tab content */}
      {activeTab === 'summary' ? (
        <SummaryTab summary={report.summary} />
      ) : null}
      {activeTab === 'timeline' ? (
        <TimelineTab events={report.events} />
      ) : null}
      {activeTab === 'screenshots' ? (
        <ScreenshotsTab events={report.events} />
      ) : null}
      {activeTab === 'danmaku' ? (
        <DanmakuTab events={report.events} />
      ) : null}
    </div>
  )
}
