"""The automated-testing loop: turns recorded test races into run rows, and run rows into the next round's plan. No streamlit imports.
Sheet layout (the PLLRanked test workbook, one tab per track): A Run #, B..Q setup (16 inputs), R..W results, X Raw, Y Round, Z Plan ID, AA Weather,
AB Weather changed?, AC Other car avg lap, AD Clean laps, AE Clean median, AF Lap slope, AG and AH are formulas (never written here), AI Race ID.
The Plan tab holds the queue the test runner follows: Round, Plan ID, Setup key to run, Input changed from leader, Why, Status."""
import json
import math
import statistics as ST

import pll_telemetry as PTL
import pll_merge as PM

SETUP_COLS = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"]
TYRES = {0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet"}
CAL_NEEDED = 6
PLAN_HEADER_ROW = 10   # the Plan tab's table header; queue rows start on the next row


def _num(x):
    if isinstance(x, bool) or x is None:
        return x
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def setup_of(you):
    """The 16 setup inputs from a recording's youStats, in sheet order; a missing value stays blank."""
    you = you or {}
    car, drv, crew = you.get("stats") or {}, you.get("driver") or {}, you.get("crew") or {}
    t = you.get("tyres")
    comp = TYRES.get(t, "" if t is None else f"Code {t}") if not isinstance(t, str) else t
    vals = [car.get("engine"), car.get("handling"), car.get("aero"), car.get("reliability"),
            drv.get("pace"), drv.get("focus"), drv.get("control"), drv.get("racecraft"), drv.get("intellect"), drv.get("nerve"),
            comp, you.get("fuelStart"), crew.get("tyreGun"), crew.get("fuelRig"), crew.get("mechanics"), crew.get("calm")]
    return ["" if v is None else _num(v) for v in vals]


def key_of(setup):
    """The Setup key as the sheet's own formula writes it: every input joined with |."""
    return "|".join("" if v is None else str(_num(v)) if not isinstance(v, str) else v for v in setup)


def clean(times):
    """Lap times (seconds, None where unknown, lap 1 first) -> {"clean": [(lap number, seconds)], "median", "n", "slope", "dropped": [lap numbers]}.
    Lap 1 (standing start) is dropped. A lap much slower than the stint's typical lap (a pit lap, or being held up) is dropped; faster laps never are.
    slope is seconds per lap by least squares over the clean laps (tyre wear and fuel burn together), None under 3 clean laps."""
    pts = [(i + 1, float(t)) for i, t in enumerate(times) if t is not None and i > 0 and t > 0]
    dropped = [1] if times and times[0] is not None else []
    if len(pts) >= 3:
        for _ in range(2):
            m = ST.median(t for _, t in pts)
            mad = ST.median(abs(t - m) for _, t in pts)
            lim = m + max(3 * 1.4826 * mad, 0.03 * m)
            keep = [(i, t) for i, t in pts if t <= lim]
            dropped += [i for i, t in pts if t > lim]
            if len(keep) == len(pts):
                break
            pts = keep
    slope = None
    if len(pts) >= 3:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        den = sum((x - mx) ** 2 for x in xs)
        slope = round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den, 4) if den else None
    return {"clean": pts, "median": round(ST.median(t for _, t in pts), 3) if pts else None, "n": len(pts), "slope": slope, "dropped": sorted(set(dropped))}


def weather_of(rec):
    """-> (first state, changed during the race?). States come from the weather readings in the snapshots."""
    seen = []
    for s in rec.get("snapshots") or []:
        w = ((s or {}).get("wx") or {}).get("out") or {}
        now = w.get("now")
        if isinstance(now, str) and now and (not seen or seen[-1] != now):
            seen.append(now)
    return (seen[0] if seen else "unknown"), len(set(seen)) > 1


