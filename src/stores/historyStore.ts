import { create } from 'zustand'

type TabName = 'summary' | 'timeline' | 'screenshots' | 'danmaku'

interface HistoryStore {
  selectedSession: string | null
  activeTab: TabName
  searchQuery: string
  dateFrom: string | null
  dateTo: string | null
  setSelectedSession: (dirName: string | null) => void
  setActiveTab: (tab: TabName) => void
  setSearchQuery: (query: string) => void
  setDateRange: (from: string | null, to: string | null) => void
}

export const useHistoryStore = create<HistoryStore>((set) => ({
  selectedSession: null,
  activeTab: 'summary',
  searchQuery: '',
  dateFrom: null,
  dateTo: null,
  setSelectedSession: (dirName) =>
    set((state) => ({ ...state, selectedSession: dirName })),
  setActiveTab: (tab) =>
    set((state) => ({ ...state, activeTab: tab })),
  setSearchQuery: (query) =>
    set((state) => ({ ...state, searchQuery: query })),
  setDateRange: (from, to) =>
    set((state) => ({ ...state, dateFrom: from, dateTo: to })),
}))
