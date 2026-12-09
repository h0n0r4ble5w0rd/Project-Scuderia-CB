"""What the collected run data says, beyond the lap-time ranking. Reads a map tab's values (header first) and returns plain tables for the app:
per-setup profile, what moves pace, car models, weather leaders, risks and how complete each tracked field is. No sheet access here, so it is easy to test."""
import math
import statistics as ST

import pll_testloop as TL

FIELDS = {"Car model": "str", "Nitro charges": "num", "Tyre wear end %": "num", "Min health": "num", "Max damage": "num", "Max pressure": "num", "Top speed": "num", "Mistakes": "num",
          "Contacts": "num", "Slipstreams": "num", "Slipstream seconds": "num", "Battles": "num", "Overtakes": "num", "Finish pos": "num", "Gap to winner (s)": "num", "DNF": "str",
          "Field size": "num", "Fuel used": "num", "Fuel per lap": "num", "Fuel at end": "num", "Fuel added (pit)": "num"}
DRIVERS = ["Top speed", "Tyre wear end %", "Fuel per lap", "Max pressure", "Mistakes", "Contacts", "Slipstream seconds", "Overtakes", "Battles", "Nitro charges"]


def read(values):
    """Every run in the tab as a dict: the planner's fields (key, delta, weather, disturbed) plus each tracked field by its header name (numbers as floats, blank as None)."""
    if not values:
        return []
    head = [str(h).strip() for h in values[0]]
    col = {h: i for i, h in enumerate(head)}
    base = TL.runs_from_sheet(values)
    seen = [r for r in values[1:] if r and str(r[col["Run #"]] if "Run #" in col and col["Run #"] < len(r) else "").strip()]
    for o, r in zip(base, seen):
        for name, kind in FIELDS.items():
            v = str(r[col[name]]).strip() if name in col and col[name] < len(r) else ""
            o[name] = (TL._f(v) if kind == "num" else v) if v != "" else None
        laps = TL._f(r[col["Laps"]]) if "Laps" in col and col["Laps"] < len(r) else None
        o["laps"] = laps
    return base


def _med(v):
    v = [x for x in v if x is not None]
    return ST.median(v) if v else None


def _rank(v):
    order = sorted(range(len(v)), key=lambda i: v[i])
    out, i = [0.0] * len(v), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return out


def spearman(x, y):
    """Rank correlation of two equal-length lists, None when fewer than 8 pairs or one side never changes."""
    pairs = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
    if len(pairs) < 8 or len({a for a, _ in pairs}) < 2 or len({b for _, b in pairs}) < 2:
        return None
    ra, rb = _rank([a for a, _ in pairs]), _rank([b for _, b in pairs])
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((a - ma) * (b - mb) for a, b in zip(ra, rb))
    den = math.sqrt(sum((a - ma) ** 2 for a in ra) * sum((b - mb) ** 2 for b in rb))
    return round(num / den, 2) if den else None


def per_setup(runs, noise=None):
    """One row per setup, best first: runs, undisturbed runs, score (the planner's), tyre wear per lap, fuel per lap, top speed, mistakes, contacts, win rate, DNF rate."""
    st = TL.stats(runs, noise)
    by = {}
    for r in runs:
        by.setdefault(r["key"], []).append(r)
    rows = []
    for k, rs in by.items():
        s = st.get(k)
        wear = [r["Tyre wear end %"] / r["laps"] for r in rs if r.get("Tyre wear end %") is not None and r.get("laps")]
        fin = [r["Finish pos"] for r in rs if r.get("Finish pos") is not None]
        dnf = [r["DNF"] for r in rs if r.get("DNF")]
        mean = lambda f: round(sum(f) / len(f), 2) if f else None
        rows.append({"Setup": k, "Runs": len(rs), "Clean runs": sum(1 for r in rs if not r["disturbed"]), "Score (s)": round(s["score"], 3) if s else None,
                     "Median delta (s)": round(s["median"], 3) if s else None, "Tyre wear %/lap": mean(wear), "Fuel/lap": mean([r["Fuel per lap"] for r in rs if r.get("Fuel per lap") is not None]),
                     "Top speed": mean([r["Top speed"] for r in rs if r.get("Top speed") is not None]), "Mistakes/run": mean([r["Mistakes"] for r in rs if r.get("Mistakes") is not None]),
                     "Contacts/run": mean([r["Contacts"] for r in rs if r.get("Contacts") is not None]), "Win rate": round(sum(1 for p in fin if p == 1) / len(fin), 2) if fin else None,
                     "DNF rate": round(sum(1 for d in dnf if d == "yes") / len(dnf), 2) if dnf else None})
    return sorted(rows, key=lambda r: (r["Score (s)"] is None, r["Score (s)"] if r["Score (s)"] is not None else 0))


