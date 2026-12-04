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


DEV_CAP = 60  # a car can hold at most 60 dev points; the sheet lists one price for each of them

CATEGORY = {"E": "Engine", "H": "Handling", "A": "Aero", "R": "Reliability", "P": "Pit"}
# Which main category each part feeds. Matches the column order on the Car tab (four subs under each main).
PART_CAT = {**{p: "E" for p in ["Engine", "Compressor", "Launch Map", "Injectors", "Variable Intake"]},
            **{p: "H" for p in ["Handling", "Anti-Roll", "Brake Discs", "Steering Rack", "Ride Height"]},
            **{p: "A" for p in ["Aerodynamics", "Dynamic Wing", "Diffuser", "Bodywork", "Front Wing"]},
            **{p: "R" for p in ["Reliability", "Impact", "Chassis", "Cooling", "ECU"]},
            **{p: "P" for p in PIT}}
# Fallback only; the sheet's Combo Assignments tab is the source of truth.
COMBO_CAT_GUESS = {"Backbone": "R", "Big Turbo": "E", "Blanked Off": "A", "Full Send": "EA", "Holeshot": "ER",
                   "Limp Home": "R", "Rotation": "H", "Sealed Floor": "AH", "Stalled Wing": "A",
                   "Survival Cell": "RH", "The Dive": "H"}


def combo_categories(name: str, parts: list[str], assigned: dict | None = None) -> str:
    """E/H/A/R letters for a combo: from the sheet's Combo Assignments tab, else the built-in default."""
    if assigned and assigned.get(name):
        return assigned[name]
    if name in COMBO_CAT_GUESS:
        return COMBO_CAT_GUESS[name]
    out = ""
    for p in parts:
        c = PART_CAT.get(p, "")
        if c and c not in out and c != "P":
            out += c
    return out


def dev_points(costs, cur: int, tgt: int) -> float:
    """Dev points to push a Main part from cur to tgt above level 10."""
    return sum(costs["dev_points"].get(l, 0.0) for l in range(max(int(cur), 10) + 1, int(tgt) + 1))


def dev_sequence(costs, n=80):
    """The sheet's Dev columns (10 levels each, six columns) form ONE price list of 60 prices, one per dev point:
    5000, 5400, ... 28600. Dev points are shared across the whole car, so the nth point ever spent costs the nth price."""
    seq = [costs["level"].get(l, {}).get(f"Dev {k}", 0.0) for k in range(1, 7) for l in range(1, 11)]
    step = (seq[-1] - seq[-2]) if len(seq) > 1 and seq[-1] and seq[-2] else 400.0
    while len(seq) < n:
        seq.append(seq[-1] + step)
    return seq


def dev_used(costs, current: dict) -> float:
    """Dev points already spent by the car's current Main levels."""
    return sum(dev_points(costs, 10, v) for p, v in current.items() if p in MAIN and v > 10)


def dev_made_default(current: dict, costs=None) -> int:
    if costs is not None:
        return int(dev_used(costs, current))
    return sum(max(0, int(v) - 10) for p, v in current.items() if p in MAIN)


def _dev_coins(seq, used: float, pts: float) -> float:
    return sum(seq[int(used):int(used + pts)])


def plan_cost(costs, current: dict, target: dict, dev_made=None):
    """Returns (coins by group incl. 'Dev', total coins, new dev points). Levels 11-20 on Mains cost dev points;
    every dev point is priced from the shared list in the order points are spent."""
    by = {"Main": 0.0, "Sub": 0.0, "Pit": 0.0, "Dev": 0.0}
    pts = 0.0
    for part, tgt in target.items():
        cur = current.get(part, 0)
        if tgt <= cur:
            continue
        g = part_group(part)
        by[g] += coin_cost(costs, g, cur, tgt)
        if g == "Main":
            pts += dev_points(costs, cur, tgt)
    used = dev_used(costs, current) if dev_made is None else dev_made
    by["Dev"] = _dev_coins(dev_sequence(costs, int(used + pts) + 5), used, pts)
    return by, sum(by.values()), pts


