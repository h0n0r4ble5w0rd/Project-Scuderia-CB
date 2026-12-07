"""Reads one racer's build out of a race recording, instead of showing it as a block of text. No streamlit imports.
The game's exact field names are not fixed here, so this is tolerant: it looks at every value in the racer's data, however deep, and recognises
car parts (Engine, Handling, Aero, Reliability groups), pit attributes, driver attributes and cards by name. Anything it cannot place is kept as "Unread"."""
import re

GROUPS = {
    "Engine": ["Engine", "Compressor", "Launch Map", "Injectors", "Variable Intake"],
    "Handling": ["Handling", "Anti-Roll", "Brake Discs", "Steering Rack", "Ride Height"],
    "Aero": ["Aerodynamics", "Dynamic Wing", "Diffuser", "Bodywork", "Front Wing"],
    "Reliability": ["Reliability", "Impact", "Chassis", "Cooling", "ECU"],
    "Pit": ["Tyre", "Fuel", "Mechanic", "Composure"],
}
DRIVER = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
ALIAS = {  # normalised key -> (group, name)
    "aero": ("Aero", "Aerodynamics"), "aerodynamic": ("Aero", "Aerodynamics"), "turbo": ("Engine", "Compressor"), "supercharger": ("Engine", "Compressor"),
    "launch": ("Engine", "Launch Map"), "intake": ("Engine", "Variable Intake"), "antiroll": ("Handling", "Anti-Roll"), "antirollbar": ("Handling", "Anti-Roll"),
    "arb": ("Handling", "Anti-Roll"), "brakes": ("Handling", "Brake Discs"), "brake": ("Handling", "Brake Discs"), "brakediscs": ("Handling", "Brake Discs"),
    "steering": ("Handling", "Steering Rack"), "wing": ("Aero", "Dynamic Wing"), "floor": ("Aero", "Diffuser"), "body": ("Aero", "Bodywork"),
    "tyregun": ("Pit", "Tyre"), "fuelrig": ("Pit", "Fuel"), "mechanics": ("Pit", "Mechanic"), "calm": ("Pit", "Composure"),
    "tire": ("Pit", "Tyre"), "tires": ("Pit", "Tyre"), "tyres": ("Pit", "Tyre"), "pitcrew": ("Pit", "Mechanic"), "crew": ("Pit", "Mechanic"),
}
for _g, _ps in GROUPS.items():
    for _p in _ps:
        ALIAS.setdefault(re.sub(r"[^a-z0-9]", "", _p.lower()), (_g, _p))
DALIAS = {"pace": "Pace", "focus": "Focus", "control": "Control", "craft": "Craft", "racecraft": "Craft", "intel": "Intel", "intellect": "Intel",
          "intelligence": "Intel", "nerve": "Nerve", "nerves": "Nerve"}
NAME_KEYS = ("part", "name", "key", "id", "stat", "label", "attr", "attribute")
VAL_KEYS = ("level", "lvl", "lv", "value", "val", "rating", "points")
TYRE_CODES = {0: "Soft", 2: "Hard", 3: "Intermediate", 4: "Wet"}   # the game's tyre codes
SKIP = {"banner", "country", "avatar", "icon", "color", "colour", "flag"}


