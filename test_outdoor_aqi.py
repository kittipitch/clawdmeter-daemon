"""Outdoor AQI from a local station log overrides the model's aqiNow (2026-12-11/12).

silverorange: CLAWDMETER_OUTDOOR_AQI_LOG points at home_aqi/{date}_aqi_log.txt
("YYYY-mm-dd HH:MM:SS<TAB>aqi<TAB>pollutant", WAQI station, written by outdoor_aqi.py).
The CYD showed Open-Meteo's modelled 43 while the station read 167. Fresh station row
(<= 120 min) -> {"aqiNow": value}; stale/garbage/unset -> {} (model value kept).
Run: python3 test_outdoor_aqi.py  (or pytest)."""
import importlib
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
module = importlib.import_module("clawdmeter_daemon")
ENV = "CLAWDMETER_OUTDOOR_AQI_LOG"
NOW = datetime(2026, 12, 12, 12, 30, 0)

with tempfile.TemporaryDirectory() as d:
    f = Path(d) / "20261212_aqi_log.txt"
    old = os.environ.get(ENV)
    try:
        os.environ.pop(ENV, None)
        assert module.poll_outdoor_aqi(now=NOW) == {}            # unset -> {}

        os.environ[ENV] = str(Path(d) / "{date}_aqi_log.txt")
        assert module.poll_outdoor_aqi(now=NOW) == {}            # missing file -> {}

        f.write_text("2026-12-12 11:00:00\t152\tpm25\n2026-12-12 12:00:00\t167\tpm25\n")
        r = module.poll_outdoor_aqi(now=NOW)
        assert r == {"aqiNow": 167}, r                           # latest fresh row wins

        f.write_text("2026-12-12 10:00:00\t140\tpm25\n")          # 150 min old -> stale
        assert module.poll_outdoor_aqi(now=NOW) == {}

        f.write_text("2026-12-12 12:00:00\tNone\tpm25\n2026-12-12 11:00:00\t150\tpm25\n")
        assert module.poll_outdoor_aqi(now=NOW) == {"aqiNow": 150}  # skips a None row

        f.write_text("garbage\n")
        assert module.poll_outdoor_aqi(now=NOW) == {}
    finally:
        if old is None:
            os.environ.pop(ENV, None)
        else:
            os.environ[ENV] = old
print("ok")
