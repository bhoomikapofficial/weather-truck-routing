"""End-to-end pipeline test with fake providers (no network)."""
import unittest
from datetime import datetime, timezone

from common.errors import TripValidationError
from routing.types import Location, ProviderRoute
from trips.services import AnalysisConfig, LocationInput, TripRequest, analyze_trip
from weather.open_meteo import coord_key
from weather.series import HourlySeries

NOW = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)
DEP = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
HOUR = 3600


def line(a, b, n=21):
    return [(a[0] + (b[0] - a[0]) * i / (n - 1), a[1] + (b[1] - a[1]) * i / (n - 1)) for i in range(n)]


class FakeGeo:
    def geocode(self, label, field):
        return {"Dallas": Location("Dallas, TX", 32.0, -97.0), "Waco": Location("Waco, TX", 33.45, -97.0)}[label]


class FakeRouter:
    def routes(self, o, d, alternatives=2):
        west = ProviderRoute("a", "via I-35", 100.0, 7200, line((32.0, -97.0), (33.45, -97.0)))
        east = ProviderRoute("b", "via US-77", 110.0, 7800, line((32.0, -97.0), (33.45, -97.0 + 1.0 / 69 * 0 + 0.0)))
        east.points = [(32.0, -97.0)] + [(p[0], p[1] + 0.35 * (1 - abs(2 * (i / 20) - 1)) * 1.0) for i, p in
                                         enumerate(line((32.0, -97.0), (33.45, -97.0)))][1:-1] + [(33.45, -97.0)]
        return [west, east]


def make_weather(storm_on_west=True, drop_east_key=None):
    """Wind 10 mph everywhere, except a 70 mph storm over the west route during the 11:00 UTC hour."""
    t0 = int(datetime(2026, 12, 16, 0, tzinfo=timezone.utc).timestamp())
    hours = 24 * 5
    storm_hour = (int(DEP.timestamp()) + HOUR - t0) // HOUR

    def fetch(points, start, end):
        series, errors = {}, {}
        for key in points:
            wind = [10.0] * hours
            west = abs(key[1] - (-97.0)) < 0.02
            if storm_on_west and west:
                wind[storm_hour] = 70.0
            series[key] = HourlySeries(t0, wind, [w + 5 for w in wind], [0.0] * hours, [0.0] * hours)
        if drop_east_key is not None:
            # Simulate a failed provider chunk covering part of the east route (around its 50-mile mark).
            for k in list(points):
                if abs(k[1] - (-97.0)) >= 0.02 and 32.6 < k[0] < 32.9:
                    series.pop(k, None)
                    errors[k] = "Forecast chunk failed."
        return series, errors
    return fetch


def request(load=35_000, interval=25):
    return TripRequest(LocationInput("Dallas"), LocationInput("Waco"), DEP, load, interval)


def run(fetch, **kw):
    return analyze_trip(request(**kw), geocoder=FakeGeo(), router=FakeRouter(), weather_fetch=fetch, now=NOW)


