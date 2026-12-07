"""z.ai quota/limit: entries are told apart by `unit`, never by `type` alone. The live response (2026-12-08, owner
confirmed against the dashboard: 5 Hours 0 %, Weekly 100 %, MCP 7 %) holds TWO TOKENS_LIMIT entries; the old parser let the
last one win, so the 5h card showed the weekly cap. unit 3 = 5-hour window, unit 6 = weekly, TIME_LIMIT = monthly MCP."""
import importlib
import json
import sys
import types
from pathlib import Path

try:
    module = importlib.import_module("clawdmeter_daemon")
except ModuleNotFoundError:
    sys.modules.pop("clawdmeter_daemon", None)
    httpx = types.ModuleType("httpx")
    httpx.HTTPError = Exception
    sys.modules.setdefault("httpx", httpx)
    sys.modules.setdefault("aqi", types.ModuleType("aqi"))
    module = importlib.import_module("clawdmeter_daemon")
import pathlib as _pathlib, tempfile as _tempfile  # noqa: E402
module.LOG_PATH = _pathlib.Path(_tempfile.mkdtemp()) / "test.log"

NOW_S = 1796953000          # fixed clock: weekly reset (1796960769998 ms) is ~129 min later
fixture = json.loads((Path(__file__).parent / "fixtures/zai-quota-limit-2026-12-08.json").read_text())


class Resp:
    def __init__(self, body): self.body = body
    def raise_for_status(self): pass
    def json(self): return self.body


def run(body):
    module.httpx.get = lambda *a, **k: Resp(body)
    module.time.time = lambda: NOW_S
    return module.poll_zai("k")


p = run(fixture)
assert p["pct5h"] == 0, p                 # the 5-hour window, NOT the weekly cap
assert "r5h" not in p, p                  # idle 5h window has no reset time
assert p["pctWk"] == 100 and p["rWk"] == 129, p
assert p["pctMcp"] == 7 and p["rMcp"] > 30000, p
assert p["ok"] is True

# Entry order must not matter (the old bug was "last TOKENS_LIMIT wins").
rev = json.loads(json.dumps(fixture)); rev["data"]["limits"].reverse()
assert run(rev) == p

# A plan with no weekly cap: no pctWk/rWk keys at all (the unit then draws two whole cards).
noweek = json.loads(json.dumps(fixture)); noweek["data"]["limits"] = [e for e in noweek["data"]["limits"] if e.get("unit") != 6]
q = run(noweek)
assert "pctWk" not in q and "rWk" not in q and q["pct5h"] == 0, q

# An unknown TOKENS_LIMIT unit is ignored rather than overwriting a known window.
odd = json.loads(json.dumps(fixture)); odd["data"]["limits"].append({"type": "TOKENS_LIMIT", "unit": 9, "number": 2, "percentage": 55, "nextResetTime": 1796999999999})
assert run(odd) == p

# Older response shape: a single TOKENS_LIMIT with no unit field is still the 5h card.
old = {"data": {"limits": [{"type": "TOKENS_LIMIT", "percentage": 12, "nextResetTime": 1796960769998}]}}
o = run(old)
assert o["pct5h"] == 12 and o["r5h"] == 129 and "pctWk" not in o, o
print("ok")
