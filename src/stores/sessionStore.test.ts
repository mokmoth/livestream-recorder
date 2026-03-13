import { describe, it, expect, beforeEach } from 'vitest'
import { useSessionStore } from './sessionStore'

describe('sessionStore', () => {
  beforeEach(() => {
    useSessionStore.setState({
      region: null,
      sessionId: null,
      fps: 15,
      alias: '',
    })
  })

  it('initializes with default values', () => {
    const state = useSessionStore.getState()
    expect(state.region).toBeNull()
    expect(state.sessionId).toBeNull()
    expect(state.fps).toBe(15)
    expect(state.alias).toBe('')
  })

  it('setRegion updates region immutably', () => {
    const region = { x: 100, y: 200, width: 1280, height: 720 }
    useSessionStore.getState().setRegion(region)
    const newState = useSessionStore.getState()
    expect(newState.region).toEqual(region)
  })

  it('setSessionId updates sessionId', () => {
    useSessionStore.getState().setSessionId('abc-123')
    expect(useSessionStore.getState().sessionId).toBe('abc-123')
  })

  it('setSessionId can clear sessionId to null', () => {
    useSessionStore.getState().setSessionId('abc-123')
    useSessionStore.getState().setSessionId(null)
    expect(useSessionStore.getState().sessionId).toBeNull()
  })

  it('setFps updates fps', () => {
    useSessionStore.getState().setFps(30)
    expect(useSessionStore.getState().fps).toBe(30)
  })

  it('setAlias updates alias', () => {
    useSessionStore.getState().setAlias('my-stream')
    expect(useSessionStore.getState().alias).toBe('my-stream')
  })
})
