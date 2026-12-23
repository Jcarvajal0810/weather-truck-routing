import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, planTrip, wakeServer, type HeatLayer, type Interval, type TripInput, type TripPlan } from './api'
import { createClock } from './clock'
import { placeTime } from './format'
import { CheckpointRoad } from './trip/CheckpointRoad'
import { IntervalPicker } from './trip/IntervalPicker'
import { TripForm } from './trip/TripForm'
import { MileageSign, Verdict } from './trip/Verdict'
import { Timeline } from './ui/Timeline'

// The map engine is most of the bundle: let the form appear without waiting for it.
const MapView = lazy(() => import('./map/MapView').then((m) => ({ default: m.MapView })))

const SLOW_AFTER_MS = 9000

export function App() {
  const [clock] = useState(createClock)
  const [input, setInput] = useState<TripInput | null>(null)
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [busy, setBusy] = useState(false)
  const [slow, setSlow] = useState(false)
  const [editing, setEditing] = useState(true)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focusedIndex, setFocusedIndex] = useState<number | null>(null)
  const [layer, setLayer] = useState<HeatLayer>('risk')
  const request = useRef<AbortController | null>(null)
  const panel = useRef<HTMLElement>(null)

  useEffect(() => {
    void wakeServer()
    return () => request.current?.abort()
  }, [])

  useEffect(() => {
    if (!busy) return
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS)
    return () => {
      clearTimeout(timer)
      setSlow(false)
    }
  }, [busy])

  const compare = async (next: TripInput) => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError(null)
    setInput(next)
    try {
      const result = await planTrip(next, controller.signal)
      if (controller.signal.aborted) return
      setPlan(result)
      setSelectedId(result.routes[0]?.id ?? null)
      setFocusedIndex(null)
      setEditing(false)
      clock.set(0)
      // Both layouts: the panel scrolls on a desktop, the page on a phone.
      panel.current?.scrollTo({ top: 0 })
      window.scrollTo({ top: 0 })
    } catch (failure) {
      if (controller.signal.aborted) return
      setError(failure instanceof ApiError ? failure : new ApiError('Something went wrong. Try again.'))
    } finally {
      if (request.current === controller) setBusy(false)
    }
  }

  const route = plan?.routes.find((r) => r.id === selectedId) ?? null
  const checkpoint = focusedIndex === null ? null : (route?.checkpoints[focusedIndex] ?? null)
  const focused = useMemo(() => (checkpoint ? { checkpoint } : null), [checkpoint])

  const selectRoute = (id: string) => {
    setSelectedId(id)
    setFocusedIndex(null)
  }
  const selectCheckpoint = (routeId: string, index: number) => {
    const eta = plan?.routes.find((r) => r.id === routeId)?.checkpoints[index]?.eta
    setSelectedId(routeId)
    setFocusedIndex(index)
    // Move the forecast to the moment the truck is there, so the map matches the row.
    if (plan && eta) clock.set((Date.parse(eta) - Date.parse(plan.trip.departure)) / 3_600_000)
  }

  return (
    <div className="app">
      <main ref={panel} className="panel" aria-busy={busy}>
        <header>
          <h1>Weather-aware truck routing</h1>
          {plan?.demo && <p className="demo">Demo data. The roads and the storm are invented.</p>}
        </header>

        {editing || !plan || !input ? (
          <>
            {!plan && <p className="sign intro">Three truck routes, compared by the weather each one meets on the way.</p>}
            <TripForm
              key={plan ? 'edit' : 'new'}
              initial={plan ? input : null}
              busy={busy}
              serverErrors={error?.fields ?? {}}
              onSubmit={(next) => void compare(next)}
            />
          </>
        ) : (
          <div className="sign trip">
            <div>
              <p className="trip-ends">
                {plan.trip.origin.label} <span>to</span> {plan.trip.destination.label}
              </p>
              <p className="trip-facts">
                Leaves {placeTime(plan.trip.departure, plan.trip.originTimezone)} with{' '}
                {plan.trip.loadLb.toLocaleString('en-US')} lb
              </p>
            </div>
            <button type="button" className="quiet" onClick={() => setEditing(true)}>Edit trip</button>
            <IntervalPicker
              value={input.intervalMi}
              disabled={busy}
              onChange={(intervalMi: Interval) => void compare({ ...input, intervalMi })}
            />
          </div>
        )}

        <div role="status">
          {busy && (
            <p className="progress">
              {slow
                ? 'Still working. A long trip, a sleeping server or the free weather limit can add up to a minute.'
                : 'Finding truck routes and reading the forecast at each checkpoint.'}
            </p>
          )}
        </div>
        {error && <p className="failure" role="alert">{error.message}</p>}

        {plan && route && (
          <div className="results" data-stale={busy}>
            <Verdict plan={plan} />
            <MileageSign route={route} />
            <CheckpointRoad
              route={route}
              departure={plan.trip.departure}
              clock={clock}
              focusedIndex={focusedIndex}
              onSelect={(index) => selectCheckpoint(route.id, index)}
            />
          </div>
        )}
      </main>

      <section className="stage" aria-label="Map and forecast">
        <Suspense fallback={<div className="map" />}>
          <MapView
            plan={plan}
            selectedId={selectedId}
            focused={focused}
            layer={layer}
            clock={clock}
            onSelectRoute={selectRoute}
            onSelectCheckpoint={selectCheckpoint}
          />
        </Suspense>
        {plan && route && (
          <Timeline
            plan={plan}
            route={route}
            layer={layer}
            clock={clock}
            onLayer={setLayer}
            onSelectRoute={selectRoute}
          />
        )}
      </section>
    </div>
  )
}
