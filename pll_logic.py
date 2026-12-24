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


DEV_PARTS = ("Engine", "Handling")   # the helper only recommends dev upgrades (levels 11+) on these Main parts
COMBO_RANK = {"H": 0, "E": 1, "A": 2, "R": 3}            # combo priority: Handling first, then Engine, then Aero (Reliability last)
COMBO_WEIGHT = {"H": 1.6, "E": 1.3, "A": 1.1, "R": 0.9}   # how much a point of combo strength is worth, by what the combo improves


def combo_rank(cats: str) -> int:
    """Priority of a combo from its E/H/A/R letters: the best-ranked letter wins. 9 when it has none."""
    return min((COMBO_RANK[x] for x in cats if x in COMBO_RANK), default=9)


def combo_weight(cats: str) -> float:
    return max((COMBO_WEIGHT[x] for x in cats if x in COMBO_WEIGHT), default=1.0)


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


def dev_check(costs, level, spent):
    """Checks a Main part's game level against the dev points invested in it, using the sheet's Point Cost table (levels 11 and up).
    -> {'level', 'spent', 'expected' (points the sheet says that level takes), 'implied' (the level those points add up to exactly, or None), 'ok'}"""
    level, spent = int(level), float(spent or 0)
    expected = dev_points(costs, 10, level) if level > 10 else 0.0
    implied, run, lv = (10 if spent == 0 else None), 0.0, 10
    while run < spent and lv < 40:
        lv += 1
        run += costs["dev_points"].get(lv, 0.0)
        if run == spent:
            implied = lv
    return {"level": level, "spent": spent, "expected": expected, "implied": implied, "ok": expected == spent}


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


def upgrade_path(costs, current: dict, target: dict, combos: list[dict], dev_made=None, assign=None):
    """Ordered list of upgrades that takes the car from current to target.

    Order: 1) bring parts to 5 (unlocks combos), 2) bring parts to 10, 3) dev upgrades above 10.
    Inside a phase, parts of Handling combos go first, then Engine, then Aero combos, then parts that sit in more combos, then the cheaper ones; dev upgrades go to Engine and Handling first. Each step says which combos it moves.
    Returns (steps, total coins, total new dev points, dev points after the plan)."""
    used0 = dev_used(costs, current) if dev_made is None else dev_made
    seq = dev_sequence(costs, int(used0) + 300)
    lv = dict(current)
    in_combo = {p: 0 for p in target}
    rank = {p: 9 for p in target}   # the best-priority combo each part feeds (Handling, then Engine, then Aero)
    for c in combo_status({p: 10 for p in target}, combos):
        r = combo_rank(combo_categories(c["name"], c["parts"], assign))
        for p in c["parts"]:
            in_combo[p] = in_combo.get(p, 0) + 1
            rank[p] = min(rank.get(p, 9), r)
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
                cand.append((rank.get(p, 9) if limit < 20 else (0 if p in DEV_PARTS else 1), -in_combo.get(p, 0), cost, p, lo, hi))
        for _, _, _, p, lo, hi in sorted(cand):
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


def targets_for_combo(levels: dict, parts: list[str], target: int) -> dict:
    t = dict(levels)
    for p in parts:
        t[p] = max(t.get(p, 0), target)
    return t


# ---------------------------------------------------------------- stash and loadout recommendations
RARITY_ORDER = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]
SKILL_EFFECTS = ["Top Speed", "Acceleration", "Cornering Grip", "Racing line", "Braking", "Hazard Reaction", "Tow", "Draft",
                 "Slingshot", "Traffic Read", "Comeback", "Pace Lost to Damage", "Nitro Power", "Nitro Charge", "Coin Bonus",
                 "Points", "Jackpot Cut", "Crash Risk", "Mistake rate", "Form Swing",
                 "Wheel-to-wheel Attack", "Defence", "Nerve Under Pressure", "Spin-to-Crash Risk", "Direction Change", "Off-line Grip",
                 "Chance of Being Spun", "Lunge Commitment", "Reaches Top Speed Sooner"]
