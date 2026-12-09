"""Upgrade advice for the car and the driver, from several angles. Pure functions, no streamlit.
Every take answers the same question, "what should I buy next?", but ranks by a different idea:
  combos        cheapest path to switch on or finish a combo (Handling combos first, then Engine, then Aero)
  section       which of Engine, Handling, Aero, Reliability, Pit is worth feeding
  value now     the single step that gives the most for its coins today (base gain, what better drivers run, what Ranked maps ask, combos moved)
Nothing here writes anything."""
import pll_logic as L

SECTIONS = ["E", "H", "A", "R", "P"]
MAIN_OF = {"E": "Engine", "H": "Handling", "A": "Aerodynamics", "R": "Reliability"}
RANKED_COL = {"E": "Engine", "H": "Handling", "A": "Aero", "R": "Reliability"}


def _top(p):
    return 20 if p in L.DEV_PARTS else 10   # dev upgrades (11+) are only recommended on Engine and Handling


def _next_target(cur):
    return 5 if cur < 5 else 10 if cur < 10 else cur + 1


def _base_value(p, cur, trends):
    """Worth of one more level on p, from the data: the more levels it sits below what the better drivers, the league average and the Ranked maps ask, the more it is worth."""
    return L.data_value(p, cur, trends, "car", _top(p))


def _data_note(p, cur, trends):
    """'you 5, data asks 8.1 (better drivers 8.3, league average 6.1, Ranked maps 7.0)' or '' when there is no data for this part."""
    want, reads = L.want_level(p, trends, "car")
    if want is None or cur >= want:
        return ""
    return f"data asks {want:.1f} (" + ", ".join(f"{lab} {v:.1f}" for lab, v in reads) + f"), you are at {cur}"


def _weights(levels, combos, assign):
    """combo name -> how much a point of its strength counts: Handling combos most, then Engine, then Aero, Reliability least."""
    return {c["name"]: L.combo_weight(L.combo_categories(c["name"], c["parts"], assign)) for c in L.combo_status({p: 10 for p in levels}, combos)}


def _strength(levels, combos):
    return {c["name"]: c["strength"] for c in L.combo_status(levels, combos)}


def _step(costs, levels, combos, trends, p, tgt, assign=None):
    """One part to tgt: coins, dev points, combo changes and a value score. None when it cannot be bought."""
    cur = levels[p]
    by, total, pts = L.plan_cost(costs, levels, {p: tgt})
    if L.dev_used(costs, levels) + pts > L.DEV_CAP or total <= 0:
        return None
    after = dict(levels)
    after[p] = tgt
    b, a = _strength(levels, combos), _strength(after, combos)
    moved = [(n, b[n], a[n]) for n in a if a[n] != b.get(n, 0)]
    w = _weights(levels, combos, assign)
    gain = sum((x[2] - x[1]) * w.get(x[0], 1.0) for x in moved) / 10
    score = (_base_value(p, cur, trends) * L.PART_W.get(L.PART_CAT.get(p, ""), 1.0) + 3 * gain) / max(total, 100) * 1000
    why = []
    note = _data_note(p, cur, trends)
    if note:
        why.append(note)
    for n, x, y in moved:
        why.append(f"{n} unlocks at {y}%" if x == 0 else f"{n} {x}%→{y}%")
    if not why:
        why.append("base stat gain only")
    return {"Step": f"{p} {cur}→{tgt}", "Coins": total, "Combos": ", ".join(f"{n} {x}→{y}%" for n, x, y in moved) or "-",
            "Why": "; ".join(why), "Value": round(score, 2), "_p": p, "_to": tgt, "_gain": gain, "_moves": {p: tgt}}


