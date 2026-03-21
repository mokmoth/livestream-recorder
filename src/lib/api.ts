import { AiStatsResponse, RegionCoords, SessionStatusResponse } from '../stores/sessionStore'

const SIDECAR_URL = 'http://127.0.0.1:8008'

// --- History / Report types ---

export interface SessionSummaryInfo {
  dir_name: string
  alias: string
  date: string
  start_time: string
  duration_seconds: number | null
  has_transcript: boolean
  has_summary: boolean
  summary_status: string
  transcript_count: number
  screenshot_count: number
  danmaku_count: number
  thumbnail_path: string | null
}

export interface TimelineEvent {
  timestamp_sec: number
  event_type: 'transcript' | 'screenshot' | 'danmaku' | 'danmaku_group'
  content: Record<string, unknown>
}

export interface SummaryChapter {
  heading: string
  time_range: string
  summary: string
  audience_feedback?: string
}

export interface SummaryResult {
  title: string
  overall_tone: string
  chapters: SummaryChapter[]
}

export interface ReportResponse {
  session_dir: string
  events: TimelineEvent[]
  summary: SummaryResult | null
}

export interface SearchResult {
  session_id: string
  event_type: string
  text: string
}

// --- Session management types ---

interface StartSessionConfig {
  region: RegionCoords
  fps: number
  alias?: string
  slot_id?: string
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
    ...(config.slot_id ? { slot_id: config.slot_id } : {}),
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

export async function fetchAiStats(
  sessionId: string
): Promise<AiStatsResponse> {
  const response = await fetch(
    `${SIDECAR_URL}/session/${sessionId}/ai-stats`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<AiStatsResponse>(response)
}

// --- History / Report API functions ---

export async function fetchSessions(): Promise<SessionSummaryInfo[]> {
  const response = await fetch(`${SIDECAR_URL}/sessions`).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionSummaryInfo[]>(response)
}

export async function fetchReport(dirName: string): Promise<ReportResponse> {
  const response = await fetch(
    `${SIDECAR_URL}/session/${encodeURIComponent(dirName)}/report`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<ReportResponse>(response)
}

export async function deleteSession(dirName: string): Promise<void> {
  const response = await fetch(
    `${SIDECAR_URL}/sessions/${encodeURIComponent(dirName)}`,
    { method: 'DELETE' }
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  if (!response.ok) {
    const text = await response.text().catch(() => 'Unknown error')
    throw new Error(`HTTP ${response.status}: ${text}`)
  }
}

export async function searchSessions(
  query: string,
  dateFrom?: string,
  dateTo?: string
): Promise<SearchResult[]> {
  const params = new URLSearchParams({ q: query })
  if (dateFrom) {
    params.set('date_from', dateFrom)
  }
  if (dateTo) {
    params.set('date_to', dateTo)
  }

  const response = await fetch(
    `${SIDECAR_URL}/sessions/search?${params.toString()}`
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SearchResult[]>(response)
}

export async function exportPdf(
  dirName: string,
  outputPath: string,
  sections: string[]
): Promise<void> {
  const response = await fetch(
    `${SIDECAR_URL}/session/${encodeURIComponent(dirName)}/export/pdf`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ output_path: outputPath, sections }),
    }
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  if (!response.ok) {
    const text = await response.text().catch(() => 'Unknown error')
    throw new Error(`HTTP ${response.status}: ${text}`)
  }
}

export async function exportMarkdown(
  dirName: string,
  outputDir: string,
  sections: string[]
): Promise<void> {
  const response = await fetch(
    `${SIDECAR_URL}/session/${encodeURIComponent(dirName)}/export/markdown`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ output_dir: outputDir, sections }),
    }
  ).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  if (!response.ok) {
    const text = await response.text().catch(() => 'Unknown error')
    throw new Error(`HTTP ${response.status}: ${text}`)
  }
}

// --- Undo auto-stop ---

export async function undoAutoStop(
  sessionId: string
): Promise<SessionStatusResponse> {
  const response = await fetch(`${SIDECAR_URL}/session/${sessionId}/undo-stop`, {
    method: 'POST',
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse>(response)
}

// --- Multi-session API functions ---

export async function stopAllSessions(): Promise<SessionStatusResponse[]> {
  const response = await fetch(`${SIDECAR_URL}/session/stop-all`, {
    method: 'POST',
  }).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse[]>(response)
}

export async function fetchActiveSessions(): Promise<SessionStatusResponse[]> {
  const response = await fetch(`${SIDECAR_URL}/session/active`).catch((err: unknown) => {
    throw new Error(`Failed to connect to sidecar: ${err instanceof Error ? err.message : String(err)}`)
  })

  return handleResponse<SessionStatusResponse[]>(response)
}