ECON_EFFECTS = {"Coin Bonus", "Points", "Jackpot Cut"}
HELPFUL_MULT = {"Tow"}              # the one multiplier that helps (Guide tab)
COUNT_WEIGHT = 3.0                  # Nitro Charge / Traffic Read are counts: each counts as 3 percentage points
DRAWBACK_WEIGHT = 5.0               # a drawback multiplier of 2.3* costs 11.5 points
PLACEMENTS_ASSUMED = 10             # same test input the Loadout tab uses for "X P" sponsors
MODES = ["Complimentary", "Supplementary", "High Risk High Reward", "Stockpile"]
MODE_HELP = {
    "Complimentary": "Fills the gaps in your build. A weak engine gets a card that adds power (Top Speed, Acceleration), a weak handling build gets grip and braking, and so on.",
    "Supplementary": "Doubles down on what your build already does best. If your engine is your strongest area, you get the card that adds the most power on top.",
    "High Risk High Reward": "The biggest effects first, drawbacks accepted. Every card gets a reward:risk rating so you can see which risks are worth it.",
    "Stockpile": "Lower-tier cards first (Bronze, then Silver...), so your best cards stay in the stash. Counts and star ratings break ties.",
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
        if v != v:  # blank/NaN cell
            continue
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


def _top_effects(d: dict, n=2):
    return ", ".join(k for k, _ in sorted(d.items(), key=lambda kv: -kv[1])[:n])


DEFAULT_EFFECT_CAT = {"Top Speed": "E", "Acceleration": "E", "Nitro Power": "E", "Nitro Charge": "E", "Comeback": "E",
                      "Cornering Grip": "H", "Racing line": "H", "Braking": "H", "Traffic Read": "H", "Mistake rate": "H",
                      "Tow": "A", "Draft": "A", "Slingshot": "A", "Hazard Reaction": "R", "Pace Lost to Damage": "R", "Crash Risk": "R",
                      "Coin Bonus": "$", "Points": "$", "Jackpot Cut": "$", "Form Swing": "-",
                      "Wheel-to-wheel Attack": "H", "Defence": "H", "Nerve Under Pressure": "H", "Spin-to-Crash Risk": "R", "Direction Change": "H",
                      "Off-line Grip": "H", "Chance of Being Spun": "R", "Lunge Commitment": "H", "Reaches Top Speed Sooner": "E"}


def parse_effect_map(rows) -> dict:
    """Rows of the Effect Map tab -> {effect: 'E'|'H'|'A'|'R'|'$'|'-'}. Missing effects fall back to the built-in map."""
    out = dict(DEFAULT_EFFECT_CAT)
    for r in rows or []:
        e, c = str(r.get("Effect", "")).strip(), str(r.get("Helps (E/H/A/R/$)", "")).strip().upper()
        if e and c[:1] in ("E", "H", "A", "R", "$", "-"):
            out[e] = c[:1]
    return out


def parse_rating(raw) -> float | None:
    """A Rating cell -> 0-100, or None. 4 / '4' / '4/5' / '★★★★' are stars; '3.5' too; a number above 5 and up to 10 is out of 10, above 10 out of 100.
    '7/10', '85/100' and '85%' are read as written."""
    t = str(raw if raw is not None else "").strip()
    if not t:
        return None
    if "★" in t:
        n = t.count("★")
        return n * 20.0 if 1 <= n <= 5 else None
    t = t.replace(",", ".")
    try:
        if t.endswith("%"):
            v = float(t[:-1])
            return v if 0 < v <= 100 else None
        if "/" in t:
            a, b = t.split("/", 1)
            v, top = float(a), float(b)
            return v / top * 100 if top > 0 and 0 < v <= top else None
        v = float(t)
    except ValueError:
        return None
    if v <= 0:
        return None
    if v <= 5:
        return v * 20.0
    if v <= 10:
        return v * 10.0
    return v if v <= 100 else None


def to_stars(score) -> int:
    """0-100 -> 1-5 stars, for the places that still show stars."""
    return 0 if score is None else max(1, min(5, int(round(float(score) / 20.0 + 1e-9))))


def card_ratings(rows) -> dict:
    """1-5 star rating per card name (the first rating found for the card covers every rarity). Same cell formats as parse_rating, rounded to whole stars."""
    out = {}
    for r in rows:
        name = str(r.get("Name", "")).strip().lower()
        v = parse_rating(r.get("Rating", ""))
        if name and v is not None and name not in out:
            out[name] = to_stars(v)
    return out


def stars(n) -> str:
    n = int(n or 0)
    return "★" * n + "☆" * (5 - n) if n else ""


def sell_values(rows) -> dict:
    """Find the 'Rarity / Sell Value' table in rows of cells (any columns) -> {rarity: coins}."""
    out = {}
    for r in rows or []:
        cells = [str(c).strip() for c in r]
        for i, c in enumerate(cells[:-1]):
            if c in RARITY_ORDER and num(cells[i + 1], None) is not None and cells[i + 1] != "":
                out[c] = num(cells[i + 1])
    return out


def sell_price(row: dict, rarity=None, table=None):
    """Sell value of a card: a price/sell column on the card row wins, else the rarity table."""
    for k, v in (row or {}).items():
        if any(w in str(k).lower() for w in ("sell", "price")) and str(v).strip():
            n = num(v, None)
            if n is not None:
                return n
    return (table or {}).get(rarity)


def build_strength(levels: dict | None):
    """How strong each car area is, 0 to 1: the average level of its Main part and four subs (Mains capped at 10)."""
    if not levels:
        return None
    out = {}
    for c in "EHAR":
        vals = [min(v, 10) for p, v in levels.items() if PART_CAT.get(p) == c]
        if vals:
            out[c] = sum(vals) / len(vals) / 10
    return out if out and any(out.values()) else None


def risk_grade(ratio, risk) -> str:
    if not risk:
        return "No drawback"
    return "A (great)" if ratio >= 3 else "B (good)" if ratio >= 1.5 else "C (fair)" if ratio >= 0.8 else "D (poor)"


def risk_ratings(skills, rated=None):
    """Reward:risk of every skill card that has a drawback, plus which kinds of risk pay best.
    Reward = sum of its gains (percentage points, counts weighted); risk = its drawback multipliers x 5.
    Returns (cards, risk_types), best first."""
    cards, by_type = [], {}
    for r in skills:
        p = skill_profile(r)
        if not p or not p["drawbacks"]:
            continue
        ratio = p["gain"] / p["drawback"] if p["drawback"] else 0.0
        cards.append({"Card": r.get("Name"), "Rarity": r.get("Rarity"), "Reward": round(p["gain"], 1), "Risk": round(p["drawback"], 1),
                      "Reward:Risk": round(ratio, 2), "Grade": risk_grade(ratio, p["drawback"]),
                      "Drawbacks": ", ".join(f"{k} {v:g}*" for k, v in p["drawbacks"].items()),
                      "Rating": stars((rated or {}).get(str(r.get("Name", "")).lower()))})
        for k, v in p["drawbacks"].items():
            by_type.setdefault(k, []).append((p["gain"], v * DRAWBACK_WEIGHT))
    types = []
    for k, v in by_type.items():
        g, rk = sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)
        types.append({"Risk": k, "Cards": len(v), "Avg reward": round(g, 1), "Avg risk": round(rk, 1), "Reward:Risk": round(g / rk, 2) if rk else 0.0,
                      "Grade": risk_grade(g / rk if rk else 0, rk)})
    return sorted(cards, key=lambda r: -r["Reward:Risk"]), sorted(types, key=lambda r: -r["Reward:Risk"])


