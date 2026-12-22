#!/usr/bin/env python3
"""Join several dump1090 receivers into one small, public-safe aircraft feed.

Every few seconds it reads each receiver, keeps one entry per aircraft and
serves the result as /aircraft.json, together with a page that draws the radar.
Only the standard library is needed.

    python3 radar.py --demo      made-up aircraft, no antenna needed

Settings (environment variables):
    RADAR_SOURCES   addresses of the aircraft.json files, separated by spaces
    RADAR_HOME      "lat,lon" of the station, rounded (one or two decimals)
    RADAR_BIND      address to listen on (default 127.0.0.1)
    RADAR_PORT      port (default 7120)
    RADAR_DB        SQLite file for the daily records (default radar.sqlite3)
"""
import json
import math
import os
import sqlite3
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

POLL_SECONDS = 5
MAX_AIRCRAFT = 25            # drawn on the radar; the totals use all of them
MAX_POSITION_AGE = 60        # seconds: older positions are not shown
HIDDEN_SQUAWKS = {"7500", "7600", "7700"}  # hijack, radio failure, emergency: not for a public page
PAGE = Path(__file__).with_name("index.html")


# --- reading and joining the receivers -----------------------------------------

def read_source(url):
    """The aircraft one receiver hears, or None if it does not answer."""
    try:
        with urllib.request.urlopen(url, timeout=3) as answer:
            return json.load(answer).get("aircraft") or []
    except Exception:  # one receiver down must not stop the others
        return None


def position_age(aircraft):
    return aircraft.get("seen_pos", 9999) if aircraft.get("lat") is not None else 9999


def merge(receivers):
    """One entry per aircraft (ICAO address), with the freshest position.

    A receiver may know the position and another one the callsign or the squawk,
    so whatever the chosen entry lacks is taken from the other.
    """
    best = {}
    for aircraft in (a for heard in receivers for a in heard):
        address = aircraft.get("hex")
        if not address:
            continue
        old = best.get(address)
        if old is None:
            best[address] = aircraft
            continue
        new, other = (aircraft, old) if position_age(aircraft) < position_age(old) else (old, aircraft)
        missing = {k: other[k] for k in ("flight", "squawk")
                   if str(other.get(k) or "").strip() and not str(new.get(k) or "").strip()}
        best[address] = {**new, **missing}
    return list(best.values())


# --- the public summary ----------------------------------------------------------

def distance_km(home, lat, lon):
    p1, p2 = math.radians(home[0]), math.radians(lat)
    dlat, dlon = p2 - p1, math.radians(lon - home[1])
    a = math.sin(dlat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlon / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))


def number(*values):
    return next((v for v in values if isinstance(v, (int, float))), None)


def summarise(aircraft, home):
    """Rounded positions, no emergencies, nearest aircraft first."""
    planes = []
    for a in aircraft:
        callsign = (a.get("flight") or "").strip()
        if not callsign or a.get("lat") is None or a.get("lon") is None:
            continue
        if str(a.get("squawk") or "") in HIDDEN_SQUAWKS or position_age(a) > MAX_POSITION_AGE:
            continue
        altitude, speed, track = number(a.get("altitude"), a.get("alt_baro")), number(a.get("speed"), a.get("gs")), number(a.get("track"))
        planes.append({
            "callsign": callsign,
            "lat": round(a["lat"], 1),
            "lon": round(a["lon"], 1),
            "km": round(distance_km(home, a["lat"], a["lon"])),
            "altitude_ft": None if altitude is None else int(altitude),
            "speed_kt": None if speed is None else round(speed),
            "track": None if track is None else round(track),
        })
    planes.sort(key=lambda p: p["km"])
    furthest = planes[-1] if planes else None
    highest = max((p for p in planes if p["altitude_ft"]), key=lambda p: p["altitude_ft"], default=None)
    return {
        "ok": True,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "home": list(home),
        "count": len(planes),
        "furthest": furthest and {k: furthest[k] for k in ("callsign", "km")},
        "highest": highest and {k: highest[k] for k in ("callsign", "altitude_ft")},
        "aircraft": planes[:MAX_AIRCRAFT],
    }


