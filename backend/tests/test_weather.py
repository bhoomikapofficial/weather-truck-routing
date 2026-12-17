import unittest
from datetime import date

from weather.open_meteo import OpenMeteoClient, coord_key, parse_response
from weather.series import HourlySeries
from common.errors import WeatherProviderError


def payload(t0=1_800_000_000, hours=4, wind=10.0, rain_mm=0.0, snow_cm=0.0):
    times = [t0 + i * 3600 for i in range(hours)]
    return {"hourly": {"time": times, "wind_speed_10m": [wind] * hours, "wind_gusts_10m": [wind + 8] * hours,
                       "rain": [rain_mm] * hours, "snowfall": [snow_cm] * hours}}


class Parsing(unittest.TestCase):
    def test_units_are_normalised_to_inches(self):
        s, e = parse_response(payload(rain_mm=2.54, snow_cm=2.54), [(1.0, 1.0)])
        series = s[(1.0, 1.0)]
        self.assertAlmostEqual(series.rain[0], 0.1, places=3)
        self.assertAlmostEqual(series.snow[0], 1.0, places=3)

    def test_multi_location_and_short_response(self):
        s, e = parse_response([payload(), payload()], [(1, 1), (2, 2), (3, 3)])
        self.assertEqual(set(s), {(1, 1), (2, 2)})
        self.assertIn((3, 3), e)

    def test_bad_location_becomes_error_not_exception(self):
        s, e = parse_response([payload(), {"hourly": {}}], [(1, 1), (2, 2)])
        self.assertIn((1, 1), s)
        self.assertIn((2, 2), e)

    def test_null_values_stay_null(self):
        p = payload()
        p["hourly"]["wind_speed_10m"][1] = None
        s, _ = parse_response(p, [(1, 1)])
        self.assertIsNone(s[(1, 1)].wind[1])


class SeriesLookup(unittest.TestCase):
    def test_nearest_hour_and_horizon(self):
        series = HourlySeries(1000 * 3600, [1, 2, 3], [1, 2, 3], [0, 0, 0], [0, 0, 0])
        self.assertEqual(series.at(1000 * 3600 + 2000).wind_mph, 2)   # 0.56 h -> rounds up to hour +1
        self.assertEqual(series.at(1000 * 3600 + 1700).wind_mph, 1)   # 0.47 h -> stays on hour 0
        self.assertEqual(series.at(1000 * 3600 + 1000).wind_mph, 1)
        self.assertIsNone(series.at(1000 * 3600 + 10 * 3600))
        self.assertIsNone(series.at(1000 * 3600 - 3 * 3600))


class FakeResp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body or {}

    def json(self):
        return self._body


class FakeSession:
    """Thread-safe fake: ``handler(n_locations, call_index) -> FakeResp``."""
    def __init__(self, handler):
        import threading
        self.handler, self.calls, self._lock = handler, [], threading.Lock()

    def get(self, url, params=None, timeout=None):
        with self._lock:
            self.calls.append(params)
            idx = len(self.calls) - 1
        return self.handler(len(params["latitude"].split(",")), idx)


class ClientBehaviour(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        patcher = mock.patch("weather.open_meteo.time.sleep", lambda *_: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rate_limit_everywhere_raises_retryable_error(self):
        client = OpenMeteoClient(session=FakeSession(lambda n, i: FakeResp(429)))
        with self.assertRaises(WeatherProviderError) as ctx:
            client.fetch([(32.0, -97.0)], date(2026, 12, 16), date(2026, 12, 18))
        self.assertTrue(ctx.exception.retryable)

    def test_batches_into_chunks_and_dedupes(self):
        pts = [(30 + i * 0.1, -97.0) for i in range(85)] + [(30.0, -97.0)]
        sess = FakeSession(lambda n, i: FakeResp(200, [payload()] * n))
        s, e = OpenMeteoClient(session=sess).fetch(pts, date(2026, 12, 16), date(2026, 12, 18))
        self.assertEqual(sorted(len(c["latitude"].split(",")) for c in sess.calls), [5, 40, 40])
        self.assertEqual(len(s), 85)
        self.assertEqual(e, {})

    def test_partial_failure_marks_only_that_chunk_unavailable(self):
        pts = [(30 + i * 0.1, -97.0) for i in range(50)]
        sess = FakeSession(lambda n, i: FakeResp(200, [payload()] * n) if n == 40 else FakeResp(500))
        s, e = OpenMeteoClient(session=sess).fetch(pts, date(2026, 12, 16), date(2026, 12, 18))
        self.assertEqual(len(s), 40)
        self.assertEqual(len(e), 10)

    def test_cache_prevents_second_call(self):
        class Cache(dict):
            def set(self, k, v, t): self[k] = v
        sess = FakeSession(lambda n, i: FakeResp(200, payload()))
        client = OpenMeteoClient(session=sess, cache=Cache())
        client.fetch([(32.0, -97.0)], date(2026, 12, 16), date(2026, 12, 18))
        client.fetch([(32.001, -97.001)], date(2026, 12, 16), date(2026, 12, 18))  # same 0.01 grid cell
        self.assertEqual(len(sess.calls), 1)


if __name__ == "__main__":
    unittest.main()
