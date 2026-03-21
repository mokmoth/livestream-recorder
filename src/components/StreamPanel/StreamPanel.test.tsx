import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import StreamPanel from './StreamPanel'
import { useMultiSessionStore } from '../../stores/multiSessionStore'

// Mock the useSessionStatus hook
const mockUseSessionStatus = vi.fn(() => ({
  data: null as ReturnType<typeof import('../../hooks/useSessionStatus').useSessionStatus>['data'],
  isLoading: false,
  error: null as Error | null,
}))

// Mock the useAiStats hook
const mockUseAiStats = vi.fn(() => ({
  data: undefined as import('../../stores/sessionStore').AiStatsResponse | undefined,
  isLoading: false,
  error: null as Error | null,
}))

vi.mock('../../hooks/useSessionStatus', () => ({
  useSessionStatus: (...args: Parameters<typeof import('../../hooks/useSessionStatus').useSessionStatus>) =>
    mockUseSessionStatus(...args),
}))

vi.mock('../../hooks/useAiStats', () => ({
  useAiStats: (...args: unknown[]) => mockUseAiStats(...args),
}))

// Mock Tauri APIs
vi.mock('@tauri-apps/api/event', () => ({
  emit: vi.fn(),
  listen: vi.fn(() => Promise.resolve(() => {})),
}))

vi.mock('@tauri-apps/api/webviewWindow', () => ({
  WebviewWindow: vi.fn(() => ({
    once: vi.fn(),
  })),
}))

vi.mock('@tauri-apps/api/window', () => ({
  getCurrentWindow: () => ({ close: vi.fn() }),
}))

// Mock api.ts
vi.mock('../../lib/api', () => ({
  startSession: vi.fn(),
  stopSession: vi.fn(),
  fetchSessionStatus: vi.fn(),
  fetchAiStats: vi.fn(),
}))

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

const TEST_SLOT_ID = 'slot-1'

function setSlotState(overrides: Record<string, unknown> = {}) {
  useMultiSessionStore.setState({
    slots: [{
      slotId: TEST_SLOT_ID,
      label: '直播 1',
      region: null,
      sessionId: null,
      fps: 15,
      alias: '',
      ...overrides,
    }],
  })
}

describe('StreamPanel', () => {
  beforeEach(() => {
    setSlotState()
    mockUseSessionStatus.mockReturnValue({
      data: null,
      isLoading: false,
      error: null,
    })
    mockUseAiStats.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: null,
    })
    vi.clearAllMocks()
  })

  it('renders StreamPanel with idle status badge', () => {
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByText('空闲')).toBeDefined()
  })

  it('shows region selector button', () => {
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByText('选择区域')).toBeDefined()
  })

  it('shows start recording button disabled when no region selected', () => {
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    const startBtn = screen.getByText('开始录制')
    expect(startBtn).toBeDefined()
    expect((startBtn as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows start recording button enabled when region is selected', () => {
    setSlotState({ region: { x: 0, y: 0, width: 1280, height: 720 } })
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    const startBtn = screen.getByText('开始录制')
    expect((startBtn as HTMLButtonElement).disabled).toBe(false)
  })

  it('shows selected region info when region is set', () => {
    setSlotState({ region: { x: 0, y: 0, width: 1920, height: 1080 } })
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByText(/1920x1080/)).toBeDefined()
  })

  it('shows StatsStrip during recording', async () => {
    mockUseSessionStatus.mockReturnValue({
      data: {
        session_id: 'sess-1',
        state: 'recording',
        duration_seconds: 65.0,
        file_size_bytes: 1048576,
        cpu_percent: 23.5,
        error_message: null,
      },
      isLoading: false,
      error: null,
    })

    mockUseAiStats.mockReturnValue({
      data: {
        session_id: 'sess-1',
        stt_status: 'pending',
        transcript_segments: 0,
        screenshot_count: 3,
        danmaku_count: 12,
      },
      isLoading: false,
      error: null,
    })

    setSlotState({
      region: { x: 0, y: 0, width: 1280, height: 720 },
      sessionId: 'sess-1',
    })

    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByTestId('stats-strip')).toBeDefined()
    expect(screen.getByText('3')).toBeDefined()
    expect(screen.getByText('12')).toBeDefined()
    expect(screen.getByText('等待中')).toBeDefined()
  })

  it('shows AI stats in StatsStrip during recording', () => {
    mockUseSessionStatus.mockReturnValue({
      data: {
        session_id: 'sess-2',
        state: 'recording',
        duration_seconds: 120.0,
        file_size_bytes: 2097152,
        cpu_percent: 30.0,
        error_message: null,
      },
      isLoading: false,
      error: null,
    })

    mockUseAiStats.mockReturnValue({
      data: {
        session_id: 'sess-2',
        stt_status: 'processing',
        transcript_segments: 5,
        screenshot_count: 7,
        danmaku_count: 25,
      },
      isLoading: false,
      error: null,
    })

    setSlotState({
      region: { x: 0, y: 0, width: 1920, height: 1080 },
      sessionId: 'sess-2',
    })

    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByTestId('stats-strip')).toBeDefined()
    expect(screen.getByText('7')).toBeDefined()
    expect(screen.getByText('25')).toBeDefined()
    expect(screen.getByText('处理中')).toBeDefined()
  })

  it('does not show StatsStrip when idle', () => {
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.queryByTestId('stats-strip')).toBeNull()
  })

  it('shows slot label instead of hardcoded title', () => {
    setSlotState({ label: '拖鞋哥直播' })
    render(<StreamPanel slotId={TEST_SLOT_ID} />, { wrapper: createWrapper() })
    expect(screen.getByText('拖鞋哥直播')).toBeDefined()
  })
})
