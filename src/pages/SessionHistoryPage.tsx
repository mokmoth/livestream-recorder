import { useState, useMemo, useCallback } from 'react'
import { useSessionHistory } from '../hooks/useSessionHistory'
import { useHistoryStore } from '../stores/historyStore'
import SessionCard from '../components/History/SessionCard'
import SearchBar from '../components/History/SearchBar'
import DeleteConfirmDialog from '../components/History/DeleteConfirmDialog'
import type { SessionSummaryInfo } from '../lib/api'

function convertThumbnail(path: string | null): string | null {
  if (!path) return null
  try {
    // Dynamic import not available synchronously; use global if present
    const convertFileSrc = (window as Record<string, unknown>).__TAURI_INTERNALS__
      ? (() => {
          // eslint-disable-next-line @typescript-eslint/no-require-imports
          const mod = require('@tauri-apps/api/core')
          return mod.convertFileSrc
        })()
      : (p: string) => `asset://${p}`
    return convertFileSrc(path)
  } catch {
    return `asset://${path}`
  }
}

function SkeletonCards() {
  return (
    <div data-testid="loading-skeleton" className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {[1, 2, 3].map((i) => (
        <div
          key={i}
          className="rounded-lg border border-gray-800 bg-gray-900 overflow-hidden animate-pulse"
        >
          <div className="h-36 bg-gray-800" />
          <div className="p-3 space-y-2">
            <div className="h-4 w-2/3 rounded bg-gray-800" />
            <div className="h-3 w-1/2 rounded bg-gray-800" />
            <div className="h-3 w-1/3 rounded bg-gray-800" />
          </div>
        </div>
      ))}
    </div>
  )
}

export default function SessionHistoryPage() {
  const { sessions, isLoading, refetch } = useSessionHistory()
  const { searchQuery, dateFrom, dateTo, setSearchQuery, setDateRange } =
    useHistoryStore()
  const [deleteTarget, setDeleteTarget] = useState<SessionSummaryInfo | null>(null)

  // Client-side filtering
  const filteredSessions = useMemo(() => {
    let result = sessions

    if (searchQuery) {
      const q = searchQuery.toLowerCase()
      result = result.filter(
        (s) =>
          s.alias.toLowerCase().includes(q) ||
          s.date.includes(q) ||
          s.dir_name.toLowerCase().includes(q)
      )
    }

    if (dateFrom) {
      result = result.filter((s) => s.date >= dateFrom)
    }
    if (dateTo) {
      result = result.filter((s) => s.date <= dateTo)
    }

    return result
  }, [sessions, searchQuery, dateFrom, dateTo])

  const handleSearchChange = useCallback(
    (query: string) => setSearchQuery(query),
    [setSearchQuery]
  )

  const handleDateRangeChange = useCallback(
    (from: string | null, to: string | null) => setDateRange(from, to),
    [setDateRange]
  )

  const handleClear = useCallback(() => {
    setSearchQuery('')
    setDateRange(null, null)
  }, [setSearchQuery, setDateRange])

  const handleDeleted = useCallback(() => {
    setDeleteTarget(null)
    refetch()
  }, [refetch])

  if (isLoading) {
    return (
      <div data-testid="session-history-page">
        <SkeletonCards />
      </div>
    )
  }

  return (
    <div data-testid="session-history-page">
      <SearchBar
        onSearchChange={handleSearchChange}
        onDateRangeChange={handleDateRangeChange}
        onClear={handleClear}
      />

      {filteredSessions.length === 0 ? (
        <p className="text-center text-gray-500 py-12">No sessions found</p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredSessions.map((session) => (
            <SessionCard
              key={session.dir_name}
              session={session}
              thumbnailSrc={convertThumbnail(session.thumbnail_path)}
              onDelete={() => setDeleteTarget(session)}
            />
          ))}
        </div>
      )}

      {deleteTarget ? (
        <DeleteConfirmDialog
          sessionName={deleteTarget.alias || deleteTarget.dir_name}
          dirName={deleteTarget.dir_name}
          onClose={() => setDeleteTarget(null)}
          onDeleted={handleDeleted}
        />
      ) : null}
    </div>
  )
}
