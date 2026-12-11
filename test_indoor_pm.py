"""Tests for poll_indoor_pm(): parsing the home_aqi cron log with
home_weather's backward-scan tolerance, per-field None drops, the 15-minute
freshness gate on the line's own timestamp, the env-var config gate, and the
indoor-only ok-derivation in do_weather_poll(). Plain-script style per repo
convention (python3 test_indoor_pm.py -> ok); pytest collects it too."""

import importlib
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
import types

try:
    import clawdmeter_daemon as module
except ModuleNotFoundError:
    sys.modules.pop("clawdmeter_daemon", None)
    httpx = types.ModuleType("httpx")
    httpx.HTTPError = Exception
    sys.modules.setdefault("httpx", httpx)
    sys.modules.setdefault("aqi", types.ModuleType("aqi"))
    import clawdmeter_daemon as module

# Keep this test's log lines out of the real ~/.clawdmeter-daemon.log (CONTRIBUTING.md rule 3).
module.LOG_PATH = Path(tempfile.mkdtemp()) / "test.log"

ENV = "CLAWDMETER_INDOOR_PM_LOG"
NOW = datetime(2026, 12, 5, 20, 30, 0)
REPO = Path(tempfile.mkdtemp()) / "home_aqi"
REPO.mkdir()
LOG = REPO / "20261205_pm_log.txt"
TEMPLATE = str(REPO / "{date}_pm_log.txt")
FULL = "20261205-20:25:03 25 5.9 10.6 25.7 72 None"
LOG.write_text(FULL + "\n", encoding="utf-8")

_orig_env = os.environ.get(ENV)
_orig = {}
try:
    # fresh full line -> all four keys
    os.environ[ENV] = TEMPLATE
    r = module.poll_indoor_pm(now=NOW)
    assert r == {"indoorAqi": 25, "indoorPm25": 5.9, "indoorTempC": 25.7, "indoorHum": 72}, r

    # line just under 15 min -> still fresh
    LOG.write_text("20261205-20:16:03 6 1.4 1.5 31.2 57.1 78\n", encoding="utf-8")
    r = module.poll_indoor_pm(now=NOW)
    assert r != {}, "line just under 15 min must stay fresh"

    # stale beyond 15 min -> {}
    LOG.write_text("20261205-20:09:00 6 1.5 1.5 31.2 57.1 78\n", encoding="utf-8")
    assert module.poll_indoor_pm(now=NOW) == {}

    # None temp/hum columns -> per-field drop
    LOG.write_text("20261205-20:25:00 6 1.4 1.5 None None 78\n", encoding="utf-8")
    r = module.poll_indoor_pm(now=NOW)
    assert r == {"indoorAqi": 6, "indoorPm25": 1.4}, r

    # backward scan skips garbage / mid-rewrite rows
    LOG.write_text(FULL + "\n\n20261205-20:2\njunk row here\n", encoding="utf-8")
    r = module.poll_indoor_pm(now=NOW)
    assert r["indoorPm25"] == 5.9, r

    # env unset -> {}
    del os.environ[ENV]
    assert module.poll_indoor_pm(now=NOW) == {}

    # template without {date} -> {}
    os.environ[ENV] = str(REPO / "pm_log.txt")
    assert module.poll_indoor_pm(now=NOW) == {}

    # missing file -> {}
    os.environ[ENV] = str(REPO.parent / "nope" / "{date}_pm_log.txt")
    assert module.poll_indoor_pm(now=NOW) == {}

    # unparseable-ts row skipped, fresh valid row wins
    os.environ[ENV] = TEMPLATE
    LOG.write_text(FULL + "\nxx yy zz\n", encoding="utf-8")
    r = module.poll_indoor_pm(now=NOW)
    assert r["indoorAqi"] == 25, r

    # RED for the ok-derivation fix: indoor merged into an ok:False payload
    # (both Open-Meteo halves failed, home_aqi healthy) must re-derive ok by
    # poll_weather's own rule so the pusher actually sends the fresh indoor
    # readings instead of going dark with the provider.
    class _FakeState:
        def __init__(self): self.payload = None
        def set_payload(self, p): self.payload = p
    fake = _FakeState()
    _loc, _pw, _rg, _pm, _st = (module.read_device_location, module.poll_weather,
                                module.reverse_geocode_city, module.poll_indoor_pm,
                                module.weather_state)
    try:
        module.read_device_location = lambda cfg: (10.0, 20.0)
        module.poll_weather = lambda lat, lon: {"ok": False}
        module.reverse_geocode_city = lambda lat, lon: None
        module.poll_indoor_pm = lambda now=None: {"indoorPm25": 5.9}
        module.weather_state = fake
        module.do_weather_poll("http://x/api/config")
        assert fake.payload.get("ok") is True, f"indoor-only payload must push as ok, got {fake.payload}"
        assert fake.payload.get("indoorPm25") == 5.9, fake.payload
    finally:
        module.read_device_location, module.poll_weather = _loc, _pw
        module.reverse_geocode_city, module.poll_indoor_pm = _rg, _pm
        module.weather_state = _st

