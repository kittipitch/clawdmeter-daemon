"""A failed Google call must not wipe the agenda: reuse that calendar's last good events (minus finished ones),
and send nothing when every call failed and nothing can be reused. An auth failure is still reported, never reused."""

import datetime
import importlib
import json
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

NET_ERR = module.httpx.HTTPError
now = datetime.datetime.now(datetime.timezone.utc)
iso = lambda dt: dt.isoformat()
FUTURE = (iso(now + datetime.timedelta(days=1)), iso(now + datetime.timedelta(days=1, hours=1)))
ENDED = (iso(now - datetime.timedelta(days=2)), iso(now - datetime.timedelta(days=1)))

def item(title, times):
    return {"summary": title, "start": {"dateTime": times[0]}, "end": {"dateTime": times[1]}}

class Resp:
    def __init__(self, status=200, items=None, bad_json=False):
        self.status_code, self._items, self._bad, self.text = status, items or [], bad_json, "x"
    def json(self):
        if self._bad:
            raise json.JSONDecodeError("bad", "", 0)
        return {"items": self._items}

behaviour = {}          # calendar id -> Resp, or an exception instance to raise

def fake_get(url, **kw):
    for cid, what in behaviour.items():
        if cid in url:
            if isinstance(what, Exception):
                raise what
            return what
    raise AssertionError("unexpected calendar " + url)

module.httpx.get = fake_get
module.fetch_active_calendars = lambda token, ids: [("cal-a", None), ("cal-b", None)]
module.fetch_event_color_map = lambda token: {}

def poll():
    return module.poll_calendar("tok", None)

def titles(res):
    return sorted(e["summary"] for e in res[0]["events"])

module._calendar_last_good.clear()
# 1. cold start, every call fails: send nothing (keeps whatever the state already holds), not an empty agenda
behaviour.update({"cal-a": NET_ERR("down"), "cal-b": NET_ERR("down")})
assert poll() == (None, False), "cold outage must not publish an empty agenda"

# 2. a good poll, then a full outage: the last good agenda is kept
behaviour.update({"cal-a": Resp(items=[item("A1", FUTURE)]), "cal-b": Resp(items=[item("B1", FUTURE)])})
assert titles(poll()) == ["A1", "B1"]
behaviour.update({"cal-a": NET_ERR("down"), "cal-b": NET_ERR("down")})
assert titles(poll()) == ["A1", "B1"], "an outage must keep the last good agenda"

# 3. one calendar fails (network, HTTP 500, bad JSON): its old events stay, the healthy one refreshes
for bad in (NET_ERR("x"), Resp(status=500), Resp(bad_json=True)):
    behaviour.update({"cal-a": Resp(items=[item("A1", FUTURE)]), "cal-b": Resp(items=[item("B1", FUTURE)])}); poll()
    behaviour.update({"cal-a": bad, "cal-b": Resp(items=[item("B2", FUTURE)])})
    assert titles(poll()) == ["A1", "B2"], "failed calendar keeps its last events, healthy one refreshes: %r" % (bad,)

# 4. an event that already ended is not reused
behaviour.update({"cal-a": Resp(items=[item("OLD", ENDED), item("A1", FUTURE)]), "cal-b": Resp(items=[])}); poll()
behaviour.update({"cal-a": NET_ERR("down"), "cal-b": Resp(items=[])})
assert titles(poll()) == ["A1"], "finished events must drop out of the reused list"

# 5. a real empty answer is an empty agenda, and it clears the memory
behaviour.update({"cal-a": Resp(items=[]), "cal-b": Resp(items=[])})
assert poll() == ({"ok": True, "events": []}, False)
behaviour.update({"cal-a": NET_ERR("down"), "cal-b": NET_ERR("down")})
assert poll() == (None, False), "after a genuinely empty agenda there is nothing to reuse"

# 6. an auth failure is reported and never papered over with old events
behaviour.update({"cal-a": Resp(items=[item("A1", FUTURE)]), "cal-b": Resp(items=[])}); poll()
behaviour.update({"cal-a": Resp(status=401), "cal-b": Resp(items=[])})
assert poll() == (None, True), "auth failure must still trigger the token retry"
print("test_calendar_last_good: OK")
