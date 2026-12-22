import json
import sqlite3
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import radar

HOME = (40.4, -3.7)


def plane(address="abc123", **changes):
    return {"hex": address, "flight": "TEST1 ", "lat": 40.61234, "lon": -3.71234, "seen_pos": 1, "alt_baro": 30000, "gs": 400.4, "track": 90.2, **changes}


class Merge(unittest.TestCase):
    def test_same_aircraft_is_counted_once_with_the_freshest_position(self):
        joined = radar.merge([[plane(seen_pos=20, lat=1)], [plane(seen_pos=2, lat=2)]])
        self.assertEqual([p["lat"] for p in joined], [2])

    def test_callsign_can_come_from_the_other_receiver(self):
        joined = radar.merge([[plane(flight="")], [{"hex": "abc123", "flight": "TEST1 "}]])
        self.assertEqual((joined[0]["flight"], joined[0]["lat"]), ("TEST1 ", 40.61234))

    def test_an_emergency_heard_by_one_receiver_hides_the_aircraft(self):
        joined = radar.merge([[plane()], [{"hex": "abc123", "squawk": "7700"}]])
        self.assertEqual(radar.summarise(joined, HOME)["count"], 0)


class Summary(unittest.TestCase):
    def test_positions_are_rounded(self):
        shown = radar.summarise([plane()], HOME)["aircraft"][0]
        self.assertEqual((shown["lat"], shown["lon"], shown["callsign"]), (40.6, -3.7, "TEST1"))

    def test_old_or_missing_positions_are_left_out(self):
        self.assertEqual(radar.summarise([plane(seen_pos=61), plane("b", lat=None), plane("c", flight=" ")], HOME)["count"], 0)

    def test_records_use_every_aircraft_and_not_only_the_drawn_ones(self):
        planes = [plane(str(i), flight=f"T{i}", lat=40.4 + i / 20, alt_baro=20000 + i) for i in range(40)]
        result = radar.summarise(planes, HOME)
        self.assertEqual((result["count"], len(result["aircraft"])), (40, radar.MAX_AIRCRAFT))
        self.assertEqual((result["furthest"]["callsign"], result["highest"]["callsign"]), ("T39", "T39"))

    def test_no_aircraft(self):
        result = radar.summarise([], HOME)
        self.assertEqual((result["count"], result["furthest"], result["highest"]), (0, None, None))

    def test_aircraft_on_the_ground_has_no_altitude(self):
        self.assertIsNone(radar.summarise([plane(alt_baro="ground")], HOME)["aircraft"][0]["altitude_ft"])

    def test_daily_record_never_goes_down(self):
        db = sqlite3.connect(":memory:")
        radar.daily_record(db, radar.summarise([plane(), plane("b", flight="T2")], HOME))
        self.assertEqual(radar.daily_record(db, radar.summarise([], HOME))["max_count"], 2)


class Receivers(unittest.TestCase):
    def test_a_receiver_that_does_not_answer_is_skipped(self):
        self.assertIsNone(radar.read_source("http://127.0.0.1:9/aircraft.json"))

    def test_demo_joins_two_receivers(self):
        near, far = radar.demo_receivers(HOME, now=1000)
        joined = radar.merge([near, far])
        self.assertGreater(len(joined), len(near))
        self.assertEqual(len(joined), len({p["hex"] for p in joined}))


class Web(unittest.TestCase):
    def setUp(self):
        self.radar = radar.Radar([], HOME, ":memory:", demo=True)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), radar.handler_for(self.radar))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def status(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=3) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, b""

    def test_old_data_is_never_served_as_fresh(self):
        self.assertEqual(self.status("/aircraft.json")[0], 503)
        self.radar.latest = radar.summarise([plane()], HOME)
        status, body = self.status("/aircraft.json")
        self.assertEqual((status, json.loads(body)["count"]), (200, 1))

    def test_only_two_addresses_exist(self):
        self.assertEqual(self.status("/")[0], 200)
        self.assertEqual(self.status("/radar.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
