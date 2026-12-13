"""Runs tools/pll_ranked_core.js on fake recordings and checks it gives the same run rows as pll_testloop.py. Needs node; skipped without it."""
import json, shutil, subprocess, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pll_testloop as T
import pll_telemetry as P
from test_core import _fake_race

def recs():
    a = _fake_race([12, 10, 10.1, 9.9, 24, 10, 10.2], [12.5, 10.6, 10.5, 10.7, 10.6, 10.6, 10.5], weather=("dry", "wet"))
    for k, s in enumerate(a["snapshots"]):
        if k % 6 == 0:
            s["fuel"] = [20 - k * 0.004 + (5 if k > 3000 else 0), 18]
            s["nitro"] = [max(0, 3 - (k % 700) / 200), 3]
    a["hello"]["racers"][0].update({"strategy": "Attack", "paceMode": "Push", "defend": "on", "cartype": "Balanced"})
    a["hello"]["myIdx"] = 0
    a["hello"]["racers"][0]["model"] = "formula"
    a["inputs"] = [{"at": 5000, "msg": {"type": "input", "pace": "push"}}, {"at": 5100, "msg": {"type": "input", "defend": False}}]
    a["finish"] = {"results": [{"racerIdx": 0, "finishPos": 2, "bestLap": 9.9, "stops": 1, "dnf": True, "dnfReason": "Engine failure"}, {"racerIdx": 1, "finishPos": 1, "bestLap": 10.5, "dnf": False}]}
    a["events"] = list(a.get("events") or []) + [{"type": "dnf", "racerIdx": 0, "t": 60.0}]
    for k, s in enumerate(a["snapshots"]):
        if k % 5 == 0:
            s["hp"] = [100 - k * 0.01, 90 - k * 0.02]; s["dmg"] = [k * 0.001, k * 0.003]
    a["notes"] = ["pit: tyres at 70% wear", "nitro: armed for the straight"]
    b = _fake_race([10, 10, 10], [11, 11, 11])
    b["hello"]["perspectives"] = [{"idx": 1, "youStats": {"stats": {"engine": 5}, "tyres": "Hard", "fuelStart": 9}}]
    return [a, b]

def main():
    if not shutil.which("node"):
        print("node missing, skipped"); return
    core = open("tools/pll_ranked_core.js").read().strip()
    assert core in open("tools/pll_recorder.user.js").read(), "recorder's embedded core differs from tools/pll_ranked_core.js"
    assert open("tools/pll_runner_core.js").read().strip() in open("tools/pll_recorder.user.js").read(), "recorder's embedded runner core differs from tools/pll_runner_core.js"
    rs = recs()
    exp = [[{k: v for k, v in r.items()} for r in T.run_rows(x, "R1")] for x in rs]
    exp_i = [T.map_intel(x) for x in rs]
    js = "eval(require('fs').readFileSync('tools/pll_ranked_core.js','utf8'));var R=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(R.map(function(x){return {runs:RK.runRows(x,'R1'),intel:RK.mapIntel(x)}})))"
    out = subprocess.run(["node", "-e", js], input=json.dumps(rs), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    bad = 0
    def same(a, b, path):
        nonlocal bad
        if isinstance(a, dict) and isinstance(b, dict):
            for k in set(a) | set(b):
                same(a.get(k), b.get(k), path + "." + str(k))
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)): same(x, y, f"{path}[{i}]")
        elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
            if abs(a - b) > 1e-6: bad += 1; print("DIFF", path, a, b)
        elif a != b:
            bad += 1; print("DIFF", path, repr(a)[:80], repr(b)[:80])
    for i in range(len(rs)):
        for j, r in enumerate(exp[i]):
            r = dict(r); g = dict(got[i]["runs"][j]); jr = json.loads(r.pop("raw")); jg = json.loads(g.pop("raw"))
            same(r, g, f"rec{i}.run{j}"); same(jr, jg, f"rec{i}.raw{j}")
        assert len(exp[i]) == len(got[i]["runs"]), (i, len(exp[i]), len(got[i]["runs"]))
        same({k: v for k, v in exp_i[i].items() if k != "data"}, {k: v for k, v in got[i]["intel"].items() if k != "data"}, f"rec{i}.intel")
    print("runs:", [len(e) for e in exp], "diffs:", bad)
    assert bad == 0

if __name__ == "__main__":
    main()