def _n(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v if v == v else None
    if isinstance(v, str) and re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", v):
        f = float(v)
        return int(f) if f == int(f) else f
    return None


def _walk(x, path, leaves, depth=0):
    """Every (path, value) leaf. A list of {name, level} objects becomes name -> level leaves."""
    if depth > 6:
        return
    if isinstance(x, dict):
        for k, v in x.items():
            if _n(k) in SKIP:
                continue
            _walk(v, path + [str(k)], leaves, depth + 1)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            if isinstance(v, dict):
                nk = next((k for k in v if _n(k) in NAME_KEYS and isinstance(v[k], str)), None)
                vk = next((k for k in v if _n(k) in VAL_KEYS and _num(v[k]) is not None), None)
                if nk and vk:
                    leaves.append((path + [v[nk]], v[vk]))
                    continue
            _walk(v, path + [str(i)], leaves, depth + 1)
    else:
        leaves.append((path, x))


def parse(raw):
    """-> {"Engine": {part: level}, "Handling": {...}, "Aero": {...}, "Reliability": {...}, "Pit": {...}, "Driver": {stat: value},
    "Cards": [names], "Tyre plan": [text], "Unread": {path: value}}"""
    out = {g: {} for g in GROUPS}
    out.update({"Driver": {}, "Cards": [], "Tyre plan": [], "Unread": {}})
    leaves = []
    _walk(raw if isinstance(raw, (dict, list)) else {}, [], leaves)
    for path, v in leaves:
        toks = [_n(t) for t in path]
        last = toks[-1] if toks else ""
        in_card = any(t.startswith(("card", "skill", "sponsor", "hand", "deal")) for t in toks[:-1]) or last.startswith(("card", "skill", "sponsor"))
        num = _num(v)
        in_driver = any(t in ("driver", "stats", "attributes", "attrs", "skills", "driverstats") for t in toks[:-1])
        if num is not None and last in ALIAS and not (in_driver and last in DALIAS and last not in ("engine",)) and last not in DALIAS:
            g, p = ALIAS[last]
            out[g][p] = num
        elif num is not None and last in DALIAS:
            out["Driver"][DALIAS[last]] = num
        elif isinstance(v, str) and last in ("name", "title", "card", "skill", "sponsor", "label") and in_card and v.strip():
            out["Cards"].append(v.strip())
        elif isinstance(v, str) and any(t in ("tyre", "tyres", "tire", "tires", "compound", "stint", "stints", "plan") for t in toks) and v.strip() and num is None:
            out["Tyre plan"].append(v.strip())
        elif num is not None and any(t in ("tyres", "tires", "stints", "compound") for t in toks[:-1] + ([last] if last in ("tyres", "tires") else [])):
            out["Tyre plan"].append(TYRE_CODES.get(int(num), f"Code {num:g}"))
        elif isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v).strip() != "":
            out["Unread"][".".join(str(t) for t in path)] = v
    out["Cards"] = list(dict.fromkeys(out["Cards"]))
    return out


def total(parsed, group):
    """Sum of the part levels in one group (None when none were read). Levels above 10 count as they are, like dev levels."""
    vals = list((parsed.get(group) or {}).values())
    return sum(vals) if vals else None


def line(parsed, group):
    """One readable line: 'Engine 8 · Compressor 7 · ...' in the sheet's part order."""
    d = parsed.get(group) or {}
    order = GROUPS.get(group) or DRIVER
    items = [(p, d[p]) for p in order if p in d] + [(p, v) for p, v in d.items() if p not in order]
    return " · ".join(f"{p} {v:g}" if isinstance(v, (int, float)) else f"{p} {v}" for p, v in items)


def table(builds):
    """builds = [(name, parsed)] -> {"car": rows, "pit": rows, "driver": rows} for display: one row per racer, one column per part, plus totals."""
    car, pit, drv = [], [], []
    for n, b in builds:
        row = {"Racer": n}
        for g in ("Engine", "Handling", "Aero", "Reliability"):
            for p in GROUPS[g]:
                if p in b[g]:
                    row[p] = b[g][p]
            t = total(b, g)
            if t is not None:
                row[f"{g} total"] = t
        car.append(row)
        pit.append({"Racer": n, **{p: b["Pit"].get(p) for p in GROUPS["Pit"]}, "Tyre plan": ", ".join(b["Tyre plan"])})
        drv.append({"Racer": n, **{s: b["Driver"].get(s) for s in DRIVER}})
    return {"car": car, "pit": pit, "driver": drv}


def combined(builds, seen=(), parts=False):
    """builds = [(name, parsed)] -> one row per racer with the car, pit crew and driver read together.
    Car areas show their totals (every part too when parts=True). seen = names whose own exact setup was recorded; the rest are read from what the game shows everyone."""
    rows = []
    for n, b in builds:
        row = {"Racer": n, "Setup": "Own recording" if n in seen else "Public data"}
        tots = []
        for g in ("Engine", "Handling", "Aero", "Reliability"):
            t = total(b, g)
            row[g] = t
            if t is not None:
                tots.append(t)
            if parts:
                for p in GROUPS[g]:
                    if p in b[g]:
                        row[f"{g} · {p}"] = b[g][p]
        row["Car total"] = sum(tots) if tots else None
        for p in GROUPS["Pit"]:
            row[f"Pit · {p}"] = b["Pit"].get(p)
        for s_ in DRIVER:
            row[f"Driver · {s_}"] = b["Driver"].get(s_)
        row["Tyres"] = ", ".join(b["Tyre plan"])
        row["Cards"] = len(b["Cards"]) or None
        rows.append(row)
    cols = list(dict.fromkeys(c for r in rows for c in r))
    cols = [c for c in cols if c in ("Racer", "Setup") or any(r.get(c) not in (None, "") for r in rows)]   # only what was read
    return [{c: r.get(c) for c in cols} for r in rows]
