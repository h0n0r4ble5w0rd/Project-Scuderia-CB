"""Upgrade advice for the car and the driver. Pure functions, no streamlit.

Car: one straight list of what to buy next (priority_plan). The order never changes, and inside each step of it the pick is the cheapest single upgrade (one level of one part):
  1. every Main part (Handling, Engine, Aero, Reliability) up to 10
  2. the parts of Handling combos, then Engine combos, then Aero combos (then any other combo), each part up to 10
  3. dev points on Handling and Engine, nothing else, alternating (Handling a level ahead), because the ranked test builds put points on both rather than all on one
  4. Pit parts, only for a player who is in Group A consistently (everyone else is told to ignore them): Tyre first, then Fuel, Mechanic and Composure last, as the tested
     builds spend them. A pit point was worth far less per lap than a car point in the same tests, so pit comes after the dev points.
Nothing here writes anything."""
import pll_logic as L

MAIN_ORDER = ["Handling", "Engine", "Aerodynamics", "Reliability"]   # Handling first, then Engine, then Aero; Reliability last
DEV_ORDER = ["Handling", "Engine"]                                    # the only parts that get dev points; they take turns, Handling first
PIT_WEIGHT = {"Tyre": 3, "Fuel": 2, "Mechanic": 1, "Composure": 1}    # the pit parts grow in this proportion (the tested builds run about Tyre 6, Fuel 4, the rest 1 or 2)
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
    devs = [p for p in DEV_ORDER if p in lv]
    stage_defs.append(("Dev points", [devs], 20))
    pits = [p for p in L.PIT if p in lv]
    if pits:
        stage_defs.append(("Pit upgrades", [pits], 10))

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
                    if label == "Dev points":
                        key = (lv[p], DEV_ORDER.index(p))                 # the lower of the two goes next; level for level, Handling first
                    elif label == "Pit upgrades":
                        key = (lv[p] / PIT_WEIGHT.get(p, 1), -PIT_WEIGHT.get(p, 1), p)   # keep the pit parts in proportion, Tyre then Fuel leading
                    else:
                        key = (total, -len(uses.get(p, [])), p)
                    cands.append((key, total, p, pts))
                if cands:
                    pick = min(cands, key=lambda c: c[0])
                    break
            if not pick:
                break
            _, total, p, pts = pick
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
