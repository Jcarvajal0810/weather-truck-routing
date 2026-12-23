import { useId, useState, type FormEvent } from 'react'
import type { Interval, Place, TripInput } from '../api'
import { nextHour } from '../format'
import { IntervalPicker } from './IntervalPicker'
import { PlaceField } from './PlaceField'

const EXAMPLE = {
  origin: { label: 'Denver, CO', lat: 39.7392, lon: -104.9903 },
  destination: { label: 'Chicago, IL', lat: 41.8781, lon: -87.6298 },
}

interface Props {
  initial: TripInput | null
  busy: boolean
  serverErrors: Record<string, string>
  onSubmit: (input: TripInput) => void
}

export function TripForm({ initial, busy, serverErrors, onSubmit }: Props) {
  const id = useId()
  const [origin, setOrigin] = useState<Place | null>(initial?.origin ?? null)
  const [destination, setDestination] = useState<Place | null>(initial?.destination ?? null)
  const [departureLocal, setDeparture] = useState(initial?.departureLocal ?? nextHour())
  const [load, setLoad] = useState(initial ? String(initial.loadLb) : '42000')
  const [intervalMi, setInterval] = useState<Interval>(initial?.intervalMi ?? 25)
  const [checked, setChecked] = useState(false)

  const loadLb = Number(load)
  const problems: Record<string, string> = {
    ...(!origin && { origin: 'Pick a place from the list.' }),
    ...(!destination && { destination: 'Pick a place from the list.' }),
    ...(!departureLocal && { departureLocal: 'Enter a date and time.' }),
    ...(!(Number.isInteger(loadLb) && loadLb >= 1 && loadLb <= 80_000) && {
      loadLb: 'Enter a whole number from 1 to 80,000 lb.',
    }),
  }
  const errors = checked ? { ...serverErrors, ...problems } : serverErrors

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (origin && destination && !Object.keys(problems).length) {
      onSubmit({ origin, destination, departureLocal, loadLb, intervalMi })
    }
  }

  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <PlaceField label="Origin" placeholder="City or address" value={origin} error={errors.origin} onChange={setOrigin} />
      <PlaceField label="Destination" placeholder="City or address" value={destination} error={errors.destination} onChange={setDestination} />
      <div className="pair">
        <div className="field">
          <label htmlFor={`${id}-when`}>Departure at origin</label>
          <input
            id={`${id}-when`}
            type="datetime-local"
            value={departureLocal}
            aria-invalid={Boolean(errors.departureLocal)}
            aria-describedby={errors.departureLocal ? `${id}-when-error` : undefined}
            onChange={(e) => setDeparture(e.target.value)}
          />
          {errors.departureLocal && <p id={`${id}-when-error`} className="error">{errors.departureLocal}</p>}
        </div>
        <div className="field weight">
          <label htmlFor={`${id}-load`}>Load, lb</label>
          <input
            id={`${id}-load`}
            type="number"
            inputMode="numeric"
            min={1}
            max={80000}
            step={1}
            value={load}
            aria-invalid={Boolean(errors.loadLb)}
            aria-describedby={errors.loadLb ? `${id}-load-error` : undefined}
            onChange={(e) => setLoad(e.target.value)}
          />
          {errors.loadLb && <p id={`${id}-load-error`} className="error">{errors.loadLb}</p>}
        </div>
      </div>
      <IntervalPicker value={intervalMi} disabled={busy} onChange={setInterval} />
      <button className="primary" type="submit" disabled={busy}>
        {busy ? 'Comparing routes…' : 'Compare routes'}
      </button>
      {!initial && (
        <button
          className="quiet"
          type="button"
          disabled={busy}
          onClick={() => {
            setOrigin(EXAMPLE.origin)
            setDestination(EXAMPLE.destination)
          }}
        >
          Fill in Denver to Chicago
        </button>
      )}
    </form>
  )
}
