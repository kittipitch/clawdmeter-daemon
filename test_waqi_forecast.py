"""WAQI daily AQI forecast in the weather payload (owner 2026-12-13: "if I select WAQI we use
that for every AQI").

WAQI's API (aqicn.org/json-api/doc, City Feed) publishes ONLY a daily forecast
(data.forecast.daily.pm25 = [{avg, max, min, day}], already in AQI units) and only on stations that
have one (official network). There is no hourly forecast. So the daemon adds, when a WAQI token is
configured:
  forecast[i]["aqiWaqi"] = WAQI daily MAX for that date (null when WAQI has none for that day)
  hourly[i]["aqiWaqi"]   = null  (WAQI has no hourly forecast; the key says "this daemon speaks
                                  per-source forecasts", so a device showing WAQI shows a dash)
Existing "aqi" keys stay the Open-Meteo values. No token -> nothing added (old behaviour).
Run: python3 test_waqi_forecast.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
m = importlib.import_module("clawdmeter_daemon")
ENV = "CLAWDMETER_WAQI_TOKEN_FILE"
NOW = datetime(2026, 12, 13, 10, 0, 0, tzinfo=timezone(timedelta(hours=7)))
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


def get_of(body):
    def get(url, **kw):
        calls.append(url)
        return Resp(body)
    return get


def boom(url, **kw):
    raise OSError("network down")


DAILY = [{"avg": 139, "day": "2026-12-13", "max": 153, "min": 100},
         {"avg": 132, "day": "2026-12-14", "max": 157, "min": 90},
         {"avg": 83, "day": "2026-12-15", "max": 101, "min": 70}]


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
        calls.clear()
        assert m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(DAILY))) is None
        assert calls == [], "must not call WAQI without a token file"
        p = payload()
        m.merge_waqi_forecast(p, DATES, None)
        assert p == payload(), p

        os.environ[ENV] = str(tok)
        m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None)

        # --- daily MAX by date (not avg), via the geo feed
        calls.clear()
        days = m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(DAILY)))
        assert days == {"2026-12-13": 153, "2026-12-14": 157, "2026-12-15": 101}, days
        assert any("geo:18.8;98.95" in c for c in calls), calls

        # --- merge: per day by date, null where WAQI has no day, hourly always null, "aqi" untouched
        p = payload()
        m.merge_waqi_forecast(p, DATES, days)
        assert [x["aqiWaqi"] for x in p["forecast"]] == [157, 101, None], p["forecast"]
        assert [x["aqi"] for x in p["forecast"]] == [40, 41, 42]
        assert all(("aqiWaqi" in h and h["aqiWaqi"] is None) for h in p["hourly"]), p["hourly"]
        assert [h["aqi"] for h in p["hourly"]] == [30, 31]
        assert p["aqiNow"] == 50

        # --- station without a forecast: WAQI IS configured, so the keys are still present (null)
        m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None)
        days = m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(None)))
        assert days == {}, days
        p = payload()
        m.merge_waqi_forecast(p, DATES, days)
        assert [x["aqiWaqi"] for x in p["forecast"]] == [None, None, None]

        # --- network failure: keep the last good forecast for 12 h, then give up ({})
        m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None)
        good = m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(DAILY)))
        assert good
        assert m.poll_waqi_forecast(18.8, 98.95, now=NOW + timedelta(hours=11), http_get=boom) == good
        assert m.poll_waqi_forecast(18.8, 98.95, now=NOW + timedelta(hours=13), http_get=boom) == {}

        # --- WAQI's forecast changes once a day: a fresh answer (< 1 h) is served from the cache, not refetched
        m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None)
        calls.clear()
        first = m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(DAILY)))
        assert first and len(calls) == 1
        again = m.poll_waqi_forecast(18.8, 98.95, now=NOW + timedelta(minutes=30), http_get=get_of(feed(DAILY)))
        assert again == first and len(calls) == 1, "second poll inside an hour must not call WAQI"
        m.poll_waqi_forecast(18.8, 98.95, now=NOW + timedelta(minutes=61), http_get=get_of(feed(DAILY)))
        assert len(calls) == 2, "after an hour it refetches"
        # a different location is never served from another location's cache
        m.poll_waqi_forecast(19.5, 99.1, now=NOW + timedelta(minutes=62), http_get=get_of(feed(DAILY)))
        assert len(calls) == 3, "moved location must refetch"

        # --- a non-numeric / odd entry is skipped, never crashes
        odd = [{"day": "2026-12-14", "max": "-"}, {"day": "bad", "max": 50}, {"max": 60}, {"day": "2026-12-15", "max": 77}]
        m._WAQI_FC_CACHE.update(stamp=None, days={}, key=None)
        assert m.poll_waqi_forecast(18.8, 98.95, now=NOW, http_get=get_of(feed(odd))) == {"2026-12-15": 77}

    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