def run_rows(rec, race_id=""):
    """One run per driver whose own setup the recording holds -> list of dicts. The other car is the other recorded racer (the median of the
    others' clean medians when there are several). Returns [] when the recording has no lap times."""
    L = PTL.laps(rec)
    if not L:
        return []
    rs = PTL.racers(rec)
    names = [r["name"] for r in rs]
    per = [clean([row[i] for row in L["times"]]) for i in range(len(names))]
    weather, changed = weather_of(rec)
    res = {r["Racer"]: r for r in PTL.results(rec, names)}
    h = rec.get("hello") or {}
    track = str((h.get("track") or {}).get("name") or (h.get("track") or {}).get("id") or h.get("trackSlug") or "")
    out = []
    for p in PM.perspectives(rec):
        i = p["idx"]
        if not (0 <= i < len(names)):
            continue
        times = [row[i] for row in L["times"]]
        valid = [t for t in times if t]
        if not valid:
            continue
        others = [per[j]["median"] for j in range(len(names)) if j != i and per[j]["median"]]
        other = round(ST.median(others), 3) if others else None
        c = per[i]
        stops = (res.get(names[i]) or {}).get("Stops")
        pitted = "yes" if (isinstance(stops, (int, float)) and stops > 0) or any(d > 1 for d in c["dropped"]) else "no"
        setup = setup_of(p.get("youStats"))
        raw = {"race": race_id, "track": track, "laps": L["laps"], "driver": names[i], "weather": weather, "weatherChanged": changed, "setup": dict(zip(SETUP_COLS, setup)),
               "times": times, "dropped": c["dropped"], "others": {names[j]: [row[j] for row in L["times"]] for j in range(len(names)) if j != i},
               "result": res.get(names[i]) or {}}
        text = json.dumps(raw, separators=(",", ":"), ensure_ascii=False)
        if len(text) > 45000:
            raw.pop("others")
            text = json.dumps(raw, separators=(",", ":"), ensure_ascii=False)
        out.append({"driver": names[i], "track": track, "setup": setup, "key": key_of(setup), "fastest": round(min(valid), 3), "slowest": round(max(valid), 3),
                    "average": round(sum(valid) / len(valid), 3), "total": round(sum(valid), 3), "laps": len(valid), "pitted": pitted, "raw": text,
                    "weather": weather, "changed": "yes" if changed else "no", "other": other, "clean_n": c["n"], "clean_median": c["median"], "slope": c["slope"], "race_id": race_id})
    return out


def sheet_cells(run, number, round_no="", plan_id=""):
    """-> the 32 cells for columns A to AF of one run row. (Race ID goes in AI separately; AG and AH are formulas.)"""
    return [number, *run["setup"], run["fastest"], run["slowest"], run["average"], run["total"], run["laps"], run["pitted"], run["raw"],
            round_no, plan_id, run["weather"], run["changed"], "" if run["other"] is None else run["other"], run["clean_n"],
            "" if run["clean_median"] is None else run["clean_median"], "" if run["slope"] is None else run["slope"]]


# ---------------------------------------------------------------- reading the sheet back, and planning
def _f(x):
    try:
        return float(str(x).strip())
    except Exception:
        return None


def runs_from_sheet(values):
    """The track tab's values (header first) -> list of runs {key, comp, fuel, median, delta, weather, round, plan_id, race}."""
    if not values:
        return []
    head = [str(h).strip() for h in values[0]]
    col = {h: i for i, h in enumerate(head)}
    get = lambda r, name: str(r[col[name]]).strip() if name in col and col[name] < len(r) else ""
    out = []
    for r in values[1:]:
        if not r or not get(r, "Run #"):
            continue
        key = "|".join(str(r[i]).strip() if i < len(r) else "" for i in range(1, 17))
        out.append({"key": key, "comp": str(r[11]).strip() if len(r) > 11 else "", "fuel": _f(r[12]) if len(r) > 12 else None, "median": _f(get(r, "Clean median")),
                    "delta": (_f(get(r, "Clean median")) - _f(get(r, "Other car avg lap"))) if _f(get(r, "Clean median")) is not None and _f(get(r, "Other car avg lap")) is not None else None,
                    "weather": get(r, "Weather"), "round": _f(get(r, "Round")), "plan_id": get(r, "Plan ID"), "race": get(r, "Race ID")})
    return out


def stats(runs, noise=None):
    """{key: {n, median, spread, score}} over runs with a clean median. Same rule as the Findings tab: score = median + (noise floor, or 1 s, when one run) or spread/sqrt(n)."""
    by = {}
    for r in runs:
        if r["median"] is not None:
            by.setdefault(r["key"], []).append(r["median"])
    out = {}
    pen = noise if isinstance(noise, (int, float)) else 1.0
    for k, v in by.items():
        n = len(v)
        sp = ST.stdev(v) if n >= 2 else None
        out[k] = {"n": n, "median": ST.median(v), "spread": sp, "score": ST.median(v) + (pen if n < 2 else sp / math.sqrt(n))}
    return out


