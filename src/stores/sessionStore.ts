import { create } from 'zustand'
import { persist } from 'zustand/middleware'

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

export interface ExtractionStatus {
  pipeline: string
  status: string
  progress: number
  error_msg: string | null
}

export interface RecordingEntry {
  dir_name: string
  dir_path: string
  video_path: string | null
  audio_path: string | null
  video_size_bytes: number
  audio_size_bytes: number
  created_at: string
  extraction_status: ExtractionStatus[]
  analysis_status: string | null
  report_path: string | null
}

interface SessionStore {
  region: RegionCoords | null
  sessionId: string | null
  fps: number
  alias: string
  enableAnalysis: boolean
  apiBaseUrl: string
  apiModel: string
  apiKey: string
  asrAppKey: string
  asrAccessKey: string
  asrMode: string  // 'cloud' | 'local' | 'auto'
  whisperModel: string
  danmakuRegion: RegionCoords | null
  audioDeviceIndex: number
  contentType: string
  customPrompt: string
  autoAnalyze: boolean
  promptTemplates: Record<string, string>
  setRegion: (region: RegionCoords) => void
  setSessionId: (id: string | null) => void
  setFps: (fps: number) => void
  setAlias: (alias: string) => void
  setEnableAnalysis: (v: boolean) => void
  setApiBaseUrl: (v: string) => void
  setApiModel: (v: string) => void
  setApiKey: (v: string) => void
  setAsrAppKey: (v: string) => void
  setAsrAccessKey: (v: string) => void
  setAsrMode: (v: string) => void
  setWhisperModel: (v: string) => void
  setDanmakuRegion: (r: RegionCoords | null) => void
  setAudioDeviceIndex: (v: number) => void
  setContentType: (v: string) => void
  setCustomPrompt: (v: string) => void
  setAutoAnalyze: (v: boolean) => void
  setPromptTemplates: (v: Record<string, string>) => void
  storagePath: string
  setStoragePath: (v: string) => void
  currentView: 'main' | { type: 'session-detail'; dirName: string; seekTo?: number }
  navigateTo: (view: 'main' | { type: 'session-detail'; dirName: string; seekTo?: number }) => void
}

export const useSessionStore = create<SessionStore>()(
  persist(
    (set) => ({
      region: null,
      sessionId: null,
      fps: 15,
      alias: '',
      enableAnalysis: false,
      apiBaseUrl: 'https://ark.cn-beijing.volces.com/api/coding/v3',
      apiModel: '',
      apiKey: '',
      asrAppKey: '',
      asrAccessKey: '',
      asrMode: 'auto',
      whisperModel: 'base',
      danmakuRegion: null,
      audioDeviceIndex: 0,
      contentType: 'auto',
      customPrompt: '',
      autoAnalyze: true,
      promptTemplates: {},
      storagePath: '',
      setRegion: (region) => set((state) => ({ ...state, region })),
      setSessionId: (sessionId) => set((state) => ({ ...state, sessionId })),
      setFps: (fps) => set((state) => ({ ...state, fps })),
      setAlias: (alias) => set((state) => ({ ...state, alias })),
      setEnableAnalysis: (enableAnalysis) => set((state) => ({ ...state, enableAnalysis })),
      setApiBaseUrl: (apiBaseUrl) => set((state) => ({ ...state, apiBaseUrl })),
      setApiModel: (apiModel) => set((state) => ({ ...state, apiModel })),
      setApiKey: (apiKey) => set((state) => ({ ...state, apiKey })),
      setAsrAppKey: (asrAppKey) => set((state) => ({ ...state, asrAppKey })),
      setAsrAccessKey: (asrAccessKey) => set((state) => ({ ...state, asrAccessKey })),
      setAsrMode: (asrMode) => set((state) => ({ ...state, asrMode })),
      setWhisperModel: (whisperModel) => set((state) => ({ ...state, whisperModel })),
      setDanmakuRegion: (danmakuRegion) => set((state) => ({ ...state, danmakuRegion })),
      setAudioDeviceIndex: (audioDeviceIndex) => set((state) => ({ ...state, audioDeviceIndex })),
      setContentType: (contentType) => set((state) => ({ ...state, contentType })),
      setCustomPrompt: (customPrompt) => set((state) => ({ ...state, customPrompt })),
      setAutoAnalyze: (autoAnalyze) => set((state) => ({ ...state, autoAnalyze })),
      setPromptTemplates: (promptTemplates) => set((state) => ({ ...state, promptTemplates })),
      setStoragePath: (storagePath) => set((state) => ({ ...state, storagePath })),
      currentView: 'main' as const,
      navigateTo: (currentView) => set((state) => ({ ...state, currentView })),
    }),
    {
      name: 'session-settings',
      // Only persist config fields, not transient state like sessionId
      partialize: (state) => ({
        fps: state.fps,
        enableAnalysis: state.enableAnalysis,
        apiBaseUrl: state.apiBaseUrl,
        apiModel: state.apiModel,
        apiKey: state.apiKey,
        asrAppKey: state.asrAppKey,
        asrAccessKey: state.asrAccessKey,
        asrMode: state.asrMode,
        whisperModel: state.whisperModel,
        audioDeviceIndex: state.audioDeviceIndex,
        contentType: state.contentType,
        customPrompt: state.customPrompt,
        autoAnalyze: state.autoAnalyze,
        promptTemplates: state.promptTemplates,
        storagePath: state.storagePath,
      }),
    }
  )
)
