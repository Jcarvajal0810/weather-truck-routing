import type { Level, Route, TripPlan } from '../api'
import { duration, miles, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'

const WORST_FIRST: Level[] = ['NO_TRAVEL', 'SEVERE', 'HIGH', 'UNKNOWN', 'MODERATE', 'LOW']
const HEADLINE = {
  recommended: 'Take route 1',
  do_not_travel: 'Do not travel at this time',
  insufficient_data: 'Not enough forecast to recommend a route',
}

interface Props {
  plan: TripPlan
  selectedId: string
  onSelect: (id: string) => void
}

export function RouteList({ plan, selectedId, onSelect }: Props) {
  const { verdict, reason } = plan.recommendation
  const incomplete = plan.routes.some((r) => r.milesByLevel.UNKNOWN > 0)
  return (
    <section aria-label="Route comparison">
      <div className="verdict" data-verdict={verdict}>
        <h2>{HEADLINE[verdict]}</h2>
        <p>{reason}</p>
        {incomplete && verdict !== 'insufficient_data' && (
          <p>Some checkpoints have no forecast. Those miles count as Severe in the ranking.</p>
        )}
        {plan.routes.length < 3 && (
          <p>
            {plan.routes.length === 1 ? 'Only one truck route exists' : 'Only two distinct truck routes exist'} for
            this trip.
          </p>
        )}
      </div>
      <ol className="routes">
        {plan.routes.map((route) => (
          <li key={route.id}>
            <button
              type="button"
              className="route"
              aria-pressed={route.id === selectedId}
              onClick={() => onSelect(route.id)}
            >
              <span className="route-head">
                <span className="route-rank">{route.rank}</span>
                <span className="route-time">{duration(route.durationMin)}</span>
                <span className="route-meta">
                  {route.via && <>via {route.via}<br /></>}
                  {miles(route.distanceMi)}
                </span>
              </span>
              <RiskStrip route={route} />
              <span className="route-miles">
                {WORST_FIRST.filter((level) => route.milesByLevel[level] >= 0.5).map((level) => (
                  <span key={level} style={{ '--level': LEVEL_STYLE[level].color }}>
                    {LEVEL_STYLE[level].label} <b>{miles(route.milesByLevel[level])}</b>
                  </span>
                ))}
              </span>
              <span className="route-foot">
                <span>Arrives {placeTime(route.arrival, route.arrivalTimezone)}</span>
                <span>
                  Average risk {route.averageRisk === null ? 'unknown' : `${route.averageRisk.toFixed(2)} of 4`}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
      <p className="note">Arrival times do not include driver rest breaks.</p>
    </section>
  )
}

/** The route laid out flat, start to end, coloured by the risk met at each mile. */
function RiskStrip({ route }: { route: Route }) {
  return (
    <span className="strip" aria-hidden="true">
      {route.segments.map((s) => (
        <i key={s.startMi} style={{ flexGrow: s.endMi - s.startMi, background: LEVEL_STYLE[s.level].color }} />
      ))}
    </span>
  )
}
