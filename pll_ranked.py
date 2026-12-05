"""Ranked tab helpers: map cards coloured by priority, tire and fuel strategy cards, and the basic-knowledge tables. Pure functions (no Streamlit)."""
import html as H

import pandas as pd

# red = Engine, green = Handling, blue = Aero (as the team reads the map list); Reliability gets amber so it never looks like one of those three
PRIO_COLORS = {"Engine": "#E5484D", "Handling": "#30A46C", "Aero": "#3E8EF7", "Reliability": "#F5A524"}
NEUTRAL = "#8B93A1"
CAR_COLS = ["Engine", "Handling", "Aero", "Reliability"]
DRIVER_COLS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
TIRE_LAPS = [4, 6, 8, 10]


def prio_of(text):
    """The priority area named in a cell ('Handling', 'handling/aero', 'Aerodynamics' ...); the first one named wins. None when blank or unknown."""
    t = str(text or "").strip().lower().replace("aerodynamics", "aero")
    hits = sorted((t.find(k.lower()), k) for k in PRIO_COLORS if k.lower() in t)
    return hits[0][1] if hits else None


def prio_color(text):
    return PRIO_COLORS.get(prio_of(text), NEUTRAL)


def num(x):
    try:
        v = float(str(x).strip().replace(",", "."))
        return v
    except ValueError:
        return None


def _bar(label, val, color):
    v = num(val)
    if v is None:
        return f'<div class="rb"><span>{H.escape(label)}</span><div class="rbt"></div><b>-</b></div>'
    w = max(0, min(v, 10)) * 10
    return f'<div class="rb"><span>{H.escape(label)}</span><div class="rbt"><div style="width:{w}%;background:{color}"></div></div><b>{v:g}</b></div>'


def _has(df, col):
    return col in df.columns


def filter_maps(df, query="", prio="All"):
    out = df
    if query and query.strip() and _has(out, "Map"):
        out = out[out["Map"].astype(str).str.contains(query.strip(), case=False, regex=False)]
    if prio and prio != "All" and _has(out, "Priority"):
        out = out[out["Priority"].map(prio_of) == prio]
    return out


def legend_html():
    chips = "".join(f'<span class="rchip" style="--pc:{c}">{n}</span>' for n, c in PRIO_COLORS.items())
    return f'<div class="rlegend"><small>Map colour = priority</small>{chips}</div>'


def map_cards_html(df):
    """One card per map: priority chip, the car split and the driver stats that were used, the pit plan, and the notes."""
    cards = []
    for _, r in df.iterrows():
        name = str(r.get("Map", "")).strip()
        if not name:
            continue
        pr = str(r.get("Priority", "")).strip()
        col = prio_color(pr)
        car = "".join(_bar(c if c != "Reliability" else "Reliab.", r.get(c), PRIO_COLORS[c]) for c in CAR_COLS)
        drv = "".join(_bar(c, r.get(c), "#9AA4B5") for c in DRIVER_COLS)
        pits = str(r.get("Pits", "")).strip()
        note = str(r.get("Notes, Comments, Future Testing", "")).strip()
        foot = f'<div class="rfoot">🛞 Pits <b>{H.escape(pits)}</b></div>' if pits else ""
        notes = f'<details class="rnote"><summary>Notes</summary><p>{H.escape(note)}</p></details>' if note else ""
        chip = f'<span class="rchip" style="--pc:{col}">{H.escape(pr)}</span>' if pr else '<span class="rchip" style="--pc:#8B93A1">No priority yet</span>'
        cards.append(f'<div class="mcard" style="--pc:{col}"><div class="mhead"><b>{H.escape(name)}</b>{chip}</div>'
                     f'<div class="mcols"><div><small>Car</small>{car}</div><div><small>Driver</small>{drv}</div></div>{foot}{notes}</div>')
    return '<div class="mapgrid">' + "".join(cards) + "</div>" if cards else ""


