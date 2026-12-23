import { Fragment, useEffect, useRef, useState, type KeyboardEvent } from 'react'
import type { Route } from '../api'
import { placeDay, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'

interface Props {
  route: Route
  focusedIndex: number | null
  onSelect: (index: number) => void
}

export function CheckpointTable({ route, focusedIndex, onSelect }: Props) {
  const current = useRef<HTMLTableRowElement>(null)
  useEffect(() => {
    current.current?.scrollIntoView({ block: 'nearest' })
  }, [focusedIndex])

  // One Tab stop for the whole list, then arrows: a long trip has over a hundred rows.
  const [cursor, setCursor] = useState(0)
  const active = Math.min(focusedIndex ?? cursor, route.checkpoints.length - 1)
  const body = useRef<HTMLTableSectionElement>(null)
  const onKeyDown = (event: KeyboardEvent) => {
    const last = route.checkpoints.length - 1
    const next = { ArrowDown: active + 1, ArrowUp: active - 1, Home: 0, End: last }[event.key]
    if (next === undefined) return
    event.preventDefault()
    const index = Math.min(last, Math.max(0, next))
    setCursor(index)
    if (focusedIndex !== null) onSelect(index)
    body.current?.querySelectorAll('button')[index]?.focus()
  }

  const days = route.checkpoints.map((c) => placeDay(c.eta, c.timezone))

  return (
    <section className="checkpoints" aria-labelledby="checkpoints-title">
      <h2 id="checkpoints-title">Checkpoints on route {route.rank}</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">Arrival</th>
            <th scope="col"><abbr title="Wind, mph">Wind</abbr></th>
            <th scope="col"><abbr title="Rain, inches per hour">Rain</abbr></th>
            <th scope="col"><abbr title="Snow, inches per hour">Snow</abbr></th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody ref={body} onKeyDown={onKeyDown}>
          {route.checkpoints.map((c, i) => (
            <Fragment key={c.mile}>
              {days[i] !== days[i - 1] && (
                <tr className="day">
                  <th colSpan={6} scope="rowgroup">{days[i]}</th>
                </tr>
              )}
              <tr
                ref={i === focusedIndex ? current : undefined}
                data-focused={i === focusedIndex}
                onClick={() => onSelect(i)}
              >
                <th scope="row">
                  <button type="button" tabIndex={i === active ? 0 : -1} aria-label={`Show mile ${Math.round(c.mile)} on the map`}>
                    {Math.round(c.mile)}
                  </button>
                </th>
                <td>{placeTime(c.eta, c.timezone, false)}</td>
                <td>{c.weather ? c.weather.windMph.toFixed(1) : 'n/a'}</td>
                <td>{c.weather ? c.weather.rainInHr.toFixed(2) : 'n/a'}</td>
                <td>{c.weather ? c.weather.snowInHr.toFixed(1) : 'n/a'}</td>
                <td title={c.reason}>
                  <span className="level" style={{ '--level': LEVEL_STYLE[c.level].color }}>
                    {LEVEL_STYLE[c.level].label}
                  </span>
                </td>
              </tr>
            </Fragment>
          ))}
        </tbody>
      </table>
    </section>
  )
}
