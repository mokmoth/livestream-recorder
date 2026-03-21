import { useState, useCallback } from 'react'
import { WebviewWindow } from '@tauri-apps/api/webviewWindow'
import { listen } from '@tauri-apps/api/event'
import { useMultiSessionStore } from '../../stores/multiSessionStore'
import { startSession, stopSession } from '../../lib/api'
import type { RegionCoords } from '../../stores/sessionStore'

const FPS_OPTIONS = [5, 15, 30] as const

interface CaptureControlsProps {
  slotId: string
  isRecording: boolean
}

export default function CaptureControls({ slotId, isRecording }: CaptureControlsProps) {
  const slot = useMultiSessionStore((state) =>
    state.slots.find((s) => s.slotId === slotId)
  )
  const setRegion = useMultiSessionStore((state) => state.setRegion)
  const setSessionId = useMultiSessionStore((state) => state.setSessionId)
  const setFps = useMultiSessionStore((state) => state.setFps)
  const setAlias = useMultiSessionStore((state) => state.setAlias)

  const [isStarting, setIsStarting] = useState(false)
  const [isStopping, setIsStopping] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const region = slot?.region ?? null
  const sessionId = slot?.sessionId ?? null
  const fps = slot?.fps ?? 15
  const alias = slot?.alias ?? ''

  const borderLabel = `recording-border-${slotId}`

  const openRegionSelector = useCallback(async () => {
    try {
      const unlisten = await listen<RegionCoords>('region:selected', (event) => {
        setRegion(slotId, event.payload)
        unlisten()
      })

      const overlay = new WebviewWindow('region-selector', {
        url: '/region-selector',
        transparent: true,
        decorations: false,
        alwaysOnTop: true,
        fullscreen: true,
        skipTaskbar: true,
      })

      overlay.once('tauri://error', () => {
        unlisten()
      })
    } catch (err) {
      setError(
        `无法打开区域选择器: ${err instanceof Error ? err.message : String(err)}`
      )
    }
  }, [slotId, setRegion])

  const spawnBorderWindow = useCallback(
    (captureRegion: RegionCoords) => {
      try {
        const win = new WebviewWindow(borderLabel, {
          url: '/recording-border',
          transparent: true,
          decorations: false,
          alwaysOnTop: true,
          skipTaskbar: true,
          x: captureRegion.x,
          y: captureRegion.y,
          width: captureRegion.width,
          height: captureRegion.height,
        })

        win.once('tauri://created', () => {
          void win.setIgnoreCursorEvents(true)
        })
      } catch {
        // Border is cosmetic — log but don't block recording
      }
    },
    [borderLabel]
  )

  const closeBorderWindow = useCallback(async () => {
    try {
      const win = await WebviewWindow.getByLabel(borderLabel)
      await win?.close()
    } catch {
      // Window may already be closed
    }
  }, [borderLabel])

  const handleStart = useCallback(async () => {
    if (!region) return
    setError(null)
    setIsStarting(true)
    try {
      const response = await startSession({
        region,
        fps,
        alias: alias || undefined,
        slot_id: slotId,
      })
      setSessionId(slotId, response.session_id)
      spawnBorderWindow(region)
    } catch (err) {
      setError(`启动失败: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setIsStarting(false)
    }
  }, [region, fps, alias, slotId, setSessionId, spawnBorderWindow])

  const handleStop = useCallback(async () => {
    if (!sessionId) return
    setError(null)
    setIsStopping(true)
    try {
      await stopSession(sessionId)
      setSessionId(slotId, null)
      await closeBorderWindow()
    } catch (err) {
      setError(`停止失败: ${err instanceof Error ? err.message : String(err)}`)
    } finally {
      setIsStopping(false)
    }
  }, [sessionId, slotId, setSessionId, closeBorderWindow])

  return (
    <div className="flex flex-col gap-3">
      {/* Region selector and FPS row */}
      <div className="flex items-center gap-2">
        <button
          onClick={openRegionSelector}
          disabled={isRecording}
          className="px-3 py-1.5 text-sm bg-gray-700 hover:bg-gray-600 disabled:opacity-50 disabled:cursor-not-allowed text-gray-100 rounded-md transition-colors"
        >
          选择区域
        </button>

        <select
          value={fps}
          onChange={(e) => setFps(slotId, Number(e.target.value))}
          disabled={isRecording}
          className="px-2 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {FPS_OPTIONS.map((f) => (
            <option key={f} value={f}>
              {f} FPS
            </option>
          ))}
        </select>
      </div>

      {/* Alias input */}
      {!isRecording && (
        <input
          type="text"
          placeholder="录制别名（可选）"
          value={alias}
          onChange={(e) => setAlias(slotId, e.target.value)}
          className="px-3 py-1.5 text-sm bg-gray-700 text-gray-100 rounded-md border border-gray-600 placeholder-gray-500 focus:outline-none focus:border-blue-500"
        />
      )}

      {/* Start / Stop buttons */}
      <div className="flex gap-2">
        {!isRecording && (
          <button
            onClick={handleStart}
            disabled={!region || isStarting}
            className="px-4 py-2 text-sm font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-md transition-colors"
          >
            {isStarting ? '启动中...' : '开始录制'}
          </button>
        )}

        {isRecording && (
          <button
            onClick={handleStop}
            disabled={isStopping}
            className="px-4 py-2 text-sm font-medium bg-red-600 hover:bg-red-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-md transition-colors"
          >
            {isStopping ? '停止中...' : '停止录制'}
          </button>
        )}
      </div>

      {/* Error message */}
      {error && (
        <p className="text-xs text-red-400">{error}</p>
      )}
    </div>
  )
}
