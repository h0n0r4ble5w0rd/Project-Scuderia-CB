"""The automated-testing loop: turns recorded test races into run rows, and run rows into the next round's plan. No streamlit imports.
Sheet layout (the PLLRanked test workbook, one tab per track): A Run #, B..Q setup (16 inputs), R..W results, X Raw, Y Round, Z Plan ID, AA Weather,
AB Weather changed?, AC Other car avg lap, AD Clean laps, AE Clean median, AF Lap slope, AG and AH are formulas (never written here), AI Race ID.
The Plan tab holds the queue the test runner follows: Round, Plan ID, Setup key to run, Input changed from leader, Why, Status."""
import json
import math
import re
import statistics as ST

import pll_telemetry as PTL
import pll_merge as PM

SETUP_COLS = ["Engine", "Handling", "Aero", "Reliability", "Pace", "Focus", "Control", "Craft", "Intel", "Nerve", "Tire Compound", "Fuel Laps", "Tire", "Fuel", "Mechanic", "Composure"]
TYRES = {0: "Soft", 1: "Medium", 2: "Hard", 3: "Intermediate", 4: "Wet"}
CAL_NEEDED = 6
# How a round is built (mirrored in tools/pll_upload.gs planRound_; tests/node_plan_parity.py keeps the two identical)
BUDGET = 16        # runs in a round, at most
REPS = 2           # runs a challenger gets each time it is planned: a setup is never judged on one lap time
LEAD_MIN = 3       # runs a setup needs before it can be the leader (a lucky single run must not take over the repeats)
MAX_RUNS = 10      # a challenger that is still close to the leader is followed up until it has this many runs; a setup with this many runs is not picked as a challenger or experiment again
LEAD_CAP = 16      # the leader stops being repeated once it has this many runs (alpha.82)
FOLLOW, NEIGH, EXPLORE = 2, 3, 2   # setups per round: promising ones that need more runs, untested one-input changes, bigger experiments
STABLE_MIN = 8     # rank on runs from steady weather once there are this many; before that every run counts
WET_WORDS = ("rain", "heavy", "drizzle", "storm", "wet", "shower")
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


STRATEGIES = ("Safe", "Balanced", "Attack")
MODES = ("Conserve", "Balanced", "Push")
DEFEND = ("On", "Off")
EXTRA_COLS = ["Car type", "Strategy", "Pace mode", "Defend"]   # parts 17 to 20 of the setup key, after the 16 setup inputs


def _nk(k):
    return re.sub(r"[^a-z0-9]", "", str(k).lower())


def _vocab(v, words):
    t = str(v).strip().lower()
    for w in words:
        if w.lower() in t:
            return w
    return ""


def tactics_of(rec, idx):
    """Car type, strategy, pace mode and defend setting for racer `idx`, found by field name in what the recording holds about that racer (the racer entry, the driver's own
    setup block and the race header). Anything not found stays blank. The names the game uses were not known when this was written, so the match is by meaning of the name
    (a name containing 'strateg', ending in 'mode', containing 'defend', or a car type name) and by the value (Safe/Balanced/Attack, Conserve/Balanced/Push, on/off)."""
    h = rec.get("hello") or {}
    flats = []
    rs = PTL.racers(rec)
    if 0 <= idx < len(rs):
        flats.append(rs[idx])
    for p in PM.perspectives(rec):
        if p["idx"] == idx and isinstance(p.get("youStats"), dict):
            flats.append(PTL._flat(p["youStats"]))
    if h.get("myIdx") == idx and isinstance(h.get("youStats"), dict):
        flats.append(PTL._flat(h["youStats"]))
    out = {"car": "", "strategy": "", "mode": "", "defend": ""}
    for f in flats:
        for k, v in f.items():
            n = _nk(k)
            if v is None or isinstance(v, (dict, list)):
                continue
            if not out["strategy"] and "strateg" in n:
                out["strategy"] = _vocab(v, STRATEGIES)
            elif not out["mode"] and (n.endswith("mode") or "stance" in n or "pacing" in n) and "weather" not in n and "wx" not in n:
                out["mode"] = _vocab(v, MODES)
            elif not out["defend"] and ("defend" in n or "defens" in n):
                t = str(v).strip().lower()
                out["defend"] = "On" if t in ("on", "true", "1", "yes", "active", "defend") else "Off" if t in ("off", "false", "0", "no", "none") else ""
            elif not out["car"] and (n.endswith("cartype") or n in ("cartypeid", "cartypename", "carclass", "carmodel", "carname", "chassistype")):
                out["car"] = str(v).strip()[:40]
    if not out["car"]:   # the chassis the game reports for the racer (formula, v1 capsule ...)
        for f in flats:
            m = f.get("model")
            if isinstance(m, str) and m.strip():
                out["car"] = m.strip().lower()[:40]
                break
    if h.get("myIdx") == idx:   # what this recorder sent to the game during the race (the game's stream does not carry the strategy, pace or defend setting)
        sent = input_tactics(rec)
        for k in ("strategy", "mode", "defend"):
            if not out[k] and sent.get(k):
                out[k] = sent[k]
    return out


PACE_WORDS = {"conserve": "Conserve", "neutral": "Balanced", "balanced": "Balanced", "push": "Push"}


def input_tactics(rec):
    """The strategy, pace mode and defend setting the race started with (rec['inputs'], each {at, msg, by}). The game page re-sends its own last values when a race starts (left over from the previous race's clicks); what the test runner then set is the setup that was tested, so the runner's first value of each kind wins. With none from the runner, the first value sent."""
    first, ran = {}, {}
    for i in rec.get("inputs") or []:
        m = i.get("msg") if isinstance(i, dict) else None
        if not isinstance(m, dict):
            continue
        for st in ([first, ran] if i.get("by") == "runner" else [first]):
            if "aggression" in m and "strategy" not in st:
                st["strategy"] = _vocab(m["aggression"], STRATEGIES)
            if "pace" in m and "mode" not in st:
                st["mode"] = PACE_WORDS.get(str(m["pace"]).strip().lower(), "")
            if "defend" in m and "defend" not in st:
                st["defend"] = "On" if m["defend"] is True else "Off" if m["defend"] is False else ""
    out = {}
    for k in ("strategy", "mode", "defend"):
        if k in ran:
            out[k] = ran[k]
        elif k in first:
            out[k] = first[k]
    return out