def tire_cols(df):
    plain = [(n, f"{n} Lap tires") for n in TIRE_LAPS]
    fuel = [(n, f"{n} Lap tires/w fuel") for n in TIRE_LAPS]
    return [(n, c) for n, c in plain if _has(df, c)], [(n, c) for n, c in fuel if _has(df, c)]


def strategy_html(df):
    """Per map: the tire plan tested for each run length, without and with fuel. Empty cells show as not tested yet."""
    plain, fuel = tire_cols(df)
    cards = []
    for _, r in df.iterrows():
        name = str(r.get("Map", "")).strip()
        if not name:
            continue
        col = prio_color(r.get("Priority", ""))

        def row(cols):
            cells = []
            for n, c in cols:
                v = str(r.get(c, "")).strip()
                cells.append(f'<div class="tc{"" if v else " empty"}"><small>{n} laps</small><b>{H.escape(v) if v else "not tested"}</b></div>')
            return "".join(cells)
        pits = str(r.get("Pits", "")).strip()
        pr = str(r.get("Priority", "")).strip()
        head = f'<div class="mhead"><b>{H.escape(name)}</b>' + (f'<span class="rchip" style="--pc:{col}">{H.escape(pr)}</span>' if pr else "") + "</div>"
        pit = f'<div class="rfoot">🛞 Pits <b>{H.escape(pits)}</b></div>' if pits else ""
        cards.append(f'<div class="mcard" style="--pc:{col}">{head}<div class="tlabel">Tires</div><div class="tgrid">{row(plain)}</div>'
                     f'<div class="tlabel">Tires with fuel</div><div class="tgrid">{row(fuel)}</div>{pit}</div>')
    return '<div class="mapgrid">' + "".join(cards) + "</div>" if cards else ""


def tire_summary(df):
    """Run length -> the plans logged without and with fuel, with the maps they were tested on."""
    plain, fuel = tire_cols(df)
    rows = []
    for n in TIRE_LAPS:
        row = {"Laps": n}
        for label, cols in (("Without fuel", plain), ("With fuel", fuel)):
            col = dict(cols).get(n)
            seen = {}
            if col:
                for _, r in df.iterrows():
                    v = str(r.get(col, "")).strip()
                    if v:
                        seen.setdefault(v, []).append(str(r.get("Map", "")).strip())
            row[label] = "; ".join(f"{k} ({', '.join(m)})" for k, m in seen.items()) or "-"
        rows.append(row)
    return pd.DataFrame(rows)


def systems_table(part_cat, category):
    """Category -> the parts feeding it, straight from the app's own part list."""
    out = {}
    for p, c in part_cat.items():
        out.setdefault(c, []).append(p)
    rows = []
    for c in ["E", "H", "A", "R", "P"]:
        if c in out:
            rows.append({"System": category.get(c, c), "Parts": ", ".join(out[c])})
    return pd.DataFrame(rows)


def nitro_cards(*frames):
    """Cards that give Nitro Power or Nitro Charge, at every rarity the sheet lists."""
    rows = []
    for f in frames:
        if f is None or f.empty:
            continue
        have = [c for c in ("Nitro Power", "Nitro Charge") if c in f.columns]
        if not have:
            continue
        for _, r in f.iterrows():
            if any(str(r.get(c, "")).strip() for c in have):
                rows.append({"Name": r.get("Name", ""), "Type": r.get("Type", ""), "Rarity": r.get("Rarity", ""),
                             "Nitro Power": str(r.get("Nitro Power", "")).strip() or "-", "Nitro Charge": str(r.get("Nitro Charge", "")).strip() or "-",
                             "Uses": str(r.get("Use Count", "")).strip()})
    return pd.DataFrame(rows, columns=["Name", "Type", "Rarity", "Nitro Power", "Nitro Charge", "Uses"])


def notes_by_topic(grid):
    """Optional 'Ranked Basics' tab (Topic, Text) -> {topic lower: [text, ...]}."""
    out = {}
    for r in (grid or [])[1:]:
        if len(r) >= 2 and str(r[0]).strip() and str(r[1]).strip():
            out.setdefault(str(r[0]).strip().lower(), []).append(str(r[1]).strip())
    return out
