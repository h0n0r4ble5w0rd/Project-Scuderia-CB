"""The Apps Script's best-build publisher (tools/pll_upload.gs) gives the same Ranked row fields as pll_testloop.publish_fields. Needs node; skipped without it."""
import json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_testloop as T

K1 = "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1|formula|Attack|Push|On"
K2 = "7|7|1|1|10|1|1|1|1|10|soft|8|6|4|1|1|formula||Conserve|"
HEAD = ["Map", "Priority", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Pits", "4 Lap tires", "6 Lap tires", "6 Lap tires/w fuel", "8 Lap tires", "Notes, Comments, Future Testing"]


def runs():
    r = []
    for i, d in enumerate([-0.30, -0.28, -0.33, -0.31]):
        r.append({"key": K1, "delta": d, "median": 90 + d, "disturbed": False, "weather": "dry", "plan_id": "R1"})
    for i, d in enumerate([-0.10, -0.12, -0.09]):
        r.append({"key": K2, "delta": d, "median": 90 + d, "disturbed": False, "weather": "dry", "plan_id": "R1"})
    r.append({"key": "1|1|1|1|1|1|1|1|1|1|hard||1|1|1|1|formula|||", "delta": -0.9, "median": 89, "disturbed": False, "weather": "dry", "plan_id": "R1"})   # one lucky run: not enough runs
    return r


def main():
    key, ent = T.best_build(runs())
    assert key == K1 and ent["n"] == 4, (key, ent)
    row = {"Map": "Albert Park Circuit", "Priority": "Handling", "4 Lap tires": "S(Push)", "6 Lap tires/w fuel": "M/M(Push)", "Notes, Comments, Future Testing": "keep an eye on rain | Auto: old note"}
    f = T.publish_fields(key, ent, HEAD, row, 6, 8)
    assert f["Engine"] == "9" and f["Pits"] == "6/4/1/1" and f["6 Lap tires"] == "H(Push)" and f["4 Lap tires"] is None and f["6 Lap tires/w fuel"] is None, f
    assert f["Notes, Comments, Future Testing"].startswith("keep an eye on rain | Auto: best build of 4 runs"), f
    assert "Priority" not in f
    f2 = T.publish_fields(K2, T.stats(runs())[K2], HEAD, {}, 6, 8)
    assert f2["6 Lap tires/w fuel"] == "S/S(Conserve)" and f2["6 Lap tires"] is None, f2
    if not shutil.which("node"):
        print("python side ok, node missing"); return
    js = """var fs=require('fs');var src=fs.readFileSync('tools/pll_upload.gs','utf8');var G={};
var S=new Function('SpreadsheetApp','LockService','PropertiesService','Utilities','ContentService',src+'\\nreturn {bestBuild_:bestBuild_,publishFields_:publishFields_};')({},{},{},{},{});
var I=JSON.parse(fs.readFileSync(0,'utf8'));var b=S.bestBuild_(I.runs);
console.log(JSON.stringify({key:b.key,n:b.entry.n,f:S.publishFields_(b.key,b.entry,I.head,I.row,6,8),f2:S.publishFields_(I.k2,I.e2,I.head,{},6,8)}));"""
    st = T.stats(runs())
    inp = {"runs": [{"key": r["key"], "delta": r["delta"], "median": r["median"], "weather": r["weather"], "round": None, "planId": "", "disturbed": False} for r in runs()],
           "head": HEAD, "row": row, "k2": K2, "e2": {"n": 3, "median": st[K2]["median"], "delta": True}}
    out = subprocess.run(["node", "-e", js], input=json.dumps(inp), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    g = json.loads(out.stdout)
    assert g["key"] == key and g["n"] == 4
    assert g["f"] == f, (g["f"], f)
    assert {k: v for k, v in g["f2"].items() if k != "Notes, Comments, Future Testing"} == {k: v for k, v in f2.items() if k != "Notes, Comments, Future Testing"}, (g["f2"], f2)
    print("publish parity ok")


main()
