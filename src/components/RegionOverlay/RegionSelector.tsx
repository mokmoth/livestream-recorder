import { useState, useCallback, useEffect, useRef } from 'react'
import { emitTo } from '@tauri-apps/api/event'
import { getCurrentWindow } from '@tauri-apps/api/window'
import type { RegionCoords } from '../../stores/sessionStore'

const MIN_SIZE = 100

type Phase = 'draw' | 'adjust'

type HandlePosition =
  | 'nw' | 'n' | 'ne'
  | 'w' | 'e'
  | 'sw' | 's' | 'se'

interface DragState {
  startX: number
  startY: number
  currentX: number
  currentY: number
}

interface AdjustDragState {
  handle: HandlePosition | 'body'
  startMouseX: number
  startMouseY: number
  startRegion: RegionCoords
}

function normalizeRegion(drag: DragState): RegionCoords {
  const x = Math.min(drag.startX, drag.currentX)
  const y = Math.min(drag.startY, drag.currentY)
  const width = Math.max(Math.abs(drag.currentX - drag.startX), MIN_SIZE)
  const height = Math.max(Math.abs(drag.currentY - drag.startY), MIN_SIZE)
  return { x, y, width, height }
}

const HANDLE_POSITIONS: HandlePosition[] = ['nw', 'n', 'ne', 'w', 'e', 'sw', 's', 'se']

function getHandleStyle(position: HandlePosition, region: RegionCoords): React.CSSProperties {
  const { x, y, width, height } = region
  const size = 8
  const half = size / 2

  const posMap: Record<HandlePosition, { left: number; top: number }> = {
    nw: { left: x - half, top: y - half },
    n:  { left: x + width / 2 - half, top: y - half },
    ne: { left: x + width - half, top: y - half },
    w:  { left: x - half, top: y + height / 2 - half },
    e:  { left: x + width - half, top: y + height / 2 - half },
    sw: { left: x - half, top: y + height - half },
    s:  { left: x + width / 2 - half, top: y + height - half },
    se: { left: x + width - half, top: y + height - half },
  }

  const cursorMap: Record<HandlePosition, string> = {
    nw: 'nwse-resize', ne: 'nesw-resize',
    sw: 'nesw-resize', se: 'nwse-resize',
    n: 'ns-resize', s: 'ns-resize',
    w: 'ew-resize', e: 'ew-resize',
  }

  return {
    position: 'fixed',
    left: posMap[position].left,
    top: posMap[position].top,
    width: size,
    height: size,
    cursor: cursorMap[position],
    backgroundColor: '#3b82f6',
    border: '1px solid white',
    zIndex: 10001,
  }
}

function applyHandleResize(
  handle: HandlePosition,
  dx: number,
  dy: number,
  startRegion: RegionCoords
): RegionCoords {
  let { x, y, width, height } = startRegion

  if (handle.includes('w')) {
    const newWidth = Math.max(MIN_SIZE, width - dx)
    const delta = width - newWidth
    x = x + delta
    width = newWidth
  }
  if (handle.includes('e')) {
    width = Math.max(MIN_SIZE, width + dx)
  }
  if (handle.includes('n')) {
    const newHeight = Math.max(MIN_SIZE, height - dy)
    const delta = height - newHeight
    y = y + delta
    height = newHeight
  }
  if (handle.includes('s')) {
    height = Math.max(MIN_SIZE, height + dy)
  }

  return { x, y, width, height }
}