def plan_breakdown(costs, current: dict, target: dict, dev_made=None):
    """Per-part rows for parts being raised. Dev points are priced in the order the parts are listed."""
    used = dev_used(costs, current) if dev_made is None else dev_made
    seq = dev_sequence(costs, int(used) + 300)
    spent, rows = 0.0, []
    for part, tgt in target.items():
        cur = current.get(part, 0)
        if tgt <= cur:
            continue
        g = part_group(part)
        coins = coin_cost(costs, g, cur, tgt)
        pts = dev_points(costs, cur, tgt) if g == "Main" else 0.0
        dev = _dev_coins(seq, used + spent, pts)
        spent += pts
        rows.append({"Part": part, "From": int(cur), "To": int(tgt), "Coins": coins + dev, "of which dev": dev, "Dev points": pts})
    return rows


def upgrade_path(costs, current: dict, target: dict, combos: list[dict], dev_made=None):
    """Ordered list of upgrades that takes the car from current to target.

    Order: 1) bring parts to 5 (unlocks combos), 2) bring parts to 10, 3) dev upgrades above 10.
    Inside a phase, parts that sit in more combos go first, then the cheaper ones. Each step says which combos it moves.
    Returns (steps, total coins, total new dev points, dev points after the plan)."""
    used0 = dev_used(costs, current) if dev_made is None else dev_made
    seq = dev_sequence(costs, int(used0) + 300)
    lv = dict(current)
    in_combo = {p: 0 for p in target}
    for c in combo_status({p: 10 for p in target}, combos):
        for p in c["parts"]:
            in_combo[p] = in_combo.get(p, 0) + 1
    phases = [(5, "Unlock combos (level 5)"), (10, "Fill out (level 10)"), (20, "Dev upgrades (11+)")]
    steps, cum, spent = [], 0.0, 0.0
    for limit, label in phases:
        cand = []
        for p, t in target.items():
            lo = lv.get(p, 0)
            hi = min(int(t), limit)
            if limit == 20 and part_group(p) != "Main":
                continue
            if hi > lo:
                g = part_group(p)
                cost = coin_cost(costs, g, lo, hi) if limit < 20 else 0.0
                cand.append((-in_combo.get(p, 0), cost, p, lo, hi))
        for _, _, p, lo, hi in sorted(cand):
            g = part_group(p)
            coins = coin_cost(costs, g, lo, hi)
            pts = dev_points(costs, lo, hi) if g == "Main" else 0.0
            dev = _dev_coins(seq, used0 + spent, pts)
            spent += pts
            before = {c["name"]: c["strength"] for c in combo_status(lv, combos)}
            lv[p] = hi
            notes = []
            for c in combo_status(lv, combos):
                b = before.get(c["name"], 0)
                if c["strength"] != b:
                    notes.append(f"{c['name']} unlocked at {c['strength']}%" if b == 0 else f"{c['name']} {b}%→{c['strength']}%")
            cum += coins + dev
            steps.append({"Step": len(steps) + 1, "Phase": label, "Part": p, "From": int(lo), "To": int(hi),
                          "Coins": coins + dev, "Total so far": cum, "Dev points": pts, "Combo effect": ", ".join(notes) or "base stat gain only",
                          "Over cap": used0 + spent > DEV_CAP})
    return steps, cum, spent, used0 + spent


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
    if not gaps:  # six stats start at 1 and every level is one stat point, so level = total - 5
        return round(stats_sum - 5), 5, 0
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


# ---------------------------------------------------------------- stash and loadout recommendations
RARITY_ORDER = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]
SKILL_EFFECTS = ["Top Speed", "Acceleration", "Cornering Grip", "Racing line", "Braking", "Hazard Reaction", "Tow", "Draft",
                 "Slingshot", "Traffic Read", "Comeback", "Pace Lost to Damage", "Nitro Power", "Nitro Charge", "Coin Bonus",
                 "Points", "Jackpot Cut", "Crash Risk", "Mistake rate", "Form Swing"]