finally:
    if _orig_env is None:
        os.environ.pop(ENV, None)
    else:
        os.environ[ENV] = _orig_env

print("ok")

# ---- poll_indoor_lux: line format (pi5 home_tuya lux log) -------------------
LUX_ENV = "CLAWDMETER_INDOOR_LUX_LOG"
LUX_REPO = Path(tempfile.mkdtemp()) / "home_tuya"
LUX_REPO.mkdir()
LUX_LOG = LUX_REPO / "20261205_lux_log.txt"
LUX_TPL = str(LUX_REPO / "{date}_lux_log.txt")
LUX_LOG.write_text("20261205-22:45:01 24\n20261205-22:55:02 24\n", encoding="utf-8")

_lorig = os.environ.get(LUX_ENV)
try:
    # fresh line -> lux value
    os.environ[LUX_ENV] = LUX_TPL
    r = module.poll_indoor_lux(now=NOW)
    assert r == {"indoorLux": 24.0}, r

    # None / garbage rows skipped backward, fresh valid row wins
    LUX_LOG.write_text("junk\n20261205-22:56:00 None\n20261205-22:56:30 143\n", encoding="utf-8")
    r = module.poll_indoor_lux(now=NOW)
    assert r == {"indoorLux": 143.0}, r

    # stale line (18 min) -> {}
    LUX_LOG.write_text("20261205-20:12:00 20\n", encoding="utf-8")
    assert module.poll_indoor_lux(now=NOW) == {}

    # env unset -> {}
    del os.environ[LUX_ENV]
    assert module.poll_indoor_lux(now=NOW) == {}

    # missing file -> {}
    os.environ[LUX_ENV] = str(LUX_REPO / "no" / "{date}_lux_log.txt")
    assert module.poll_indoor_lux(now=NOW) == {}

    # ---- JSON format (silverorange webcam room-light.json) ------------------
    import json as _json
    J = LUX_REPO / "room-light.json"
    os.environ[LUX_ENV] = str(J)
    epoch_now = int(NOW.timestamp())  # absolute epoch of local-naive NOW
    J.write_text(_json.dumps({"ts": epoch_now - 60, "luma": 143, "state": "lit"}), encoding="utf-8")
    r = module.poll_indoor_lux(now=NOW)
    assert r == {"indoorLux": 143.0}, r

    # JSON ts 20 min old -> {}
    J.write_text(_json.dumps({"ts": epoch_now - 1200, "luma": 90}), encoding="utf-8")
    assert module.poll_indoor_lux(now=NOW) == {}

    # JSON with a calibrated "lux" field (roomlight.py since 2026-11-05) -> lux wins
    # over raw luma; the CYD showed luma 126 as "lux" until 2026-12-11.
    J.write_text(_json.dumps({"ts": epoch_now - 60, "luma": 127.2, "lux": 77.0}), encoding="utf-8")
    r = module.poll_indoor_lux(now=NOW)
    assert r == {"indoorLux": 77.0}, r

    # lux null (failed read) -> fall back to luma
    J.write_text(_json.dumps({"ts": epoch_now - 60, "luma": 50.0, "lux": None}), encoding="utf-8")
    r = module.poll_indoor_lux(now=NOW)
    assert r == {"indoorLux": 50.0}, r

    # JSON without luma -> {}
    J.write_text(_json.dumps({"ts": epoch_now}), encoding="utf-8")
    assert module.poll_indoor_lux(now=NOW) == {}
finally:
    if _lorig is None:
        os.environ.pop(LUX_ENV, None)
    else:
        os.environ[LUX_ENV] = _lorig
