import { create } from 'zustand'
import type { RegionCoords } from './sessionStore'

export interface SlotState {
  slotId: string
  label: string
  region: RegionCoords | null
  sessionId: string | null
  fps: number
  alias: string
}

interface MultiSessionStore {
  slots: SlotState[]
  addSlot: () => void
  removeSlot: (slotId: string) => void
  setRegion: (slotId: string, region: RegionCoords) => void
  setSessionId: (slotId: string, sessionId: string | null) => void
  setFps: (slotId: string, fps: number) => void
  setAlias: (slotId: string, alias: string) => void
  setLabel: (slotId: string, label: string) => void
}

function createDefaultSlot(slotNumber: number): SlotState {
  return {
    slotId: `slot-${slotNumber}`,
    label: `直播 ${slotNumber}`,
    region: null,
    sessionId: null,
    fps: 15,
    alias: '',
  }
}

function updateSlot(
  slots: SlotState[],
  slotId: string,
  updater: (slot: SlotState) => SlotState
): SlotState[] {
  return slots.map((slot) =>
    slot.slotId === slotId ? updater(slot) : slot
  )
}

export const useMultiSessionStore = create<MultiSessionStore>((set) => ({
  slots: [createDefaultSlot(1)],

  addSlot: () =>
    set((state) => {
      if (state.slots.length >= 3) return state
      const usedNumbers = state.slots.map((s) =>
        parseInt(s.slotId.replace('slot-', ''), 10)
      )
      let nextNumber = 1
      while (usedNumbers.includes(nextNumber)) {
        nextNumber++
      }
      return {
        ...state,
        slots: [...state.slots, createDefaultSlot(nextNumber)],
      }
    }),

  removeSlot: (slotId) =>
    set((state) => ({
      ...state,
      slots: state.slots.filter((s) => s.slotId !== slotId),
    })),

  setRegion: (slotId, region) =>
    set((state) => ({
      ...state,
      slots: updateSlot(state.slots, slotId, (s) => ({ ...s, region })),
    })),

  setSessionId: (slotId, sessionId) =>
    set((state) => ({
      ...state,
      slots: updateSlot(state.slots, slotId, (s) => ({ ...s, sessionId })),
    })),

  setFps: (slotId, fps) =>
    set((state) => ({
      ...state,
      slots: updateSlot(state.slots, slotId, (s) => ({ ...s, fps })),
    })),

  setAlias: (slotId, alias) =>
    set((state) => ({
      ...state,
      slots: updateSlot(state.slots, slotId, (s) => ({ ...s, alias })),
    })),

  setLabel: (slotId, label) =>
    set((state) => ({
      ...state,
      slots: updateSlot(state.slots, slotId, (s) => ({ ...s, label })),
    })),
}))