def value_steps(costs, levels, combos, trends=None, top=8, assign=None):
    """Best single steps right now, by value for the coins. Each part is tried at its next milestone (5, then 10, then each dev level) and one level up."""
    trends, rows, seen = trends or {}, [], set()
    for p, cur in levels.items():
        if cur >= _top(p):
            continue
        for tgt in sorted({_next_target(cur), cur + 1}):
            if tgt > _top(p) or (p, tgt) in seen:
                continue
            seen.add((p, tgt))
            r = _step(costs, levels, combos, trends, p, tgt, assign)
            if r:
                rows.append(r)
    for c in L.combo_status(levels, combos):  # a combo only gains strength when its lowest part rises, so price the whole bundle
        if c["lowest"] >= 10:
            continue
        tgt = 5 if c["lowest"] < 5 else c["lowest"] + 1
        moves = {p: tgt for p in c["parts"] if levels[p] < tgt}
        if not moves or any(tgt > _top(p) for p in moves):
            continue
        by, total, pts = L.plan_cost(costs, levels, moves)
        if total <= 0 or L.dev_used(costs, levels) + pts > L.DEV_CAP:
            continue
        after = {**levels, **moves}
        b, a = _strength(levels, combos), _strength(after, combos)
        moved = [(n, b[n], a[n]) for n in a if a[n] != b.get(n, 0)]
        w = _weights(levels, combos, assign)
        gain = sum((x[2] - x[1]) * w.get(x[0], 1.0) for x in moved) / 10
        base = sum(_base_value(p, levels[p], trends) for p in moves)
        why = [f"{n} unlocks at {y}%" if x == 0 else f"{n} {x}%→{y}%" for n, x, y in moved]
        rows.append({"Step": f"{c['name']}: " + ", ".join(f"{p} {levels[p]}→{t}" for p, t in moves.items()), "Coins": total,
                     "Combos": ", ".join(f"{n} {x}→{y}%" for n, x, y in moved) or "-", "Why": "; ".join(why) or "base stat gain only",
                     "Value": round((base + 3 * gain) / max(total, 100) * 1000, 2), "_p": next(iter(moves)), "_to": tgt, "_gain": gain, "_moves": moves})
    rows.sort(key=lambda r: -r["Value"])
    return rows[:top]


def combo_takes(costs, levels, combos, assign=None):
    """Combos ranked by coins for each 10% of combo strength they add. Shared parts show which other combos the same coins also lift."""
    rows = []
    status = L.combo_status(levels, combos)
    uses = {}
    for c in status:
        for p in c["parts"]:
            uses.setdefault(p, []).append(c["name"])
    for c in status:
        if c["lowest"] >= 10:
            continue
        tgt = 5 if c["lowest"] < 5 else 10
        cost = L.unlock_cost(costs, levels, c["parts"], tgt)
        gain = (tgt * 10) - (c["strength"])
        also = sorted({n for p in c["parts"] if levels[p] < tgt for n in uses[p]} - {c["name"]})
        rows.append({"Combo": c["name"], "Step": "Unlock (all parts to 5)" if tgt == 5 else "Complete (all parts to 10)",
                     "Raise": ", ".join(f"{p} {levels[p]}→{tgt}" for p in c["parts"] if levels[p] < tgt), "Coins": cost,
                     "Strength": f"{c['strength']}%→{tgt * 10}%", "Coins per 10%": round(cost / (gain / 10), 0) if gain else None,
                     "Area": L.combo_categories(c["name"], c["parts"], assign), "Boost": c["boosts"], "Also lifts": ", ".join(also) or "-", "_parts": c["parts"], "_target": tgt, "_gain": gain})
    rows.sort(key=lambda r: (L.combo_rank(r["Area"]), r["Coins per 10%"] is None, r["Coins per 10%"] or 0))   # Handling combos first, then Engine, then Aero, then the rest; cheapest first inside each
    return rows