ECON_EFFECTS = {"Coin Bonus", "Points", "Jackpot Cut"}
HELPFUL_MULT = {"Tow"}              # the one multiplier that helps (Guide tab)
COUNT_WEIGHT = 3.0                  # Nitro Charge / Traffic Read are counts: each counts as 3 percentage points
DRAWBACK_WEIGHT = 5.0               # a drawback multiplier of 2.3* costs 11.5 points
PLACEMENTS_ASSUMED = 10             # same test input the Loadout tab uses for "X P" sponsors
MODES = ["Complimentary", "Supplementary", "High Risk High Reward", "Stockpile"]
MODE_HELP = {
    "Complimentary": "A racing skill (speed, grip, braking...) paired with your best-paying sponsor. They do different jobs, so nothing overlaps.",
    "Supplementary": "A skill that adds to your payout (Coin Bonus, Points, Jackpot Cut) paired with a sponsor that also pays. The two stack on the same thing.",
    "High Risk High Reward": "Biggest raw effects first, drawbacks (Crash Risk, Mistake rate, Form Swing) accepted. Higher rarity breaks ties.",
    "Stockpile": "Lower-tier cards first (Bronze, then Silver...), so your best cards stay in the stash. Cards with many uses are used up first.",
}


def rarity_index(r: str) -> int:
    return RARITY_ORDER.index(r) if r in RARITY_ORDER else 0


def stack_size(row) -> int:
    return int(num((row or {}).get("Use Count"), 0))


def uses_total(stacks, loose, size) -> int:
    return int(stacks) * int(size) + int(loose)


