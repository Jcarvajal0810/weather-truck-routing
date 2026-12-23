export const miles = (value: number) => `${Math.round(value).toLocaleString('en-US')} mi`

export function duration(minutes: number): string {
  const hours = Math.floor(minutes / 60)
  const rest = Math.round(minutes % 60)
  return rest === 60 ? `${hours + 1} h 00 m` : `${hours} h ${String(rest).padStart(2, '0')} m`
}

const formatters = new Map<string, Intl.DateTimeFormat>()

/** "Thu 24, 3:40 PM CST", always in the local time of the place it refers to. */
export function placeTime(moment: string | number, timeZone: string, withDay = true): string {
  const key = `${timeZone}|${withDay}`
  let formatter = formatters.get(key)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-US', {
      timeZone,
      ...(withDay && { weekday: 'short', day: 'numeric' }),
      hour: 'numeric',
      minute: '2-digit',
      timeZoneName: 'short',
    })
    formatters.set(key, formatter)
  }
  const part = Object.fromEntries(formatter.formatToParts(new Date(moment)).map((p) => [p.type, p.value]))
  const time = `${part.hour}:${part.minute} ${part.dayPeriod} ${part.timeZoneName}`
  return withDay ? `${part.weekday} ${part.day}, ${time}` : time
}

/** Keeps the state when there is room: there is a Chicago in North Dakota too. */
export const placeName = (label: string) => (label.length <= 26 ? label : (label.split(',')[0] ?? label))

export const placeDay = (moment: string, timeZone: string) =>
  new Date(moment).toLocaleDateString('en-US', { timeZone, weekday: 'long', month: 'long', day: 'numeric' })

/** Next whole hour on this device, as the value of a datetime-local input. */
export function nextHour(now = new Date()): string {
  const d = new Date(now)
  d.setHours(d.getHours() + 1, 0, 0, 0)
  const two = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}`
}