class Pipeline(unittest.TestCase):
    def test_weather_is_sampled_at_each_checkpoints_eta_not_departure(self):
        res = run(make_weather())
        west = next(r for r in res["routes"] if r["route_id"] == "route_1")
        by_dist = {c["distance_from_origin_miles"]: c for c in west["checkpoints"]}
        self.assertEqual(by_dist[0.0]["risk"]["overall"], "Low")        # leaves at 10:00, storm is at 11:00
        self.assertEqual(by_dist[50.0]["estimated_arrival"], "2026-12-16T11:00:00Z")
        self.assertEqual(by_dist[50.0]["risk"]["overall"], "No Travel")
        self.assertEqual(by_dist[100.0]["risk"]["overall"], "Low")      # arrives 12:00, storm has passed
        self.assertEqual(by_dist[50.0]["weather"]["forecast_timestamp"], "2026-12-16T11:00:00Z")

    def test_storm_route_is_flagged_and_not_recommended(self):
        res = run(make_weather())
        self.assertEqual(res["recommended_route_id"], "route_2")
        self.assertEqual(res["recommendation_status"], "recommended")
        west = next(r for r in res["routes"] if r["route_id"] == "route_1")
        self.assertTrue(west["has_no_travel"])
        self.assertTrue(west["excluded_from_recommendation"])
        self.assertGreater(west["severe_miles"], 0)
        self.assertEqual(res["routes"][0]["route_id"], "route_2")   # best first

    def test_without_storm_shorter_route_wins_on_time(self):
        res = run(make_weather(storm_on_west=False))
        self.assertEqual(res["recommended_route_id"], "route_1")
        self.assertIn("travel time", res["recommendation_reason"])

    def test_missing_forecast_is_unavailable_not_low(self):
        res = run(make_weather(storm_on_west=False, drop_east_key=True))
        east = next(r for r in res["routes"] if r["route_id"] == "route_2")
        bad = [c for c in east["checkpoints"] if c["weather_data_status"] == "unavailable"]
        self.assertTrue(bad)
        for c in bad:
            self.assertEqual(c["risk"]["overall"], "Unavailable")
            self.assertEqual(c["risk"]["overall_level"], 0)
            self.assertIsNotNone(c["weather_issue"])
        self.assertGreater(east["unavailable_miles"], 0)
        self.assertTrue(any("unavailable" in w for w in res_warnings(res)))

    def test_load_rule_changes_outcome(self):
        def fetch(points, start, end):
            t0 = int(datetime(2026, 12, 16, 0, tzinfo=timezone.utc).timestamp())
            n = 24 * 5
            return {k: HourlySeries(t0, [40.0] * n, [45.0] * n, [0.0] * n, [0.0] * n) for k in points}, {}
        light = run(fetch, load=20_000)["routes"][0]["checkpoints"][0]
        heavy = run(fetch, load=45_000)["routes"][0]["checkpoints"][0]
        self.assertEqual(light["risk"]["overall"], "High")
        self.assertEqual(heavy["risk"]["overall"], "Severe")
        self.assertIsNotNone(heavy["load_rule_applied"])
        self.assertIsNone(light["load_rule_applied"])

    def test_every_checkpoint_has_required_fields(self):
        res = run(make_weather(), interval=10)
        for r in res["routes"]:
            for c in r["checkpoints"]:
                for field in ("checkpoint_id", "distance_from_origin_miles", "latitude", "longitude",
                              "estimated_arrival", "weather", "risk", "load_rule_applied", "weather_data_status"):
                    self.assertIn(field, c)
            self.assertEqual(r["checkpoints"][0]["kind"], "origin")
            self.assertEqual(r["checkpoints"][-1]["kind"], "destination")
            self.assertAlmostEqual(r["checkpoints"][-1]["distance_from_origin_miles"], r["distance_miles"], delta=0.06)

    def test_heatmap_series_cover_48_hours_with_levels(self):
        res = run(make_weather())
        hm = res["heatmap"]
        self.assertEqual(hm["hours"], 49)
        self.assertTrue(hm["available"])
        west = [p for p in hm["points"] if abs(p["lng"] + 97.0) < 0.06]
        self.assertTrue(west)
        p = west[0]
        self.assertEqual(len(p["levels"]["combined"]), 49)
        self.assertEqual(p["levels"]["combined"][0], 1)
        self.assertEqual(p["levels"]["combined"][1], 5)
        self.assertEqual(p["levels"]["wind"][1], 5)
        self.assertEqual(p["levels"]["rain"][1], 1)

    def test_same_origin_and_destination_rejected(self):
        class Same(FakeGeo):
            def geocode(self, label, field):
                return Location(label, 32.0, -97.0)
        with self.assertRaises(TripValidationError) as ctx:
            analyze_trip(request(), geocoder=Same(), router=FakeRouter(), weather_fetch=make_weather(), now=NOW)
        self.assertEqual(ctx.exception.field, "destination")

    def test_fewer_than_three_routes_is_reported_honestly(self):
        res = run(make_weather())
        self.assertEqual(res["routes_returned"], 2)
        self.assertTrue(res["warnings"][0].startswith("The routing provider returned 2"))

    def test_deterministic(self):
        a = run(make_weather())
        b = run(make_weather())
        self.assertEqual(a["recommended_route_id"], b["recommended_route_id"])
        self.assertEqual([r["route_id"] for r in a["routes"]], [r["route_id"] for r in b["routes"]])


def res_warnings(res):
    return res["warnings"]


if __name__ == "__main__":
    unittest.main()
