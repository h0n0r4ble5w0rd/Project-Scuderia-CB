"""Upgrade advice for the car and the driver. Pure functions, no streamlit.

Car: one straight list of what to buy next (priority_plan). The order never changes, and inside each step of it the pick is the cheapest single upgrade (one level of one part):
  1. every Main part (Handling, Engine, Aero, Reliability) up to 10
  2. the parts of Handling combos, then Engine combos, then Aero combos (then any other combo), each part up to 10
  3. Pit parts, only for a player who is in Group A consistently (everyone else is told to ignore them)
  4. dev points: Handling first, then Engine, nothing else
Driver: stat tables and four ways of spending the next stat points.
Nothing here writes anything."""
import pll_logic as L

MAIN_ORDER = ["Handling", "Engine", "Aerodynamics", "Reliability"]   # Handling first, then Engine, then Aero; Reliability last
DEV_ORDER = ["Handling", "Engine"]                                    # the only parts that get dev points, in this order
COMBO_STAGES = [(0, "Handling combos"), (1, "Engine combos"), (2, "Aero combos"), (3, "Other combos")]   # L.combo_rank of a combo -> its stage


def _effects(costs, combos, before, after):
    """'Rotation unlocks at 50%', 'Big Turbo 50%→60%' for the combos one change moves."""
    b = {c["name"]: c["strength"] for c in L.combo_status(before, combos)}
    out = []
    for c in L.combo_status(after, combos):
        x, y = b.get(c["name"], 0), c["strength"]
        if x != y:
            out.append(f"{c['name']} unlocks at {y}%" if x == 0 else f"{c['name']} {x}%→{y}%")
    return out


def priority_plan(costs, levels, combos, assign=None, group_a=False):
    """The whole upgrade list for a car, in the order to buy it. -> (steps, stages)
    steps: [{"Order", "Stage", "Upgrade", "Coins", "Running total", "Dev points", "Why", "_p", "_to", "_moves"}]; Coins include the dev-point coins.
    stages: [{"Stage", "Steps", "Coins", "State"}] with State Done / Next / Waiting / Ignore (Pit for a player who is not in Group A).
    Inside a stage the highest tier that still has something to buy goes first, and inside a tier the cheapest next level of any one part."""
    lv = {p: int(v) for p, v in levels.items()}
    status = L.combo_status({p: 10 for p in lv}, combos)
    rank = {c["name"]: L.combo_rank(L.combo_categories(c["name"], c["parts"], assign)) for c in status}
    uses = {}
    for c in status:
        for p in c["parts"]:
            uses.setdefault(p, []).append(c["name"])
    mains = [p for p in MAIN_ORDER if p in lv]
    stage_defs = [("Mains to 10", [[p] for p in mains], 10)]
    seen = set(mains)
    for r, label in COMBO_STAGES:
        parts = []
        for c in status:
            if (rank[c["name"]] if rank[c["name"]] <= 3 else 3) == r:
                parts += [p for p in c["parts"] if p not in seen and p not in parts]
        seen.update(parts)
        if parts:
            stage_defs.append((label, [parts], 10))
    pits = [p for p in L.PIT if p in lv]
    if pits:
        stage_defs.append(("Pit upgrades", [pits], 10))
    stage_defs.append(("Dev points", [[p] for p in DEV_ORDER if p in lv], 20))

    steps, stages, cum = [], [], 0.0
    for label, tiers, cap in stage_defs:
        row = {"Stage": label, "Steps": 0, "Coins": 0.0, "State": ""}
        if label == "Pit upgrades" and not group_a:
            row["State"] = "Ignore"
            stages.append(row)
            continue
        while True:
            pick = None
            for tier in tiers:   # the highest tier with something left to buy
                cands = []
                for p in tier:
                    if lv[p] >= cap or (label == "Dev points" and lv[p] < 10):
                        continue
                    by, total, pts = L.plan_cost(costs, lv, {p: lv[p] + 1})
                    if label == "Dev points" and L.dev_used(costs, lv) + pts > L.DEV_CAP:
                        continue
                    cands.append((total, -len(uses.get(p, [])), p, pts))
                if cands:
                    pick = min(cands)
                    break
            if not pick:
                break
            total, _, p, pts = pick
            before = dict(lv)
            lv[p] += 1
            cum += total
            row["Steps"] += 1
            row["Coins"] += total
            fx = _effects(costs, combos, before, lv)
            if fx:
                why = "; ".join(fx)
            elif label == "Dev points":
                why = f"dev upgrade: {pts:g} dev point(s)"
            elif label == "Pit upgrades":
                why = "pit stop speed"
            elif label == "Mains to 10":
                why = "main part, needed at 10 before the combos"
            else:
                need = uses.get(p, [])
                why = "toward " + ", ".join(need[:3]) if need else "toward a combo"
            steps.append({"Order": len(steps) + 1, "Stage": label, "Upgrade": f"{p} {before[p]}→{lv[p]}", "Coins": total, "Running total": cum, "Dev points": pts, "Why": why,
                          "_p": p, "_to": lv[p], "_moves": {p: lv[p]}})
        stages.append(row)
    nxt = True
    for row in stages:   # the first stage that still has something to buy is the one to work on
        if row["State"]:
            continue
        if row["Steps"] and nxt:
            row["State"], nxt = "Next", False
        else:
            row["State"] = "Waiting" if row["Steps"] else "Done"
    return steps, stages


