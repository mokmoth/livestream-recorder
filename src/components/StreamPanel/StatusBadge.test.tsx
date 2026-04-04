import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import StatusBadge from './StatusBadge'

describe('StatusBadge', () => {
  it('renders 空闲 label for idle status', () => {
    render(<StatusBadge status="idle" />)
    expect(screen.getByText('空闲')).toBeDefined()
  })

  it('renders 录制中 label for recording status', () => {
    render(<StatusBadge status="recording" />)
    expect(screen.getByText('录制中')).toBeDefined()
  })

  it('renders 停止中 label for stopping status', () => {
    render(<StatusBadge status="stopping" />)
    expect(screen.getByText('停止中')).toBeDefined()
  })

  it('renders 错误 label for error status', () => {
    render(<StatusBadge status="error" />)
    expect(screen.getByText('错误')).toBeDefined()
  })

  it('applies gray class for idle status', () => {
    render(<StatusBadge status="idle" />)
    const badge = screen.getByTestId('status-badge')
    expect(badge.className).toContain('gray')
  })

  it('applies red class for recording status', () => {
    render(<StatusBadge status="recording" />)
    const badge = screen.getByTestId('status-badge')
    expect(badge.className).toContain('red')
  })

  it('applies pulse animation for recording status', () => {
    render(<StatusBadge status="recording" />)
    const badge = screen.getByTestId('status-badge')
    expect(badge.className).toContain('animate-pulse')
  })

  it('applies yellow class for stopping status', () => {
    render(<StatusBadge status="stopping" />)
    const badge = screen.getByTestId('status-badge')
    expect(badge.className).toContain('yellow')
  })

  it('applies red class for error status', () => {
    render(<StatusBadge status="error" />)
    const badge = screen.getByTestId('status-badge')
    expect(badge.className).toContain('red')
  })
})
