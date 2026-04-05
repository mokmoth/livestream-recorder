import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import StreamPanel from './StreamPanel'
import { useSessionStore } from '../../stores/sessionStore'

// Mock the useSessionStatus hook
const mockUseSessionStatus = vi.fn(() => ({
  data: null as ReturnType<typeof import('../../hooks/useSessionStatus').useSessionStatus>['data'],
  isLoading: false,
  error: null as Error | null,
}))

vi.mock('../../hooks/useSessionStatus', () => ({
  useSessionStatus: () => mockUseSessionStatus(),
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
  fetchAudioDevices: vi.fn(() => Promise.resolve([{ index: 0, name: 'Default' }])),
  fetchInterrupted: vi.fn(() => Promise.resolve([])),
  dismissInterrupted: vi.fn(() => Promise.resolve({ status: 'dismissed' })),
  fetchStoragePath: vi.fn(() => Promise.resolve({ path: '/tmp/test', free_gb: 100 })),
  setStoragePath: vi.fn(() => Promise.resolve({ status: 'ok' })),
}))

function createWrapper() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
}

describe('StreamPanel', () => {
  beforeEach(() => {
    useSessionStore.setState({
      region: null,
      sessionId: null,
      fps: 15,
      alias: '',
    })
    mockUseSessionStatus.mockReturnValue({
      data: null,
      isLoading: false,
      error: null,
    })
    vi.clearAllMocks()
  })

  it('renders StreamPanel with idle status badge', () => {
    render(<StreamPanel />, { wrapper: createWrapper() })
    expect(screen.getByText('空闲')).toBeDefined()
  })

  it('shows region selector button', () => {
    render(<StreamPanel />, { wrapper: createWrapper() })
    expect(screen.getByText('选择区域')).toBeDefined()
  })

  it('shows start recording button disabled when no region selected', () => {
    render(<StreamPanel />, { wrapper: createWrapper() })
    const startBtn = screen.getByText('开始录制')
    expect(startBtn).toBeDefined()
    expect((startBtn as HTMLButtonElement).disabled).toBe(true)
  })

  it('shows start recording button enabled when region is selected', () => {
    useSessionStore.setState({
      region: { x: 0, y: 0, width: 1280, height: 720 },
      sessionId: null,
      fps: 15,
      alias: '',
    })
    render(<StreamPanel />, { wrapper: createWrapper() })
    const startBtn = screen.getByText('开始录制')
    expect((startBtn as HTMLButtonElement).disabled).toBe(false)
  })

  it('shows selected region info when region is set', () => {
    useSessionStore.setState({
      region: { x: 0, y: 0, width: 1920, height: 1080 },
      sessionId: null,
      fps: 15,
      alias: '',
    })
    render(<StreamPanel />, { wrapper: createWrapper() })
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

    useSessionStore.setState({
      region: { x: 0, y: 0, width: 1280, height: 720 },
      sessionId: 'sess-1',
      fps: 15,
      alias: '',
    })

    render(<StreamPanel />, { wrapper: createWrapper() })
    expect(screen.getByTestId('stats-strip')).toBeDefined()
  })

  it('does not show StatsStrip when idle', () => {
    render(<StreamPanel />, { wrapper: createWrapper() })
    expect(screen.queryByTestId('stats-strip')).toBeNull()
  })
})
