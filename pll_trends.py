"""Trend and outlier helpers for the Vej and Ladder tabs, plus build-vs-results. Pure functions (no Streamlit), lower placement is better."""
import numpy as np
import pandas as pd

PART_FIRST, PART_LAST = "Engine", "ECU"  # the sheet's Stat totals add up these car parts


def num(x):
    """A number, or None for blanks and for DNF / AFG / any other text."""
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x) if np.isfinite(x) else None
    try:
        return float(str(x).strip().replace(",", "."))
    except ValueError:
        return None


def parse_series(grid, first_col):
    """Rows of a Vej/Ladder tab -> [{driver, team, days: [(label, number or None, raw)]}]. Only filled cells count; text such as DNF stays as a miss."""
    if not grid:
        return []
    labels = [str(c).strip() for c in grid[0]]
    out = []
    for r in grid[1:]:
        name = str(r[0]).strip() if r else ""
        if not name:
            continue
        days = []
        for i in range(first_col, len(labels)):
            if not labels[i] or i >= len(r) or str(r[i]).strip() == "":
                continue
            days.append((labels[i], num(r[i]), str(r[i]).strip()))
        if days:
            out.append(dict(driver=name, team=str(r[1]).strip() if len(r) > 1 else "", days=days))
    return out


def values(s):
    return [v for _, v, _ in s["days"] if v is not None]


def trend_label(vals):
    """improving / worsening / steady from the slope over the days, relative to the driver's own median. Needs 3 results."""
    if len(vals) < 3:
        return "too few days"
    med = float(np.median(vals)) or 1.0
    rel = float(np.polyfit(range(len(vals)), vals, 1)[0]) / med
    return "improving" if rel <= -0.15 else "worsening" if rel >= 0.15 else "steady"


def summary(series):
    rows = []
    for s in series:
        v = values(s)
        misses = [raw for _, x, raw in s["days"] if x is None]
        rows.append(dict(Driver=s["driver"], Team=s["team"], Days=len(v), Median=float(np.median(v)) if v else np.nan,
                         Best=min(v) if v else np.nan, Worst=max(v) if v else np.nan, First=v[0] if v else np.nan, Latest=v[-1] if v else np.nan,
                         Change=(v[-1] - v[0]) if len(v) > 1 else np.nan, Trend=trend_label(v), Misses=", ".join(misses)))
    return pd.DataFrame(rows)


def by_day(series):
    labels = []
    for s in series:
        for lab, _, _ in s["days"]:
            if lab not in labels:
                labels.append(lab)
    rows = []
    for lab in labels:
        v = [x for s in series for l, x, _ in s["days"] if l == lab and x is not None]
        rows.append(dict(Day=lab, Entries=len(v), Median=float(np.median(v)) if v else np.nan, Best=min(v) if v else np.nan, Worst=max(v) if v else np.nan))
    return pd.DataFrame(rows)


def outliers(series, ratio=3.0, min_days=3):
    """A result is an outlier when it is `ratio` times worse or better than the median of the same driver's OTHER results."""
    rows = []
    for s in series:
        pts = [(lab, x) for lab, x, _ in s["days"] if x is not None]
        if len(pts) < min_days:
            continue
        for i, (lab, x) in enumerate(pts):
            rest = [y for j, (_, y) in enumerate(pts) if j != i]
            usual = float(np.median(rest))
            if usual <= 0 or x <= 0:
                continue
            times = x / usual
            if times >= ratio or times <= 1 / ratio:
                rows.append(dict(Driver=s["driver"], Team=s["team"], Day=lab, Result=x, Usual=usual, Times=round(max(times, 1 / times), 1),
                                 Direction="worse" if times > 1 else "better"))
    df = pd.DataFrame(rows, columns=["Driver", "Team", "Day", "Result", "Usual", "Times", "Direction"])
    return df.sort_values("Times", ascending=False).reset_index(drop=True) if not df.empty else df


def rank_corr(a, b):
    """Spearman rank correlation without scipy; None with fewer than 5 pairs."""
    df = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(df) < 5 or df["a"].nunique() < 2 or df["b"].nunique() < 2:
        return None
    return float(df["a"].rank().corr(df["b"].rank()))


def build_totals(car):
    """Driver -> sum of Engine..ECU, only for drivers whose build is filled in."""
    cols = list(car.columns)
    if PART_FIRST not in cols or PART_LAST not in cols:
        return {}
    parts = cols[cols.index(PART_FIRST):cols.index(PART_LAST) + 1]
    out = {}
    for _, r in car.iterrows():
        v = [num(r[c]) for c in parts]
        if any(x is not None and x > 0 for x in v):
            out[str(r["Driver"]).strip()] = sum(x for x in v if x is not None)
    return out


def build_vs_results(car, ovr, vej, ladder):
    """One row per driver with a build: total stats, engine, and results. Plus the rank correlations (negative = more stats, better finishes)."""
    totals = build_totals(car)
    eng = {str(r["Driver"]).strip(): num(r.get("Engine")) for _, r in car.iterrows()}
    o = ovr.set_index(ovr["Driver"].astype(str).str.strip())
    vm = {s["driver"]: float(np.mean(values(s))) for s in vej if values(s)}
    lm = {s["driver"]: float(np.median(values(s))) for s in ladder if values(s)}
    rows = []
    for n, t in totals.items():
        rows.append(dict(Driver=n, Team=o["Team"].get(n, "") if "Team" in o else "", Total=t, Engine=eng.get(n),
                         Daily=o["Daily AVG"].get(n) if "Daily AVG" in o else np.nan, Vej=vm.get(n, np.nan), Ladder=lm.get(n, np.nan),
                         Composite=o["Composite"].get(n) if "Composite" in o else np.nan))
    df = pd.DataFrame(rows)
    if df.empty:
        return df, pd.DataFrame()
    for c in ["Daily", "Vej", "Ladder", "Composite"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    cors = []
    for m in ["Daily", "Vej", "Ladder", "Composite"]:
        ok = df[[m]].notna().all(axis=1)
        cors.append(dict(Measure=m, **{"Total stats": rank_corr(df.loc[ok, "Total"], df.loc[ok, m]), "Engine only": rank_corr(df.loc[ok, "Engine"], df.loc[ok, m]), "Drivers": int(ok.sum())}))
    # who beats or misses what their build predicts: rank by total stats (high = 1) vs rank by composite (low = 1)
    ok = df["Composite"].notna()
    df["Build rank"] = np.nan
    df["Result rank"] = np.nan
    df.loc[ok, "Build rank"] = df.loc[ok, "Total"].rank(ascending=False, method="min")
    df.loc[ok, "Result rank"] = df.loc[ok, "Composite"].rank(ascending=True, method="min")
    df["Vs build"] = df["Build rank"] - df["Result rank"]  # positive = finishing better than the build suggests
    return df.sort_values("Total", ascending=False).reset_index(drop=True), pd.DataFrame(cors)