def _fit(prof, build, effect_cat, mode):
    """How well a skill's gains match the driver's build. Complimentary rewards covering weak areas, supplementary rewards strong ones."""
    total = 0.0
    for e, v in prof["gains"].items():
        c = effect_cat.get(e, "-")
        if c in ("E", "H", "A", "R") and c in build:
            w = (1 - build[c] + 0.1) if mode == "Complimentary" else (build[c] + 0.1)
        elif c == "$":
            w = 0.3
        else:
            w = 0.1
        total += v * w
    return total - 0.5 * prof["drawback"]


def recommend_loadouts(stash, skills, sponsors, mode, log_stats=None, top=5, build=None, effect_cat=None, ratings=None):
    """One recommended loadout per owned skill card, best first, using only cards in the stash.
    Styles depend on the driver's build, not on the sponsor: Complimentary covers weak car areas, Supplementary leans into strong ones,
    High Risk High Reward goes for the biggest effects and rates reward:risk, Stockpile spends low-tier cards first.
    The sponsor in each loadout is the best-paying one owned (lowest tier in Stockpile). Star ratings add a small bonus.
    Returns (rows, note)."""
    log_stats, ratings, effect_cat = log_stats or {}, ratings or {}, effect_cat or DEFAULT_EFFECT_CAT
    sk_rows = {(str(r.get("Name", "")).lower(), r.get("Rarity", "")): r for r in skills}
    sp_rows = {(str(r.get("Name", "")).lower(), r.get("Rarity", "")): r for r in sponsors}
    own_sk = [e for e in stash if e["Type"] == "Skill" and int(num(e["Uses"])) > 0]
    own_sp = [e for e in stash if e["Type"] == "Sponsor" and int(num(e["Uses"])) > 0]
    if not own_sk or not own_sp:
        return [], "Add at least one skill card and one sponsor card to your stash first."
    S = [{**e, "row": sk_rows.get((e["Name"].lower(), e["Rarity"]), {}), "prof": skill_profile(sk_rows.get((e["Name"].lower(), e["Rarity"]), {}))} for e in own_sk]
    P = [{**e, "row": sp_rows.get((e["Name"].lower(), e["Rarity"]), {}), "prof": sponsor_profile(sp_rows.get((e["Name"].lower(), e["Rarity"]), {}))} for e in own_sp]
    star = lambda e: ratings.get(e["Name"].lower(), 0)
    pmax = max([p["prof"]["value"] for p in P if p["prof"]] or [0])
    pscore = lambda p: ((p["prof"]["value"] / pmax if (p["prof"] and pmax) else 0.0) * 0.85 + 0.15 * star(p) / 5)
    if mode == "Stockpile":
        sponsor = min(P, key=lambda p: (rarity_index(p["Rarity"]), -p["Uses"], -pscore(p)))
    else:
        sponsor = max(P, key=pscore)
    note = ""
    personal = mode in ("Complimentary", "Supplementary") and build
    if mode in ("Complimentary", "Supplementary") and not build:
        note = "No car data for this driver, so this ranks cards by overall strength instead of by your build."
    core = {}
    for s in S:
        p = s["prof"]
        if mode == "Stockpile":
            core[id(s)] = 0.7 * (1 - rarity_index(s["Rarity"]) / 4) + 0.2 * min(s["Uses"], 16) / 16 + 0.1 * (p["net"] > 0 if p else 0)
        elif not p:
            continue
        elif mode == "High Risk High Reward":
            core[id(s)] = p["gain"]
        elif personal:
            core[id(s)] = _fit(p, build, effect_cat, mode)
        else:
            core[id(s)] = p["net"]
    if not core:
        return [], {"Complimentary": "None of your skill cards have effect values in the sheet yet.", "Supplementary": "None of your skill cards have effect values in the sheet yet."}.get(mode, "Your cards have no effect values in the sheet yet.")
    if mode == "High Risk High Reward":
        mx = max(core.values()) or 1
        for s in S:
            if id(s) in core:
                p = s["prof"]
                ratio = (p["gain"] / p["drawback"]) if p["drawback"] else 5.0
                core[id(s)] = 0.7 * core[id(s)] / mx + 0.3 * min(ratio, 5) / 5
    elif mode != "Stockpile":
        mx = max(core.values())
        mn = min(core.values())
        for k in core:
            core[k] = (core[k] - min(mn, 0)) / ((mx - min(mn, 0)) or 1)
    out = []
    for s in S:
        if id(s) not in core:
            continue
        score = core[id(s)] * 0.85 + 0.15 * star(s) / 5
        p = s["prof"]
        key = (s["Name"], s["Rarity"], sponsor["Name"], sponsor["Rarity"])
        if mode == "Stockpile":
            why = f"Spends {s['Rarity']} cards first and keeps your higher tiers in the stash."
        elif mode == "High Risk High Reward":
            risk = f" Risk: {', '.join(f'{k} {v:g}*' for k, v in p['drawbacks'].items())}." if p["drawbacks"] else " No drawback."
            why = f"Big effects ({_top_effects(p['gains'])}).{risk}"
        elif personal:
            cats = {}
            for e, v in p["gains"].items():
                c = effect_cat.get(e, "-")
                if c in "EHAR" and c in build:
                    cats[c] = cats.get(c, 0) + v
            c0 = (min(cats, key=lambda c: build[c]) if mode == "Complimentary" else max(cats, key=lambda c: build[c])) if cats else None
            if c0:
                lvl = round(build[c0] * 10)
                why = (f"Your {CATEGORY[c0]} is {'your weakest area' if mode == 'Complimentary' else 'your strongest area'} (around level {lvl}): " + (f"{s['Name']} adds {_top_effects(p['gains'])} to cover it." if mode == "Complimentary"
                                                                          else f"{s['Name']} adds {_top_effects(p['gains'])} on top of your strongest side."))
            else:
                why = f"{s['Name']} adds {_top_effects(p['gains'])}."
        else:
            why = f"{s['Name']} adds {_top_effects(p['gains'])}."
        row = {"Skill": s["Name"], "Skill rarity": s["Rarity"], "Sponsor": sponsor["Name"], "Sponsor rarity": sponsor["Rarity"],
               "Score": round(score * 100), "Why": why, "Skill count": s["Uses"], "Sponsor count": sponsor["Uses"],
               "Rating": stars(star(s)), "Logged avg placement": log_stats.get(key), "_nodata": not (p and sponsor["prof"])}
        if mode == "High Risk High Reward" and p:
            ratio = p["gain"] / p["drawback"] if p["drawback"] else 0.0
            row.update({"Reward": round(p["gain"], 1), "Risk": round(p["drawback"], 1), "Reward:Risk": round(ratio, 2) if p["drawback"] else None,
                        "Grade": risk_grade(ratio, p["drawback"])})
        out.append(row)
    out.sort(key=lambda r: -r["Score"])
    picked = out[:top]
    if any(r["_nodata"] for r in picked) and not note:
        note = "Some cards have no effect values in the sheet yet, so they are ranked by tier only." if mode == "Stockpile" else "The sponsor has no payout values in the sheet yet."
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
    stat_all = {s: _mean([r["stats"].get(s) for r in rows if r.get("stats")]) for s in STATS}  # everybody with data, not just the better half
    all_parts = sorted({p for r in rows for p in (r.get("car") or {})})
    car_all = {p: _mean([(r["car"] or {}).get(p) for r in rows if r.get("car")]) for p in all_parts}
    maps = sum(1 for r in ranked_rows if any(str(r.get(k, "")).strip() for k in list(STATS) + list(RANKED_CAR)))
    return {"drivers_with_data": len(rows), "top_group": len(top), "stat_avg": clean(stat_avg), "car_avg": clean(car_avg),
            "stat_all_avg": clean(stat_all), "car_all_avg": clean(car_all), "ranked_maps": maps,
            "ranked_stat": clean(rk_stat), "ranked_car": clean(rk_car)}


