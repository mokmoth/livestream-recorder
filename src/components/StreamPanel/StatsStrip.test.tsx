import { describe, it, expect } from 'vitest'
import { render, screen } from '@testing-library/react'
import StatsStrip from './StatsStrip'

describe('StatsStrip', () => {
  const baseProps = {
    duration: 3661,
    fileSize: 1024 * 1024 * 5,
    cpuPercent: 12.5,
  }

  it('renders duration in HH:MM:SS format', () => {
    render(<StatsStrip {...baseProps} />)
    expect(screen.getByText('01:01:01')).toBeDefined()
  })

  it('renders file size label', () => {
    render(<StatsStrip {...baseProps} />)
    expect(screen.getByText('大小')).toBeDefined()
  })

  it('renders CPU percent label', () => {
    render(<StatsStrip {...baseProps} />)
    expect(screen.getByText('CPU')).toBeDefined()
  })

  it('has stats-strip test id', () => {
    render(<StatsStrip {...baseProps} />)
    expect(screen.getByTestId('stats-strip')).toBeDefined()
  })

  // AI stats tests
  describe('AI stats', () => {
    it('renders screenshot count with 截图 label when screenshotCount provided', () => {
      render(<StatsStrip {...baseProps} screenshotCount={7} />)
      expect(screen.getByText('截图')).toBeDefined()
      expect(screen.getByText('7')).toBeDefined()
    })

    it('renders danmaku count with 弹幕 label when danmakuCount provided', () => {
      render(<StatsStrip {...baseProps} danmakuCount={42} />)
      expect(screen.getByText('弹幕')).toBeDefined()
      expect(screen.getByText('42')).toBeDefined()
    })

    it('renders 转写 label when sttStatus provided', () => {
      render(<StatsStrip {...baseProps} sttStatus="none" />)
      expect(screen.getByText('转写')).toBeDefined()
    })

    it('maps sttStatus none to 无', () => {
      render(<StatsStrip {...baseProps} sttStatus="none" />)
      expect(screen.getByText('无')).toBeDefined()
    })

    it('maps sttStatus pending to 等待中', () => {
      render(<StatsStrip {...baseProps} sttStatus="pending" />)
      expect(screen.getByText('等待中')).toBeDefined()
    })

    it('maps sttStatus processing to 处理中', () => {
      render(<StatsStrip {...baseProps} sttStatus="processing" />)
      expect(screen.getByText('处理中')).toBeDefined()
    })

    it('maps sttStatus complete to 完成', () => {
      render(<StatsStrip {...baseProps} sttStatus="complete" />)
      expect(screen.getByText('完成')).toBeDefined()
    })

    it('maps sttStatus error to 错误', () => {
      render(<StatsStrip {...baseProps} sttStatus="error" />)
      expect(screen.getByText('错误')).toBeDefined()
    })

    it('does not render 截图 label when screenshotCount is undefined', () => {
      render(<StatsStrip {...baseProps} />)
      expect(screen.queryByText('截图')).toBeNull()
    })

    it('does not render 弹幕 label when danmakuCount is undefined', () => {
      render(<StatsStrip {...baseProps} />)
      expect(screen.queryByText('弹幕')).toBeNull()
    })

    it('does not render 转写 label when sttStatus is undefined', () => {
      render(<StatsStrip {...baseProps} />)
      expect(screen.queryByText('转写')).toBeNull()
    })

    it('renders all three AI stats together', () => {
      render(
        <StatsStrip
          {...baseProps}
          screenshotCount={3}
          danmakuCount={15}
          sttStatus="complete"
        />
      )
      expect(screen.getByText('截图')).toBeDefined()
      expect(screen.getByText('弹幕')).toBeDefined()
      expect(screen.getByText('转写')).toBeDefined()
      expect(screen.getByText('完成')).toBeDefined()
    })
  })
})
