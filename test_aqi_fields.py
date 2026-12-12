"""Both outdoor AQI sources in the payload, plainly named (owner 2026-12-12).

aqiWaqi      = measured by a WAQI station (nearest fresh one, or the station log file)
aqiOpenMeteo = Open-Meteo's model estimate (what the payload's aqiNow was before)
aqiNow       = unchanged contract for old firmware: WAQI when available, else Open-Meteo.
Devices get a web-UI toggle to show WAQI or Open-Meteo.
Run: python3 test_aqi_fields.py"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
m = importlib.import_module("clawdmeter_daemon")

p = m.merge_outdoor_aqi({"ok": True, "aqiNow": 43}, {"aqiNow": 64, "aqiStation": "Yupparaj"})
assert p == {"ok": True, "aqiNow": 64, "aqiWaqi": 64, "aqiOpenMeteo": 43, "aqiStation": "Yupparaj"}, p

p = m.merge_outdoor_aqi({"ok": True, "aqiNow": 43}, {})
assert p == {"ok": True, "aqiNow": 43, "aqiOpenMeteo": 43}, p

p = m.merge_outdoor_aqi({"ok": True}, {"aqiNow": 64})       # model half failed
assert p == {"ok": True, "aqiNow": 64, "aqiWaqi": 64}, p

p = m.merge_outdoor_aqi({"ok": True}, {})
assert p == {"ok": True}, p
print("ok")