def want_level(key, trends, kind="car"):
    """What the data says a car part or driver stat should be. kind is "car" or "stat".
    A weighted average of three readings: the better drivers, everybody with data, and what Ranked maps ask for. A reading backed by few
    drivers counts for less (n / (n + 3)); the alliance-wide average counts half as much as the better half. Returns (level or None, [(label, value)])."""
    trends = trends or {}
    n_top, n_all, maps = trends.get("top_group", 0), trends.get("drivers_with_data", 0), trends.get("ranked_maps", 0)
    reads = []
    if key in trends.get(f"{kind}_avg", {}):
        reads.append(("better drivers", trends[f"{kind}_avg"][key], n_top / (n_top + 3) if n_top else 0.5))
    if key in trends.get(f"{kind}_all_avg", {}):
        reads.append(("alliance average", trends[f"{kind}_all_avg"][key], 0.5 * n_all / (n_all + 3) if n_all else 0.25))
    if key in trends.get(f"ranked_{kind}", {}):
        reads.append(("Ranked maps", trends[f"ranked_{kind}"][key], maps / (maps + 2) if maps else 0.8))
    w = sum(r[2] for r in reads)
    if not reads or w <= 0:
        return None, []
    return sum(r[1] * r[2] for r in reads) / w, [(r[0], r[1]) for r in reads]


