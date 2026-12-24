"""Ranked rating (RR): read it from the game, keep the latest value per driver on the RR tab of PLLTrack, and how the composite uses it. No streamlit imports.

More RR is better, so the composite (where lower is better) is multiplied by (median RR / the driver's RR) ^ weight. A driver with no RR is left exactly as they were.
The same rule lives in the OVR tab's formulas (columns Q and U, the weight in M2 and the minimum number of drivers in M3); adjust() here is the same arithmetic."""
import datetime as dt
import re

TAB = "RR"
LOG_TAB = "RR log"
HEADER = ["Driver", "Current Team", "RR", "Updated", "Source", "Tier"]
LOG_HEADER = ["Time", "Driver", "RR", "Tier", "Source"]
SOURCES = ("sync", "profile", "macro")

TIERS = ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Master", "Grandmaster", "Champion", "Legend")
_TIER = "(" + "|".join(TIERS) + ")"
_BEFORE = re.compile(r"(?:" + _TIER + r"\w*\s*)?\b(\d{3,5})\s*RR\b", re.I)
_AFTER = re.compile(r"\bRR\s*[:\-]?\s*(\d{3,5})\b", re.I)

WEIGHT = 0.1       # the same weight the Vej result has in the composite
MIN_DRIVERS = 2    # fewer drivers than this with an RR and the median means nothing, so nobody is adjusted


def valid(v):
    """The RR as a whole number, or None when it is not a believable rating."""
    try:
        x = float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return int(round(x)) if 1 <= x <= 99999 else None


def clean_tier(t):
    t = str(t or "").strip().title()
    return t if t in TIERS else ""


def parse_text(text):
    """The ranked line of a profile page ('Gold 2110 RR') -> {'rr': 2110, 'tier': 'Gold'}, or None."""
    text = str(text or "")
    m = _BEFORE.search(text)
    if m and valid(m[2]):
        return {"rr": valid(m[2]), "tier": clean_tier(m[1])}
    m = _AFTER.search(text)
    if m and valid(m[1]):
        return {"rr": valid(m[1]), "tier": ""}
    return None


def label(entry):
    """'Gold 2110' or '2110', for showing."""
    if not entry or not entry.get("rr"):
        return ""
    return f"{entry['tier']} {entry['rr']}".strip() if entry.get("tier") else str(entry["rr"])


def read(rows):
    """The RR tab as read (header first) -> {driver: {'rr', 'date', 'source', 'tier', 'row'}}. Rows without a believable RR are left out."""
    out = {}
    for i, r in enumerate(rows or []):
        if i == 0 or not r or not str(r[0]).strip():
            continue
        r = list(r) + [""] * 6
        v = valid(r[2]) if str(r[2]).strip() else None
        if v:
            out[str(r[0]).strip()] = {"rr": v, "date": str(r[3]).strip(), "source": str(r[4]).strip(), "tier": clean_tier(r[5]), "row": i + 1}
    return out


def plan(rows, driver, rr, tier="", team="", source="sync", now=None):
    """What to write for one reading. rows = the RR tab as read (header first).
    -> {'update': {'row', 'values'} or None, 'append': [row] or None, 'log': [row] or None, 'note': one line}
    A reading equal to the one on record writes nothing. A new value is written over the old one and logged, so the history stays on the RR log tab."""
    v = valid(rr)
    if v is None:
        return {"update": None, "append": None, "log": None, "note": "No ranked rating was read."}
    now = now or dt.datetime.now(dt.timezone.utc)
    day, stamp = f"{now:%Y-%m-%d}", f"{now:%Y-%m-%d %H:%M}"
    tier = clean_tier(tier)
    row = next((i + 1 for i, r in enumerate(rows or []) if i and r and str(r[0]).strip().lower() == driver.strip().lower()), None)
    log = [stamp, driver, v, tier, source]
    if row is None:
        return {"update": None, "append": [driver, team, v, day, source, tier], "log": log, "note": f"Ranked RR {v} saved."}
    cur = (list(rows[row - 1]) + [""] * 6)[:6]
    if valid(cur[2]) == v:
        return {"update": None, "append": None, "log": None, "note": f"Ranked RR {v} was already on record."}
    return {"update": {"row": row, "values": [v, day, source, tier]}, "append": None, "log": log, "note": f"Ranked RR {v} saved."}


def median(values):
    xs = sorted(v for v in (valid(x) for x in values) if v)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def adjust(base, rr, med, weight=WEIGHT, drivers=None, minimum=MIN_DRIVERS):
    """The composite after RR: base x (median / rr) ^ weight. Lower is better, so a higher RR lowers it. Unchanged when the driver has no RR, when
    there is no composite, or when `drivers` (how many have an RR) is given and is below `minimum`."""
    v = valid(rr)
    if isinstance(base, bool) or not isinstance(base, (int, float)) or v is None or not med or (drivers is not None and drivers < minimum):
        return base
    return base * (med / v) ** weight
