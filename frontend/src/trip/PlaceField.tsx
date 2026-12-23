import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'
import { searchPlaces, type Place } from '../api'

interface Props {
  label: string
  placeholder: string
  value: Place | null
  error: string | undefined
  onChange: (place: Place | null) => void
}

type Search = { status: 'idle' | 'loading' | 'done' | 'failed'; places: Place[] }
const IDLE: Search = { status: 'idle', places: [] }

export function PlaceField({ label, placeholder, value, error, onChange }: Props) {
  const id = useId()
  const [draft, setDraft] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [search, setSearch] = useState<Search>(IDLE)
  const pending = useRef<{ timer?: number; request?: AbortController }>({})

  const cancel = () => {
    clearTimeout(pending.current.timer)
    pending.current.request?.abort()
  }
  useEffect(() => cancel, [])

  const type = (text: string) => {
    cancel()
    setDraft(text)
    setOpen(true)
    setActive(0)
    if (value) onChange(null)
    const query = text.trim()
    if (query.length < 2) {
      setSearch(IDLE)
      return
    }
    setSearch((s) => ({ ...s, status: 'loading' }))
    pending.current.timer = window.setTimeout(() => {
      const request = new AbortController()
      pending.current.request = request
      searchPlaces(query, request.signal).then(
        (places) => setSearch({ status: 'done', places }),
        () => !request.signal.aborted && setSearch({ status: 'failed', places: [] }),
      )
    }, 220)
  }

  const choose = (place: Place) => {
    cancel()
    onChange(place)
    setDraft('')
    setSearch(IDLE)
    setOpen(false)
  }

  const onKeyDown = (event: KeyboardEvent) => {
    const { places } = search
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!places.length) return
      event.preventDefault()
      setOpen(true)
      setActive((active + (event.key === 'ArrowDown' ? 1 : places.length - 1)) % places.length)
    } else if (event.key === 'Enter' && open && places[active]) {
      event.preventDefault()
      choose(places[active])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const message =
    search.status === 'failed'
      ? 'Place search is not answering. Try again.'
      : search.status === 'done' && !search.places.length
        ? 'No places match. Try a city and state.'
        : search.status === 'loading' && !search.places.length
          ? 'Searching…'
          : null
  const showList = open && search.status !== 'idle'

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-activedescendant={showList && search.places.length ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={value ? value.label : draft}
        onChange={(e) => type(e.target.value)}
        onKeyDown={onKeyDown}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
      />
      {showList && (
        <div className="options">
          <ul id={`${id}-list`} role="listbox" aria-label={label}>
            {search.places.map((place, i) => (
              <li
                key={place.label}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => {
                  e.preventDefault() // Keeps the focus, so blur does not close the list first.
                  choose(place)
                }}
              >
                {place.label}
              </li>
            ))}
          </ul>
          {message && <p role="status">{message}</p>}
        </div>
      )}
      {error && <p id={`${id}-error`} className="error">{error}</p>}
    </div>
  )
}