def targets_after(levels, steps):
    t = dict(levels)
    for s in steps:
        for p, to in (s.get("_moves") or {s["_p"]: s["_to"]}).items():
            t[p] = max(t.get(p, 0), to)
    return t


# ---------------------------------------------------------------- driver
def stat_table(stats, trends=None, ranked_rows=None):
    trends = trends or {}
    rows = []
    for s in L.STATS:
        if s not in stats:
            continue
        top, ask, allv = trends.get("stat_avg", {}).get(s), trends.get("ranked_stat", {}).get(s), trends.get("stat_all_avg", {}).get(s)
        want, _ = L.want_level(s, trends, "stat")
        rows.append({"Stat": s, "Now": stats[s], "Better drivers": round(top, 1) if top is not None else None, "Alliance average": round(allv, 1) if allv is not None else None,
                     "Ranked maps ask": round(ask, 1) if ask is not None else None, "Data target": round(want, 1) if want is not None else None,
                     "Gap to target": round(want - stats[s], 1) if want is not None else None})
    return rows


def _greedy(stats, n, target, tie):
    st_ = {s: int(stats[s]) for s in stats}
    steps = []
    for _ in range(n):
        cand = [s for s in st_ if st_[s] < 10]
        if not cand:
            break
        s = max(cand, key=lambda x: (target[x] - st_[x], tie.get(x, 0)))
        steps.append((s, st_[s], st_[s] + 1))
        st_[s] += 1
    return steps


def skill_takes(stats, trends=None, n=8):
    """{take: [{Point, Stat, Step, Why}]}: the next n stat points for four ideas."""
    trends = trends or {}
    stats = {s: int(v) for s, v in stats.items() if s in L.STATS}
    if not stats:
        return {}
    top, ask = trends.get("stat_avg", {}), trends.get("ranked_stat", {})
    out = {}

    def pack(steps, why):
        return [{"Point": i, "Stat": s, "Step": f"{s} {a}→{b}", "Why": why(s, a)} for i, (s, a, b) in enumerate(steps, 1)]
    if top:
        steps = _greedy(stats, n, {s: min(10, top.get(s, 0)) for s in stats}, {s: top.get(s, 0) for s in stats})
        out["Follow the better drivers"] = pack(steps, lambda s, a: f"better drivers average {top.get(s, 0):.1f}, you are at {a}")
    if ask:
        steps = _greedy(stats, n, {s: min(10, ask.get(s, 0)) for s in stats}, {s: ask.get(s, 0) for s in stats})
        out["Meet the Ranked maps"] = pack(steps, lambda s, a: f"maps ask about {ask.get(s, 0):.1f}, you are at {a}")
    steps = _greedy(stats, n, {s: 10 for s in stats}, {})
    low = sorted(stats, key=lambda s: stats[s])
    steps = []
    cur = dict(stats)
    for _ in range(n):
        cand = [s for s in cur if cur[s] < 10]
        if not cand:
            break
        s = min(cand, key=lambda x: (cur[x], low.index(x)))
        steps.append((s, cur[s], cur[s] + 1))
        cur[s] += 1
    out["Fix the weakest first"] = pack(steps, lambda s, a: f"your lowest stat is {a}")
    allv = trends.get("stat_all_avg", {})
    if allv:
        steps = _greedy(stats, n, {s: min(10, allv.get(s, 0)) for s in stats}, {s: allv.get(s, 0) for s in stats})
        out["Reach the alliance average"] = pack(steps, lambda s, a: f"everyone with data averages {allv.get(s, 0):.1f}, you are at {a}")
    w, tgt = {}, {}
    for s in stats:
        want, _ = L.want_level(s, trends, "stat")
        tgt[s] = want
        w[s] = want / 10 if want is not None else 0.5
    mx = max(w.values()) or 1
    steps = _greedy(stats, n, {s: 10 * w[s] / mx for s in stats}, w)
    out["Best right now (blend)"] = pack(steps, lambda s, a: (f"the data blend asks {tgt[s]:.1f}, you are at {a}" if tgt.get(s) is not None else "no data yet, spread evenly"))
    return out