def daily_record(db, summary):
    """Keep the best numbers of the day, so they survive a restart."""
    db.execute("CREATE TABLE IF NOT EXISTS daily (day TEXT PRIMARY KEY, max_count INTEGER, furthest_km INTEGER, highest_ft INTEGER)")
    day = datetime.now().strftime("%Y-%m-%d")
    old = db.execute("SELECT max_count, furthest_km, highest_ft FROM daily WHERE day = ?", (day,)).fetchone() or (0, 0, 0)
    now = (summary["count"], (summary["furthest"] or {}).get("km", 0), (summary["highest"] or {}).get("altitude_ft", 0))
    best = tuple(max(a, b) for a, b in zip(old, now))
    db.execute("INSERT OR REPLACE INTO daily VALUES (?, ?, ?, ?)", (day, *best))
    db.commit()
    return dict(zip(("max_count", "furthest_km", "highest_ft"), best), day=day)


# --- demo: two receivers with made-up aircraft ------------------------------------

def demo_receivers(home, now=None):
    """The first one hears little; the second one hears further but misses one aircraft."""
    now = time.time() if now is None else now
    planes = []
    for i in range(18):
        heading = (i * 47) % 360
        along = ((now * 0.23 + i * 61) % 420) - 210                  # km from the closest point
        aside = (i * 37 % 300) - 150                                 # how far it passes from home
        rad = math.radians(heading)
        east, north = along * math.sin(rad) + aside * math.cos(rad), along * math.cos(rad) - aside * math.sin(rad)
        lat = home[0] + north / 111.2
        planes.append({
            "hex": f"demo{i:02d}", "flight": f"DEMO{i + 1:02d} ", "lat": lat,
            "lon": home[1] + east / (111.2 * math.cos(math.radians(lat))),
            "seen_pos": i % 5, "alt_baro": 24000 + (i * 1700) % 17000, "gs": 380 + (i * 13) % 110, "track": heading,
        })
    planes = [p for p in planes if distance_km(home, p["lat"], p["lon"]) < 230]
    near = [p for p in planes if distance_km(home, p["lat"], p["lon"]) < 120]
    return [near, [p for p in planes if p["hex"] != "demo03"]]


# --- running it --------------------------------------------------------------------

class Radar:
    def __init__(self, sources, home, db_path, demo=False):
        self.sources, self.home, self.db_path, self.demo = sources, home, db_path, demo
        self.latest = {"ok": False, "error": "starting"}

    def read(self):
        if self.demo:
            return demo_receivers(self.home)
        with ThreadPoolExecutor(len(self.sources)) as pool:
            return [heard for heard in pool.map(read_source, self.sources) if heard is not None]

    def poll_forever(self):
        db = sqlite3.connect(self.db_path)
        while True:
            started = time.monotonic()
            try:
                answers = self.read()
                if not answers:
                    raise ConnectionError("no receiver answers")
                summary = summarise(merge(answers), self.home)
                summary.update(receivers=len(answers), demo=self.demo, today=daily_record(db, summary))
                self.latest = summary
            except Exception as error:  # say that it is not fresh instead of showing old data as new
                self.latest = {**self.latest, "ok": False, "error": type(error).__name__}
            time.sleep(max(0.5, POLL_SECONDS - (time.monotonic() - started)))


def handler_for(radar):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/aircraft.json":
                latest = radar.latest
                self.reply(200 if latest["ok"] else 503, "application/json", json.dumps(latest).encode())
            elif path == "/":
                self.reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
            else:
                self.send_error(404)

        def reply(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    return Handler


def main():
    demo = "--demo" in sys.argv
    sources = os.environ.get("RADAR_SOURCES", "").split()
    if not demo and not sources:
        sys.exit("Set RADAR_SOURCES, or try: python3 radar.py --demo")
    home = tuple(float(x) for x in os.environ.get("RADAR_HOME", "40.4,-3.7").split(","))  # default: Madrid
    address = (os.environ.get("RADAR_BIND", "127.0.0.1"), int(os.environ.get("RADAR_PORT", "7120")))
    radar = Radar(sources, home, ":memory:" if demo else os.environ.get("RADAR_DB", "radar.sqlite3"), demo)
    threading.Thread(target=radar.poll_forever, daemon=True).start()
    print(f"Radar on http://{address[0]}:{address[1]}/" + (" (made-up aircraft)" if demo else ""))
    try:
        ThreadingHTTPServer(address, handler_for(radar)).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
