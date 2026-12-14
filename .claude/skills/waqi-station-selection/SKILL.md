---
name: waqi-station-selection
description: Use when daemon WAQI AQI station pick is wrong.
category: data-sources
---

# WAQI station selection in the clawdmeter daemon

Rule: outdoor AQI is the nearest FRESH station by real distance over ALL networks. Fallback is the official feed/geo. Never reverse that order.
Shipped in `v1.0.0-kitt47` (2026-12-13) and deployed to pi5, silverorange and ubuntu_office; tests under `TZ="" UTC Asia/Tokyo America/Los_Angeles` all pass.

## Order (`poll_waqi_geo`, `clawdmeter_daemon.py`)
1. `_waqi_nearest`: `api.waqi.info/v2/map/bounds`, `networks=all`, box ±`radius_deg` (0.15° ≈ 16 km). Skip non-numeric AQI and stamps older than 120 min. Rank by `d2 = dlat² + (dlon·cos(lat))²`.
2. `_waqi_geo_feed` only when step 1 finds nothing: `feed/geo:{lat};{lon}`, official network only.
3. Neither fresh: return `{}`. The caller then uses the station log, then Open-Meteo.

## Traps
- `feed/geo` and the v1 `/map/bounds/` list the official network only. They returned a station 3.4 km away while 0.3 km citizen sensors existed (owner: "yupparaj is far away"). Do not put them first.
- Longitude degrees shrink with latitude. Scale dlon by `cos(lat)` or "nearest" skews east-west.
- The geo feed `time` has no offset in `s`; pin it with `tz` (`s + tz`). Otherwise the 2 h check uses host-local time and fails across zones.
- Test under several zones: `TZ=""`, `UTC`, `Asia/Tokyo`, `America/Los_Angeles`.
- When the order changes, update `README.md` (WAQI section, around line 807) and `CHANGELOG.md` in the same change. Both still described the old order after the code moved.
- Citizen sensors can be less reliable than official stations. A sanity cap is a separate owner decision, not part of this fix.

Tests: `test_waqi_geo.py` (fake HTTP getter; assert the nearest-first call and that feed/geo is not called when a station is found) and `test_outdoor_aqi.py`. No live WAQI call in tests.
