"""Tests for poll_indoor_pm(): parsing the home_aqi cron log with
home_weather's backward-scan tolerance, per-field None drops, the 15-minute
freshness gate on the line's own timestamp, and the env-var config gate."""

import importlib
from datetime import datetime
import sys
import types

try:
    module = importlib.import_module("clawdmeter_daemon")
except ModuleNotFoundError:
    sys.modules.pop("clawdmeter_daemon", None)
    httpx = types.ModuleType("httpx")
    httpx.HTTPError = Exception
    sys.modules.setdefault("httpx", httpx)
    sys.modules.setdefault("aqi", types.ModuleType("aqi"))
    module = importlib.import_module("clawdmeter_daemon")

# Keep this test's log lines out of the real ~/.clawdmeter-daemon.log (CONTRIBUTING.md rule 3).
import pathlib as _pathlib, tempfile as _tempfile  # noqa: E402
module.LOG_PATH = _pathlib.Path(_tempfile.mkdtemp()) / "test.log"

ENV = "CLAWDMETER_INDOOR_PM_LOG"
NOW = datetime(2026, 12, 5, 20, 30, 0)


def _repo(tmp_path, lines):
    d = tmp_path / "home_aqi"
    d.mkdir(exist_ok=True)
    f = d / "20261205_pm_log.txt"
    f.write_text("\n".join(lines) + "\n")
    return str(d / "{date}_pm_log.txt")


FULL = "20261205-20:25:03 25 5.9 10.6 25.7 72 None"


def test_fresh_full_line(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, [FULL]))
    r = module.poll_indoor_pm(now=NOW)
    assert r == {"indoorAqi": 25, "indoorPm25": 5.9, "indoorTempC": 25.7, "indoorHum": 72}


def test_line_just_under_15_min_stays_fresh(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, ["20261205-20:16:03 6 1.4 1.5 31.2 57.1 78"]))
    r = module.poll_indoor_pm(now=NOW)  # 13m57s old -> still fresh
    assert r != {}


def test_stale_beyond_15_min(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, ["20261205-20:09:00 6 1.4 1.5 31.2 57.1 78"]))
    r = module.poll_indoor_pm(now=NOW)  # 21 min old
    assert r == {}


def test_none_temp_hum_dropped_per_field(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, ["20261205-20:25:00 6 1.4 1.5 None None 78"]))
    r = module.poll_indoor_pm(now=NOW)
    assert r == {"indoorAqi": 6, "indoorPm25": 1.4}


def test_backward_scan_skips_garbage(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, [FULL, "", "20261205-20:2", "junk row here"]))
    r = module.poll_indoor_pm(now=NOW)
    assert r["indoorPm25"] == 5.9


def test_env_unset_disables(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV, raising=False)
    assert module.poll_indoor_pm(now=NOW) == {}


def test_template_without_date_disables(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path / "pm_log.txt"))
    assert module.poll_indoor_pm(now=NOW) == {}


def test_missing_file_disables(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, str(tmp_path / "nope" / "{date}_pm_log.txt"))
    assert module.poll_indoor_pm(now=NOW) == {}


def test_unparseable_ts_row_skipped_for_fresh_valid(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, _repo(tmp_path, [FULL, "xx yy zz"]))
    r = module.poll_indoor_pm(now=NOW)
    assert r["indoorAqi"] == 25
