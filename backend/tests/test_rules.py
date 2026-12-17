import math
import unittest

from risk.rules import Risk, assess, classify_rain, classify_snow, classify_wind


class WindBoundaries(unittest.TestCase):
    def test_bands(self):
        cases = [(0, Risk.LOW), (24.9, Risk.LOW), (25, Risk.MODERATE), (34.9, Risk.MODERATE),
                 (35, Risk.HIGH), (44.9, Risk.HIGH), (45, Risk.SEVERE), (54.9, Risk.SEVERE),
                 (55, Risk.NO_TRAVEL), (80, Risk.NO_TRAVEL)]
        for mph, expected in cases:
            with self.subTest(mph=mph):
                self.assertEqual(classify_wind(mph), expected)


class RainBoundaries(unittest.TestCase):
    def test_bands(self):
        cases = [(0, Risk.LOW), (0.09, Risk.LOW), (0.10, Risk.MODERATE), (0.24, Risk.MODERATE),
                 (0.25, Risk.HIGH), (0.49, Risk.HIGH), (0.50, Risk.SEVERE), (1.00, Risk.SEVERE),
                 (1.01, Risk.NO_TRAVEL)]
        for v, expected in cases:
            with self.subTest(v=v):
                self.assertEqual(classify_rain(v), expected)


class SnowBoundaries(unittest.TestCase):
    def test_bands(self):
        cases = [(0, Risk.LOW), (0.49, Risk.LOW), (0.5, Risk.MODERATE), (0.99, Risk.MODERATE),
                 (1.0, Risk.HIGH), (1.99, Risk.HIGH), (2.0, Risk.SEVERE), (3.0, Risk.SEVERE),
                 (3.01, Risk.NO_TRAVEL)]
        for v, expected in cases:
            with self.subTest(v=v):
                self.assertEqual(classify_snow(v), expected)


class LoadRules(unittest.TestCase):
    def test_wind_55_is_no_travel_for_any_load(self):
        self.assertEqual(assess(55, 0, 0, 1).overall, Risk.NO_TRAVEL)

    def test_45_to_54_over_30000_is_no_travel(self):
        self.assertEqual(assess(50, 0, 0, 30_001).overall, Risk.NO_TRAVEL)
        self.assertIsNotNone(assess(50, 0, 0, 30_001).load_rule)

    def test_45_to_54_at_or_under_30000_stays_severe(self):
        a = assess(50, 0, 0, 30_000)
        self.assertEqual(a.wind, Risk.SEVERE)
        self.assertIsNone(a.load_rule)

    def test_35_to_44_over_40000_is_severe(self):
        a = assess(40, 0, 0, 40_001)
        self.assertEqual(a.wind, Risk.SEVERE)
        self.assertEqual(a.overall, Risk.SEVERE)
        self.assertIn("35", a.load_rule.description)

    def test_35_to_44_at_40000_stays_high(self):
        self.assertEqual(assess(40, 0, 0, 40_000).wind, Risk.HIGH)

    def test_load_rule_never_lowers_risk(self):
        # Heavy rain already No Travel; wind load rule must not reduce overall.
        self.assertEqual(assess(40, 1.5, 0, 45_000).overall, Risk.NO_TRAVEL)

    def test_rules_do_not_touch_rain_or_snow(self):
        a = assess(0, 0.3, 1.2, 80_000)
        self.assertEqual((a.rain, a.snow), (Risk.HIGH, Risk.HIGH))

    def test_overall_is_worst_of_three(self):
        self.assertEqual(assess(10, 0.12, 2.5, 10_000).overall, Risk.SEVERE)


class MissingData(unittest.TestCase):
    def test_missing_value_is_never_low(self):
        for args in [(None, 0, 0), (10, None, 0), (10, 0, None), (math.nan, 0, 0)]:
            with self.subTest(args=args):
                self.assertIsNone(assess(*args, 10_000).overall)


if __name__ == "__main__":
    unittest.main()
