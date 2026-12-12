"""Outdoor AQI from the WAQI station nearest the configured lat/lon (2026-12-12).

Owner: the outdoor value must follow lat/lon (home pi5, office silverorange), not a
fixed file. poll_waqi_geo(lat, lon) asks api.waqi.info/feed/geo:{lat};{lon}/ with the
token from CLAWDMETER_WAQI_TOKEN_FILE (mode-600 file; .env holds only the path).
Fresh (<= 120 min) numeric reading -> {"aqiNow": int, "aqiStation": name};
otherwise {} so the next source (station log, then the model) is used.
Run: python3 test_waqi_geo.py"""
import importlib
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
module = importlib.import_module("clawdmeter_daemon")
ENV = "CLAWDMETER_WAQI_TOKEN_FILE"
# Aware (+07), not naive: a naive NOW is read as the machine's local time, which made the
# "+09:00" / "+07:00" station stamps below stale on any host outside Bangkok (CI runs UTC).
NOW = datetime(2026, 12, 12, 12, 30, 0, tzinfo=timezone(timedelta(hours=7)))
calls = []


class Resp:
    def __init__(self, body):
        self._b = body
        self.status_code = 200

    def json(self):
        return self._b


def fake(body):
    def get(url, **kw):
        calls.append(url)
        return Resp(body)
    return get


def ok(aqi, t="2026-12-12 12:00:00", name="Chiang Mai Station"):
    return {"status": "ok", "data": {"aqi": aqi, "city": {"name": name}, "time": {"s": t}}}


with tempfile.TemporaryDirectory() as d:
    tok = Path(d) / "token"
    tok.write_text("dummy-token\n")
    old = os.environ.get(ENV)
    try:
        os.environ.pop(ENV, None)
        calls.clear()
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake(ok(167))) == {}
        assert calls == [], "must not call WAQI without a token file"

        os.environ[ENV] = str(tok)
        calls.clear()
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake(ok(167)))
        assert r == {"aqiNow": 167, "aqiStation": "Chiang Mai Station"}, r
        assert "geo:18.8;98.95" in calls[0], calls

        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake(ok(160, t="2026-12-12 09:00:00"))) == {}
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake({"status": "error", "data": "Invalid key"})) == {}
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake(ok("-"))) == {}

        def boom(url, **kw):
            raise OSError("network down")
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=boom) == {}

        # Owner 2026-12-12: nearest station not updated for > 2 h -> switch to the
        # nearest station (map/bounds) that IS fresh. Times carry offsets like WAQI's.
        bounds = {"status": "ok", "data": [
            {"uid": 1, "aqi": "70", "lat": 18.80, "lon": 98.96,          # nearest, stale
             "station": {"name": "Stale Near", "time": "2026-12-12T09:00:00+07:00"}},
            {"uid": 2, "aqi": "-", "lat": 18.81, "lon": 98.96,           # no number
             "station": {"name": "Dash", "time": "2026-12-12T12:00:00+07:00"}},
            {"uid": 3, "aqi": "88", "lat": 18.85, "lon": 98.95,          # fresh, farther
             "station": {"name": "Fresh Mid", "time": "2026-12-12T14:00:00+09:00"}},
            {"uid": 4, "aqi": "99", "lat": 18.95, "lon": 98.95,          # fresh, farthest
             "station": {"name": "Fresh Far", "time": "2026-12-12T12:10:00+07:00"}},
        ]}

        def route(geo_body, bounds_body):
            def get(url, **kw):
                calls.append(url)
                return Resp(bounds_body if "map/bounds" in url else geo_body)
            return get

        calls.clear()
        stale_geo = ok(70, t="2026-12-12 09:00:00", name="Stale Near")
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(stale_geo, bounds))
        assert r == {"aqiNow": 88, "aqiStation": "Fresh Mid"}, r
        assert any("map/bounds" in c for c in calls), calls

        calls.clear()
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(ok(64), bounds))
        assert r == {"aqiNow": 64, "aqiStation": "Chiang Mai Station"}, r
        assert not any("map/bounds" in c for c in calls), "fresh nearest must not list stations"

        all_stale = {"status": "ok", "data": [bounds["data"][0]]}
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(stale_geo, all_stale)) == {}
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
