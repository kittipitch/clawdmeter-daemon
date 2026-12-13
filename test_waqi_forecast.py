"""WAQI daily AQI forecast in the weather payload (owner 2026-12-13: "if I select WAQI we use that for
every AQI"; and: get the list of stations first, probe them, and remember).

WAQI's API (aqicn.org/json-api/doc, City Feed) publishes ONLY a daily forecast (data.forecast.daily.pm25 =
[{avg, max, min, day}], already in AQI units) and only on stations that have one (the official network;
citizen sensors have none). There is no hourly forecast. So, when a WAQI token is configured, the daemon:
  1. lists the stations around lat/lon (/v2/map/bounds, all networks) and sorts them by REAL distance,
  2. probes them nearest-first (feed/@uid) until one has forecast.daily.pm25, and REMEMBERS that station
     (plus the ones that have none) for 7 days, so later polls fetch only that one feed,
  3. falls back to feed/geo when the list call fails,
  and adds forecast[i]["aqiWaqi"] (that day's max, null when WAQI has none). Hourly entries get no aqiWaqi key
  (WAQI has no hourly forecast), so units keep showing their Open-Meteo hourly value.
Existing "aqi" keys stay the Open-Meteo values. No token -> nothing added.
Run: python3 test_waqi_forecast.py"""
import importlib
import math
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
m = importlib.import_module("clawdmeter_daemon")
ENV = "CLAWDMETER_WAQI_TOKEN_FILE"
NOW = datetime(2026, 12, 13, 10, 0, 0, tzinfo=timezone(timedelta(hours=7)))
LAT, LON = 18.8, 98.95
calls = []


class Resp:
    def __init__(self, b):
        self._b = b

    def json(self):
        return self._b


def feed(daily, name="Chiang Mai"):
    data = {"aqi": 60, "city": {"name": name}, "time": {"s": "2026-12-13 10:00:00", "tz": "+07:00"}}
    if daily is not None:
        data["forecast"] = {"daily": {"pm25": daily}}
    return {"status": "ok", "data": data}


def station(uid, dlat_km, dlon_km=0.0):
    """a map/bounds row dlat_km north and dlon_km east of the point"""
    return {"uid": uid, "lat": LAT + dlat_km / 111.0,
            "lon": LON + dlon_km / (111.0 * math.cos(math.radians(LAT))), "aqi": "60",
            "station": {"name": f"st{uid}", "time": "2026-12-13T10:00:00+07:00"}}


def router(stations, feeds, geo=None, bounds_ok=True):
    def get(url, **kw):
        calls.append(url)
        if "map/bounds" in url:
            if not bounds_ok:
                raise OSError("bounds down")
            return Resp({"status": "ok", "data": stations})
        if "/feed/@" in url:
            uid = url.split("@")[1].strip("/")
            if uid not in feeds:
                raise OSError("feed down")
            return Resp(feeds[uid])
        if "feed/geo" in url:
            if geo is None:
                raise OSError("geo down")
            return Resp(geo)
        raise AssertionError(url)
    return get


def boom(url, **kw):
    raise OSError("network down")


def reset():
    m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None, station=None, nofc=set(), found=None)
    calls.clear()


def n(kind):
    return sum(1 for c in calls if kind in c)


DAILY = [{"avg": 139, "day": "2026-12-13", "max": 153, "min": 100},
         {"avg": 132, "day": "2026-12-14", "max": 157, "min": 90},
         {"avg": 83, "day": "2026-12-15", "max": 101, "min": 70}]
WANT = {"2026-12-13": 153, "2026-12-14": 157, "2026-12-15": 101}
# near sensors (no forecast), then two official stations; D is listed FIRST but is farther than C
STATIONS = [station(4, 3.7), station(1, 0.3), station(2, 1.0), station(3, 3.4)]
FEEDS = {"1": feed(None), "2": feed(None), "3": feed(DAILY), "4": feed([{"day": "2026-12-14", "max": 5}])}


def payload():
    return {"ok": True, "aqiNow": 50,
            "forecast": [{"day": "Tmr", "aqi": 40}, {"day": "Tue", "aqi": 41}, {"day": "Wed", "aqi": 42}],
            "hourly": [{"time": "11:00", "aqi": 30}, {"time": "12:00", "aqi": 31}]}


DATES = ["2026-12-14", "2026-12-15", "2026-12-16"]      # tomorrow, +2, +3 (3rd has no WAQI day)

