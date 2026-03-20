import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import SessionHistoryPage from './SessionHistoryPage'
import { useHistoryStore } from '../stores/historyStore'
import type { SessionSummaryInfo } from '../lib/api'

// Module-level mock fns to prevent inter-test leakage
const mockUseSessionHistory = vi.fn<() => {
  sessions: SessionSummaryInfo[]
  isLoading: boolean
  error: Error | null
  refetch: () => void
}>()

const mockDeleteSession = vi.fn<(dirName: string) => Promise<void>>()

vi.mock('../hooks/useSessionHistory', () => ({
  useSessionHistory: () => mockUseSessionHistory(),
}))

vi.mock('../lib/api', () => ({
  deleteSession: (dirName: string) => mockDeleteSession(dirName),
}))

vi.mock('@tauri-apps/api/core', () => ({
  convertFileSrc: (path: string) => `asset://${path}`,
}))

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const mockSessions: SessionSummaryInfo[] = [
  {
    dir_name: 'session-001',
    alias: 'Morning Stream',
    date: '2026-03-18',
    start_time: '09-30',
    duration_seconds: 3600,
    has_transcript: true,
    has_summary: true,
    summary_status: 'complete',
    transcript_count: 42,
    screenshot_count: 15,
    danmaku_count: 200,
    thumbnail_path: '/tmp/thumb1.jpg',
  },
  {
    dir_name: 'session-002',
    alias: 'Test Session',
    date: '2026-03-17',
    start_time: '14-00',
    duration_seconds: 1800,
    has_transcript: false,
    has_summary: false,
    summary_status: 'none',
    transcript_count: 0,
    screenshot_count: 5,
    danmaku_count: 30,
    thumbnail_path: null,
  },
  {
    dir_name: 'session-003',
    alias: 'Evening Show',
    date: '2026-03-16',
    start_time: '20-00',
    duration_seconds: 7200,
    has_transcript: true,
    has_summary: false,
    summary_status: 'processing',
    transcript_count: 100,
    screenshot_count: 30,
    danmaku_count: 500,
    thumbnail_path: '/tmp/thumb3.jpg',
  },
]

describe('SessionHistoryPage', () => {
  beforeEach(() => {
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    mockDeleteSession.mockResolvedValue(undefined)
    useHistoryStore.setState({
      selectedSession: null,
      activeTab: 'summary',
      searchQuery: '',
      dateFrom: null,
      dateTo: null,
    })
    vi.clearAllMocks()
  })

  it('renders 3 session cards when API returns 3 sessions', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    const cards = screen.getAllByTestId('session-card')
    expect(cards).toHaveLength(3)
  })

  it('shows "No sessions found" for empty array', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    expect(screen.getByText(/no sessions found/i)).toBeDefined()
  })

  it('shows loading skeleton while data is fetching', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: [],
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    expect(screen.getByTestId('loading-skeleton')).toBeDefined()
  })

  it('search input filters cards client-side', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    // Set searchQuery directly in store to bypass debounce
    useHistoryStore.setState({ searchQuery: 'Test' })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    const cards = screen.getAllByTestId('session-card')
    expect(cards).toHaveLength(1)
  })

  it('clicking trash icon shows delete confirmation dialog', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    const deleteButtons = screen.getAllByTestId('delete-btn')
    fireEvent.click(deleteButtons[0])
    expect(screen.getByTestId('delete-confirm-dialog')).toBeDefined()
  })

  it('clicking Cancel in dialog closes it', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    const deleteButtons = screen.getAllByTestId('delete-btn')
    fireEvent.click(deleteButtons[0])
    const cancelBtn = screen.getByText(/cancel/i)
    fireEvent.click(cancelBtn)
    expect(screen.queryByTestId('delete-confirm-dialog')).toBeNull()
  })

  it('clicking Delete in dialog calls deleteSession API', async () => {
    const refetchFn = vi.fn()
    mockUseSessionHistory.mockReturnValue({
      sessions: mockSessions,
      isLoading: false,
      error: null,
      refetch: refetchFn,
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    const deleteButtons = screen.getAllByTestId('delete-btn')
    fireEvent.click(deleteButtons[0])
    const confirmBtn = screen.getByTestId('confirm-delete-btn')
    fireEvent.click(confirmBtn)
    await waitFor(() => {
      expect(mockDeleteSession).toHaveBeenCalledWith('session-001')
    })
  })

  it('SessionCard displays alias, date, duration, and data counts', () => {
    mockUseSessionHistory.mockReturnValue({
      sessions: [mockSessions[0]],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    })
    render(<SessionHistoryPage />, { wrapper: createWrapper() })
    expect(screen.getByText('Morning Stream')).toBeDefined()
    expect(screen.getByText('2026-03-18')).toBeDefined()
    expect(screen.getByText('01:00:00')).toBeDefined()
    expect(screen.getByText('42')).toBeDefined()
    expect(screen.getByText('15')).toBeDefined()
    expect(screen.getByText('200')).toBeDefined()
  })
})