def noise_floor(runs):
    """The spread of the paired delta between two identical cars, from runs with Plan ID CAL. None until enough calibration runs exist."""
    d = [r["delta"] for r in runs if r["plan_id"] == "CAL" and r["delta"] is not None]
    return ST.stdev(d) if len(d) >= CAL_NEEDED else None


def leader(st):
    return min(st, key=lambda k: st[k]["score"]) if st else None


def neighbours(key, compounds=("Soft", "Medium", "Hard"), fuel_step=2):
    """Setups one input away from `key`: another tyre compound, or fuel laps one step up or down. -> [(key, input changed)]."""
    p = key.split("|")
    if len(p) != 16:
        return []
    out = []
    for c in compounds:
        if c != p[10]:
            q = list(p)
            q[10] = c
            out.append(("|".join(q), f"Tire Compound {p[10] or '?'} to {c}"))
    f = _f(p[11])
    if f is not None:
        for d in (-fuel_step, fuel_step):
            if f + d > 0:
                q = list(p)
                q[11] = str(int(f + d)) if float(f + d).is_integer() else str(f + d)
                out.append(("|".join(q), f"Fuel Laps {p[11]} to {q[11]}"))
    return out


def plan_round(runs, plan_rows, budget=10, leader_share=0.7, compounds=("Soft", "Medium", "Hard"), fuel_step=2, force=False, map_name=""):
    """The next round of tests -> list of [Round, Plan ID, Setup key, Input changed, Why, Status]. Empty while the last round is unfinished (unless force).
    1. Until CAL_NEEDED calibration runs exist (the same setup in both cars), only calibration runs are planned.
    2. Then about leader_share of the budget repeats the leader and the rest tests setups one input away from it, fewest runs first.
       A challenger with 3 or more runs that is clearly behind the leader (by more than the noise floor) is not tested again.
    3. A weather state seen before but never run with the leader is queued as a run that waits for that weather."""
    rows = [list(r) + [""] * (7 - len(r)) for r in plan_rows or [] if r and any(str(c).strip() for c in r)]
    rows = [r for r in rows if str(r[6]).strip() in ("", map_name)]   # only this map's queue (rows with no map belong to whichever map asks)
    pending = [r for r in rows if str(r[5]).lower().startswith(("pending", "waiting"))]
    if pending and not force:
        return []
    rnd = int(max([_f(r[0]) or 0 for r in rows] + [r["round"] or 0 for r in runs] + [0])) + 1
    noise = noise_floor(runs)
    st = stats(runs, noise)
    lead = leader(st)
    cal = sum(1 for r in runs if r["plan_id"] == "CAL")
    if cal < CAL_NEEDED:
        base = lead or (runs[-1]["key"] if runs else "")
        return [[rnd, "CAL", base or "(your usual setup, the same in both cars)", "none", "Calibration: the same setup in both cars measures the noise floor", "Pending", map_name] for _ in range(CAL_NEEDED - cal)]
    out, n = [], 0
    nl = max(1, round(budget * leader_share))
    for _ in range(nl):
        n += 1
        out.append([rnd, f"R{rnd}-{n}", lead, "none (leader)", f"Repeat the leader (median {st[lead]['median']:.3f} s, {st[lead]['n']} run(s))", "Pending", map_name])
    cands = []
    for k, what in neighbours(lead, compounds, fuel_step):
        s = st.get(k)
        if s and s["n"] >= 3 and noise is not None and s["score"] - st[lead]["score"] > noise:
            continue
        cands.append((s["n"] if s else 0, k, what))
    cands.sort(key=lambda c: (c[0], c[2]))
    left = budget - nl
    i = 0
    while left > 0 and cands:
        n_runs, k, what = cands[i % len(cands)]
        n += 1
        left -= 1
        out.append([rnd, f"R{rnd}-{n}", k, what, f"Challenger: {what}" + (f" ({n_runs} run(s) so far)" if n_runs else " (untested)"), "Pending", map_name])
        i += 1
        if i >= len(cands) * 3:
            break
    seen = {r["weather"] for r in runs if r["weather"] and r["weather"] != "unknown"}
    have = {r["weather"] for r in runs if r["key"] == lead}
    for w in sorted(seen - have):
        n += 1
        out.append([rnd, f"R{rnd}-{n}", lead, "none (leader)", f"Run the leader when the weather is {w}", f"Waiting: weather {w}", map_name])
    return out


