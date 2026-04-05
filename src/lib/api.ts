import { RegionCoords, SessionStatusResponse, RecordingEntry } from '../stores/sessionStore'

// In dev mode (Vite), proxy through /sidecar to avoid WKWebView blocking direct localhost fetch.
// In production (Tauri custom protocol), use the direct sidecar URL.
const isDev = import.meta.env.DEV
const SIDECAR_URL = isDev ? '/sidecar' : 'http://127.0.0.1:8008'

interface StartSessionConfig {
  region: RegionCoords
  fps: number
  alias?: string
  enable_analysis?: boolean
  danmaku_region?: { left: number; top: number; width: number; height: number } | null
  api_base_url?: string
  api_model?: string
  api_key?: string
  asr_app_key?: string
  asr_access_key?: string
  asr_mode?: string
  whisper_model?: string
  audio_device_index?: number
  content_type?: string
  custom_prompt?: string
  auto_analyze?: boolean
}

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text().catch(() => 'Unknown error')
    throw new Error(`HTTP ${response.status}: ${text}`)
  }
  return response.json() as Promise<T>
}

export async function startSession(
  config: StartSessionConfig
): Promise<SessionStatusResponse> {
  const body = {
    region: {
      left: config.region.x,
      top: config.region.y,
      width: config.region.width,
      height: config.region.height,
    },
    fps: config.fps,
    ...(config.alias ? { alias: config.alias } : {}),
    enable_analysis: config.enable_analysis ?? false,
    ...(config.danmaku_region ? { danmaku_region: config.danmaku_region } : {}),
    ...(config.api_base_url ? { api_base_url: config.api_base_url } : {}),
    ...(config.api_model ? { api_model: config.api_model } : {}),
    ...(config.api_key ? { api_key: config.api_key } : {}),
    ...(config.asr_app_key ? { asr_app_key: config.asr_app_key } : {}),
    ...(config.asr_access_key ? { asr_access_key: config.asr_access_key } : {}),
    asr_mode: config.asr_mode ?? 'auto',
    whisper_model: config.whisper_model ?? 'base',
    audio_device_index: config.audio_device_index ?? 0,
    content_type: config.content_type ?? 'auto',
    custom_prompt: config.custom_prompt ?? '',
    auto_analyze: config.auto_analyze ?? true,
  }

  const response = await fetch(`${SIDECAR_URL}/session/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse>(response)
}

export async function stopSession(
  sessionId: string
): Promise<SessionStatusResponse> {
  const response = await fetch(`${SIDECAR_URL}/session/${sessionId}/stop`, {
    method: 'POST',
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse>(response)
}

export async function fetchSessionStatus(
  sessionId: string
): Promise<SessionStatusResponse> {
  const response = await fetch(
    `${SIDECAR_URL}/session/${sessionId}/status`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse>(response)
}

export async function fetchRecordings(): Promise<RecordingEntry[]> {
  const response = await fetch(`${SIDECAR_URL}/recordings`).catch(
    (err: unknown) => {
      throw new Error(
        `Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`
      )
    }
  )
  return handleResponse<RecordingEntry[]>(response)
}

export async function triggerAnalysis(
  sessionId: string,
  config: { content_type?: string; custom_prompt?: string; prompt_template?: string }
): Promise<{ status: string }> {
  const response = await fetch(`${SIDECAR_URL}/session/${sessionId}/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<{ status: string }>(response)
}

export async function triggerRecordingAnalysis(config: {
  dir_path: string
  api_base_url: string
  api_key: string
  api_model: string
  content_type?: string
  custom_prompt?: string
}): Promise<{ status: string }> {
  const response = await fetch(`${SIDECAR_URL}/recordings/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  }).catch((err: unknown) => {
    throw new Error(`Failed: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<{ status: string }>(response)
}

export async function fetchAudioDevices(): Promise<Array<{ index: number; name: string }>> {
  const response = await fetch(`${SIDECAR_URL}/devices/audio`).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<Array<{ index: number; name: string }>>(response)
}

export interface RecordingDetail {
  dir_name: string
  dir_path: string
  video_path: string | null
  audio_path: string | null
  video_segments: string[]
  transcripts: Array<{
    id: number; start_time: number; end_time: number; text: string; confidence: number; source: string
  }>
  keyframes: Array<{
    id: number; timestamp: number; image_path: string; ocr_text: string | null; scene_score: number; source: string
  }>
  danmaku: Array<{
    id: number; timestamp: number; text: string; source: string
  }>
  analysis_meta: {
    content_type: string; full_summary: string | null; status: string
  } | null
  analysis_segments: Array<{
    id: number; start_time: number; end_time: number; summary: string; key_info: string; events: string; content_type: string; status: string
  }>
}

export function getKeyframeUrl(dirName: string, imagePath: string): string {
  const filename = imagePath.split('/').pop() || ''
  return `${SIDECAR_URL}/recordings/${dirName}/keyframes/${filename}`
}

export function getVideoUrl(dirName: string): string {
  return `${SIDECAR_URL}/recordings/${dirName}/video`
}

export function getSegmentUrl(dirName: string, filename: string): string {
  return `${SIDECAR_URL}/recordings/${dirName}/video/${filename}`
}

export function getAudioUrl(dirName: string): string {
  return `${SIDECAR_URL}/recordings/${dirName}/audio`
}

export async function fetchInterrupted(): Promise<Array<{dir_name: string; started_at: string; segments_recorded: number; config: Record<string, unknown>}>> {
  const response = await fetch(`${SIDECAR_URL}/recordings/interrupted`).catch((err: unknown) => {
    throw new Error(`Failed: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse(response)
}

export async function dismissInterrupted(dirName: string): Promise<{status: string}> {
  const response = await fetch(`${SIDECAR_URL}/recordings/${dirName}/dismiss`, { method: 'POST' }).catch((err: unknown) => {
    throw new Error(`Failed: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse(response)
}

export async function fetchStoragePath(): Promise<{path: string; free_gb: number}> {
  const response = await fetch(`${SIDECAR_URL}/settings/storage-path`).catch((err: unknown) => {
    throw new Error(`Failed: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse(response)
}

export async function setStoragePath(path: string): Promise<{status: string}> {
  const response = await fetch(`${SIDECAR_URL}/settings/storage-path`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path }),
  }).catch((err: unknown) => {
    throw new Error(`Failed: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse(response)
}

export async function fetchRecordingDetail(dirName: string): Promise<RecordingDetail> {
  const response = await fetch(`${SIDECAR_URL}/recordings/${dirName}/detail`).catch(
    (err: unknown) => {
      throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
    }
  )
  return handleResponse<RecordingDetail>(response)
}

export interface SearchMatch {
  source: string
  timestamp: number
  end_time?: number
  text: string
}

export interface SearchResultGroup {
  dir_name: string
  matches: SearchMatch[]
}

export interface SearchResponse {
  query: string
  results: SearchResultGroup[]
}

export async function searchRecordings(query: string): Promise<SearchResponse> {
  const response = await fetch(
    `${SIDECAR_URL}/recordings/search?q=${encodeURIComponent(query)}`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })
  return handleResponse<SearchResponse>(response)
}