def section_rows(costs, levels, combos, trends=None, ranked_rows=None, assign=None):
    """One row per car section: how strong it is, how much the maps lean on it, how many combos it feeds, and what the next step costs."""
    trends, ranked_rows = trends or {}, ranked_rows or []
    status = L.combo_status(levels, combos)
    rows = []
    maps_total = max(1, sum(1 for r in ranked_rows if str(r.get("Priority", "")).strip()))
    for c in SECTIONS:
        parts = [p for p in levels if L.PART_CAT.get(p) == c]
        if not parts:
            continue
        avg = sum(min(levels[p], 10) for p in parts) / len(parts)
        weakest = min(parts, key=lambda p: levels[p])
        name = L.CATEGORY[c]
        leaning = sum(1 for r in ranked_rows if str(r.get("Priority", "")).strip().lower() == RANKED_COL.get(c, "").lower()) if c in RANKED_COL else 0
        fed = sum(1 for s in status if any(p in s["parts"] for p in parts))
        nxt = [s for s in (value_steps(costs, {p: levels[p] for p in levels}, combos, trends, top=60, assign=assign)) if len(s["_moves"]) == 1 and L.PART_CAT.get(s["_p"]) == c]
        best = nxt[0] if nxt else None
        c5, c10 = L.unlock_cost(costs, levels, parts, 5), L.unlock_cost(costs, levels, parts, 10)
        need = (10 - avg) / 10
        demand = leaning / maps_total
        main_gap = 0.0  # how far the data says the section's lead part still has to go
        if c in MAIN_OF:
            want, _ = L.want_level(MAIN_OF[c], trends, "car")
            if want is not None:
                main_gap = min(1.0, max(0.0, (want - levels.get(MAIN_OF[c], 0)) / 10))
        else:
            gaps = [(L.want_level(p, trends, "car")[0], levels[p]) for p in parts]
            gaps = [max(0.0, (w - cur) / 10) for w, cur in gaps if w is not None]
            main_gap = min(1.0, sum(gaps) / len(gaps)) if gaps else 0.0
        score = (0.45 * need + 0.30 * demand + 0.15 * main_gap + 0.10 * min(fed, 6) / 6) * (0.6 if c == "P" else 1.0)
        rows.append({"Section": name, "Average level": round(avg, 1), "Weakest part": f"{weakest} {levels[weakest]}", "Maps leaning on it": leaning,
                     "Combos it feeds": fed, "All to 5": c5, "All to 10": c10,
                     "Best next step": f"{best['Step']} ({best['Coins']:,.0f})" if best else "done", "_coins": best["Coins"] if best else None, "_score": round(score, 3), "_c": c, "_parts": parts})
    rows.sort(key=lambda r: -r["_score"])
    for i, r in enumerate(rows):
        r["Verdict"] = "Feed this first" if i == 0 else ("Next" if i == 1 else "Later")
    return rows


def compare_takes(costs, levels, combos, trends=None, ranked_rows=None, assign=None):
    """The first pick of each take, side by side, with a one-line reason. -> list of dicts (Take, Pick, Coins, Why)."""
    out = []
    cb = combo_takes(costs, levels, combos, assign)
    if cb:
        r = cb[0]
        out.append({"Take": "Combos", "Pick": f"{r['Combo']}: {r['Raise']}", "Coins": r["Coins"], "Why": f"cheapest strength: {r['Coins per 10%']:,.0f} coins per 10% ({r['Strength']})"})
    sec = section_rows(costs, levels, combos, trends, ranked_rows, assign)
    if sec:
        r = sec[0]
        out.append({"Take": "Section", "Pick": f"{r['Section']}: {r['Best next step']}", "Coins": r.get("_coins"),
                    "Why": f"weakest area for what the maps ask ({r['Maps leaning on it']} maps lean on it, average level {r['Average level']})"})
    v = value_steps(costs, levels, combos, trends, top=1, assign=assign)
    if v:
        r = v[0]
        out.append({"Take": "Best value now", "Pick": r["Step"], "Coins": r["Coins"], "Why": r["Why"]})
    return out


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
        rows.append({"Stat": s, "Now": stats[s], "Better drivers": round(top, 1) if top is not None else None, "League average": round(allv, 1) if allv is not None else None,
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
        out["Reach the league average"] = pack(steps, lambda s, a: f"everyone with data averages {allv.get(s, 0):.1f}, you are at {a}")
    w, tgt = {}, {}
    for s in stats:
        want, _ = L.want_level(s, trends, "stat")
        tgt[s] = want
        w[s] = want / 10 if want is not None else 0.5
    mx = max(w.values()) or 1
    steps = _greedy(stats, n, {s: 10 * w[s] / mx for s in stats}, w)
    out["Best right now (blend)"] = pack(steps, lambda s, a: (f"the data blend asks {tgt[s]:.1f}, you are at {a}" if tgt.get(s) is not None else "no data yet, spread evenly"))
    return out
