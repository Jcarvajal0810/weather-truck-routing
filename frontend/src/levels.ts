import type { Level } from './api'

/** Risk owns colour in this interface: nothing else uses these hues. */
export const LEVEL_STYLE: Record<Level, { label: string; color: string; ink: string }> = {
  LOW: { label: 'Low', color: '#4fb39a', ink: '#04211b' },
  MODERATE: { label: 'Moderate', color: '#f0cf4b', ink: '#2a2200' },
  HIGH: { label: 'High', color: '#ff8a3c', ink: '#2d1200' },
  SEVERE: { label: 'Severe', color: '#f0413e', ink: '#ffffff' },
  NO_TRAVEL: { label: 'No Travel', color: '#c04df0', ink: '#ffffff' },
  UNKNOWN: { label: 'No forecast', color: '#7e929c', ink: '#0d1a21' },
}
