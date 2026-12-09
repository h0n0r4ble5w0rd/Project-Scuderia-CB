"""The Apps Script planner (tools/pll_upload.gs) must plan exactly what pll_testloop.plan_round plans. Needs node; skipped without it."""
import json, os, random, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_testloop as T

HEAD = ["Run #", "Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire ", "Fuel", "Mechanic", "Composure"] + [""] * 7 + \
       ["Round", "Plan ID", "Weather", "Weather changed?", "Other car avg lap", "Clean laps", "Clean median", "Lap slope", "Delta", "Setup key"]

def sheet(cal, rows):
    out = [HEAD]
    for n, (key, med, other, pid, wx) in enumerate(rows, 1):
        r = [n] + key.split("|")[:16] + [""] * 7 + ["", pid, wx, "no", other, 5, med, "", "", key]
        out.append(r)
    return out

def main():
    if not shutil.which("node"):
        print("node missing, skipped"); return
    random.seed(4)
    keyA, keyB = "9|5|1|1|10|1|1|1|1|10|hard||6|4|1|1||||", "7|7|1|1|10|1|1|1|1|10|hard||6|4|1|1||||"
    cases = []
    rows = [(keyB, 31 + random.random() * .1, 31.0, "CAL", "dry") for _ in range(3)]
    cases.append((sheet(0, rows), []))                                                   # calibration still short
    rows = [(keyB, 31 + random.random() * .1, 31.0 + random.random() * .02, "CAL", "dry") for _ in range(6)] + \
           [(keyA, 30.9 + random.random() * .3, 31.0, "", "dry") for _ in range(5)] + [(keyB, 31.2 + random.random() * .3, 31.0, "", "rain") for _ in range(4)]
    cases.append((sheet(6, rows), []))
    done = [[1, "CAL", keyB, "none", "x", "Done (R1)", "Albert"]] * 6
    cases.append((sheet(6, rows), done))
    cases.append((sheet(6, rows), done + [[2, "R2-1", keyA, "none", "x", "Pending", "Albert"]]))
    # weather-proof ranking: A runs in dry (fast laps, delta +0.1), B runs in rain (slow laps, delta -0.5): B must lead although its laps are 16 s slower
    rowsd = [(keyA, 31.0 + i * 0.01, 30.9 + i * 0.01, "CAL" if i < 6 else "", "dry") for i in range(8)] + [(keyB, 47.0 + i * 0.01, 47.5 + i * 0.01, "", "rain") for i in range(8)]
    cases.append((sheet(6, rowsd), done))
    _r = T.runs_from_sheet(sheet(6, rowsd)); assert T.leader(T.stats(_r, T.noise_floor(_r))) == keyB
    # runs after contact or damage are set aside, and runs from before the car model was recorded join the rest
    ext = sheet(6, rowsd)
    ext[0] = ext[0] + ["Contacts", "Max damage", "DNF"]
    for n, r in enumerate(ext[1:]):
        r += [1 if n % 3 == 0 else 0, 0, "no"]
    for r in ext[1:5]:
        r[-4] = "|".join(r[-4].split("|")[:16] + ["formula"] + r[-4].split("|")[17:])
    cases.append((ext, done))
    exp = []
    for sh, plan in cases:
        runs = T.runs_from_sheet(sh)
        exp.append(T.plan_round(runs, plan, map_name="Albert"))
    js = """eval(require('fs').readFileSync('tools/pll_upload.gs','utf8'));var C=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(C.map(function(c){return planRound_(runsFromSheet_(c[0]),c[1],'Albert')})))"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(cases), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout)
    for i, (e, g) in enumerate(zip(exp, got)):
        e = json.loads(json.dumps(e))
        assert e == g, f"case {i} differs:\n py {e[:3]}\n js {g[:3]}"
    print("planner cases:", [len(e) for e in exp], "identical")

if __name__ == "__main__":
    main()