with tempfile.TemporaryDirectory() as d:
    tok = Path(d) / "token"
    tok.write_text("dummy-token\n")
    old = os.environ.get(ENV)
    try:
        # --- no token: WAQI is not in use; the payload stays exactly as before
        os.environ.pop(ENV, None)
        reset()
        assert m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS)) is None
        assert calls == [], "must not call WAQI without a token file"
        p = payload()
        m.merge_waqi_forecast(p, DATES, None)
        assert p == payload(), p

        os.environ[ENV] = str(tok)

        # --- list first, probe nearest-first, take the nearest station that HAS a forecast (daily max, not avg)
        reset()
        days = m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS))
        assert days == WANT, days
        assert n("map/bounds") == 1 and n("feed/geo") == 0
        probed = [c.split("@")[1].strip("/") for c in calls if "/feed/@" in c]
        assert probed == ["1", "2", "3"], probed          # real-distance order; stopped at the first with a forecast
        assert m._WAQI_FC_CACHE["station"] == "3" and m._WAQI_FC_CACHE["nofc"] == {"1", "2"}

        # --- remembered: a poll an hour later fetches ONLY the chosen station (no list, no re-probing)
        calls.clear()
        again = m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(minutes=61), http_get=router(STATIONS, FEEDS))
        assert again == WANT and len(calls) == 1 and "@3" in calls[0], calls

        # --- a fresh answer (< 1 h) is served from the cache with no call at all
        calls.clear()
        assert m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(minutes=90), http_get=router(STATIONS, FEEDS)) == WANT
        assert calls == []

        # --- a moved location is never served from another location's memory
        calls.clear()
        m.poll_waqi_forecast(19.5, 99.1, now=NOW + timedelta(minutes=91), http_get=router(STATIONS, FEEDS))
        assert n("map/bounds") == 1, "moved location must list stations again"

        # --- the remembered station stops publishing a forecast: probe on, skipping it
        reset()
        m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS))
        calls.clear()
        feeds2 = dict(FEEDS, **{"3": feed(None)})
        got = m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(hours=2), http_get=router(STATIONS, feeds2))
        assert got == {"2026-12-14": 5}, got               # fell through to station 4
        assert m._WAQI_FC_CACHE["station"] == "4"

        # --- the station is remembered for 7 days (probe about weekly): 25 h and 6 days later still one call
        reset()
        m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS))
        for later in (timedelta(hours=25), timedelta(days=6)):
            calls.clear()
            assert m.poll_waqi_forecast(LAT, LON, now=NOW + later, http_get=router(STATIONS, FEEDS)) == WANT
            assert len(calls) == 1 and "@3" in calls[0], (later, calls)
        # ...and after 8 days the list is fetched and probed again
        calls.clear()
        m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(days=8), http_get=router(STATIONS, FEEDS))
        assert n("map/bounds") == 1

        # --- list call fails: fall back to WAQI's own geo feed
        reset()
        got = m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS, geo=feed(DAILY), bounds_ok=False))
        assert got == WANT and n("feed/geo") == 1, calls

        # --- nobody in the list has a forecast and geo has none: configured but nothing usable
        reset()
        got = m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS[1:3], FEEDS, geo=feed(None)))
        assert got == {}, got

        # --- at most 12 stations are probed
        reset()
        many = [station(100 + i, 0.2 + i * 0.1) for i in range(30)]
        m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(many, {str(100 + i): feed(None) for i in range(30)}, geo=feed(None)))
        assert n("/feed/@") == 12, n("/feed/@")

        # --- merge: per day by date, null where WAQI has no day, hourly always null, "aqi" untouched
        p = payload()
        m.merge_waqi_forecast(p, DATES, WANT)
        assert [x["aqiWaqi"] for x in p["forecast"]] == [157, 101, None], p["forecast"]
        assert [x["aqi"] for x in p["forecast"]] == [40, 41, 42]
        # WAQI has no hourly forecast: hourly entries carry NO aqiWaqi key, so firmware shows their Open-Meteo "aqi"
        # (owner 2026-12-13: hourly = Open-Meteo even with WAQI selected)
        assert all("aqiWaqi" not in h for h in p["hourly"]), p["hourly"]
        assert [h["aqi"] for h in p["hourly"]] == [30, 31]
        assert p["aqiNow"] == 50
        p = payload()
        m.merge_waqi_forecast(p, DATES, {})                # configured but empty: keys present, all null
        assert [x["aqiWaqi"] for x in p["forecast"]] == [None, None, None]

        # --- network failure: keep the last good forecast for 12 h, then give up ({})
        reset()
        good = m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router(STATIONS, FEEDS))
        assert good
        assert m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(hours=11), http_get=boom) == good
        assert m.poll_waqi_forecast(LAT, LON, now=NOW + timedelta(hours=13), http_get=boom) == {}

        # --- a non-numeric / odd entry is skipped, never crashes
        odd = [{"day": "2026-12-14", "max": "-"}, {"day": "bad", "max": 50}, {"max": 60}, {"day": "2026-12-15", "max": 77}]
        reset()
        assert m.poll_waqi_forecast(LAT, LON, now=NOW, http_get=router([station(3, 1.0)], {"3": feed(odd)})) == {"2026-12-15": 77}
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
