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
}

export interface RecordingEntry {
  dir_name: string
  dir_path: string
  video_path: string | null
  audio_path: string | null
  video_size_bytes: number
  audio_size_bytes: number
  created_at: string
}

interface SessionStore {
  region: RegionCoords | null
  sessionId: string | null
  fps: number
  alias: string
  enableAnalysis: boolean
  apiProvider: string
  apiKey: string
  danmakuRegion: RegionCoords | null
  setRegion: (region: RegionCoords) => void
  setSessionId: (id: string | null) => void
  setFps: (fps: number) => void
  setAlias: (alias: string) => void
  setEnableAnalysis: (v: boolean) => void
  setApiProvider: (v: string) => void
  setApiKey: (v: string) => void
  setDanmakuRegion: (r: RegionCoords | null) => void
}

export const useSessionStore = create<SessionStore>((set) => ({
  region: null,
  sessionId: null,
  fps: 15,
  alias: '',
  enableAnalysis: false,
  apiProvider: '',
  apiKey: '',
  danmakuRegion: null,
  setRegion: (region) => set((state) => ({ ...state, region })),
  setSessionId: (sessionId) => set((state) => ({ ...state, sessionId })),
  setFps: (fps) => set((state) => ({ ...state, fps })),
  setAlias: (alias) => set((state) => ({ ...state, alias })),
  setEnableAnalysis: (enableAnalysis) => set((state) => ({ ...state, enableAnalysis })),
  setApiProvider: (apiProvider) => set((state) => ({ ...state, apiProvider })),
  setApiKey: (apiKey) => set((state) => ({ ...state, apiKey })),
  setDanmakuRegion: (danmakuRegion) => set((state) => ({ ...state, danmakuRegion })),
}))