def uses_split(total, size):
    """Total uses -> (full stacks, loose uses). Overflow past a full stack becomes another stack."""
    total, size = int(total), int(size)
    return (total // size, total % size) if size > 0 else (0, total)


def uses_text(total, size) -> str:
    total = int(total)
    if size <= 0:
        return f"{total} uses"
    s, loose = uses_split(total, size)
    bits = []
    if s:
        bits.append(f"{s} stack{'s' if s != 1 else ''} of {size}")
    if loose or not s:
        bits.append(f"{loose} loose")
    return " + ".join(bits)


def parse_effect(raw):
    """'12.10%' -> ('pct', 12.1); '2.3*' -> ('mult', 2.3); '3' -> ('count', 3); blank -> None."""
    t = str(raw).strip()
    if not t:
        return None
    try:
        if t.endswith("*"):
            return "mult", float(t[:-1])
        if t.endswith("%"):
            return "pct", float(t[:-1])
        return "count", float(t)
    except ValueError:
        return None


def skill_profile(row: dict):
    """Gains and drawbacks of a skill card row. Returns None when the sheet has no effect values for it yet."""
    gains, drawbacks = {}, {}
    for e in SKILL_EFFECTS:
        p = parse_effect(row.get(e, ""))
        if not p:
            continue
        kind, v = p
        if kind == "pct":
            gains[e] = v
        elif kind == "count":
            gains[e] = v * COUNT_WEIGHT
        elif e in HELPFUL_MULT:
            gains[e] = v * DRAWBACK_WEIGHT
        else:
            drawbacks[e] = v
    if not gains and not drawbacks:
        return None
    gain = sum(gains.values())
    econ = sum(v for k, v in gains.items() if k in ECON_EFFECTS)
    return {"gain": gain, "drawback": sum(drawbacks.values()) * DRAWBACK_WEIGHT, "gains": gains, "drawbacks": drawbacks,
            "net": gain - sum(drawbacks.values()) * DRAWBACK_WEIGHT,
            "domain": "economy" if gain and econ / gain >= 0.5 else "racing"}


def sponsor_profile(row: dict):
    flat, pts = num(row.get("Flat Coins")), num(row.get("Point Bonus"))
    per = 0.0
    raw = str(row.get("Placement Gains", "")).upper().replace(" ", "")
    if "XP" in raw:
        per = num(raw.split("XP")[0])
    if not (flat or pts or per):
        return None
    return {"value": flat + pts + per * PLACEMENTS_ASSUMED, "flat": flat, "points": pts, "per_place": per}


def _norm(vals):
    top = max(vals) if vals else 0
    return [(v / top if top > 0 else 0.0) for v in vals]


def _top_effects(d: dict, n=2):
    return ", ".join(k for k, _ in sorted(d.items(), key=lambda kv: -kv[1])[:n])


def recommend_loadouts(stash, skills, sponsors, mode, log_stats=None, top=5):
    """stash = [{'Type','Name','Rarity','Uses'}]; skills/sponsors = sheet rows as dicts. Only owned cards are used.
    Returns (list of loadouts, note). Scores are 0-100 and only meaningful within one mode."""
    log_stats = log_stats or {}
    sk_rows = {(str(r.get("Name", "")).lower(), r.get("Rarity", "")): r for r in skills}
    sp_rows = {(str(r.get("Name", "")).lower(), r.get("Rarity", "")): r for r in sponsors}
    own_sk = [e for e in stash if e["Type"] == "Skill" and int(num(e["Uses"])) > 0]
    own_sp = [e for e in stash if e["Type"] == "Sponsor" and int(num(e["Uses"])) > 0]
    if not own_sk or not own_sp:
        return [], "Add at least one skill card and one sponsor card to your stash first."
    S, P = [], []
    for e in own_sk:
        row = sk_rows.get((e["Name"].lower(), e["Rarity"]), {})
        S.append({**e, "row": row, "prof": skill_profile(row), "size": stack_size(row)})
    for e in own_sp:
        row = sp_rows.get((e["Name"].lower(), e["Rarity"]), {})
        P.append({**e, "row": row, "prof": sponsor_profile(row), "size": stack_size(row)})
    sn = dict(zip(map(id, S), _norm([max(0.0, s["prof"]["net"]) if s["prof"] else 0.0 for s in S])))
    sg = dict(zip(map(id, S), _norm([s["prof"]["gain"] if s["prof"] else 0.0 for s in S])))
    pn = dict(zip(map(id, P), _norm([p["prof"]["value"] if p["prof"] else 0.0 for p in P])))
    out, note = [], ""
    for s in S:
        for p in P:
            sp_, pp_ = s["prof"], p["prof"]
            si, pi = rarity_index(s["Rarity"]), rarity_index(p["Rarity"])
            if mode == "Stockpile":
                score = 0.7 * (1 - (si + pi) / 8) + 0.2 * (0.5 * sn[id(s)] + 0.5 * pn[id(p)]) \
                    + 0.1 * min(int(num(s["Uses"])) + int(num(p["Uses"])), 16) / 16
                why = f"Uses up {s['Rarity']} and {p['Rarity']} cards first and keeps your higher tiers in the stash."
            else:
                if not sp_ or not pp_:
                    continue
                if mode == "Complimentary":
                    if sp_["domain"] != "racing":
                        continue
                    score = 0.5 * sn[id(s)] + 0.5 * pn[id(p)]
                    why = f"{s['Name']} lifts {_top_effects(sp_['gains'])}; {p['Name']} pays out. Different jobs, so they do not overlap."
                elif mode == "Supplementary":
                    if sp_["domain"] != "economy":
                        continue
                    score = 0.5 * sn[id(s)] + 0.5 * pn[id(p)]
                    why = f"{s['Name']} boosts {_top_effects(sp_['gains'])} and {p['Name']} pays too: both add to the same payout."
                else:  # High Risk High Reward
                    score = 0.6 * sg[id(s)] + 0.25 * pn[id(p)] + 0.15 * (si + pi) / 8
                    risk = f" Drawback: {', '.join(f'{k} {v:g}*' for k, v in sp_['drawbacks'].items())}." if sp_["drawbacks"] else ""
                    why = f"Biggest effects first ({_top_effects(sp_['gains'])}).{risk}"
            key = (s["Name"], s["Rarity"], p["Name"], p["Rarity"])
            out.append({"Skill": s["Name"], "Skill rarity": s["Rarity"], "Sponsor": p["Name"], "Sponsor rarity": p["Rarity"],
                        "Score": round(score * 100), "Why": why,
                        "Skill uses": uses_text(num(s["Uses"]), s["size"]), "Sponsor uses": uses_text(num(p["Uses"]), p["size"]),
                        "Logged avg placement": log_stats.get(key), "_nodata": not (sp_ and pp_)})
    out.sort(key=lambda r: -r["Score"])
    picked, per_sk, per_sp = [], {}, {}
    for r in out:  # keep the list varied: at most 2 loadouts per skill card and per sponsor card
        a, b = (r["Skill"], r["Skill rarity"]), (r["Sponsor"], r["Sponsor rarity"])
        if per_sk.get(a, 0) >= 2 or per_sp.get(b, 0) >= 2:
            continue
        per_sk[a], per_sp[b] = per_sk.get(a, 0) + 1, per_sp.get(b, 0) + 1
        picked.append(r)
        if len(picked) >= top:
            break
    if not picked:
        note = {"Complimentary": "None of your skill cards have racing effects filled in on the Skills tab yet.",
                "Supplementary": "None of your skill cards add to payout (Coin Bonus, Points, Jackpot Cut) with values in the sheet yet.",
                }.get(mode, "Your cards have no effect values in the sheet yet.")
    elif any(r["_nodata"] for r in picked):
        note = "Some cards have no effect values in the sheet yet, so they are ranked by tier only."
    return picked, note


# ---------------------------------------------------------------- league trends and auto builds
def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def league_trends(rows, ranked_rows):
    """rows = [{'composite': float, 'stats': {stat: level}, 'car': {part: level}}] for drivers with data (lower composite = better).
    ranked_rows = Ranked-tab rows as dicts. Trend = what the better half of the drivers have, plus what Ranked maps ask for."""
    rows = [r for r in rows if r.get("composite") is not None and (r.get("stats") or r.get("car"))]
    rows = sorted(rows, key=lambda r: r["composite"])
    top = rows[:max(2, len(rows) // 2)] if len(rows) >= 2 else rows
    stat_avg = {s: _mean([r["stats"].get(s) for r in top if r.get("stats")]) for s in STATS}
    parts = sorted({p for r in top for p in (r.get("car") or {})})
    car_avg = {p: _mean([(r["car"] or {}).get(p) for r in top if r.get("car")]) for p in parts}
    rk_stat = {s: _mean([num(r.get(s), None) if str(r.get(s, "")).strip() else None for r in ranked_rows]) for s in STATS}
    rk_car = {part: _mean([num(r.get(col), None) if str(r.get(col, "")).strip() else None for r in ranked_rows]) for col, part in RANKED_CAR.items()}
    clean = lambda d: {k: v for k, v in d.items() if v is not None}
    return {"drivers_with_data": len(rows), "top_group": len(top), "stat_avg": clean(stat_avg), "car_avg": clean(car_avg),
            "ranked_stat": clean(rk_stat), "ranked_car": clean(rk_car)}


def auto_driver_build(stats: dict, points: int, trends: dict):
    """Spend `points` stat points. Each stat gets a weight from what the better drivers carry and what Ranked maps ask for;
    points go to the stat furthest below its weighted target (the most wanted stat targets 10)."""
    st_ = {s: int(stats.get(s, 1)) for s in STATS}
    w = {}
    for s in STATS:
        parts = [trends.get("stat_avg", {}).get(s), trends.get("ranked_stat", {}).get(s)]
        parts = [p / 10 for p in parts if p is not None]
        w[s] = sum(parts) / len(parts) if parts else 0.5
    top = max(w.values()) or 1
    target = {s: 10 * w[s] / top for s in STATS}
    added = {s: 0 for s in STATS}
    for _ in range(int(points)):
        cand = [s for s in STATS if st_[s] < 10]
        if not cand:
            break
        s = max(cand, key=lambda x: (target[x] - st_[x], w[x]))
        st_[s] += 1
        added[s] += 1
    why = {}
    for s in STATS:
        if added[s]:
            bits = []
            if s in trends.get("stat_avg", {}):
                bits.append(f"better drivers average {trends['stat_avg'][s]:.1f}")
            if s in trends.get("ranked_stat", {}):
                bits.append(f"Ranked maps ask about {trends['ranked_stat'][s]:.1f}")
            why[s] = f"+{added[s]} {s}: " + (", ".join(bits) if bits else "no trend data yet, spread evenly")
    return {"stats": st_, "added": {k: v for k, v in added.items() if v}, "why": why, "weights": w}


def auto_car_plan(costs, current: dict, combos: list[dict], budget: float, trends: dict | None = None):
    """Greedy build for a coin budget. Value per coin from: base gain of each part (more when it is below what the better
    drivers run or what Ranked maps ask for), combo strength gained, and dev upgrades last. Combos are bought as bundles because a
    combo only gains strength when its lowest part rises. Returns targets plus a short reason list."""
    trends = trends or {}
    car_t, rk = trends.get("car_avg", {}), trends.get("ranked_car", {})
    lv = {p: int(v) for p, v in current.items()}
    seq = dev_sequence(costs, 400)
    used = dev_used(costs, lv)
    spent = 0.0
    top_of = lambda p: 20 if part_group(p) == "Main" else 10

    def advance(l, u, p):  # cost and dev points of one more level on p
        g, cur = part_group(p), l[p]
        c = coin_cost(costs, g, cur, cur + 1)
        pts = costs["dev_points"].get(cur + 1, 0.0) if (g == "Main" and cur >= 10) else 0.0
        return c + _dev_coins(seq, u, pts), pts

    def base_value(p, cur):
        v = 1.0
        if p in car_t and cur < car_t[p]:
            v += 1.0
        if p in rk and cur < rk[p]:
            v += 1.5
        return v * (0.5 if cur >= 10 else 1.0)

    def strength(l):
        return {c["name"]: c["strength"] for c in combo_status(l, combos)}

    why = {}
    for _ in range(500):
        s0 = strength(lv)
        options = []
        for p in lv:
            if lv[p] < top_of(p):
                c, pts = advance(lv, used, p)
                if used + pts <= DEV_CAP:
                    after = dict(lv)
                    after[p] += 1
                    gain = sum(strength(after)[k] - s0[k] for k in s0) / 10
                    options.append(((base_value(p, lv[p]) + 3 * gain) / max(c, 100), c, {p: 1}, p))
        for c_ in combo_status(lv, combos):
            if c_["lowest"] >= 10:
                continue
            tgt = 5 if c_["lowest"] < 5 else c_["lowest"] + 1
            sim, u, cost, base, ok = dict(lv), used, 0.0, 0.0, True
            for p in c_["parts"]:
                while sim[p] < tgt:
                    if sim[p] >= top_of(p):
                        ok = False
                        break
                    c, pts = advance(sim, u, p)
                    base += base_value(p, sim[p])
                    cost, u, sim[p] = cost + c, u + pts, sim[p] + 1
            if ok and u <= DEV_CAP and cost > 0:
                gain = sum(strength(sim)[k] - s0[k] for k in s0) / 10
                options.append(((base + 3 * gain) / max(cost, 100), cost, {p: sim[p] - lv[p] for p in c_["parts"] if sim[p] > lv[p]}, f"combo {c_['name']}"))
        options = [o for o in options if spent + o[1] <= budget]
        if not options:
            break
        _, c, moves, label = max(options, key=lambda o: o[0])
        for p, n in moves.items():
            for _i in range(n):
                cc, pts = advance(lv, used, p)
                spent += cc
                used += pts
                lv[p] += 1
        if label.startswith("combo "):
            why[label] = why.get(label, 0) + 1
    final = {c["name"]: c["strength"] for c in combo_status(lv, combos)}
    notes = [f"{n.replace('combo ', '')} reaches {final.get(n.replace('combo ', ''), 0)}%" for n in why]
    return {"targets": lv, "spent": spent, "budget": budget, "why": notes}


# ---------------------------------------------------------------- card screenshot scanning
SPONSOR_FIELDS = ["Placement Gains", "Flat Coins", "Point Bonus", "Race form"]


def validate_scan(raw) -> list[dict]:
    """Clean what the vision model returned. Keeps only known effect names with well-formed values.
    Each card: Type, Name, Rarity, Uses (owned count if visible), effects {sheet column: raw text}, confidence, problems."""
    out = []
    for c in (raw if isinstance(raw, list) else []):
        if not isinstance(c, dict):
            continue
        problems = []
        kind = "Sponsor" if str(c.get("type", "")).strip().lower().startswith("spons") else "Skill"
        name = str(c.get("name") or "").strip()
        rar = str(c.get("rarity") or "").strip().title()
        if rar not in RARITY_ORDER:
            problems.append(f"rarity '{rar}' not recognised")
        if not name:
            problems.append("no card name read")
        eff, allowed = {}, (SKILL_EFFECTS if kind == "Skill" else SPONSOR_FIELDS)
        for k, v in (c.get("effects") or {}).items():
            key = next((a for a in allowed if a.lower() == str(k).strip().lower()), None)
            val = str(v).strip() if v is not None else ""
            if not key or not val:
                if key is None and val:
                    problems.append(f"unknown effect '{k}' ignored")
                continue
            if kind == "Skill" and not parse_effect(val):
                problems.append(f"{key} value '{val}' not understood")
                continue
            if kind == "Sponsor" and key in ("Flat Coins", "Point Bonus") and num(val, None) is None:
                problems.append(f"{key} value '{val}' not understood")
                continue
            if kind == "Sponsor" and key == "Placement Gains":
                m = val.upper().replace(" ", "")
                if "XP" not in m or num(m.split("XP")[0], None) is None:
                    problems.append(f"Placement Gains '{val}' should look like '4 X P'")
                    continue
                val = f"{int(num(m.split('XP')[0]))} X P"
            eff[key] = val
        uses = int(num(c.get("uses"), 0))
        conf = str(c.get("confidence", "low")).lower()
        out.append({"Type": kind, "Name": name, "Rarity": rar, "Uses": uses, "effects": eff,
                    "confidence": conf if conf in ("high", "medium", "low") else "low", "problems": problems,
                    "ok": bool(name) and rar in RARITY_ORDER and not problems and conf == "high"})
    return out


def chart_fills(existing: dict | None, card: dict) -> dict:
    """Effect cells to write on the card chart. Only blank cells are filled; existing values are never changed."""
    have = existing or {}
    return {k: v for k, v in card["effects"].items() if str(have.get(k, "")).strip() == ""}


# ---------------------------------------------------------------- loadout edits and combo insights
def loadout_change_kind(old: dict, new: dict) -> str:
    """Decide whether saving an edited loadout updates the existing log entry or adds another one.
    Same four cards and same mode = the same loadout, so only uses (and notes) change -> 'update'.
    A new placement on an entry that already has a different placement is a new run -> 'new'.
    Different cards or mode = a different loadout -> 'new'."""
    same_cards = all(str(old.get(k, "")).strip().lower() == str(new.get(k, "")).strip().lower()
                     for k in ("Skill", "Skill rarity", "Sponsor", "Sponsor rarity", "Mode"))
    if not same_cards:
        return "new"
    po, pn = str(old.get("Placement", "")).strip(), str(new.get("Placement", "")).strip()
    if po and pn and po != pn:
        return "new"
    return "update"


def effects_text(row: dict, kind: str) -> str:
    """Known effect values of a card as one line; '*' multipliers that hurt are marked as drawbacks."""
    cols = SKILL_EFFECTS if kind == "Skill" else SPONSOR_FIELDS
    bits = []
    for c in cols:
        v = str(row.get(c, "")).strip()
        if not v:
            continue
        p = parse_effect(v) if kind == "Skill" else None
        bad = bool(p and p[0] == "mult" and c not in HELPFUL_MULT)
        bits.append(f"{c} {v}" + (" (drawback)" if bad else ""))
    return ", ".join(bits) if bits else "no effect values in the sheet yet"


def _ranks(vals):
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(xs, ys):
    if len(xs) < 3 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sx = sum((a - mx) ** 2 for a in rx) ** 0.5
    sy = sum((b - my) ** 2 for b in ry) ** 0.5
    return sum((a - mx) * (b - my) for a, b in zip(rx, ry)) / (sx * sy) if sx and sy else None


def combo_table(costs, combos, driver_levels: dict, assign: dict | None = None):
    """One row per combo: what it improves, what it costs to unlock and to max, and how the league runs it.
    driver_levels = {driver: {part: level}} for drivers that have car data."""
    rows = []
    for c in combos:
        parts = resolve_parts(c["requires"], sorted({p for lv in driver_levels.values() for p in lv}) or list(PART_CAT))
        if not parts:
            continue
        unlock = sum(coin_cost(costs, part_group(p), 0, 5) for p in parts)
        full = sum(coin_cost(costs, part_group(p), 0, 10) for p in parts)
        strengths, bottleneck = [], {}
        for drv, lv in driver_levels.items():
            if not all(p in lv for p in parts):
                continue
            low = min(lv[p] for p in parts)
            strengths.append((drv, 0 if low < 5 else min(100, low * 10)))
            if low < 10:
                for p in parts:
                    if lv[p] == low:
                        bottleneck[p] = bottleneck.get(p, 0) + 1
        n = len(strengths)
        rows.append({"Combo": c["name"], "Improves": combo_categories(c["name"], parts, assign), "Parts": " + ".join(parts),
                     "Cost to unlock (all to 5)": unlock, "Cost to max (all to 10)": full,
                     "Drivers active": sum(1 for _, s in strengths if s > 0), "Drivers full": sum(1 for _, s in strengths if s >= 100),
                     "Avg strength %": round(sum(s for _, s in strengths) / n) if n else None, "Drivers counted": n,
                     "Usual bottleneck": max(bottleneck, key=bottleneck.get) if bottleneck else "",
                     "Boost": str(c.get("boosts", ""))})
    return rows


def part_leverage(costs, combos, parts_known: list[str], assign: dict | None = None):
    """Which parts feed the most combos, and what a part costs to take to 10. Best value first."""
    fed: dict = {}
    for c in combos:
        for p in resolve_parts(c["requires"], parts_known or list(PART_CAT)):
            fed.setdefault(p, []).append(c["name"])
    rows = []
    for p, names in fed.items():
        cost = coin_cost(costs, part_group(p), 0, 10)
        rows.append({"Part": p, "Category": CATEGORY.get(PART_CAT.get(p, ""), ""), "Combos fed": len(names), "Feeds": ", ".join(names),
                     "Cost to 10": cost, "Cost per combo": round(cost / len(names))})
    return sorted(rows, key=lambda r: (-r["Combos fed"], r["Cost per combo"]))


def combo_vs_composite(driver_levels: dict, composites: dict, combos):
    """Rank correlation between how many combos a car has active and the driver's composite (lower is better).
    Negative = more combos go with better results. Returns (n drivers, correlation) or (n, None)."""
    xs, ys = [], []
    for drv, lv in driver_levels.items():
        if drv in composites and lv:
            xs.append(sum(1 for c in combo_status(lv, combos) if c["strength"] > 0))
            ys.append(composites[drv])
    return len(xs), spearman(xs, ys)
