import type { Level, Route, TripPlan } from '../api'
import { miles, placeTime } from '../format'
import { LEVEL_STYLE } from '../levels'
import { Shield } from '../ui/signs'

const WORST_FIRST: Level[] = ['NO_TRAVEL', 'SEVERE', 'HIGH', 'UNKNOWN', 'MODERATE', 'LOW']
const HEADLINE = {
  recommended: 'Take route 1',
  do_not_travel: 'Do not travel at this time',
  insufficient_data: 'Not enough forecast to recommend',
}

export function Verdict({ plan }: { plan: TripPlan }) {
  const { verdict, reason } = plan.recommendation
  const incomplete = plan.routes.some((r) => r.milesByLevel.UNKNOWN > 0)
  return (
    <section className="sign verdict" data-verdict={verdict} aria-label="Recommendation">
      {verdict === 'recommended' && <Shield rank={1} />}
      <h2>{HEADLINE[verdict]}</h2>
      <p>{reason}</p>
      {incomplete && verdict !== 'insufficient_data' && (
        <p>Some checkpoints have no forecast. Those miles count as Severe in the ranking.</p>
      )}
      {plan.routes.length < 3 && (
        <p>{plan.routes.length === 1 ? 'Only one truck route exists' : 'Only two distinct truck routes exist'} for this trip.</p>
      )}
    </section>
  )
}

/** Laid out like a distance sign: what lies ahead on the left, how many miles of it on the right. */
export function MileageSign({ route }: { route: Route }) {
  return (
    <section className="sign mileage" aria-label={`Miles by risk on route ${route.rank}`}>
      <h3>
        Route {route.rank} arrives {placeTime(route.arrival, route.arrivalTimezone)}
      </h3>
      <dl>
        {WORST_FIRST.filter((level) => route.milesByLevel[level] >= 0.5).map((level) => (
          <div key={level} style={{ '--level': LEVEL_STYLE[level].color }}>
            <dt>{LEVEL_STYLE[level].label}</dt>
            <dd>{Math.round(route.milesByLevel[level]).toLocaleString('en-US')}</dd>
          </div>
        ))}
      </dl>
      <p>
        {miles(route.distanceMi)} in all{route.via && `, mostly ${route.via}`}. Average risk{' '}
        {route.averageRisk === null ? 'unknown' : `${route.averageRisk.toFixed(2)} of 4`}. Arrival times do not
        include driver rest breaks.
      </p>
    </section>
  )
}
