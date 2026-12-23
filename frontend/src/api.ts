export const LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL'] as const
export type Level = (typeof LEVELS)[number] | 'UNKNOWN'
export type HeatLayer = 'risk' | 'wind' | 'rain' | 'snow'
export type Interval = 10 | 25 | 50

export interface Place {
  label: string
  lat: number
  lon: number
}

export interface Checkpoint {
  mile: number
  lat: number
  lon: number
  eta: string
  timezone: string
  level: Level
  reason: string
  raisedByLoad: boolean
  weather: {
    windMph: number
    gustMph: number | null
    rainInHr: number
    snowInHr: number
  } | null
}

export interface Segment {
  level: Level
  from: number
  to: number
  startMi: number
  endMi: number
}

export interface Route {
  id: string
  rank: number
  via: string | null
  distanceMi: number
  durationMin: number
  arrival: string
  arrivalTimezone: string
  averageRisk: number | null
  worstLevel: Level
  milesByLevel: Record<Level, number>
  /** [longitude, latitude, minutes since departure] */
  path: [number, number, number][]
  segments: Segment[]
  checkpoints: Checkpoint[]
}

export interface Heatmap {
  spacingMi: number
  nodes: [number, number][]
  /** Intensity x10 by hour and node; -1 means no forecast. */
  layers: Record<HeatLayer, number[][]>
}

export interface TripPlan {
  demo: boolean
  trip: {
    origin: Place
    destination: Place
    departure: string
    originTimezone: string
    loadLb: number
    intervalMi: Interval
    weatherResolutionMi: number
  }
  recommendation: {
    verdict: 'recommended' | 'do_not_travel' | 'insufficient_data'
    routeId: string
    reason: string
  }
  routes: Route[]
  heatmap: Heatmap
}

export interface TripInput {
  origin: Place
  destination: Place
  departureLocal: string
  loadLb: number
  intervalMi: Interval
}

export class ApiError extends Error {
  readonly fields: Record<string, string>

  constructor(message: string, fields: Record<string, string> = {}) {
    super(message)
    this.fields = fields
  }
}

/** In production the API answers on the same domain, under /api. */
const BASE: string = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? 'http://localhost:8000' : '')

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(BASE + path, init)
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('The server could not be reached. Check your connection and try again.')
  }
  const body: unknown = await response.json().catch(() => null)
  if (response.ok && body) return body as T
  const problem = (body ?? {}) as { title?: string; errors?: Record<string, unknown> }
  const fields = Object.entries(problem.errors ?? {}).map(([name, value]) => [name, firstText(value)])
  throw new ApiError(
    problem.title ?? 'The server answered with an error. Try again in a minute.',
    Object.fromEntries(fields) as Record<string, string>,
  )
}

function firstText(value: unknown): string {
  if (typeof value === 'string') return value
  if (value && typeof value === 'object') return firstText(Object.values(value)[0])
  return 'Check this field.'
}

export const planTrip = (input: TripInput, signal: AbortSignal) =>
  request<TripPlan>('/api/trips/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
    signal,
  })

export const searchPlaces = async (query: string, signal: AbortSignal) =>
  (await request<{ places: Place[] }>(`/api/places?q=${encodeURIComponent(query)}`, { signal })).places

/** Free hosting sleeps when idle: wake it while the user fills in the form. */
export const wakeServer = () => request('/api/health').catch(() => undefined)
