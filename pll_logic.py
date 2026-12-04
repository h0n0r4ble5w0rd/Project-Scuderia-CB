"""Pure logic for the PLL assistant (no Streamlit imports, so it can be tested on its own)."""
from __future__ import annotations

MAIN = ["Engine", "Handling", "Aerodynamics", "Reliability"]
PIT = ["Tyre", "Fuel", "Mechanic", "Composure"]


def num(x, default=0.0):
    try:
        return float(str(x).replace(",", "").strip())
    except (ValueError, TypeError):
        return default


def cell(row, i):
    return row[i] if i < len(row) else ""


def part_group(part: str) -> str:
    return "Main" if part in MAIN else "Pit" if part in PIT else "Sub"


def parse_costs(grid):
    """grid = Car!AA1:AJ60 as rows of strings (column AA is index 0).

    Returns dict with level_cost (level -> {Main/Pit, Sub, Dev1..Dev6}), totals, dev_points, combos.
    Blank prices count as 0 (the sheet leaves them empty).
    """
    out = {"level": {}, "totals": {}, "dev_points": {}, "combos": [], "sheet_level_totals": {}}
    for r in grid[1:11]:  # sheet rows 2-11 = levels 1-10
        lvl = int(num(cell(r, 1)))
        if not lvl:
            continue
        out["level"][lvl] = {
            "Main/Pit": num(cell(r, 2)),
            "Sub": num(cell(r, 3)),
            **{f"Dev {k}": num(cell(r, 3 + k)) for k in range(1, 7)},
        }
    if len(grid) > 11:  # row 12 holds the sheet's own per-column totals
        r = grid[11]
        out["sheet_level_totals"] = {
            "Main/Pit": num(cell(r, 2)),
            "Sub": num(cell(r, 3)),
            **{f"Dev {k}": num(cell(r, 3 + k)) for k in range(1, 7)},
        }
    in_combo = False
    in_total = False
    in_dev = False
    for r in grid:
        if cell(r, 1) == "Combo":
            in_combo = True
            continue
        if in_combo:
            if cell(r, 1) and cell(r, 3):
                out["combos"].append({"name": cell(r, 1), "boosts": cell(r, 2), "requires": cell(r, 3)})
            elif out["combos"]:
                in_combo = False
        if cell(r, 6) == "Section":
            in_total = True
            continue
        if in_total and cell(r, 6):
            out["totals"][cell(r, 6)] = num(cell(r, 7))
            if cell(r, 6) == "Total":
                in_total = False
        if cell(r, 4) == "Main Level":
            in_dev = True
            continue
        if in_dev:
            if cell(r, 4) and cell(r, 5):
                out["dev_points"][int(num(cell(r, 4)))] = num(cell(r, 5))
            else:
                in_dev = False
    return out


def coin_cost(costs, group: str, cur: int, tgt: int) -> float:
    """Coins to take a part from level cur to tgt (levels above 10 use dev points, not coins)."""
    col = "Sub" if group == "Sub" else "Main/Pit"
    return sum(costs["level"].get(l, {}).get(col, 0.0) for l in range(int(cur) + 1, min(int(tgt), 10) + 1))


def dev_points(costs, cur: int, tgt: int) -> float:
    """Dev points to push a Main part from cur to tgt above level 10."""
    return sum(costs["dev_points"].get(l, 0.0) for l in range(max(int(cur), 10) + 1, int(tgt) + 1))


def dev_sequence(costs, n=80):
    """The sheet's six Dev columns (10 levels each) form one straight-line price list: 5400, 5800, ... 29000.
    The nth dev upgrade bought on a car (a Main level above 10) costs the nth price."""
    seq = [costs["level"].get(l, {}).get(f"Dev {k}", 0.0) for k in range(1, 7) for l in range(1, 11)]
    step = (seq[-1] - seq[-2]) if len(seq) > 1 and seq[-1] and seq[-2] else 400.0
    while len(seq) < n:
        seq.append(seq[-1] + step)
    return seq


def dev_made_default(current: dict) -> int:
    return sum(max(0, int(v) - 10) for p, v in current.items() if p in MAIN)


def plan_cost(costs, current: dict, target: dict, dev_made=None):
    """Returns (coins by group incl. 'Dev', total coins, dev points). Levels 11-20 on Mains are dev upgrades."""
    by = {"Main": 0.0, "Sub": 0.0, "Pit": 0.0, "Dev": 0.0}
    pts, steps = 0.0, 0
    for part, tgt in target.items():
        cur = current.get(part, 0)
        if tgt <= cur:
            continue
        g = part_group(part)
        by[g] += coin_cost(costs, g, cur, tgt)
        if g == "Main":
            pts += dev_points(costs, cur, tgt)
            steps += max(0, int(tgt) - max(int(cur), 10))
    made = dev_made_default(current) if dev_made is None else int(dev_made)
    seq = dev_sequence(costs, made + steps + 5)
    by["Dev"] = sum(seq[made:made + steps])
    return by, sum(by.values()), pts


def plan_breakdown(costs, current: dict, target: dict, dev_made=None):
    """Per-part rows for parts being raised. Dev upgrades are priced in the order the parts are listed."""
    made = dev_made_default(current) if dev_made is None else int(dev_made)
    seq = dev_sequence(costs, made + 200)
    used, rows = 0, []
    for part, tgt in target.items():
        cur = current.get(part, 0)
        if tgt <= cur:
            continue
        g = part_group(part)
        coins = coin_cost(costs, g, cur, tgt)
        steps = max(0, int(tgt) - max(int(cur), 10)) if g == "Main" else 0
        dev = sum(seq[made + used: made + used + steps])
        used += steps
        rows.append({"Part": part, "From": int(cur), "To": int(tgt), "Coins": coins + dev,
                     "of which dev": dev, "Dev points": dev_points(costs, cur, tgt) if g == "Main" else 0.0})
    return rows


