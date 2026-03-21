import { useState, useEffect, useCallback } from 'react'
import { WebviewWindow } from '@tauri-apps/api/webviewWindow'
import { useMultiSessionStore } from '../stores/multiSessionStore'
import { stopAllSessions } from '../lib/api'
import StreamPanel from './StreamPanel/StreamPanel'

const MAX_SLOTS = 3

export default function MultiStreamContainer() {
  const slots = useMultiSessionStore((state) => state.slots)
  const addSlot = useMultiSessionStore((state) => state.addSlot)
  const removeSlot = useMultiSessionStore((state) => state.removeSlot)
  const setSessionId = useMultiSessionStore((state) => state.setSessionId)

  const [isStopping, setIsStopping] = useState(false)
  const [cpuWarning, setCpuWarning] = useState(false)

  const hasRecording = slots.some((s) => s.sessionId !== null)
  const isMaxSlots = slots.length >= MAX_SLOTS

  const handleAddSlot = useCallback(() => {
    if (isMaxSlots) return
    addSlot()
    if (slots.length + 1 >= MAX_SLOTS) {
      setCpuWarning(true)
    }
  }, [isMaxSlots, addSlot, slots.length])

  useEffect(() => {
    if (!cpuWarning) return
    const timer = setTimeout(() => setCpuWarning(false), 5000)
    return () => clearTimeout(timer)
  }, [cpuWarning])

  const handleRemoveSlot = useCallback(
    (slotId: string) => {
      const slot = slots.find((s) => s.slotId === slotId)
      if (slot?.sessionId !== null) return
      removeSlot(slotId)
    },
    [slots, removeSlot]
  )

  const handleStopAll = useCallback(async () => {
    setIsStopping(true)
    try {
      await stopAllSessions()
      for (const slot of slots) {
        if (slot.sessionId !== null) {
          setSessionId(slot.slotId, null)
          try {
            const win = await WebviewWindow.getByLabel(`recording-border-${slot.slotId}`)
            await win?.close()
          } catch {
            // Border window may already be closed
          }
        }
      }
    } catch {
      // Error stopping — individual panels will show their own errors via status polling
    } finally {
      setIsStopping(false)
    }
  }, [slots, setSessionId])

  return (
    <div className="flex flex-col gap-4">
      {/* Stop All button */}
      {hasRecording && (
        <div className="flex justify-end">
          <button
            onClick={handleStopAll}
            disabled={isStopping}
            className="px-4 py-2 text-sm font-medium bg-red-600 hover:bg-red-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-md transition-colors"
          >
            {isStopping ? '停止中...' : '全部停止'}
          </button>
        </div>
      )}

      {/* CPU warning */}
      {cpuWarning && (
        <div className="px-4 py-2 text-sm text-yellow-200 bg-yellow-900/50 border border-yellow-700 rounded-lg">
          注意：同时录制 3 路直播可能影响性能
        </div>
      )}

      {/* Stream panels */}
      {slots.map((slot) => (
        <div key={slot.slotId} className="relative">
          {/* Remove button — only for idle panels when more than 1 panel exists */}
          {slot.sessionId === null && slots.length > 1 && (
            <button
              onClick={() => handleRemoveSlot(slot.slotId)}
              className="absolute top-3 right-3 z-10 w-6 h-6 flex items-center justify-center text-gray-500 hover:text-red-400 hover:bg-gray-800 rounded transition-colors"
              title="移除面板"
            >
              x
            </button>
          )}
          <StreamPanel slotId={slot.slotId} />
        </div>
      ))}

      {/* Add slot button */}
      <button
        onClick={handleAddSlot}
        disabled={isMaxSlots}
        className="px-4 py-2 text-sm border border-dashed border-gray-700 hover:border-gray-500 disabled:opacity-40 disabled:cursor-not-allowed text-gray-400 hover:text-gray-200 rounded-xl transition-colors"
        title={isMaxSlots ? '已达最大数量' : undefined}
      >
        {isMaxSlots ? '已达最大数量' : '+ 添加直播'}
      </button>
    </div>
  )
}