def pace_drivers(runs):
    """For each tracked number, how it moves with pace across runs (Spearman, delta vs the other car; negative = higher value goes with a faster car). Needs 8+ runs with both."""
    use = TL._use_delta(runs)
    pace = [r["delta"] if use else r["median"] for r in runs]
    out = []
    for f in DRIVERS:
        c = spearman([r.get(f) for r in runs], pace)
        if c is not None:
            out.append({"Field": f, "Correlation with lap time": c, "Reads as": "higher goes with faster" if c < -0.3 else "higher goes with slower" if c > 0.3 else "little link"})
    return sorted(out, key=lambda r: -abs(r["Correlation with lap time"]))


def by_group(runs, field):
    """Median pace per car model or weather, with run counts (weather uses the paired delta, so rain does not look like a slow setup)."""
    use = TL._use_delta(runs)
    g = {}
    for r in runs:
        v = r["delta"] if use else r["median"]
        k = r.get(field) if field in r else r.get("weather")
        if v is not None and k:
            g.setdefault(k, []).append(v)
    return sorted(({"Group": k, "Runs": len(v), "Median": round(ST.median(v), 3)} for k, v in g.items()), key=lambda r: r["Median"])


def weather_leaders(runs, noise=None, min_runs=2):
    """The best setup per weather, from setups with at least `min_runs` runs in that weather."""
    out = []
    for w in sorted({r["weather"] for r in runs if r["weather"] and r["weather"] != "unknown"}):
        sub = [r for r in runs if r["weather"] == w]
        st = TL.stats(sub, noise)
        ok = {k: v for k, v in st.items() if v["n"] >= min_runs}
        if ok:
            k = TL.leader(ok)
            out.append({"Weather": w, "Best setup": k, "Runs": ok[k]["n"], "Score (s)": round(ok[k]["score"], 3)})
    return out


def risks(runs):
    """Setups that look risky: tyres near the end (wear 95 % or more) on a run with no stop, fuel nearly out with no stop, contact on a third of runs or more, any DNF."""
    out = {}
    for r in runs:
        k, notes = r["key"], []
        stopped = (r.get("Fuel added (pit)") or 0) > 0
        if (r.get("Tyre wear end %") or 0) >= 95 and not stopped:
            notes.append("tyres at 95 %+ with no stop")
        if r.get("Fuel at end") is not None and r["Fuel at end"] < 0.2 and not stopped:
            notes.append("fuel nearly out")
        if r.get("DNF") == "yes":
            notes.append("DNF")
        for n in notes:
            out.setdefault(k, {}).setdefault(n, 0)
            out[k][n] += 1
    by = {}
    for r in runs:
        by.setdefault(r["key"], []).append(r)
    for k, rs in by.items():
        c = sum(1 for r in rs if (r.get("Contacts") or 0) > 0)
        if len(rs) >= 3 and c / len(rs) >= 1 / 3:
            out.setdefault(k, {})["contact on %d of %d runs" % (c, len(rs))] = 1
    return [{"Setup": k, "Flags": "; ".join(f"{n} (x{c})" if c > 1 else n for n, c in v.items())} for k, v in out.items()]


def coverage(runs):
    """Share of runs holding each tracked field, so a field the recorder stopped filling shows up. Newest 20 runs and all runs."""
    out = []
    last = runs[-20:]
    for f in FIELDS:
        have = lambda rs: round(100 * sum(1 for r in rs if r.get(f) not in (None, "")) / len(rs)) if rs else None
        out.append({"Field": f, "All runs %": have(runs), "Newest 20 %": have(last)})
    return out
