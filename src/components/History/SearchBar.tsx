import { useState, useEffect, useCallback } from 'react'

interface SearchBarProps {
  onSearchChange: (query: string) => void
  onDateRangeChange: (from: string | null, to: string | null) => void
  onClear: () => void
}

export default function SearchBar({
  onSearchChange,
  onDateRangeChange,
  onClear,
}: SearchBarProps) {
  const [localQuery, setLocalQuery] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  // Debounce search query
  useEffect(() => {
    const timer = setTimeout(() => {
      onSearchChange(localQuery)
    }, 300)
    return () => clearTimeout(timer)
  }, [localQuery, onSearchChange])

  const handleDateFromChange = useCallback(
    (value: string) => {
      setDateFrom(value)
      onDateRangeChange(value || null, dateTo || null)
    },
    [dateTo, onDateRangeChange]
  )

  const handleDateToChange = useCallback(
    (value: string) => {
      setDateTo(value)
      onDateRangeChange(dateFrom || null, value || null)
    },
    [dateFrom, onDateRangeChange]
  )

  const handleClear = useCallback(() => {
    setLocalQuery('')
    setDateFrom('')
    setDateTo('')
    onClear()
  }, [onClear])

  return (
    <div className="flex flex-wrap items-center gap-3 mb-6">
      <input
        type="text"
        value={localQuery}
        onChange={(e) => setLocalQuery(e.target.value)}
        placeholder="Search sessions..."
        className="flex-1 min-w-48 rounded-md border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-100 placeholder-gray-500 focus:border-blue-500 focus:outline-none"
      />
      <input
        type="date"
        value={dateFrom}
        onChange={(e) => handleDateFromChange(e.target.value)}
        className="rounded-md border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-400 focus:border-blue-500 focus:outline-none"
      />
      <input
        type="date"
        value={dateTo}
        onChange={(e) => handleDateToChange(e.target.value)}
        className="rounded-md border border-gray-700 bg-gray-900 px-3 py-2 text-sm text-gray-400 focus:border-blue-500 focus:outline-none"
      />
      <button
        onClick={handleClear}
        className="rounded-md border border-gray-700 bg-gray-800 px-3 py-2 text-sm text-gray-400 hover:text-gray-200 hover:border-gray-600"
      >
        Clear
      </button>
    </div>
  )
}
