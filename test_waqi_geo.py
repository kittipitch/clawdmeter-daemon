"""Outdoor AQI from the WAQI station nearest the configured lat/lon (2026-12-12).

Owner: the outdoor value must follow lat/lon (home pi5, office silverorange), not a
fixed file. poll_waqi_geo(lat, lon) searches the nearest station BY DISTANCE over every
network (api.waqi.info/v2/map/bounds, default networks=all) and only then asks the
official-network feed/geo:{lat};{lon}/, with the
token from CLAWDMETER_WAQI_TOKEN_FILE (mode-600 file; .env holds only the path).
2026-12-13: the daemon used to trust feed/geo first and the v1 /map/bounds/ (official network
only: 3 stations) as fallback, so a station 3.4 km away won over CMU stations 0.3 km away.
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
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=fake(ok(167)))   # bounds reply has no list -> geo
        assert r == {"aqiNow": 167, "aqiStation": "Chiang Mai Station"}, r
        assert "v2/map/bounds" in calls[0], calls          # nearest-station search is asked FIRST
        assert any("geo:18.8;98.95" in c for c in calls), calls   # ... then the geo feed as fallback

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
        assert any("v2/map/bounds" in c for c in calls), calls

        # THE BUG (2026-12-13): an official-network station 3.4 km away (what feed/geo returns) must
        # NOT beat a fresh station 0.3 km away that only the all-networks list contains.
        calls.clear()
        near_citizen = {"status": "ok", "data": [
            {"uid": 9, "aqi": "99", "lat": 18.8003, "lon": 98.9500,      # ~0.03 km, fresh
             "station": {"name": "Near Sensor", "time": "2026-12-12T05:00:00Z"}},     # 12:00 +07, Z suffix
            {"uid": 8, "aqi": "60", "lat": 18.83, "lon": 98.95,          # far official one
             "station": {"name": "Far Official", "time": "2026-12-12T12:00:00+07:00"}},
        ]}
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(ok(60, name="Far Official"), near_citizen))
        assert r == {"aqiNow": 99, "aqiStation": "Near Sensor"}, r
        assert not any("geo:" in c for c in calls), "a usable nearest station must not consult feed/geo"
        # the request names the v2 path and all networks, never the v1 official-only one
        assert all("/map/bounds/" not in c for c in calls), calls

        # bounds search empty or failing -> the geo feed still answers (old behaviour kept as fallback)
        calls.clear()
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(ok(64), {"status": "ok", "data": []}))
        assert r == {"aqiNow": 64, "aqiStation": "Chiang Mai Station"}, r
        r = module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(ok(64), {"status": "error", "data": "x"}))
        assert r == {"aqiNow": 64, "aqiStation": "Chiang Mai Station"}, r

        all_stale = {"status": "ok", "data": [bounds["data"][0]]}
        assert module.poll_waqi_geo(18.8, 98.95, now=NOW, http_get=route(stale_geo, all_stale)) == {}

        # "Nearest" is real distance, not raw degrees: at lat 60 one degree of longitude is
        # half as long as one of latitude. East is 0.15 deg lon (~8 km), north is 0.10 deg
        # lat (~11 km) -> east is nearer although its raw degree gap is bigger.
        hi_lat = {"status": "ok", "data": [
            {"uid": 5, "aqi": "50", "lat": 60.10, "lon": 10.00,          # north 11 km
             "station": {"name": "North", "time": "2026-12-12T12:00:00+07:00"}},
            {"uid": 6, "aqi": "60", "lat": 60.00, "lon": 10.15,          # east 8 km
             "station": {"name": "East", "time": "2026-12-12T12:00:00+07:00"}},
        ]}
        r = module.poll_waqi_geo(60.0, 10.0, now=NOW, http_get=route(ok(1, t="2026-12-12 09:00:00"), hi_lat))
        assert r == {"aqiNow": 60, "aqiStation": "East"}, r

        # Station clock is its own zone: a naive "s" + "tz" must be read in that zone, not the
        # host's. 12:00 at +09:00 is 10:00 at +07:00 -> 150 min old at NOW -> stale -> {}.
        tz_stale = {"status": "ok", "data": {"aqi": 77, "city": {"name": "Tokyo"},
                                              "time": {"s": "2026-12-12 12:00:00", "tz": "+09:00"}}}
        assert module.poll_waqi_geo(35.7, 139.7, now=NOW, http_get=route(tz_stale, {"status": "ok", "data": []})) == {}
        # 14:00 at +09:00 is 12:00 at +07:00 -> 30 min old -> fresh.
        tz_fresh = {"status": "ok", "data": {"aqi": 77, "city": {"name": "Tokyo"},
                                              "time": {"s": "2026-12-12 14:00:00", "tz": "+09:00"}}}
        r = module.poll_waqi_geo(35.7, 139.7, now=NOW, http_get=route(tz_fresh, {"status": "ok", "data": []}))
        assert r == {"aqiNow": 77, "aqiStation": "Tokyo"}, r
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
