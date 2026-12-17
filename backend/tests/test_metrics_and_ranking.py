import unittest

from risk.metrics import compute_route_metrics, segment_bounds
from risk.recommend import RouteScore, rank_routes
from risk.rules import Risk


class SegmentAllocation(unittest.TestCase):
    def test_segments_cover_route_exactly(self):
        d = [0, 25, 50, 60]
        b = segment_bounds(d, 60)
        self.assertEqual(b[0][0], 0)
        self.assertEqual(b[-1][1], 60)
        self.assertAlmostEqual(sum(hi - lo for lo, hi in b), 60)
        for (_, hi), (lo, _) in zip(b, b[1:]):
            self.assertAlmostEqual(hi, lo)

    def test_partial_final_segment(self):
        # Last interval checkpoint at 50, destination at 60 -> they split 45..60 evenly at 55.
        b = segment_bounds([0, 25, 50, 60], 60)
        self.assertEqual(b[2], (37.5, 55.0))
        self.assertEqual(b[3], (55.0, 60))


class RouteMetrics(unittest.TestCase):
    def test_miles_not_checkpoint_counts(self):
        # One Severe checkpoint at 25 mi represents 12.5..37.5 = 25 miles, not "1".
        m = compute_route_metrics([0, 25, 50], [Risk.LOW, Risk.SEVERE, Risk.LOW], 50)
        self.assertAlmostEqual(m["severe_miles"], 25.0)

    def test_no_travel_counts_toward_severe_miles(self):
        m = compute_route_metrics([0, 50, 100], [Risk.LOW, Risk.NO_TRAVEL, Risk.SEVERE], 100)
        self.assertAlmostEqual(m["severe_miles"], 75.0)
        self.assertTrue(m["has_no_travel"])

    def test_distance_weighted_average(self):
        m = compute_route_metrics([0, 50, 100], [Risk.LOW, Risk.HIGH, Risk.LOW], 100)
        # 25 mi LOW, 50 mi HIGH, 25 mi LOW -> (1*25 + 3*50 + 1*25) / 100
        self.assertAlmostEqual(m["average_risk_score"], 2.0)

    def test_unavailable_is_tracked_not_scored_as_low(self):
        m = compute_route_metrics([0, 50, 100], [Risk.LOW, None, Risk.LOW], 100)
        self.assertAlmostEqual(m["unavailable_miles"], 50.0)
        self.assertAlmostEqual(m["average_risk_score"], 1.0)
        self.assertAlmostEqual(m["miles_by_risk"]["Low"], 50.0)


def score(i, severe=0.0, high=0.0, avg=1.0, minutes=100.0, nt=False):
    return RouteScore(f"route_{i}", f"Route {i}", i, nt, severe, high, avg, minutes)


class Ranking(unittest.TestCase):
    def test_severe_miles_dominates_everything_else(self):
        r = rank_routes([score(1, severe=5, high=0, avg=1.0, minutes=60),
                         score(2, severe=0, high=90, avg=2.9, minutes=300)])
        self.assertEqual(r.recommended_id, "route_2")
        self.assertIn("severe", r.reason.lower())

    def test_high_miles_breaks_severe_tie(self):
        r = rank_routes([score(1, high=20), score(2, high=10, minutes=500)])
        self.assertEqual(r.recommended_id, "route_2")
        self.assertIn("high-risk", r.reason)

    def test_average_risk_breaks_next_tie(self):
        r = rank_routes([score(1, avg=1.6), score(2, avg=1.2, minutes=400)])
        self.assertEqual(r.recommended_id, "route_2")

    def test_travel_time_is_last_resort(self):
        r = rank_routes([score(1, minutes=200), score(2, minutes=150)])
        self.assertEqual(r.recommended_id, "route_2")
        self.assertIn("travel time", r.reason)

    def test_float_noise_is_a_tie(self):
        r = rank_routes([score(1, severe=10.0000001, minutes=200), score(2, severe=10.0, minutes=100)])
        self.assertEqual(r.recommended_id, "route_2")

    def test_full_tie_is_deterministic(self):
        a = rank_routes([score(1), score(2), score(3)])
        b = rank_routes([score(3), score(1), score(2)])
        self.assertEqual(a.recommended_id, "route_1")
        self.assertEqual(b.recommended_id, "route_1")

    def test_no_travel_route_excluded_when_alternative_exists(self):
        r = rank_routes([score(1, severe=0, nt=True), score(2, severe=40, high=40, avg=3.0)])
        self.assertEqual(r.recommended_id, "route_2")
        self.assertEqual(r.ordered_ids, ["route_2", "route_1"])
        self.assertEqual(r.excluded_ids, ["route_1"])

    def test_all_no_travel_means_no_safe_route(self):
        r = rank_routes([score(1, severe=30, nt=True), score(2, severe=10, nt=True)])
        self.assertIsNone(r.recommended_id)
        self.assertEqual(r.status, "no_safe_route")
        self.assertEqual(r.best_available_id, "route_2")
        self.assertIn("no route is considered safe", r.reason)

    def test_policy_can_be_disabled(self):
        r = rank_routes([score(1, severe=0, nt=True), score(2, severe=40)], exclude_no_travel=False)
        self.assertEqual(r.recommended_id, "route_1")

    def test_single_route(self):
        r = rank_routes([score(1)])
        self.assertEqual(r.recommended_id, "route_1")
        self.assertEqual(r.reason, "Only route available.")


if __name__ == "__main__":
    unittest.main()