def input_log(rec, limit=40):
    """The recorder's own inputs as short [ms since the first one, message] pairs for the run's Raw JSON."""
    ins = [i for i in rec.get("inputs") or [] if isinstance(i, dict) and isinstance(i.get("msg"), dict)]
    if not ins:
        return []
    t0 = ins[0].get("at") or 0
    return [[int((i.get("at") or t0) - t0), i["msg"]] for i in ins[:limit]]


EXTRA_HEADER = ["Car model", "Nitro charges", "Start fuel setting", "Tyre wear end %", "Tyre wear by lap %", "Min health", "Max damage", "Max pressure", "Top speed", "Mistakes", "Contacts",
                "Slipstreams", "Slipstream seconds", "Battles", "Overtakes", "Finish pos", "Gap to winner (s)", "DNF", "Field size", "Room (kind/visibility/car source)", "Pit wear multiplier", "Tank (laps)"]


def extras_of(rec, idx, you, length=0.0, total=0):
    """22 more facts about one racer's race, for the columns after the fuel columns: car model, nitro charges owned, start fuel setting, tyre wear (end and by lap), health, damage,
    pressure, top speed, event counts (mistakes, contacts, slipstreams, battles, overtakes), the finish, the field size, the room kind and the pit rules. Blank when the recording lacks it."""
    h = rec.get("hello") or {}
    you = you or {}
    rs = h.get("racers") or []
    me = rs[idx] if 0 <= idx < len(rs) and isinstance(rs[idx], dict) else {}
    snaps = sorted((x for x in rec.get("snapshots") or [] if isinstance(x, dict) and "tick" in x), key=lambda x: x["tick"])

    def series(key):
        out = []
        for x in snaps:
            v = x.get(key)
            if isinstance(v, list) and 0 <= idx < len(v) and isinstance(v[idx], (int, float)) and not isinstance(v[idx], bool):
                s_ = x.get("s") or []
                out.append((float(v[idx]), float(s_[idx]) if 0 <= idx < len(s_) and isinstance(s_[idx], (int, float)) else None))
        return out

    blank = lambda v: "" if v is None else v
    wear, hp, dmg, press, speed = series("wear"), series("hp"), series("dmg"), series("press"), series("v")
    by_lap = ""
    if wear and length and total:
        marks = []
        for lap in range(1, max(1, int(total)) + 1):
            seen = [v for v, d in wear if d is not None and d <= lap * length]
            if seen:
                marks.append(f"L{lap} {round(seen[-1])}")
        by_lap = "; ".join(marks)
    ev = [e for e in rec.get("events") or [] if isinstance(e, dict)]
    mine = lambda e: e.get("racerIdx") == idx
    both = lambda e: e.get("racerIdx") == idx or e.get("racerIdx2") == idx
    sling = [e for e in ev if e.get("type") == "slingshot" and mine(e)]
    fin = next((r for r in ((rec.get("finish") or {}).get("results") or []) if isinstance(r, dict) and r.get("racerIdx") == idx), {})
    kind = "/".join(str(h.get(k) or "") for k in ("kind", "visibility", "carSource"))
    pit = h.get("pit") or {}
    return [blank(you.get("model") or me.get("model")), blank(you.get("nitro")), "auto" if you.get("fuelStart") is None else you.get("fuelStart"),
            round(wear[-1][0]) if wear else "", by_lap, round(min(v for v, _ in hp)) if hp else "", round(max(v for v, _ in dmg)) if dmg else "", round(max(v for v, _ in press)) if press else "",
            round(max(v for v, _ in speed), 1) if speed else "", sum(1 for e in ev if e.get("type") == "mistake" and mine(e)), sum(1 for e in ev if e.get("type") == "contact" and both(e)),
            len(sling), round(sum(float(e.get("dur") or 0) for e in sling), 2), sum(1 for e in ev if e.get("type") == "battle" and both(e)), sum(1 for e in ev if e.get("type") == "overtake" and mine(e)),
            blank(fin.get("finishPos")), blank(fin.get("gapToWinner")), ("yes" if fin.get("dnf") else "no") if fin else "", len(rs) or "", kind.strip("/"), blank(pit.get("wearX")), blank(pit.get("tank"))]


def nitro_uses(rec, idx):
    """How many times racer `idx` used nitro and where. Uses nitro events for that racer when the game sends them; otherwise a use is a run of falling readings in the
    snapshots' nitro value (the recorder keeps about every sixth snapshot). -> (count, "L2 41%; L3 8%"), where each place is the lap and how far round the lap the car was."""
    h = rec.get("hello") or {}
    length = float((h.get("track") or {}).get("length") or 0)
    snaps = sorted((x for x in rec.get("snapshots") or [] if isinstance(x, dict) and "tick" in x), key=lambda x: x["tick"])
    ticks = [x["tick"] for x in snaps]

    def place(tick):
        if not length or not ticks:
            return ""
        j = min(range(len(ticks)), key=lambda i: abs(ticks[i] - tick)) if len(ticks) < 4000 else next((i for i, t in enumerate(ticks) if t >= tick), len(ticks) - 1)
        s_ = (snaps[j].get("s") or [])
        if not (0 <= idx < len(s_)) or s_[idx] is None:
            return ""
        d = float(s_[idx])
        return f"L{int(d // length) + 1} {round(100 * (d % length) / length)}%"
    ev = [e for e in rec.get("events") or [] if isinstance(e, dict) and "nitro" in str(e.get("type", "")).lower() and e.get("racerIdx") in (idx, None)]
    if ev:
        return len(ev), "; ".join(p for p in (place(e.get("t", 0)) for e in ev) if p)
    uses, last, falling = [], None, False
    for x in snaps:
        v = x.get("nitro")
        if not isinstance(v, list) or not (0 <= idx < len(v)) or not isinstance(v[idx], (int, float)):
            continue
        cur = float(v[idx])
        if last is not None:
            if cur < last - 1e-6 and not falling:
                falling = True
                uses.append(place(x["tick"]))
            elif cur >= last - 1e-6:
                falling = False
        last = cur
    return len(uses), "; ".join(u for u in uses if u)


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