def parse_levels(text: str) -> dict:
    out = {}
    for chunk in str(text).split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            if k.strip():
                out[k.strip()] = int(num(v))
    return out


def estimate_level(pairs, stats_sum):
    """pairs = [(sum of six stats, level)] from drivers with data. Level is about stat total minus a constant;
    the constant is the median gap seen in the sheet (it adapts as more drivers are filled in)."""
    gaps = sorted(s - l for s, l in pairs)
    if not gaps:
        return None, None, 0
    mid = len(gaps) // 2
    offset = gaps[mid] if len(gaps) % 2 else (gaps[mid - 1] + gaps[mid]) / 2
    return round(stats_sum - offset), offset, len(gaps)


def resolve_parts(requires: str, parts: list[str]) -> list[str]:
    """'Brake + Steering' -> ['Brake Discs', 'Steering Rack'] by matching the start of each part name."""
    found = []
    for tok in [t.strip() for t in requires.split("+") if t.strip()]:
        hit = next((p for p in parts if p.lower().startswith(tok.lower())), None)
        if hit is None:
            hit = next((p for p in parts if tok.lower() in p.lower()), None)
        if hit:
            found.append(hit)
    return found


def combo_status(levels: dict, combos: list[dict]):
    """Status per combo: Locked (<5), Active (min>=5), Full (all >=10). Strength between is not stated by the sheet."""
    rows = []
    parts = list(levels)
    for c in combos:
        req = resolve_parts(c["requires"], parts)
        if not req:
            continue
        lows = min(levels[p] for p in req)
        status = "Full" if lows >= 10 else "Active (part strength)" if lows >= 5 else "Locked"
        strength = min(100, lows * 10) if lows >= 5 else 0  # lowest part level x 10% (5 = 50%, 10 = 100%)
        rows.append({**c, "parts": req, "lowest": lows, "status": status, "strength": strength})
    return rows


def unlock_cost(costs, levels: dict, combo_parts: list[str], target: int) -> float:
    return sum(coin_cost(costs, part_group(p), levels.get(p, 0), target) for p in combo_parts if levels.get(p, 0) < target)


def combos_from_log(rows):
    """rows = list of dicts with Skill, Skill rarity, Sponsor, Sponsor rarity, Placement. Empirical stats only."""
    agg: dict = {}
    for r in rows:
        p = num(r.get("Placement"), None) if str(r.get("Placement", "")).strip() else None
        if p is None or not (r.get("Skill") and r.get("Sponsor")):
            continue
        k = (r["Skill"], r.get("Skill rarity", ""), r["Sponsor"], r.get("Sponsor rarity", ""))
        agg.setdefault(k, []).append(p)
    out = []
    for (s, sr, sp, spr), v in agg.items():
        out.append({"Skill": s, "Skill rarity": sr, "Sponsor": sp, "Sponsor rarity": spr,
                    "Runs": len(v), "Avg placement": round(sum(v) / len(v), 1), "Best": min(v), "Worst": max(v)})
    return sorted(out, key=lambda d: (d["Avg placement"], -d["Runs"]))


STATS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
RANKED_CAR = {"Engine": "Engine", "Handling": "Handling", "Aero": "Aerodynamics", "Reliability": "Reliability"}


def recommend_combo_upgrades(costs, levels: dict, combos: list[dict]):
    """Cheapest next step per car combo: unlock (all parts to 5) then complete (all parts to 10)."""
    rows = []
    for c in combo_status(levels, combos):
        if c["lowest"] >= 10:
            continue
        tgt = 5 if c["lowest"] < 5 else 10
        steps = [f"{p} {levels[p]}->{tgt}" for p in c["parts"] if levels[p] < tgt]
        rows.append({"Combo": c["name"], "Step": "Unlock" if tgt == 5 else "Complete", "Raise": ", ".join(steps),
                     "Coins": unlock_cost(costs, levels, c["parts"], tgt), "Boost": c["boosts"],
                     "_parts": c["parts"], "_target": tgt})
    return sorted(rows, key=lambda r: r["Coins"])


def targets_for_combo(levels: dict, parts: list[str], target: int) -> dict:
    t = dict(levels)
    for p in parts:
        t[p] = max(t.get(p, 0), target)
    return t


def ranked_gaps(ranked_row: dict, stats: dict, levels: dict, costs):
    """Compare a driver with one Ranked-map row. Gap > 0 means the driver is below the map's value."""
    stat_rows = []
    for s in STATS:
        raw = str(ranked_row.get(s, "")).strip()
        if raw == "":
            continue
        cur = stats.get(s)
        t = num(raw)
        stat_rows.append({"Stat": s, "Current": cur, "Target": t, "Gap": None if cur is None else round(t - cur, 1)})
    car_rows = []
    for col, part in RANKED_CAR.items():
        raw = str(ranked_row.get(col, "")).strip()
        if raw == "" or part not in levels:
            continue
        t = int(num(raw))
        cur = levels[part]
        car_rows.append({"Part": part, "Current": cur, "Target": t, "Gap": t - cur,
                         "Coins": coin_cost(costs, "Main", cur, t) if t > cur else 0.0})
    return stat_rows, car_rows


def targets_for_ranked(levels: dict, ranked_row: dict) -> dict:
    t = dict(levels)
    for col, part in RANKED_CAR.items():
        raw = str(ranked_row.get(col, "")).strip()
        if raw != "" and part in t:
            t[part] = max(t[part], int(num(raw)))
    return t
