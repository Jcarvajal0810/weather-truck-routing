import type { Route } from '../api'

export interface TruckPosition {
  lngLat: [number, number]
  /** Degrees clockwise from north. */
  heading: number
  arrived: boolean
}

export function truckAt(path: Route['path'], minutes: number): TruckPosition {
  const lastIndex = path.length - 1
  let low = 0
  let high = lastIndex
  while (high - low > 1) {
    const middle = (low + high) >> 1
    if ((path[middle] as [number, number, number])[2] <= minutes) low = middle
    else high = middle
  }
  const a = path[low] as [number, number, number]
  const b = path[high] as [number, number, number]
  const t = b[2] > a[2] ? Math.min(1, Math.max(0, (minutes - a[2]) / (b[2] - a[2]))) : 1
  const dx = (b[0] - a[0]) * Math.cos((a[1] * Math.PI) / 180)
  return {
    lngLat: [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t],
    heading: (Math.atan2(dx, b[1] - a[1]) * 180) / Math.PI,
    arrived: minutes >= (path[lastIndex] as [number, number, number])[2],
  }
}