export default function RegionSelector() {
  const [phase, setPhase] = useState<Phase>('draw')
  const [drag, setDrag] = useState<DragState | null>(null)
  const [region, setRegion] = useState<RegionCoords | null>(null)
  const adjustDragRef = useRef<AdjustDragState | null>(null)
  const overlayRef = useRef<HTMLDivElement>(null)

  const confirmRegion = useCallback(async () => {
    if (!region) return
    const finalRegion = {
      x: region.x,
      y: region.y,
      width: Math.max(region.width, MIN_SIZE),
      height: Math.max(region.height, MIN_SIZE),
    }
    try {
      await emitTo('main', 'region:selected', finalRegion)
    } catch (e) {
      console.error('emitTo region:selected failed:', e)
    }
    await getCurrentWindow().close()
  }, [region])

  const cancelRegion = useCallback(async () => {
    await getCurrentWindow().close()
  }, [])

  // Reset back to draw phase so user can redraw the selection
  const resetRegion = useCallback(() => {
    setRegion(null)
    setDrag(null)
    setPhase('draw')
    adjustDragRef.current = null
  }, [])

  // Use window-level keyboard listener — more reliable than onKeyDown on a div
  // because it doesn't depend on DOM focus which can be lost in transparent windows.
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (phase === 'adjust') {
          resetRegion()
        } else {
          cancelRegion()
        }
      } else if (e.key === 'Enter' && phase === 'adjust') {
        confirmRegion()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [phase, confirmRegion, cancelRegion, resetRegion])

  // Draw phase handlers
  const handleMouseDown = useCallback(
    (e: React.MouseEvent) => {
      if (phase !== 'draw') return
      e.preventDefault()
      setDrag({
        startX: e.clientX,
        startY: e.clientY,
        currentX: e.clientX,
        currentY: e.clientY,
      })
    },
    [phase]
  )

  const handleMouseMove = useCallback(
    (e: React.MouseEvent) => {
      if (phase === 'draw' && drag) {
        setDrag((prev) =>
          prev
            ? { ...prev, currentX: e.clientX, currentY: e.clientY }
            : null
        )
        return
      }

      // Adjust phase: handle dragging
      if (phase === 'adjust' && adjustDragRef.current && region) {
        const { handle, startMouseX, startMouseY, startRegion } =
          adjustDragRef.current
        const dx = e.clientX - startMouseX
        const dy = e.clientY - startMouseY

        if (handle === 'body') {
          setRegion({
            ...startRegion,
            x: startRegion.x + dx,
            y: startRegion.y + dy,
          })
        } else {
          setRegion(applyHandleResize(handle, dx, dy, startRegion))
        }
      }
    },
    [phase, drag, region]
  )

  const handleMouseUp = useCallback(
    (e: React.MouseEvent) => {
      if (phase === 'draw' && drag) {
        const normalized = normalizeRegion({
          ...drag,
          currentX: e.clientX,
          currentY: e.clientY,
        })
        setRegion(normalized)
        setDrag(null)
        setPhase('adjust')
        return
      }

      if (phase === 'adjust') {
        adjustDragRef.current = null
      }
    },
    [phase, drag]
  )

  // Handle mouseup outside overlay during adjust
  useEffect(() => {
    const handler = () => {
      if (adjustDragRef.current) {
        adjustDragRef.current = null
      }
    }
    window.addEventListener('mouseup', handler)
    return () => window.removeEventListener('mouseup', handler)
  }, [])

  const startHandleDrag = useCallback(
    (handle: HandlePosition | 'body') =>
      (e: React.MouseEvent) => {
        if (!region) return
        e.stopPropagation()
        e.preventDefault()
        adjustDragRef.current = {
          handle,
          startMouseX: e.clientX,
          startMouseY: e.clientY,
          startRegion: { ...region },
        }
      },
    [region]
  )

  const drawingRect =
    drag
      ? {
          x: Math.min(drag.startX, drag.currentX),
          y: Math.min(drag.startY, drag.currentY),
          width: Math.abs(drag.currentX - drag.startX),
          height: Math.abs(drag.currentY - drag.startY),
        }
      : null

  const displayDimensions =
    phase === 'adjust' && region
      ? `${region.width}x${region.height}`
      : drawingRect
      ? `${drawingRect.width}x${drawingRect.height}`
      : null

  return (
    <div
      ref={overlayRef}
      data-testid="region-overlay"
      tabIndex={0}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      style={{
        position: 'fixed',
        inset: 0,
        cursor: phase === 'draw' ? 'crosshair' : 'default',
        backgroundColor: 'rgba(0, 0, 0, 0.2)',
        zIndex: 9999,
        userSelect: 'none',
      }}
    >
      {/* Always-visible close button at top-right */}
      <button
        data-testid="close-overlay-button"
        onClick={(e) => { e.stopPropagation(); cancelRegion() }}
        onMouseDown={(e) => e.stopPropagation()}
        style={{
          position: 'fixed',
          top: 16,
          right: 16,
          zIndex: 10010,
          padding: '8px 16px',
          backgroundColor: 'rgba(220, 38, 38, 0.85)',
          color: 'white',
          border: 'none',
          borderRadius: '8px',
          cursor: 'pointer',
          fontSize: '14px',
          fontWeight: 600,
          backdropFilter: 'blur(4px)',
        }}
      >
        ✕ 关闭
      </button>
      {/* Hint text at top-center */}
      {phase === 'draw' && (
        <div
          style={{
            position: 'fixed',
            top: 16,
            left: '50%',
            transform: 'translateX(-50%)',
            zIndex: 10010,
            color: 'white',
            fontSize: '14px',
            backgroundColor: 'rgba(0,0,0,0.6)',
            padding: '8px 16px',
            borderRadius: '8px',
            pointerEvents: 'none',
          }}
        >
          拖拽鼠标画出录制区域 · 按 Esc 关闭
        </div>
      )}
      {/* Draw phase: rubber-band rectangle */}
      {drawingRect && drawingRect.width > 0 && drawingRect.height > 0 && (
        <div
          data-testid="rubber-band"
          style={{
            position: 'fixed',
            left: drawingRect.x,
            top: drawingRect.y,
            width: drawingRect.width,
            height: drawingRect.height,
            border: '2px dashed #60a5fa',
            backgroundColor: 'rgba(59, 130, 246, 0.1)',
            zIndex: 10000,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Adjust phase: region with resize handles */}
      {phase === 'adjust' && region && (
        <>
          {/* Region body */}
          <div
            data-testid="selected-region"
            onMouseDown={startHandleDrag('body')}
            style={{
              position: 'fixed',
              left: region.x,
              top: region.y,
              width: region.width,
              height: region.height,
              border: '2px solid #60a5fa',
              backgroundColor: 'rgba(59, 130, 246, 0.1)',
              cursor: 'move',
              zIndex: 10000,
            }}
          />

          {/* 8 resize handles */}
          {HANDLE_POSITIONS.map((pos) => (
            <div
              key={pos}
              data-testid={`resize-handle-${pos}`}
              onMouseDown={startHandleDrag(pos)}
              style={getHandleStyle(pos, region)}
            />
          ))}

          {/* Confirm / Reset buttons */}
          <div
            style={{
              position: 'fixed',
              left: region.x + region.width / 2 - 80,
              top: region.y + region.height + 12,
              zIndex: 10002,
              display: 'flex',
              gap: '8px',
            }}
          >
            <button
              data-testid="reset-button"
              onClick={resetRegion}
              style={{
                padding: '8px 16px',
                backgroundColor: '#6b7280',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                cursor: 'pointer',
                fontSize: '14px',
              }}
            >
              重新选
            </button>
            <button
              data-testid="confirm-button"
              onClick={confirmRegion}
              style={{
                padding: '8px 20px',
                backgroundColor: '#3b82f6',
                color: 'white',
                border: 'none',
                borderRadius: '6px',
                cursor: 'pointer',
                fontSize: '14px',
              }}
            >
              确认选区
            </button>
          </div>
        </>
      )}

      {/* Dimension text */}
      {displayDimensions && (
        <div
          data-testid="dimension-text"
          style={{
            position: 'fixed',
            left: drag ? drag.currentX + 10 : region ? region.x + region.width + 10 : 0,
            top: drag ? drag.currentY + 10 : region ? region.y : 0,
            color: 'white',
            fontSize: '12px',
            backgroundColor: 'rgba(0,0,0,0.6)',
            padding: '2px 6px',
            borderRadius: '3px',
            zIndex: 10002,
            pointerEvents: 'none',
          }}
        >
          {displayDimensions}
        </div>
      )}
    </div>
  )
}