def _wx_state(w):
    """One weather reading -> a tidy lowercase state, or ''. The game sends {"out": {"now": ...}}; a bare string is accepted too."""
    if isinstance(w, dict):
        w = (w.get("out") or {}).get("now") if isinstance(w.get("out"), dict) else w.get("now")
    return w.strip().lower() if isinstance(w, str) else ""


def weather_by_lap(rec, idx, length, total):
    """-> list of one state per lap (or '' when no reading reached that lap). A reading counts for the lap `idx` was on when it arrived and carries
    forward until the next reading; laps before the first reading stay blank rather than guessed."""
    out, cur, k = [""] * total, "", 0
    for sn in rec.get("snapshots") or []:
        st = _wx_state((sn or {}).get("wx"))
        pos = (sn or {}).get("s")
        try:
            lap = min(total, int(pos[idx] // length) + 1) if length and pos else 1
        except (TypeError, IndexError, ValueError):
            lap = 1
        if st:
            cur = st
        while k < lap - 1:                       # laps finished since the last snapshot take the state held when they ended
            k += 1
        if 0 <= lap - 1 < total and cur:
            out[lap - 1] = cur
    last = ""
    for j in range(total):                       # a lap with no reading of its own keeps the state before it
        if out[j]:
            last = out[j]
        elif last:
            out[j] = last
    return out


def weather_of(rec, idx=0, length=0.0, total=0, dropped=()):
    """-> (state over the clean laps, changed?, per-lap list). The state is the one most clean laps ran in; 'changed' means more than one real
    state appeared on any lap. 'unknown' only when no lap has a reading at all."""
    if total and length:
        per = weather_by_lap(rec, idx, length, total)
    else:
        per = []
        for sn in rec.get("snapshots") or []:
            st = _wx_state((sn or {}).get("wx"))
            if st and (not per or per[-1] != st):
                per.append(st)
    known = [w for w in per if w]
    if not known:
        return "unknown", False, per
    clean = [w for n, w in enumerate(per, 1) if w and n not in set(dropped)] or known
    top = max(sorted(set(clean)), key=clean.count)
    return top, len(set(known)) > 1, per


def fuel_use(rec, idx, length=0.0, total=0, start=None):
    """How much fuel racer `idx` carried in and how it was spent. Readings come from the snapshots' fuel value (about every sixth snapshot).
    -> dict(start, end, used, per_lap, added, by_lap). `start` is the declared fuel at the line when the recording has it, else the first reading.
    `used` counts only falling readings (so a pit refuel does not hide the burn), `added` is what a stop put back, `by_lap` the reading at the end of each lap."""
    snaps = sorted((x for x in rec.get("snapshots") or [] if isinstance(x, dict) and "tick" in x), key=lambda x: x["tick"])
    pts = []
    for x in snaps:
        v = x.get("fuel")
        if isinstance(v, list) and 0 <= idx < len(v) and isinstance(v[idx], (int, float)) and not isinstance(v[idx], bool):
            s_ = x.get("s") or []
            d = float(s_[idx]) if 0 <= idx < len(s_) and isinstance(s_[idx], (int, float)) else None
            pts.append((float(v[idx]), d))
    out = {"start": start if isinstance(start, (int, float)) else None, "end": None, "used": None, "per_lap": None, "added": None, "by_lap": ""}
    if not pts:
        return out
    if out["start"] is None:
        out["start"] = pts[0][0]
    used = added = 0.0
    for (a, _), (b, _) in zip(pts, pts[1:]):
        if b < a - 1e-9:
            used += a - b
        elif b > a + 1e-9:
            added += b - a
    out["end"], out["used"], out["added"] = round(pts[-1][0], 3), round(used, 3), round(added, 3)
    laps = max(1, int(total or 0))
    if length and total:
        out["per_lap"] = round(used / laps, 3)
        marks = []
        for lap in range(1, laps + 1):
            seen = [v for v, d in pts if d is not None and d <= lap * length]
            if seen:
                marks.append(f"L{lap} {round(seen[-1], 2)}")
        out["by_lap"] = "; ".join(marks)
    return out


def _truthy(x):   # JavaScript truthiness for a recording's field: {} and [] count as present
    return x is not None and x is not False and x != 0 and x != ""


def _isnum(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf")


def dnf_review(rec, idx, finish):
    """What the recording shows around a retirement (mirror of dnfReview in the recorder core). Observations only: they do not establish a cause."""
    snaps = sorted((x for x in rec.get("snapshots") or [] if isinstance(x, dict) and "tick" in x), key=lambda x: x["tick"])
    rate = float((rec.get("hello") or {}).get("tickRate") or 30) or 30.0
    ev = next((e for e in rec.get("events") or [] if isinstance(e, dict) and str(e.get("type")).lower() == "dnf" and e.get("racerIdx") == idx and _isnum(e.get("t"))), None)
    tick = ev["t"] * rate if ev else None
    first = snaps[0]["tick"] if snaps else 0
    last = snaps[-1]["tick"] if snaps else 0
    timed = tick is not None and first <= tick <= last + rate
    end = tick if timed else last

    def readings(key):
        vals = [x[key][idx] for x in snaps if x["tick"] <= end and x["tick"] >= end - 30 * rate and isinstance(x.get(key), list) and 0 <= idx < len(x[key]) and _isnum(x[key][idx])]
        return {"first": vals[0], "last": vals[-1], "min": min(vals), "max": max(vals), "samples": len(vals)} if vals else None
    return {"reason": finish.get("dnfReason") or "Unknown", "window": "30 seconds before reported DNF" if timed else "Last recorded 30 seconds; failure time unavailable", "health": readings("hp"), "damage": readings("dmg")}


def _int0(x):
    try:
        return int(float(x or 0))
    except (TypeError, ValueError):
        return 0


def _f0(x):
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _test_perspectives(rec, names):
    """Whose setup a recording holds, for the test rig: the usual perspectives, plus the recorder's own seat when the race finished but its setup was not captured (the run keeps its result)."""
    out = list(PM.perspectives(rec))
    h = rec.get("hello") or {}
    me = h.get("myIdx")
    if isinstance(me, int) and not isinstance(me, bool) and _truthy(rec.get("finish")) and not any(p["idx"] == me for p in out):
        ys = h.get("youStats")
        out.append({"idx": me, "name": names[me] if 0 <= me < len(names) else f"Racer {me + 1}", "youStats": ys if isinstance(ys, dict) else {}, "recordedAt": rec.get("recordedAt", "")})
    return out


def run_rows(rec, race_id=""):
    """One run per driver whose own setup the recording holds -> list of dicts. The other car is the other recorded racer (the median of the
    others' clean medians when there are several). Returns [] when the recording has no lap times."""
    L = PTL.laps(rec)
    rs = PTL.racers(rec)
    names = [r["name"] for r in rs]
    if not L:   # a race the game finished but whose positions were not recorded still counts: the result and the setup are kept, the lap times stay unknown (mirror of pll_ranked_core.js)
        if not _truthy(rec.get("finish")) or not names:
            return []
        expected = max(0, min(50, _int0((rec.get("hello") or {}).get("laps"))))
        L = {"length": _f0(((rec.get("hello") or {}).get("track") or {}).get("length")), "laps": expected, "times": [[None] * len(names) for _ in range(expected)]}
    per = [clean([row[i] for row in L["times"]]) for i in range(len(names))]
    res = {r["Racer"]: r for r in PTL.results(rec, names)}
    h = rec.get("hello") or {}
    track = str((h.get("track") or {}).get("name") or (h.get("track") or {}).get("id") or h.get("trackSlug") or "")
    out = []
    for p in _test_perspectives(rec, names):
        i = p["idx"]
        if not (0 <= i < len(names)):
            continue
        times = [row[i] for row in L["times"]]
        valid = [t for t in times if t]
        if not valid and not _truthy(rec.get("finish")):
            continue
        others = [per[j]["median"] for j in range(len(names)) if j != i and per[j]["median"]]
        other = round(ST.median(others), 3) if others else None
        c = per[i]
        weather, changed, wx_laps = weather_of(rec, i, L["length"], L["laps"], c["dropped"])
        stops = (res.get(names[i]) or {}).get("Stops")
        pitted = "yes" if (_isnum(stops) and stops > 0) or any(d > 1 for d in c["dropped"]) else "no" if (_isnum(stops) or valid) else ""
        setup = setup_of(p.get("youStats"))
        tac = tactics_of(rec, i)
        nit_n, nit_where = nitro_uses(rec, i)
        fuel = fuel_use(rec, i, L["length"], L["laps"], (p.get("youStats") or {}).get("fuelStart"))
        extra = extras_of(rec, i, p.get("youStats"), L["length"], L["laps"])
        full = setup + [tac["car"], tac["strategy"], tac["mode"], tac["defend"]]
        raw = {"race": race_id, "track": track, "laps": L["laps"], "driver": names[i], "weather": weather, "weatherChanged": changed, "weatherByLap": wx_laps, "setup": dict(zip(SETUP_COLS + EXTRA_COLS, full)), "nitro": {"uses": nit_n, "where": nit_where}, "fuel": fuel,
               "times": times, "dropped": c["dropped"], "others": {names[j]: [row[j] for row in L["times"]] for j in range(len(names)) if j != i},
               "result": res.get(names[i]) or {}}
        raw["recordedAt"] = rec.get("recordedAt") or ""
        raw["performance"] = {"cleanMedian": c["median"], "cleanLaps": c["n"], "completedLaps": len(valid), "fastest": round(min(valid), 3) if valid else None}
        fin = next((x for x in (rec.get("finish") or {}).get("results") or [] if isinstance(x, dict) and x.get("racerIdx") == i), None)
        if fin and fin.get("dnf"):
            raw["dnfReview"] = dnf_review(rec, i, fin)
        raw["recordIdentity"] = 1   # race ID + driver identifies this result for a compatible receiver
        raw["recordQuality"] = {"lapTimes": "observed" if valid else "unavailable",
                                "setup": "observed" if all(_isnum(v) for v in setup[:10] + setup[12:16]) else "incomplete"}
        raw["opponents"] = [nm for j, nm in enumerate(names) if j != i]
        if rec.get("testContext") and i == h.get("myIdx"):
            raw["testContext"] = rec["testContext"]
        log = input_log(rec) if (h.get("myIdx") == i) else []
        if log:
            raw["inputs"] = log
        if h.get("myIdx") == i and isinstance(rec.get("notes"), list) and rec["notes"]:
            raw["decisions"] = rec["notes"][-40:]
        text = json.dumps(raw, separators=(",", ":"), ensure_ascii=False)
        for k in ("others", "decisions", "dnfReview", "inputs"):   # the cell holds 50000 characters: the least useful parts go first
            if len(text) > 45000 and k in raw:
                raw.pop(k)
                text = json.dumps(raw, separators=(",", ":"), ensure_ascii=False)
        out.append({"driver": names[i], "track": track, "setup": setup, "key": key_of(full), "car": tac["car"], "strategy": tac["strategy"], "mode": tac["mode"], "defend": tac["defend"], "nitro_n": nit_n, "nitro_where": nit_where, "fuel": fuel, "extra": extra, "fastest": round(min(valid), 3) if valid else None, "slowest": round(max(valid), 3) if valid else None,
                    "average": round(sum(valid) / len(valid), 3) if valid else None, "total": round(sum(valid), 3) if valid else None, "laps": len(valid), "pitted": pitted, "raw": text,
                    "weather": weather, "changed": "yes" if changed else "no", "other": other, "clean_n": c["n"], "clean_median": c["median"], "slope": c["slope"], "race_id": race_id})
    return out


def run_sig(raw):
    """(driver, lap times) of one run, from its Raw JSON text or dict. The same race uploaded twice (each player's recorder sends its own copy, under a different race id)
    gives the same signature, so the second copy is not added again. None when it cannot be read."""
    try:
        j = json.loads(raw) if isinstance(raw, str) else dict(raw)
        times = tuple(round(float(t), 3) if t is not None else None for t in (j.get("times") or []))
        if times and any(t is not None for t in times):
            return (str(j.get("driver", "")).strip().lower(), times)
        if j.get("recordIdentity") == 1 and j.get("race"):   # a finished race with no lap times: the race id and the driver are all that tells it apart
            return ("race", str(j["race"]), str(j.get("driver", "")).strip().lower())
        return None
    except Exception:
        return None


def sheet_cells(run, number, round_no="", plan_id=""):
    """-> the 32 cells for columns A to AF of one run row. (Race ID goes in AI separately; AG and AH are formulas.)"""
    blank = lambda v: "" if v is None else v
    return [number, *run["setup"], blank(run["fastest"]), blank(run["slowest"]), blank(run["average"]), blank(run["total"]), run["laps"], run["pitted"], run["raw"],
            round_no, plan_id, run["weather"], run["changed"], "" if run["other"] is None else run["other"], run["clean_n"],
            "" if run["clean_median"] is None else run["clean_median"], "" if run["slope"] is None else run["slope"]]


def tail_cells(run):
    """The cells from column AI on: Race ID, Car type, Strategy, Pace mode, Defend, Nitro uses, Nitro where, the fuel columns, then the 22 extra facts (EXTRA_HEADER)."""
    f = run.get("fuel") or {}
    blank = lambda v: "" if v is None else v
    return [run["race_id"], run["car"], run["strategy"], run["mode"], run["defend"], run["nitro_n"], run["nitro_where"],
            blank(f.get("start")), blank(f.get("end")), blank(f.get("used")), blank(f.get("per_lap")), blank(f.get("added")), f.get("by_lap", "")] + list(run.get("extra") or [""] * len(EXTRA_HEADER))


TAIL_HEADER = ["Race ID", "Car type", "Strategy (Safe/Balanced/Attack)", "Pace mode (Conserve/Balanced/Push)", "Defend (On/Off)", "Nitro uses", "Nitro where (lap, % of lap)",
               "Fuel at start", "Fuel at end", "Fuel used", "Fuel per lap", "Fuel added (pit)", "Fuel left by lap"] + EXTRA_HEADER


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
        key = get(r, "Setup key") or "|".join(str(r[i]).strip() if i < len(r) else "" for i in range(1, 17))
        dmg, con, mis = _f(get(r, "Max damage")), _f(get(r, "Contacts")), _f(get(r, "Mistakes"))
        out.append({"key": key, "comp": str(r[11]).strip() if len(r) > 11 else "", "fuel": _f(r[12]) if len(r) > 12 else None, "median": _f(get(r, "Clean median")),
                    "delta": (_f(get(r, "Clean median")) - _f(get(r, "Other car avg lap"))) if _f(get(r, "Clean median")) is not None and _f(get(r, "Other car avg lap")) is not None else None,
                    "weather": get(r, "Weather"), "changed": get(r, "Weather changed?").lower() == "yes", "round": _f(get(r, "Round")), "plan_id": get(r, "Plan ID"), "race": get(r, "Race ID"),
                    "disturbed": bool((con or 0) > 0 or (dmg or 0) > 0 or get(r, "DNF").lower() == "yes"), "mistakes": mis})
    cars = {}
    for o in out:
        c = o["key"].split("|")[16].strip() if len(o["key"].split("|")) > 16 else ""
        if c:
            cars[c] = cars.get(c, 0) + 1
    if cars:   # runs from before the car model was recorded are the same car as the rest
        dom = max(cars, key=cars.get)
        for o in out:
            ps = o["key"].split("|")
            if len(ps) > 16 and not ps[16].strip():
                ps[16] = dom
                o["key"] = "|".join(ps)
    return out


def _use_delta(runs):
    """Rank on the paired delta (own clean median minus the other car's) when most runs have one: weather moves a lap by 0.5 to 17 s, the other car moves with it."""
    dn = sum(1 for r in runs if r["delta"] is not None)
    return dn >= max(6, 0.75 * len(runs))


def stats(runs, noise=None):
    """{key: {n, median, spread, score, delta}} . Runs with contact, damage or a DNF are set aside for a setup that has other runs. Score = median + (noise floor, or 1 s, when one run) or spread/sqrt(n), on the paired delta vs the other car when most runs have one
    (weather-proof), else on the raw clean median. Same rule as the Findings tab."""
    use = _use_delta(runs)
    field = "delta" if use else "median"
    by, dirty = {}, {}
    for r in runs:
        if r[field] is not None:
            (dirty if r.get("disturbed") else by).setdefault(r["key"], []).append(r[field])
    for k, v in dirty.items():   # a lap time after contact or damage says little about the setup: use those runs only when a setup has no others
        by.setdefault(k, v)
    out = {}
    pen = noise if isinstance(noise, (int, float)) else 1.0
    for k, v in by.items():
        n = len(v)
        sp = ST.stdev(v) if n >= 2 else None
        out[k] = {"n": n, "median": ST.median(v), "spread": sp, "score": ST.median(v) + (pen if n < 2 else sp / math.sqrt(n)), "delta": use}
    return out


def noise_floor(runs):
    """The noise in one lap-time comparison: the larger of (a) the spread of the paired delta between two identical cars (Plan ID CAL, once CAL_NEEDED of them exist) and
    (b) the pooled within-setup spread of the delta over every setup with 3 or more runs (so calm-weather calibration cannot understate it). None until either exists."""
    d = [r["delta"] for r in runs if r["plan_id"] == "CAL" and r["delta"] is not None]
    cal = ST.stdev(d) if len(d) >= CAL_NEEDED else None
    by = {}
    for r in runs:
        if r["delta"] is not None:
            by.setdefault(r["key"], []).append(r["delta"])
    var = [ST.variance(v) for v in by.values() if len(v) >= 3]
    pooled = math.sqrt(sum(var) / len(var)) if var else None
    got = [x for x in (cal, pooled) if x is not None]
    return max(got) if got else None


def is_wet(w):
    w = str(w or "").lower()
    return any(x in w for x in WET_WORDS)


def stable(runs):
    """The runs a ranking should rest on: weather that did not change during the race and was not wet. A wet or changing race moves one lap by 5 to 12 s and the other car does not move with it
    (tyres), so a few of them make the noise floor so large that no setup can ever be told apart. Until there are STABLE_MIN such runs every run counts."""
    s = [r for r in runs if not r.get("changed") and not is_wet(r.get("weather"))]
    return s if len(s) >= STABLE_MIN else list(runs)


def leader(st, min_runs=LEAD_MIN):
    """The best score among setups with at least `min_runs` runs (a single lucky run does not lead); when none has that many, the best score of all."""
    pool = {k: v for k, v in st.items() if v["n"] >= min_runs} or st
    return min(pool, key=lambda k: pool[k]["score"]) if pool else None


def neighbours(key, compounds=("Soft", "Medium", "Hard"), fuel_step=2):
    """Setups one input away from `key`: another tyre compound, or fuel laps one step up or down. -> [(key, input changed)]."""
    p = key.split("|")
    if len(p) not in (16, 20):
        return []
    out = []
    for c in compounds:
        if c.lower() != p[10].lower():
            q = list(p)
            q[10] = c.lower() if p[10] and p[10] == p[10].lower() else c   # the sheet keeps the game's own spelling
            out.append(("|".join(q), f"Tire Compound {p[10] or '?'} to {c}"))
    f = _f(p[11])
    if f is not None:
        for d in (-fuel_step, fuel_step):
            if f + d > 0:
                q = list(p)
                q[11] = str(int(f + d)) if float(f + d).is_integer() else str(f + d)
                out.append(("|".join(q), f"Fuel Laps {p[11]} to {q[11]}"))
    for lo, hi, group in ((0, 4, "car"), (4, 10, "driver"), (12, 16, "crew")):   # move one point between two inputs of a group (the totals stay the same, each stays 1 to 10)
        for a in range(lo, hi):
            for b in range(lo, hi):
                x, y = _f(p[a]), _f(p[b])
                if a != b and x is not None and y is not None and x < 10 and y > 1:
                    q = list(p)
                    q[a], q[b] = str(int(x + 1)), str(int(y - 1))
                    out.append(("|".join(q), f"{SETUP_COLS[a]} {int(x)} to {int(x + 1)}, {SETUP_COLS[b]} {int(y)} to {int(y - 1)}"))
    if len(p) == 20:   # tactics: one thing at a time, from where the leader is
        for idx, opts, name in ((17, STRATEGIES + ("Auto",), "Strategy"), (18, MODES + ("Auto",), "Pace mode"), (19, DEFEND, "Defend")):
            for o in opts:
                if o != p[idx]:
                    q = list(p)
                    q[idx] = o
                    out.append(("|".join(q), f"{name} {p[idx] or '?'} to {o}"))
    return out


NAMES = SETUP_COLS + EXTRA_COLS


def describe(a, b):
    """What differs between two setup keys, in the Plan tab's words: 'Aero 1 to 2, Engine 7 to 6'."""
    pa, pb = a.split("|"), b.split("|")
    return ", ".join(f"{NAMES[i]} {pa[i].strip() or '?'} to {pb[i].strip() or '?'}" for i in range(min(len(pa), len(pb), 20)) if pa[i].strip() != pb[i].strip())


def explore(key):
    """Bigger steps than one input, so the tests are not only the leader's immediate neighbours: two points moved at once inside a group (car, driver, pit crew), or strategy and pace mode both changed.
    -> [(key, input changed)]"""
    p = key.split("|")
    if len(p) not in (16, 20):
        return []
    out = []
    for lo, hi in ((0, 4), (4, 10), (12, 16)):
        for a in range(lo, hi):
            for b in range(lo, hi):
                x, y = _f(p[a]), _f(p[b])
                if a != b and x is not None and y is not None and x <= 8 and y >= 3:
                    q = list(p)
                    q[a], q[b] = str(int(x + 2)), str(int(y - 2))
                    out.append(("|".join(q), describe(key, "|".join(q))))
    if len(p) == 20:
        for s in STRATEGIES:
            for m in MODES:
                if s != p[17] and m != p[18]:
                    q = list(p)
                    q[17], q[18] = s, m
                    out.append(("|".join(q), describe(key, "|".join(q))))
    return out


def _hash(s):
    """32-bit FNV-1a: the same few lines in the Apps Script, so both pick the same experiments."""
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


KINDS = ("car", "tactic", "tyre", "crew", "driver")


def _kind(what):
    w = what.split(" ")[0]
    if what.startswith(("Tire Compound", "Fuel Laps")):
        return "tyre"
    if w in ("Engine", "Handling", "Aero", "Reliability"):
        return "car"
    if w in ("Strategy", "Defend") or what.startswith("Pace mode"):
        return "tactic"
    if w in ("Tire", "Fuel", "Mechanic", "Composure"):
        return "crew"
    return "driver"


def plan_round(runs, plan_rows, budget=BUDGET, reps=REPS, compounds=("Soft", "Medium", "Hard"), fuel_step=2, force=False, map_name=""):
    """The next round of tests -> list of [Round, Plan ID, Setup key, Input changed, Why, Status, Map]. Empty while the last round is unfinished (unless force). A 'Waiting: weather' row never holds a round up.
    1. Until CAL_NEEDED calibration runs exist (the same setup in both cars), only calibration runs are planned.
    2. Then the leader is repeated only as often as it needs (3, 2 or 1 runs as its run count grows) and everything else goes to other setups, each `reps` runs at a time:
       follow-ups (setups that looked as good as the leader but have too few runs), one-input changes from the leader (one of each kind in turn: car, tactics, tyres and fuel, pit crew, driver),
       and experiments (two inputs moved at once). A setup that is clearly behind the leader (3+ runs, worse by more than the noise floor) is left alone.
    3. Ranking uses runs from steady weather (see stable). A weather state seen before but never run with the leader is queued as a row that waits for it, once."""
    rows = [list(r) + [""] * (7 - len(r)) for r in plan_rows or [] if r and any(str(c).strip() for c in r)]
    rows = [r for r in rows if str(r[6]).strip() in ("", map_name)]   # only this map's queue (rows with no map belong to whichever map asks)
    pending = [r for r in rows if str(r[5]).lower().startswith(("pending", "running"))]
    if pending and not force:
        return []
    rnd = int(max([_f(r[0]) or 0 for r in rows] + [r["round"] or 0 for r in runs] + [0])) + 1
    sr = stable(runs)
    noise = noise_floor(sr)
    st = stats(sr, noise)
    lead = leader(st)
    cal = sum(1 for r in runs if r["plan_id"] == "CAL")
    if cal < CAL_NEEDED:
        base = lead or (runs[-1]["key"] if runs else "")
        return [[rnd, "CAL", base or "(your usual setup, the same in both cars)", "none", "Calibration: the same setup in both cars measures the noise floor", "Pending", map_name] for _ in range(CAL_NEEDED - cal)]
    if lead is None:
        return []
    ls = st[lead]
    behind = lambda s: s["n"] >= 3 and noise is not None and s["score"] - ls["score"] > noise
    nl = 0 if ls["n"] >= LEAD_CAP else min(3 if ls["n"] < 6 else 2 if ls["n"] < 12 else 1, budget)
    used = {lead}
    fol = sorted((s["score"] - ls["score"], k) for k, s in st.items() if k != lead and 1 <= s["n"] < MAX_RUNS and not behind(s) and (noise is None or s["score"] - ls["score"] <= noise))[:FOLLOW]
    used |= {k for _, k in fol}
    groups_f = [(k, describe(lead, k), f"Follow-up: {describe(lead, k)} ({st[k]['n']} run(s) so far, close to the leader)", min(reps, MAX_RUNS - st[k]["n"])) for _, k in fol]
    pool = []
    for k, what in neighbours(lead, compounds, fuel_step):
        s = st.get(k)
        if k not in used and not (s and (behind(s) or s["n"] >= MAX_RUNS)):
            pool.append((s["n"] if s else 0, k, what))
    pri = lambda what: 0 if what.split(" ")[0] in ("Engine", "Handling", "Aero", "Reliability") else 1 if what.startswith(("Tire", "Fuel")) else 3 if what.split(" ")[0] in ("Pace", "Focus", "Control", "Craft", "Intel", "Nerve") else 2
    by_kind = {kd: sorted((c for c in pool if _kind(c[2]) == kd), key=lambda c: (c[0], pri(c[2]), c[2])) for kd in KINDS}   # least tested first inside a kind
    shift = (rnd - 1) % len(KINDS)
    order = KINDS[shift:] + KINDS[:shift]   # which kind goes first rotates from round to round
    picked, i = [], 0
    while len(picked) < NEIGH and any(by_kind[kd] for kd in KINDS):
        kd = order[i % len(order)]
        i += 1
        if by_kind[kd]:
            picked.append(by_kind[kd].pop(0))
    for _, k, _ in picked:
        used.add(k)
    groups_n = [(k, what, f"Challenger: {what}" + (f" ({n} run(s) so far)" if n else " (untested)"), reps) for n, k, what in picked]
    ex = []
    for k, what in explore(lead):
        s = st.get(k)
        if k not in used and not (s and (behind(s) or s["n"] >= MAX_RUNS)):
            ex.append((s["n"] if s else 0, _hash(f"{rnd}|{k}"), k, what))
    ex.sort()
    groups_e = [(k, what, f"Experiment: {what}" + (f" ({n} run(s) so far)" if n else " (untested)"), reps) for n, _, k, what in ex[:EXPLORE]]
    groups = [(lead, "none (leader)", f"Repeat the leader ({'median delta' if ls['delta'] else 'median'} {ls['median']:.3f} s{' vs the other car' if ls['delta'] else ''}, {ls['n']} run(s))", nl)]
    left = budget - nl
    for j in range(max(len(groups_f), len(groups_n), len(groups_e))):   # fill the round: follow-up, one-input change, experiment, then the next of each
        for lst in (groups_f, groups_n, groups_e):
            if j < len(lst) and left > 0:
                g = lst[j]
                take = min(g[3], left)
                if take > 0:
                    groups.append((g[0], g[1], g[2], take))
                    left -= take
    out, n = [], 0
    for rep in range(max(g[3] for g in groups)):   # one run of each setup, then the next run of each: a drifting track or weather does not land on one setup
        for k, what, why, cnt in groups:
            if rep < cnt:
                n += 1
                out.append([rnd, f"R{rnd}-{n}", k, what, why, "Pending", map_name])
    seen = {r["weather"] for r in runs if r["weather"] and r["weather"] != "unknown"}
    have = {r["weather"] for r in runs if r["key"] == lead}
    waiting = {(str(r[2]).strip(), str(r[5]).strip().lower()) for r in rows if str(r[5]).lower().startswith("waiting")}
    for w in sorted(seen - have):
        if (lead, f"waiting: weather {w}".lower()) in waiting:
            continue
        n += 1
        out.append([rnd, f"R{rnd}-{n}", lead, "none (leader)", f"Run the leader when the weather is {w}", f"Waiting: weather {w}", map_name])
    return out


def keys_match(plan_key, run_key):
    """A run answers a plan row when every part of its setup key equals the plan's, except that a part left blank on either side (the recorder could not read it, or the plan does not fix it) matches anything."""
    a, b = plan_key.split("|"), run_key.split("|")
    n = max(len(a), len(b), 20)   # a 16-part key (no tactics) and a 20-part key with blank tactics are the same setup
    a, b = [x.strip().lower() for x in a + [""] * (n - len(a))], [y.strip().lower() for y in b + [""] * (n - len(b))]
    return all(x == "" or y == "" or x == y for x, y in zip(a, b))


def match_plan(plan_rows, key, weather="", map_name=""):
    """Index of the oldest open plan row this run answers: same setup key, and for a weather row the same weather. A row a runner has claimed ("Running") wins over an
    unclaimed one. A calibration row with no fixed setup matches any run. None when the run was not planned (it is still stored, with no Plan ID)."""
    for want in (("running",), ("pending", "waiting")):
        for i, r in enumerate(plan_rows):
            r = list(r) + [""] * (7 - len(r))
            if str(r[6]).strip() and str(r[6]).strip().lower() != map_name.strip().lower():
                continue
            status = str(r[5]).strip()
            if not status.lower().startswith(want):
                continue
            if status.lower().startswith("waiting") and weather and weather.lower() not in status.lower():
                continue
            if keys_match(str(r[2]).strip(), key) or (str(r[1]).strip() == "CAL" and str(r[2]).startswith("(")):
                return i
    return None


# ---------------------------------------------------------------- maps: one tab per map, and what the uploads tell us about each map
INTEL_HEADER = ["Map", "Track id", "Length", "Laps (latest)", "Races seen", "Last race", "Fastest lap seen (s)", "Set by", "Weather seen", "Ranked seen", "Track data (everything the game sent about the map)"]
RESERVED = {"findings", "findings template", "template", "plan", "how it works", "map intel", "pll race uploads", "run sigs", "changes", "release", "release log"}   # the same list as in tools/pll_upload.gs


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


# ---------------------------------------------------------------- publishing the best build to the app's Ranked tab
PUBLISH_MIN_RUNS = 3
AUTO_TAG = "Auto:"
RANKED_LAPS = (4, 6, 8, 10)
_LETTER = {"soft": "S", "medium": "M", "hard": "H"}


def best_build(runs, min_runs=PUBLISH_MIN_RUNS):
    """The setup with the best score so far that has at least `min_runs` runs counted in its score -> (key, stats entry) or (None, None)."""
    sr = stable(runs) if runs else []
    st = stats(sr, noise_floor(sr)) if sr else {}
    ok = {k: v for k, v in st.items() if v["n"] >= min_runs}
    k = leader(ok)
    return (k, ok[k]) if k else (None, None)


def tire_text(key):
    """'H(Push)' for the plan without fuel, 'H/H(Push)' style is the game's own pattern; with a fuel load the plan is written start/finish compound with the pace mode in brackets."""
    p = key.split("|")
    c = _LETTER.get(p[10].strip().lower(), "") if len(p) > 10 else ""
    if not c:
        return ""
    mode = p[18].strip() if len(p) > 18 else ""
    mode = {"Neutral": "Balanced"}.get(mode, mode)
    return f"{c}({mode})" if mode else c


def publish_fields(key, entry, header, row, laps=6, runs_n=None, note=None):
    """What to write on a map's Ranked row so the build the tests found best is the only one there. -> {column: text or None}; None clears the cell.
    Stats and pits come from the key. The tyre plan goes in the column for this run length (with fuel when the setup carries a fuel load), and the
    other run lengths' cells are cleared: they belong to other builds. Priority and human notes are kept; our own note (starts with 'Auto:') is replaced."""
    p = key.split("|")
    if len(p) < 16:
        return {}
    out = {}
    for i, name in enumerate(SETUP_COLS[:10]):
        out[name] = p[i].strip()
    out["Pits"] = "/".join(p[i].strip() or "1" for i in (12, 13, 14, 15))
    fuel = _f(p[11]) if len(p) > 11 else None
    have = fuel is not None and fuel > 0
    col = f"{int(laps)} Lap tires/w fuel" if have else f"{int(laps)} Lap tires"
    if int(laps) in RANKED_LAPS:
        for n in RANKED_LAPS:
            for c in (f"{n} Lap tires", f"{n} Lap tires/w fuel"):
                out[c] = None
        txt = tire_text(key)
        if have and txt:
            txt = txt.replace("(", f"/{txt[0]}(", 1) if "(" in txt else f"{txt}/{txt}"   # start/finish compound, e.g. S/S(Push)
        out[col] = txt or None
    if note is None:
        note = f"{AUTO_TAG} best build of {entry['n']} runs" + (f" (of {runs_n} on this map)" if runs_n else "") + f", median {entry['median']:+.3f}s" + (" vs the other car" if entry.get("delta") else "")
    old = ""
    if "Notes, Comments, Future Testing" in header:
        old = str(row.get("Notes, Comments, Future Testing", "") or "").strip()
        human = " | ".join(x.strip() for x in old.split("|") if x.strip() and not x.strip().startswith(AUTO_TAG))
        out["Notes, Comments, Future Testing"] = (human + " | " if human else "") + note
    return {k: v for k, v in out.items() if k in header}
