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
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
module = importlib.import_module("clawdmeter_daemon")
ENV = "CLAWDMETER_WAQI_TOKEN_FILE"
NOW = datetime(2026, 12, 12, 12, 30, 0)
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
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
