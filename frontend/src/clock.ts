import { useSyncExternalStore } from 'react'

export const MAX_HOUR = 48
const HOURS_PER_SECOND = 4

/**
 * Hours after departure shown on the map. It lives outside React state because it
 * changes on every animation frame: only the map and the timeline listen to it.
 */
export interface Clock {
  get: () => number
  set: (hour: number) => void
  subscribe: (listener: () => void) => () => void
}

export function createClock(): Clock {
  let hour = 0
  const listeners = new Set<() => void>()
  return {
    get: () => hour,
    set(next) {
      const clamped = Math.min(MAX_HOUR, Math.max(0, next))
      if (clamped === hour) return
      hour = clamped
      listeners.forEach((listener) => listener())
    },
    subscribe(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}

export const useClock = (clock: Clock) => useSyncExternalStore(clock.subscribe, clock.get)

/** Runs the clock until the end. Returns a function that stops it. */
export function play(clock: Clock, onEnd: () => void): () => void {
  let frame = 0
  let last = performance.now()
  const tick = (now: number) => {
    // A background tab pauses frames: cap the step so it does not jump on return.
    clock.set(clock.get() + (Math.min(now - last, 100) / 1000) * HOURS_PER_SECOND)
    last = now
    if (clock.get() >= MAX_HOUR) onEnd()
    else frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
  return () => cancelAnimationFrame(frame)
}