def data_value(key, cur, trends, kind="car", top=10):
    """How much one more level on this part or stat is worth, from the data alone. 1.0 when there is no data; more for each level still below
    what the data asks (at most the part's top level); a bit less once the level is at or above it. Half again once at 10."""
    want, _ = want_level(key, trends, kind)
    if want is None:
        v = 1.0
    else:
        short = max(0.0, min(want, top) - cur)
        v = 1.0 + 0.5 * short if short > 0 else 0.6
    return v * (0.5 if cur >= 10 else 1.0)


def auto_driver_build(stats: dict, points: int, trends: dict):
    """Spend `points` stat points. Each stat gets a weight from what the better drivers carry and what Ranked maps ask for;
    points go to the stat furthest below its weighted target (the most wanted stat targets 10)."""
    st_ = {s: int(stats.get(s, 1)) for s in STATS}
    w = {}
    for s in STATS:
        want, _ = want_level(s, trends, "stat")
        w[s] = want / 10 if want is not None else 0.5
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
            bits = [f"{lab} {v:.1f}" for lab, v in want_level(s, trends, "stat")[1]]
            why[s] = f"+{added[s]} {s}: " + (", ".join(bits) if bits else "no trend data yet, spread evenly")
    return {"stats": st_, "added": {k: v for k, v in added.items() if v}, "why": why, "weights": w}


