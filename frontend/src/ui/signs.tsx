import type { Checkpoint, Level } from '../api'
import { LEVEL_STYLE } from '../levels'

export type Cause = 'risk' | 'wind' | 'rain' | 'snow'

const GLYPHS: Record<Cause, string> = {
  risk: 'M12 4v9M12 17.5v.5',
  wind: 'M3 9h11a3 3 0 1 0-3-3M3 13h15a3 3 0 1 1-3 3M3 17h7',
  rain: 'M7 4 5 9M13 4l-2 5M19 4l-2 5M9 13l-2 5M15 13l-2 5',
  snow: 'M12 3v18M4.2 7.5 19.8 16.5M19.8 7.5 4.2 16.5M9.5 4.5 12 7l2.5-2.5M9.5 19.5 12 17l2.5 2.5',
}

export function Glyph({ name }: { name: Cause }) {
  return (
    <svg className="glyph" viewBox="0 0 24 24" aria-hidden="true">
      <path d={GLYPHS[name]} fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/** Interstate-style shield carrying the rank of a route. */
export function Shield({ rank }: { rank: number }) {
  return (
    <svg className="shield" viewBox="0 0 70 78" aria-hidden="true">
      <path d="M7 3c9 4 19 4 28-1 9 5 19 5 28 1 5 10 6 20 4 31-3 20-14 33-32 42C17 67 6 54 3 34 1 23 2 13 7 3Z" />
      <text x="35" y="55" textAnchor="middle">{rank}</text>
    </svg>
  )
}

const causeOf = ({ reason }: Checkpoint): Cause =>
  (['wind', 'rain', 'snow'] as const).find((name) => reason.toLowerCase().startsWith(name)) ?? 'risk'

/** The shape repeats what the colour says: dot for Low, diamond for a warning, octagon for No Travel. */
export function RiskSign({ checkpoint }: { checkpoint: Checkpoint }) {
  const { level } = checkpoint
  const { color, ink } = LEVEL_STYLE[level]
  return (
    <svg className="risk-sign" viewBox="0 0 48 48" aria-hidden="true">
      {shape(level, color)}
      {level !== 'LOW' && (
        <g transform="translate(13.5 13.5) scale(.875)" style={{ color: ink }}>
          <path d={GLYPHS[causeOf(checkpoint)]} fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
    </svg>
  )
}

function shape(level: Level, color: string) {
  if (level === 'LOW') return <circle cx="24" cy="24" r="7" fill={color} />
  if (level === 'NO_TRAVEL')
    return <path d="M15 3h18l12 12v18L33 45H15L3 33V15Z" fill={color} stroke="#fff" strokeWidth="2.5" />
  return (
    <rect x="8" y="8" width="32" height="32" rx="4" transform="rotate(45 24 24)" fill={color} stroke={LEVEL_STYLE[level].ink} strokeWidth="2" />
  )
}

/** Truck seen from above, heading right. */
export function TruckTop() {
  return (
    <svg className="truck-top" viewBox="0 0 54 22" aria-hidden="true">
      <rect x="1" y="2" width="36" height="18" rx="2" fill="#fff" />
      <path d="M8 3v16M15 3v16M22 3v16M29 3v16" stroke="#c3ccd2" strokeWidth="1.5" />
      <path d="M39 4h8a5 5 0 0 1 5 5v4a5 5 0 0 1-5 5h-8Z" fill="#fff" />
      <path d="M45 6h2.5a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-2.5 2.5H45Z" fill="#14202b" />
    </svg>
  )
}
