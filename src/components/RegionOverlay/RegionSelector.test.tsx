import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, act } from '@testing-library/react'
import RegionSelector from './RegionSelector'

// Mock Tauri APIs
const mockEmit = vi.fn()
const mockClose = vi.fn()

vi.mock('@tauri-apps/api/event', () => ({
  emit: (...args: unknown[]) => mockEmit(...args),
}))

vi.mock('@tauri-apps/api/window', () => ({
  getCurrentWindow: () => ({ close: mockClose }),
}))

describe('RegionSelector', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  afterEach(() => {
    vi.clearAllMocks()
  })

  it('renders a full-screen overlay', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')
    expect(overlay).toBeDefined()
  })

  it('starts in draw phase with crosshair cursor', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')
    expect(overlay.style.cursor).toBe('crosshair')
  })

  it('transitions to adjust phase after mousedown/mousemove/mouseup sequence', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    // Draw phase: mousedown, mousemove, mouseup
    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 300, clientY: 300 })
    fireEvent.mouseUp(overlay, { clientX: 300, clientY: 300 })

    // Should be in adjust phase — confirm button appears
    expect(screen.getByTestId('confirm-button')).toBeDefined()
    // Should NOT have called emit or close yet
    expect(mockEmit).not.toHaveBeenCalled()
    expect(mockClose).not.toHaveBeenCalled()
  })

  it('shows rubber-band rectangle while dragging', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 300, clientY: 250 })

    const rubber = screen.getByTestId('rubber-band')
    expect(rubber).toBeDefined()
  })

  it('shows 8 resize handles in adjustment phase', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 400, clientY: 350 })
    fireEvent.mouseUp(overlay, { clientX: 400, clientY: 350 })

    const handles = screen.getAllByTestId(/^resize-handle-/)
    expect(handles).toHaveLength(8)
  })

  it('shows dimension text while dragging', () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 400, clientY: 350 })

    const dimText = screen.getByTestId('dimension-text')
    expect(dimText.textContent).toMatch(/\d+x\d+/)
  })

  it('confirm button emits region:selected event with correct coordinates and closes window', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 400, clientY: 350 })
    fireEvent.mouseUp(overlay, { clientX: 400, clientY: 350 })

    const confirmBtn = screen.getByTestId('confirm-button')
    await act(async () => {
      fireEvent.click(confirmBtn)
    })

    expect(mockEmit).toHaveBeenCalledWith('region:selected', {
      x: 100,
      y: 100,
      width: 300,
      height: 250,
    })
    expect(mockClose).toHaveBeenCalled()
  })

  it('Escape key closes without emitting in draw phase', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    await act(async () => {
      fireEvent.keyDown(overlay, { key: 'Escape' })
    })

    expect(mockEmit).not.toHaveBeenCalled()
    expect(mockClose).toHaveBeenCalled()
  })

  it('Escape key cancels and closes in adjust phase without emitting', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 400, clientY: 350 })
    fireEvent.mouseUp(overlay, { clientX: 400, clientY: 350 })

    await act(async () => {
      fireEvent.keyDown(overlay, { key: 'Escape' })
    })

    expect(mockEmit).not.toHaveBeenCalled()
    expect(mockClose).toHaveBeenCalled()
  })

  it('Enter key confirms in adjust phase', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 400, clientY: 350 })
    fireEvent.mouseUp(overlay, { clientX: 400, clientY: 350 })

    await act(async () => {
      fireEvent.keyDown(overlay, { key: 'Enter' })
    })

    expect(mockEmit).toHaveBeenCalledWith('region:selected', expect.objectContaining({
      x: 100,
      y: 100,
      width: 300,
      height: 250,
    }))
    expect(mockClose).toHaveBeenCalled()
  })

  it('normalizes coordinates for reverse drag (handles drag in any direction)', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    // Drag from bottom-right to top-left
    fireEvent.mouseDown(overlay, { clientX: 400, clientY: 350 })
    fireEvent.mouseMove(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseUp(overlay, { clientX: 100, clientY: 100 })

    const confirmBtn = screen.getByTestId('confirm-button')
    await act(async () => {
      fireEvent.click(confirmBtn)
    })

    expect(mockEmit).toHaveBeenCalledWith('region:selected', {
      x: 100,
      y: 100,
      width: 300,
      height: 250,
    })
  })

  it('enforces minimum region size of 100x100', async () => {
    render(<RegionSelector />)
    const overlay = screen.getByTestId('region-overlay')

    // Draw a very small region
    fireEvent.mouseDown(overlay, { clientX: 100, clientY: 100 })
    fireEvent.mouseMove(overlay, { clientX: 120, clientY: 120 })
    fireEvent.mouseUp(overlay, { clientX: 120, clientY: 120 })

    const confirmBtn = screen.getByTestId('confirm-button')
    await act(async () => {
      fireEvent.click(confirmBtn)
    })

    expect(mockEmit).toHaveBeenCalledWith('region:selected', expect.objectContaining({
      width: 100,
      height: 100,
    }))
  })
})
