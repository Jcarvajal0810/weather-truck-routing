import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react'
import type { Checkpoint, Route } from '../api'
import type { Clock } from '../clock'
import { placeDay, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'
import { Glyph, RiskSign, TruckTop } from '../ui/signs'

interface Props {
  route: Route
  departure: string
  clock: Clock
  focusedIndex: number | null
  onSelect: (index: number) => void
}

/** The trip as a road: one mile post per checkpoint, with the truck driving down it. */
export function CheckpointRoad({ route, departure, clock, focusedIndex, onSelect }: Props) {
  const { checkpoints } = route
  const list = useRef<HTMLOListElement>(null)
  const truck = useRef<HTMLDivElement>(null)
  const [cursor, setCursor] = useState(0)
  const active = Math.min(focusedIndex ?? cursor, checkpoints.length - 1)

  useEffect(() => {
    if (focusedIndex !== null) list.current?.children[focusedIndex]?.scrollIntoView({ block: 'nearest' })
  }, [focusedIndex])

  // Outside React state: the clock ticks on every frame while the forecast plays.
  useLayoutEffect(() => {
    const start = Date.parse(departure)
    const hours = checkpoints.map((c) => (Date.parse(c.eta) - start) / 3_600_000)
    const move = () => {
      const posts = list.current?.querySelectorAll<HTMLElement>('.post')
      if (!posts?.length || !truck.current) return
      const hour = clock.get()
      const next = hours.findIndex((h) => h > hour)
      const from = next < 0 ? hours.length - 1 : Math.max(0, next - 1)
      const to = next < 0 ? from : next
      const [a, b] = [hours[from] ?? 0, hours[to] ?? 0]
      const center = (i: number) => {
        const post = posts[i] as HTMLElement
        const row = post.closest('li') as HTMLElement
        return row.offsetTop + post.offsetTop + post.offsetHeight / 2
      }
      const t = b > a ? (hour - a) / (b - a) : 0
      truck.current.style.transform = `translateY(${center(from) + (center(to) - center(from)) * t}px)`
    }
    move()
    const observer = new ResizeObserver(move)
    if (list.current) observer.observe(list.current)
    const stop = clock.subscribe(move)
    return () => {
      stop()
      observer.disconnect()
    }
  }, [checkpoints, departure, clock])

  // One Tab stop for the whole road, then arrows: a long trip has over a hundred posts.
  const onKeyDown = (event: KeyboardEvent) => {
    const last = checkpoints.length - 1
    const next = { ArrowDown: active + 1, ArrowUp: active - 1, Home: 0, End: last }[event.key]
    if (next === undefined) return
    event.preventDefault()
    const index = Math.min(last, Math.max(0, next))
    setCursor(index)
    if (focusedIndex !== null) onSelect(index)
    list.current?.querySelectorAll('button')[index]?.focus()
  }

  const days = checkpoints.map((c) => placeDay(c.eta, c.timezone))
  return (
    <section className="road" aria-labelledby="road-title">
      <h2 id="road-title">The road ahead</h2>
      <p className="road-units" aria-hidden="true">
        <span><Glyph name="wind" /> mph</span>
        <span><Glyph name="rain" /> in/hr</span>
        <span><Glyph name="snow" /> in/hr</span>
      </p>
      <div className="road-lane">
        <div ref={truck} className="road-truck"><TruckTop /></div>
        <ol ref={list} onKeyDown={onKeyDown}>
          {checkpoints.map((c, i) => (
            <li key={c.mile} data-level={c.level} style={{ '--level': LEVEL_STYLE[c.level].color }}>
              {days[i] !== days[i - 1] && <p className="road-day">{days[i]}</p>}
              <button
                type="button"
                className="post"
                tabIndex={i === active ? 0 : -1}
                aria-label={describe(c)}
                aria-current={i === focusedIndex}
                onClick={() => onSelect(i)}
              >
                <span className="mile"><small>Mile</small>{Math.round(c.mile)}</span>
                <span className="post-body">
                  <span className="post-top">
                    <b>{placeTime(c.eta, c.timezone, false)}</b>
                    <span>{LEVEL_STYLE[c.level].label}</span>
                  </span>
                  <span className="post-data">
                    <span><Glyph name="wind" />{c.weather ? c.weather.windMph.toFixed(1) : 'n/a'}</span>
                    <span><Glyph name="rain" />{c.weather ? c.weather.rainInHr.toFixed(2) : 'n/a'}</span>
                    <span><Glyph name="snow" />{c.weather ? c.weather.snowInHr.toFixed(1) : 'n/a'}</span>
                  </span>
                </span>
                <RiskSign checkpoint={c} />
              </button>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function describe(c: Checkpoint): string {
  const place = `Mile ${Math.round(c.mile)}, ${placeTime(c.eta, c.timezone)}, risk ${LEVEL_STYLE[c.level].label}.`
  if (!c.weather) return `${place} ${c.reason}.`
  const { windMph, rainInHr, snowInHr } = c.weather
  return `${place} Wind ${windMph.toFixed(1)} mph, rain ${rainInHr.toFixed(2)} and snow ${snowInHr.toFixed(1)} inches per hour.`
}
