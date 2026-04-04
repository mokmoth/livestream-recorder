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
