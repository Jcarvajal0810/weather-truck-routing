import type { Route, TripPlan } from '../api'
import { MAX_HOUR, useClock, type Clock } from '../clock'
import { duration, miles, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'
import { Shield, TruckTop } from './signs'

const share = (minutes: number) => `${Math.min(100, (minutes / 60 / MAX_HOUR) * 100)}%`

interface Props {
  plan: TripPlan
  selectedId: string
  clock: Clock
  valueText: string
  onScrub: (hour: number) => void
  onSelect: (id: string) => void
}

/** One highway lane per route on a shared clock, so bad weather can be compared in time. */
export function Lanes({ plan, selectedId, clock, valueText, onScrub, onSelect }: Props) {
  const hour = useClock(clock)
  return (
    <div className="lanes">
      <div className="lane-axis" aria-hidden="true">
        {[0, 12, 24, 36, 48].map((h) => <span key={h}>{h ? `${h} h` : 'Departure'}</span>)}
      </div>
      <div className="highway">
        {plan.routes.map((route) => (
          <Lane key={route.id} route={route} hour={hour} selected={route.id === selectedId} onSelect={onSelect} />
        ))}
        <div className="scrub">
          <input
            type="range"
            min={0}
            max={MAX_HOUR}
            step={0.25}
            value={hour}
            aria-label="Hours after departure"
            aria-valuetext={valueText}
            onChange={(e) => onScrub(Number(e.target.value))}
          />
          <div className="playhead" style={{ left: share(hour * 60) }} />
        </div>
      </div>
    </div>
  )
}

interface LaneProps {
  route: Route
  hour: number
  selected: boolean
  onSelect: (id: string) => void
}

function Lane({ route, hour, selected, onSelect }: LaneProps) {
  const minutesAt = (index: number) => route.path[index]?.[2] ?? 0
  const arrival = placeTime(route.arrival, route.arrivalTimezone)
  return (
    <button type="button" className="lane" aria-pressed={selected} onClick={() => onSelect(route.id)}>
      <span className="lane-name">
        <Shield rank={route.rank} />
        <span>
          <strong>{duration(route.durationMin)}</strong>
          <small>{route.via && `${route.via}, `}{miles(route.distanceMi)}</small>
        </span>
      </span>
      <span className="lane-track">
        {route.segments.map((s) => (
          <i
            key={s.startMi}
            style={{
              left: share(minutesAt(s.from)),
              width: `calc(${share(minutesAt(s.to))} - ${share(minutesAt(s.from))})`,
              background: LEVEL_STYLE[s.level].color,
            }}
          />
        ))}
        <span className="lane-truck" style={{ left: share(Math.min(hour * 60, route.durationMin)) }}><TruckTop /></span>
        <span className="exit" data-side={route.durationMin / 60 > 36 ? 'left' : 'right'} style={{ left: share(route.durationMin) }}>
          <small>Arrives</small> {arrival}
        </span>
      </span>
    </button>
  )
}
