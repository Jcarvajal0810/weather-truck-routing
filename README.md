# Weather-aware truck routing

Compares three truck routes by the weather each one will meet, at the time the truck will be there, and recommends the safest.

![Three routes from Denver to Chicago as highway lanes, with the checkpoints of the selected one](docs/screenshot.png)

*Screenshot taken in demo mode: the roads and the storm are invented.*

**Stack:** Django REST Framework, React, TypeScript, MapLibre GL, TomTom (truck routing and place search), Open-Meteo (forecast), OpenFreeMap (basemap).

## Run it

You need Python 3.13+ and Node 22+. The commands are for PowerShell; on macOS or Linux use `source .venv/bin/activate` and `cp`.

```powershell
# Terminal 1: API on http://localhost:8000
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env      # then paste your TomTom key into .env
python manage.py runserver

# Terminal 2: web on http://localhost:5173
cd frontend
npm ci
npm run dev
```

No TomTom key? Set `TRIPS_PROVIDER=demo` in `backend/.env`. The app then uses invented data and says so on screen.

Checks: `pytest`, `ruff check .`, `mypy .` in `backend`; `npm test`, `npm run lint`, `npm run build` in `frontend`.

## How it decides

1. **Routes.** TomTom is asked for a truck route plus two alternatives, with the load and a 35,000 lb empty tractor-trailer as the vehicle weight. It uses live traffic, so a closed interstate is routed around. If it returns fewer than three, the app provokes others (avoid tolls, detour either side), drops any that overlap 90% or take over 60% longer, and says so when three do not exist.
2. **Checkpoints.** Origin, every 10, 25 or 50 miles, and destination. Each arrival time comes from TomTom's own travel times along the route.
3. **Weather.** Each checkpoint reads the forecast at its own arrival time. Wind is interpolated between hours. Rain and snow are totals of the hour being driven. Rain includes convective showers, which Open-Meteo reports separately.
4. **Risk.** Each checkpoint takes the worst of wind, rain and snow, after the load rules. It stands for the miles closest to it, so miles by level always add up to the route.
5. **Recommendation.** An ordered comparison, not a blended score: No Travel miles, Severe miles, High miles, average risk (Low 0 to No Travel 4, weighted by miles), travel time. The app states which criterion decided.

### Where the brief leaves room

| Question | Decision |
|---|---|
| No Travel is not in the preference list | It ranks before Severe. If every route has it, the app says not to travel |
| Ranges share edges (rain 0.25 is Moderate and High) | The higher level wins, except 1.00 rain and 3.0 snow, because No Travel is written as ">" |
| Sustained wind or gusts | Sustained wind sets the level. Gusts are shown |
| No forecast for a checkpoint | Shown as "No forecast", never as Low. Its miles count as Severe in the ranking, so missing data cannot win |
| What the 0-48 h slider starts from | The departure, so the truck and the weather move together |
| Rest breaks | Not in the arrival times. The app says so |

A finer interval can change the recommendation, because it can catch a short Severe stretch that a coarser one steps over. That is expected.

## Architecture

```
backend/trips/
  domain/          rules in plain Python: risk, sampling, ranking, forecast lookup
  application/     the PlanTrip use case and the ports it needs
  infrastructure/  TomTom, Open-Meteo, caches, demo providers
  http/            validation, JSON contract, errors
  container.py     chooses the implementation behind each port
frontend/src/
  map/             MapLibre view, weather field, truck position
  trip/            form, route comparison, checkpoints
  clock.ts         the forecast hour, kept outside React state
```

There is no database because nothing is stored. The API contract is at `/api/schema`; errors use Problem Details (RFC 9457).

**Why not MapLibre's heatmap layer?** It adds up point density, so two nearby Moderate points would glow like a Severe one. Here a small canvas paints the actual value. All the geometry is computed once per trip, and an hour is then one loop (about 1 ms per frame, measured in Node on a 1,100-mile trip). All 49 hours arrive with the plan, so moving the slider makes no requests.

**Quotas.** Open-Meteo's free plan allows 600 calls a minute, and each location counts as one. So the heatmap reuses the checkpoints' forecasts, nearby points share one, and a plan never asks for more than 450. On long trips this lowers the weather resolution; the response reports it as `weatherResolutionMi`. If the minute's quota runs out, the API waits for the next minute instead of failing. Routes are cached for 15 minutes and forecasts for 30.

## Deploy to Vercel

`vercel.json` publishes both parts as one project with [Vercel Services](https://vercel.com/docs/services): requests under `/api` go to Django and the rest to the static site, on the same domain.

1. In Vercel choose **Add New > Project** and import this repository.
2. Add the environment variable `TOMTOM_API_KEY` before the first deployment. The API refuses to start without it.
3. Deploy, then open `/api/health` to check that it answers `"provider":"live"`.

## Limits

- Open-Meteo's free plan is for non-commercial use.
- Departures up to 14 days ahead. Forecasts lose accuracy with distance in time.
- Cache and rate limits live in the memory of each server instance. Sharing them needs a store such as Redis.
- Rate limits identify visitors by proxy headers. Behind a different proxy chain, adjust `NUM_PROXIES`.
- This is decision support. It does not replace official warnings, road closures or the driver's judgement.
