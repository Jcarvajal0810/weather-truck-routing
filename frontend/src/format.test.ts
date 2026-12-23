import { expect, test } from 'vitest'
import { duration, nextHour, placeName, placeTime } from './format'

test('duration never shows 60 minutes', () => {
  expect(duration(1218)).toBe('20 h 18 m')
  expect(duration(119.7)).toBe('2 h 00 m')
})

test('times are shown in the zone of the place', () => {
  expect(placeTime('2026-12-24T15:00:00Z', 'America/Denver')).toBe('Thu 24, 8:00 AM MST')
  expect(placeTime('2026-12-24T15:00:00Z', 'America/Chicago', false)).toBe('9:00 AM CST')
})

test('nextHour rolls over midnight', () => {
  expect(nextHour(new Date(2026, 11, 31, 23, 40))).toBe('2027-01-01T00:00')
})

test('short place names keep their state', () => {
  expect(placeName('Chicago, ND')).toBe('Chicago, ND')
  expect(placeName('Lincoln (Abraham) Park, N Lake Shore Dr, Chicago, IL 60614')).toBe('Lincoln (Abraham) Park')
})
