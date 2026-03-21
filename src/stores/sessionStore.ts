import { create } from 'zustand'

export interface RegionCoords {
  x: number
  y: number
  width: number
  height: number
}

export interface SessionStatusResponse {
  session_id: string
  state: 'idle' | 'recording' | 'stopping' | 'error'
  duration_seconds: number
  file_size_bytes: number
  cpu_percent: number
  error_message: string | null
  // AI stats — present once AI modules are active (optional for backward compat)
  stt_status?: string
  screenshot_count?: number
  danmaku_count?: number
  // Auto-stop fields
  auto_stopped?: boolean
  auto_stop_time?: number | null
}

export interface AiStatsResponse {
  session_id: string
  stt_status: string  // none|pending|processing|complete|error
  transcript_segments: number
  screenshot_count: number
  danmaku_count: number
}

interface SessionStore {
  region: RegionCoords | null
  sessionId: string | null
  fps: number
  alias: string
  setRegion: (region: RegionCoords) => void
  setSessionId: (id: string | null) => void
  setFps: (fps: number) => void
  setAlias: (alias: string) => void
}

export const useSessionStore = create<SessionStore>((set) => ({
  region: null,
  sessionId: null,
  fps: 15,
  alias: '',
  setRegion: (region) => set((state) => ({ ...state, region })),
  setSessionId: (sessionId) => set((state) => ({ ...state, sessionId })),
  setFps: (fps) => set((state) => ({ ...state, fps })),
  setAlias: (alias) => set((state) => ({ ...state, alias })),
}))
