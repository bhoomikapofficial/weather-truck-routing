import unittest

from routing import flexpolyline
from routing.geometry import decimate, haversine_miles
from routing.here import parse_routes
from routing.profile import RouteProfile, checkpoint_distances
from routing.types import ProviderRoute


class FlexPolyline(unittest.TestCase):
    def test_decodes_reference_example(self):
        # Example from the HERE flexible-polyline specification repository.
        pts = flexpolyline.decode("BFoz5xJ67i1B1B7PzIhaxL7Y")
        expected = [(50.10228, 8.69821), (50.10201, 8.69567), (50.10063, 8.69150), (50.09878, 8.68752)]
        self.assertEqual(len(pts), 4)
        for got, want in zip(pts, expected):
            self.assertAlmostEqual(got[0], want[0], places=5)
            self.assertAlmostEqual(got[1], want[1], places=5)

    def test_round_trip_including_negative_coordinates(self):
        pts = [(32.7767, -96.797), (29.7604, -95.3698), (-33.8688, 151.2093)]
        for a, b in zip(pts, flexpolyline.decode(flexpolyline.encode(pts))):
            self.assertAlmostEqual(a[0], b[0], places=5)
            self.assertAlmostEqual(a[1], b[1], places=5)

    def test_rejects_garbage(self):
        with self.assertRaises(ValueError):
            flexpolyline.decode("!!!")


def straight_route(total_miles=100.0, minutes=120.0, n=11, anchors=None):
    pts = [(30.0, -100.0 + i * 0.0145 * (total_miles / 10) / (n - 1) * 10 / 10) for i in range(n)]
    return ProviderRoute("r", "via test", total_miles, minutes * 60, pts, anchors or [])


class Checkpoints(unittest.TestCase):
    def test_distances_include_origin_interval_steps_and_destination(self):
        self.assertEqual(checkpoint_distances(60, 25), [0, 25, 50, 60])

    def test_no_duplicate_near_destination(self):
        self.assertEqual(checkpoint_distances(50.2, 25), [0, 25, 50.2])
        self.assertEqual(checkpoint_distances(50, 25), [0, 25, 50])

    def test_short_route(self):
        self.assertEqual(checkpoint_distances(7, 10), [0, 7])

    def test_all_intervals_strictly_increasing(self):
        for interval in (10, 25, 50):
            ds = checkpoint_distances(437.3, interval)
            self.assertTrue(all(b > a for a, b in zip(ds, ds[1:])))


class Profile(unittest.TestCase):
    def test_position_follows_geometry_and_uses_provider_length(self):
        route = straight_route()
        prof = RouteProfile(route)
        lat0, lng0 = prof.position_at(0)
        lat1, lng1 = prof.position_at(prof.total_miles)
        self.assertEqual((lat0, lng0), route.points[0])
        self.assertEqual((lat1, lng1), route.points[-1])
        mid = prof.position_at(prof.total_miles / 2)
        d0 = haversine_miles(route.points[0], mid)
        d1 = haversine_miles(mid, route.points[-1])
        self.assertAlmostEqual(d0, d1, delta=0.5)

    def test_uniform_eta_when_no_spans(self):
        prof = RouteProfile(straight_route(100, 120))
        self.assertAlmostEqual(prof.seconds_at(50), 3600, delta=1)
        self.assertAlmostEqual(prof.seconds_at(100), 7200, delta=1)

    def test_eta_uses_per_span_speeds(self):
        # 40 miles in 30 min (fast highway) then 60 miles in 150 min (slow).
        anchors = [(0, 0), (40, 1800), (100, 10800)]
        prof = RouteProfile(straight_route(100, 180, anchors=anchors))
        self.assertAlmostEqual(prof.seconds_at(40), 1800, delta=1)
        self.assertAlmostEqual(prof.seconds_at(70), 1800 + 30 / 60 * 9000, delta=1)
        # A uniform estimate would have said 70 miles = 7560 s; the span-based one differs.
        self.assertNotAlmostEqual(prof.seconds_at(70), 7560, delta=100)


class HereParsing(unittest.TestCase):
    def test_parse_routes_builds_anchors_and_summary(self):
        poly = flexpolyline.encode([(32.0, -97.0), (32.5, -97.0), (33.0, -97.0)])
        payload = {"routes": [{"id": "abc", "sections": [{
            "polyline": poly,
            "summary": {"length": 160934, "duration": 5400},
            "spans": [
                {"offset": 0, "length": 80467, "duration": 3000, "routeNumbers": [{"value": "I-35E"}]},
                {"offset": 1, "length": 80467, "duration": 2400, "names": [{"value": "Main St"}]},
            ]}]}]}
        routes = parse_routes(payload)
        self.assertEqual(len(routes), 1)
        r = routes[0]
        self.assertAlmostEqual(r.distance_miles, 100, delta=0.01)
        self.assertEqual(r.duration_seconds, 5400)
        self.assertEqual(len(r.points), 3)
        self.assertEqual(r.anchors[-1][1], 5400)
        self.assertIn("I-35E", r.summary)

    def test_joined_sections_do_not_duplicate_boundary_point(self):
        a = flexpolyline.encode([(32.0, -97.0), (32.5, -97.0)])
        b = flexpolyline.encode([(32.5, -97.0), (33.0, -97.0)])
        payload = {"routes": [{"sections": [
            {"polyline": a, "summary": {"length": 1000, "duration": 60}},
            {"polyline": b, "summary": {"length": 1000, "duration": 60}}]}]}
        r = parse_routes(payload)[0]
        self.assertEqual(len(r.points), 3)
        self.assertEqual(r.duration_seconds, 120)

    def test_empty_payload(self):
        self.assertEqual(parse_routes({}), [])


class Decimate(unittest.TestCase):
    def test_keeps_endpoints(self):
        pts = [(i * 0.01, 0.0) for i in range(5000)]
        out = decimate(pts, 500)
        self.assertLessEqual(len(out), 501)
        self.assertEqual(out[0], pts[0])
        self.assertEqual(out[-1], pts[-1])


if __name__ == "__main__":
    unittest.main()