def match_plan(plan_rows, key, weather="", map_name=""):
    """Index of the oldest open plan row this run answers: same setup key, and for a weather row the same weather. A calibration row with no fixed setup matches any run.
    None when the run was not planned (it is still stored, with no Plan ID)."""
    for i, r in enumerate(plan_rows):
        r = list(r) + [""] * (7 - len(r))
        if str(r[6]).strip() and str(r[6]).strip().lower() != map_name.strip().lower():
            continue
        status = str(r[5]).strip()
        if not status.lower().startswith(("pending", "waiting")):
            continue
        if status.lower().startswith("waiting") and weather and weather.lower() not in status.lower():
            continue
        if str(r[2]).strip() == key or (str(r[1]).strip() == "CAL" and str(r[2]).startswith("(")):
            return i
    return None


# ---------------------------------------------------------------- maps: one tab per map, and what the uploads tell us about each map
INTEL_HEADER = ["Map", "Track id", "Length", "Laps (latest)", "Races seen", "Last race", "Fastest lap seen (s)", "Set by", "Weather seen", "Ranked seen", "Track data (everything the game sent about the map)"]
RESERVED = {"findings", "findings template", "template", "plan", "how it works", "map intel", "pll race uploads"}


def map_tab_name(name):
    """A safe tab name for a map: no characters Sheets or the formulas dislike, at most 90 characters, never one of the workbook's own tabs."""
    n = "".join(c for c in str(name or "") if c not in "[]:*?/\\'\"").strip()[:90].strip()
    n = n or "Unknown map"
    return f"{n} (map)" if n.lower() in RESERVED or n.lower().endswith(" findings") else n


def is_map_tab(title):
    t = str(title).strip().lower()
    return t not in RESERVED and not t.endswith(" findings")


def map_intel(rec):
    """What one recording says about its map: name, id, length, laps, every field the game sent about the track, weather seen, fastest lap by any car, and who set it."""
    h = rec.get("hello") or {}
    t = h.get("track") or {}
    name = str(t.get("name") or t.get("id") or h.get("trackSlug") or "").strip()
    fastest, who = None, ""
    L = PTL.laps(rec)
    names = [r["name"] for r in PTL.racers(rec)]
    if L:
        for row in L["times"]:
            for i, x in enumerate(row):
                if x and x > 0 and (fastest is None or x < fastest):
                    fastest, who = round(x, 3), names[i] if i < len(names) else ""
    seen = []
    for s in rec.get("snapshots") or []:
        now = (((s or {}).get("wx") or {}).get("out") or {}).get("now")
        if isinstance(now, str) and now and now not in seen:
            seen.append(now)
    return {"map": name, "id": str(t.get("id") or h.get("trackSlug") or ""), "length": t.get("length") or "", "laps": h.get("laps") or "", "fastest": fastest, "by": who,
            "weather": seen, "ranked": bool(h.get("ranked")), "data": json.dumps(PTL._flat(t), ensure_ascii=False, separators=(",", ":"))[:3000]}


def merge_intel(row, intel, race_id):
    """Fold one race into the map's row of the Map intel tab (list of 11 cells, or None for a new map) -> the new row."""
    row = list(row or []) + [""] * (len(INTEL_HEADER) - len(row or []))
    best = _f(row[6])
    new_best = intel["fastest"] if intel["fastest"] is not None and (best is None or intel["fastest"] < best) else None
    weather = [w for w in str(row[8]).split(", ") if w]
    for w in intel["weather"]:
        if w not in weather:
            weather.append(w)
    return [intel["map"], intel["id"] or row[1], intel["length"] or row[2], intel["laps"] or row[3], int(_f(row[4]) or 0) + 1, race_id,
            new_best if new_best is not None else row[6], intel["by"] if new_best is not None else row[7], ", ".join(weather),
            "yes" if intel["ranked"] or str(row[9]) == "yes" else "", intel["data"] or row[10]]
