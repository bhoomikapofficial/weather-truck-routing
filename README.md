# Weather-Aware Truck Routing

A React + Django app that compares up to three truck routes by **weather risk, load weight and travel time**, recommends one, and shows every route, checkpoint and a 0 to 48 hour weather heatmap on a map.

| Concern | Choice | Why |
|---|---|---|
| Routing + geocoding | **TomTom Routing API** (`transportMode=truck`) and TomTom Geocoding | Truck-aware profile, native route alternatives, per-span distance and duration for accurate ETAs |
| Weather | **Open-Meteo** hourly forecast | Hourly wind, rain and snowfall, batched multi-location requests, 16-day horizon, no key needed for non-commercial use |
| Map | Leaflet + CARTO basemap, custom canvas heat layer | Smooth slider scrubbing without re-rendering the map |
| Backend | Django 5 + Django REST Framework, stateless | Analysis runs on demand; nothing to migrate |
| Hosting | Render (API), Vercel (web) | |

## Run locally

You need a TomTom API key (<https://developer.tomtom.com/>, create a project and an API key).

```bash
# 1. API
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then set TOMTOM_API_KEY
python manage.py runserver      # http://localhost:8000

# 2. Web (second terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

Run the tests (no network, no keys needed):

```bash
cd backend
python -m unittest discover -s tests -t .      # or: python manage.py test
```

## How it works

1. **Geocode** origin and destination (skipped when the user picked an autocomplete suggestion).
2. **Routes**: one TomTom truck-routing request with `alternatives=2` returns up to three routes. If TomTom returns fewer, the UI says so and shows only real routes.
3. **Checkpoints**: origin, every 10 / 25 / 50 miles along the road, and the destination. Distances come from the polyline, rescaled to TomTom's reported length.
4. **ETA at each checkpoint**: departure time plus elapsed time, interpolated from TomTom's per-span durations (so a fast highway stretch and a slow urban stretch are not averaged together).
5. **Weather at the ETA**: the Open-Meteo forecast hour nearest the checkpoint's arrival time. All checkpoints and heatmap points for all routes go out in a few parallel, de-duplicated, cached batch requests.
6. **Risk** per checkpoint (rules below), then **route metrics** and **ranking**.
7. **Heatmap**: weather for the whole corridor for hours 0 to 48 after departure is computed server-side and sent once, so the slider is instant and never calls the network.

### Risk rules

The brief's table has overlapping endpoints (for example 25 mph appears in two bands), so bands are **lower-inclusive, upper-exclusive**: 25.0 mph is Moderate. Rain above 1.00 in/hr and snow above 3.0 in/hr are No Travel (strictly greater, as written); wind at or above 55 mph is No Travel.

Load rules are applied after base classification and can only raise risk:

* wind 45 to 54 mph and load over 30,000 lb: No Travel
* wind 35 to 44 mph and load over 40,000 lb: Severe
* wind 55 mph or more: No Travel for any load (already in the base table)

A checkpoint's overall risk is the worst of wind, rain and snow. The checkpoint panel shows which load rule fired.

### Route metrics and recommendation

Each checkpoint represents the road from the midpoint to the previous checkpoint to the midpoint to the next one, so represented miles always sum to the route length (including the short final segment). Metrics are therefore in **miles**, not checkpoint counts.

* **Severe miles** = miles at Severe **or worse** (No Travel miles count too, so a No Travel route can never look better than a Severe one)
* **High miles** = miles at High
* **Average risk** = distance-weighted mean of scores Low 1, Moderate 2, High 3, Severe 4, No Travel 5 (the brief does not define weights; this ordinal scale is the documented choice)

Ranking is lexicographic, as the brief specifies: fewest severe miles, then fewest high miles, then lowest average risk, then shortest travel time. Miles are compared to 0.1 mi so floating-point noise cannot decide a winner, and exact ties fall back to the provider's order, so results are deterministic.

**No Travel policy:** a route with any No Travel checkpoint is excluded from the recommendation when an alternative without one exists. If every route has one, the app recommends nothing, says no route is considered safe, and only labels the least-exposed one. Switch the policy off with `EXCLUDE_NO_TRAVEL_ROUTES=false`.

### Missing data is never "Low"

If a forecast is missing (provider chunk failed, arrival beyond the forecast window, null values), that checkpoint is marked **Unavailable**. It is excluded from average risk, tracked as `unavailable_miles`, shown hatched in grey on the map, strip and heatmap, and called out on the route card.

## API

`POST /api/v1/trips/analyze/`

```json
{
  "origin": "Dallas, TX",
  "destination": {"label": "Denver, CO", "lat": 39.7392, "lng": -104.9903},
  "departure_datetime": "2026-12-17T14:00:00Z",
  "load_weight_lb": 42000,
  "checkpoint_interval_miles": 25
}
```

Locations may be a string or `{label, lat, lng}`. The response contains `routes[]` (ranked, each with `summary`, `distance_miles`, `duration_minutes`, `estimated_arrival`, `severe_miles`, `high_miles`, `average_risk_score`, `miles_by_risk`, `unavailable_miles`, `geometry`, and `checkpoints[]` with ETA, weather, per-condition risk, `load_rule_applied` and `weather_data_status`), `recommended_route_id`, `recommendation_status`, `recommendation_reason`, `warnings[]`, and `heatmap` (per-point hourly values and risk levels for 0 to 48 h).

Other endpoints: `GET /api/v1/locations/suggest/?q=` (autocomplete proxy, keeps the TomTom key server-side) and `GET /api/v1/health/`.

Errors always look like `{"error": {"code", "message", "fields?", "retryable"}}`.

## Deploy

**API on Render:** create a Blueprint from `render.yaml` (or a Web Service with root `backend`). Set `TOMTOM_API_KEY`, and set `CORS_ALLOWED_ORIGINS` to your Vercel URL.
**Web on Vercel:** import the repo, set the root directory to `frontend`, and add `VITE_API_BASE_URL=https://<your-api>.onrender.com/api/v1`.

Render's free tier sleeps when idle, so the first request after a pause is slow.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `TOMTOM_API_KEY` | required | Routing and geocoding |
| `OPEN_METEO_API_KEY` | none | Optional paid plan (commercial use, higher limits) |
| `WEATHER_WIND_METRIC` | `sustained` | `gust` classifies on gusts instead (more conservative) |
| `EXCLUDE_NO_TRAVEL_ROUTES` | `true` | No Travel policy above |
| `HEATMAP_MAX_POINTS` | `160` | Heatmap sample cap; lower it to use fewer weather calls |
| `GEOCODE_COUNTRIES` | worldwide | e.g. `USA,CAN,MEX` |

## Known limitations and trade-offs

* **Weather call volume.** A long trip checks a few hundred locations. Results are cached 20 minutes and de-duplicated, but the free Open-Meteo tier is rate-limited per day. Use a larger interval, lower `HEATMAP_MAX_POINTS`, or a paid key under heavy use. Rate limits surface as a retryable error, and partial failures only mark the affected checkpoints unavailable.
* **ETAs are traffic-free.** TomTom's typical truck durations are used; live traffic and mandatory driver breaks are not modeled.
* **Truck dimensions** (height, axle weight, hazmat) are not configured in the routing request; load weight only affects weather risk, as the brief specifies.
* **Forecast horizon.** Departures can be up to about 13 days ahead. ETAs past the available forecast show as unavailable.
* **Wind** is 10 m sustained wind by default; gusts are shown and selectable.
* **Heatmap** is a sampled corridor (roughly one point per 15+ miles), not a continuous surface.
* **Times** are shown in the browser's time zone.


