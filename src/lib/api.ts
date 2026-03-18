import { AiStatsResponse, RegionCoords, SessionStatusResponse } from '../stores/sessionStore'

const SIDECAR_URL = 'http://127.0.0.1:8008'

interface StartSessionConfig {
  region: RegionCoords
  fps: number
  alias?: string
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