PART_W = {"H": 1.2, "E": 1.1, "A": 1.0, "R": 0.9}   # a part's own stat gain, by the area it feeds


def auto_car_plan(costs, current: dict, combos: list[dict], budget: float, trends: dict | None = None, assign=None):
    """Greedy build for a coin budget. Value per coin from: base gain of each part (more when it is below what the better
    drivers run or what Ranked maps ask for), combo strength gained, and dev upgrades last. Combos are bought as bundles because a
    combo only gains strength when its lowest part rises. Returns targets plus a short reason list."""
    trends = trends or {}
    car_t, rk = trends.get("car_avg", {}), trends.get("ranked_car", {})
    lv = {p: int(v) for p, v in current.items()}
    seq = dev_sequence(costs, 400)
    used = dev_used(costs, lv)
    spent = 0.0
    top_of = lambda p: 20 if p in DEV_PARTS else 10   # dev upgrades are only recommended on Engine and Handling
    cw = {c["name"]: combo_weight(combo_categories(c["name"], c["parts"], assign)) for c in combo_status({p: 10 for p in lv}, combos)}

    def advance(l, u, p):  # cost and dev points of one more level on p
        g, cur = part_group(p), l[p]
        c = coin_cost(costs, g, cur, cur + 1)
        pts = costs["dev_points"].get(cur + 1, 0.0) if (g == "Main" and cur >= 10) else 0.0
        return c + _dev_coins(seq, u, pts), pts

    def base_value(p, cur):
        return data_value(p, cur, trends, "car", top_of(p))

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
                    gain = sum((strength(after)[k] - s0[k]) * cw.get(k, 1.0) for k in s0) / 10
                    options.append(((base_value(p, lv[p]) * PART_W.get(PART_CAT.get(p, ""), 1.0) + 3 * gain) / max(c, 100), c, {p: 1}, p))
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
                gain = sum((strength(sim)[k] - s0[k]) * cw.get(k, 1.0) for k in s0) / 10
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
SPONSOR_FIELDS = ["Placement Gains", "Flat Coins", "Point Bonus", "Race form", "Place Bonus Cap", "Prize Flat Coins", "DNF Payout", "Pre-race DNF Risk", "Mid-race Failure Risk"]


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
    """One row per combo: what it improves, what it costs to unlock and to max, and how the alliance runs it.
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
