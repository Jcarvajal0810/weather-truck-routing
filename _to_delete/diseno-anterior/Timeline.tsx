import { useEffect, useState } from 'react'
import { LEVELS, type HeatLayer, type Route, type TripPlan } from '../api'
import { MAX_HOUR, play, useClock, type Clock } from '../clock'
import { placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'

const LAYERS: [HeatLayer, string][] = [
  ['risk', 'Risk'],
  ['wind', 'Wind'],
  ['rain', 'Rain'],
  ['snow', 'Snow'],
]

interface Props {
  plan: TripPlan
  route: Route
  layer: HeatLayer
  clock: Clock
  onLayer: (layer: HeatLayer) => void
}

/** The slider track shows what the truck meets at each hour, so a drag has a target. */
export function Timeline({ plan, route, layer, clock, onLayer }: Props) {
  const hour = useClock(clock)
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (playing) return play(clock, () => setPlaying(false))
  }, [playing, clock])

  const toggle = () => {
    if (!playing && clock.get() >= MAX_HOUR) clock.set(0)
    setPlaying(!playing)
  }

  const moment = new Date(plan.trip.departure).getTime() + hour * 3_600_000
  const time = placeTime(moment, plan.trip.originTimezone)
  const minutes = hour * 60
  const checkpoint = route.checkpoints.findLast((c) => new Date(c.eta).getTime() <= moment + 1000)
  const status =
    minutes >= route.durationMin
      ? 'Truck has arrived'
      : `Truck near mile ${Math.round(checkpoint?.mile ?? 0)}`

  return (
    <section className="timeline" aria-label="Forecast timeline">
      <div className="timeline-top">
        <button type="button" className="play" onClick={toggle} aria-label={playing ? 'Pause' : 'Play the forecast'}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d={playing ? 'M7 5h3.5v14H7zM13.5 5H17v14h-3.5z' : 'M8 5v14l11-7z'} />
          </svg>
        </button>
        <p className="now">
          <b>+{Math.floor(hour)} h</b>
          <span>{time}</span>
          <span className="now-status">{status}</span>
        </p>
        <div className="switch layers" role="group" aria-label="Map layer">
          {LAYERS.map(([id, name]) => (
            <button key={id} type="button" aria-pressed={id === layer} onClick={() => onLayer(id)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <div className="track">
        <div className="track-risk" aria-hidden="true">
          {route.segments.map((s) => {
            const start = Math.min(((route.path[s.from]?.[2] ?? 0) / 60 / MAX_HOUR) * 100, 100)
            const end = Math.min(((route.path[s.to]?.[2] ?? 0) / 60 / MAX_HOUR) * 100, 100)
            return (
              <i
                key={s.startMi}
                style={{ left: `${start}%`, width: `${end - start}%`, background: LEVEL_STYLE[s.level].color }}
              />
            )
          })}
        </div>
        <input
          type="range"
          min={0}
          max={MAX_HOUR}
          step={0.25}
          value={hour}
          aria-label="Hours after departure"
          aria-valuetext={`${Math.floor(hour)} hours after departure, ${time}. ${status}`}
          onChange={(e) => {
            setPlaying(false)
            clock.set(Number(e.target.value))
          }}
        />
        <div className="ticks" aria-hidden="true">
          {[0, 12, 24, 36, 48].map((h) => (
            <span key={h}>{h ? `${h} h` : 'Departure'}</span>
          ))}
        </div>
      </div>
      <div className="key">
        <ul className="legend" aria-label="Risk levels">
          {LEVELS.map((level) => (
            <li key={level} style={{ '--level': LEVEL_STYLE[level].color }}>{LEVEL_STYLE[level].label}</li>
          ))}
        </ul>
        <p>Lines show the risk when the truck arrives. The glow shows the weather at the hour above.</p>
      </div>
    </section>
  )
}
