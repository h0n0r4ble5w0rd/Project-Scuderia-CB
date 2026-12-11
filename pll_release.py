"""The Release tab of the PLLRanked workbook, as the app uses it. Pure functions (no Streamlit, nothing is read or written here).

The sheet script rebuilds the Release tab from every map's Findings page: one row per map with the released setup (a setup is released once it has enough runs), plus the strategy,
pace, pit and nitro plan it was tested with. The app reads that tab and shows it on the Ranked pages, and an admin can write it into the Ranked tab of PLLStats.
Rules that keep a person's own work safe: the notes and the Priority of a Ranked row are never touched; a row the person named differently from the release ("Albert Park" for
"Albert Park Circuit") only gets the car, driver and pit numbers, never its tyre plans."""
import unicodedata

import pll_testloop as TL

REL_RANGE = "Release!A1:AI80"
NOISE = {"circuit", "international", "autodromo", "de", "del", "the", "gp", "grand", "prix"}
NOTES_COL = "Notes, Comments, Future Testing"
STAT_COLS = TL.SETUP_COLS[:10] + ["Pits"]   # what a release sets on a row besides the tyre plans
NO_KEY = ("", None)


def map_key(name):
    """'Albert Park Circuit' and 'Albert Park' are the same map: accents, punctuation and filler words do not count (same rule as mapKey_ in the sheet script)."""
    s = unicodedata.normalize("NFD", str(name or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(c if c.isalnum() or c == " " else " " for c in s)
    return " ".join(w for w in s.split() if w not in NOISE)


def _num(x):
    try:
        return float(str(x).strip().replace(",", "."))
    except ValueError:
        return None


def parse(values):
    """The Release tab (a list of rows) -> {'updated': text, 'rows': [dict by header]}. The header is the row whose first cell says 'Map'; rows without a map name are dropped."""
    values = values or []
    head_at = next((i for i, r in enumerate(values) if r and str(r[0]).strip() == "Map"), None)
    if head_at is None:
        return {"updated": "", "rows": []}
    updated = ""
    for r in values[:head_at]:
        if r and str(r[0]).strip().startswith("Updated") and len(r) > 1:
            updated = str(r[1]).strip()
    head = [str(h).strip() for h in values[head_at]]
    rows = []
    for r in values[head_at + 1:]:
        if not r or not str(r[0]).strip():
            continue
        row = {h: (str(r[i]).strip() if i < len(r) else "") for i, h in enumerate(head) if h}
        rows.append(row)
    return {"updated": updated, "rows": rows}


def has_build(row):
    return bool(str(row.get("Setup key", "")).strip()) and len(str(row["Setup key"]).split("|")) >= 16


def entry(row):
    """The stats entry the publishing code wants: runs, median, and that the median is against the other car."""
    n = _num(row.get("Runs"))
    m = _num(row.get("Median delta (s)"))
    return {"n": int(n) if n is not None else 0, "median": m if m is not None else 0.0, "delta": True}


def release_note(row):
    """Our own note on a Ranked row (starts with 'Auto:' so a person's notes next to it stay)."""
    e = entry(row)
    num = str(row.get("Release #", "")).strip()
    wait = str(row.get("Candidate (not released yet)", "")).strip()
    return f"{TL.AUTO_TAG} release {num}, {e['n']} runs, median {e['median']:+.3f}s vs the other car" + (" (a newer #1 is waiting for runs)" if wait else "")


def plan_text(row):
    """One line for the race plan the release was tested with: 'Balanced strategy, Push pace, defend Off, pit auto, nitro at:20'. Empty parts are left out."""
    bits = []
    for col, fmt in (("Strategy", "{} strategy"), ("Pace mode", "{} pace"), ("Defend", "defend {}"), ("Pit plan", "pit {}"), ("Nitro plan", "nitro {}")):
        v = str(row.get(col, "")).strip()
        if v:
            bits.append(fmt.format(v))
    return ", ".join(bits)


def summary(row):
    e = entry(row)
    num = str(row.get("Release #", "")).strip()
    return f"Release {num}: {e['n']} runs, {e['median']:+.2f} s vs the other car" if num else ""


def _same(a, b):
    return str("" if a is None else a).strip() == str("" if b is None else b).strip()


def plan_sync(ranked_values, release_rows, laps=6, only=None):
    """What to write on the Ranked tab so it follows the releases. ranked_values = the tab as rows, header first.
    -> [{'name', 'row' (1-based, None for a new row), 'fields' {column: text, '' clears}, 'kind': 'update' | 'own row' | 'new' | 'placeholder'}], changed cells only.
    A release with a build sets the car, driver and pit numbers and the tyre plan; a map with no build yet gets a 'not tested yet' row when it has none."""
    header = [str(h).strip() for h in (ranked_values[0] if ranked_values else [])]
    if "Map" not in header:
        return []
    rows = [dict(zip(header, (list(r) + [""] * len(header))[:len(header)])) for r in ranked_values[1:]]
    at_name, at_key = {}, {}
    for i, r in enumerate(rows):
        nm = str(r.get("Map", "")).strip()
        if nm:
            at_name.setdefault(nm.lower(), i)
            at_key.setdefault(map_key(nm), i)
    out, next_row = [], len(ranked_values) + 1
    for rel in release_rows:
        name = str(rel.get("Map", "")).strip()
        if not name or (only and map_key(only) != map_key(name)):
            continue
        i = at_name.get(name.lower())
        alias = i is None and map_key(name) in at_key
        if alias:
            i = at_key[map_key(name)]
        cur = rows[i] if i is not None else {}
        if has_build(rel):
            f = TL.publish_fields(str(rel["Setup key"]).strip(), entry(rel), header, cur, laps, note=release_note(rel))
            f = {k: ("" if v is None else v) for k, v in f.items()}
            if alias:   # somebody's own row under another name: the numbers follow the release, the tyre plans and notes stay theirs
                f = {k: v for k, v in f.items() if k in STAT_COLS}
            kind = "own row" if alias else ("update" if i is not None else "new")
        elif i is None:
            f = {NOTES_COL: f"{TL.AUTO_TAG} not tested yet"} if NOTES_COL in header else {}
            kind = "placeholder"
        else:
            continue
        diff = {k: v for k, v in f.items() if not _same(cur.get(k), v)}
        if i is None:
            if diff or kind == "placeholder":
                out.append({"name": name, "row": None, "fields": {"Map": name, **diff}, "kind": kind, "new_row": next_row})
                next_row += 1
        elif diff:
            out.append({"name": name, "row": i + 2, "fields": diff, "kind": kind})
    return out


def overlay(ranked_df, release_rows, laps=6):
    """The Ranked table as the app shows it: the releases applied on top (in memory only, nothing is written). Adds two columns, 'Release' and 'Race plan'.
    A map with no row yet is added with its released build; the notes and the Priority stay as the sheet has them."""
    import pandas as pd
    cols = list(ranked_df.columns) if ranked_df is not None else []
    base = ranked_df.copy().reset_index(drop=True) if ranked_df is not None and len(cols) else pd.DataFrame(columns=cols)
    for c in ("Release", "Race plan"):
        base[c] = ""
    if not release_rows or "Map" not in cols:
        return base
    values = [cols] + base[cols].astype(str).values.tolist()
    by_key = {map_key(r.get("Map")): r for r in release_rows}
    for step in plan_sync(values, [r for r in release_rows if has_build(r)], laps):
        if step["row"] is not None:
            for k, v in step["fields"].items():
                base.iat[step["row"] - 2, base.columns.get_loc(k)] = v
        elif has_build(by_key.get(map_key(step["name"]), {})):
            new = {c: "" for c in base.columns}
            new.update({k: v for k, v in step["fields"].items() if k in new})
            base.loc[len(base)] = new
    for i, r in base.iterrows():
        rel = by_key.get(map_key(r.get("Map")))
        if rel and has_build(rel):
            base.at[i, "Release"] = summary(rel)
            base.at[i, "Race plan"] = plan_text(rel)
    return base.reset_index(drop=True)
