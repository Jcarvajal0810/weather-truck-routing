import { useId } from 'react'
import type { Interval } from '../api'

const OPTIONS: Interval[] = [10, 25, 50]

interface Props {
  value: Interval
  disabled: boolean
  onChange: (value: Interval) => void
}

export function IntervalPicker({ value, disabled, onChange }: Props) {
  const name = useId()
  return (
    <fieldset className="interval" disabled={disabled}>
      <legend>Check the weather every</legend>
      <div className="switch">
        {OPTIONS.map((option) => (
          <label key={option}>
            <input type="radio" name={name} checked={option === value} onChange={() => onChange(option)} />
            <span>{option} mi</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
