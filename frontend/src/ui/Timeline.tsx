import { useEffect, useState } from 'react'
import { LEVELS, type HeatLayer, type Route, type TripPlan } from '../api'
import { MAX_HOUR, play, useClock, type Clock } from '../clock'
import { placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'
import { Lanes } from './Lanes'
import { Glyph } from './signs'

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
  onSelectRoute: (id: string) => void
}

const clockLabel = (hour: number) =>
  `${Math.floor(hour)}:${String(Math.floor((hour % 1) * 60)).padStart(2, '0')}`

export function Timeline({ plan, route, layer, clock, onLayer, onSelectRoute }: Props) {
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
          <b>+{clockLabel(hour)}</b>
          <span><strong>{time}</strong>{status}</span>
        </p>
        <div className="layers" role="group" aria-label="Map layer">
          {LAYERS.map(([id, name]) => (
            <button key={id} type="button" aria-pressed={id === layer} onClick={() => onLayer(id)}>
              <Glyph name={id} />
              {name}
            </button>
          ))}
        </div>
      </div>
      <Lanes
        plan={plan}
        selectedId={route.id}
        clock={clock}
        valueText={`${Math.floor(hour)} hours after departure, ${time}. ${status}`}
        onScrub={(next) => {
          setPlaying(false)
          clock.set(next)
        }}
        onSelect={onSelectRoute}
      />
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
