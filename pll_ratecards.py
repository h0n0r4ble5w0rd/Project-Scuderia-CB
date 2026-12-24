"""Card rating entry for admins (pure, no Streamlit): the table the Rate cards page edits, how a typed rating is read, and exactly which cells get written.

A rating lives in the Rating cell of a card's row in the Skills or Sponsors tab (one row per card and rarity). This module never writes anything itself:
  table()        every card row of both tabs, with the numbers that help to rate it
  read_rating()  one typed rating -> what it means (0-100) and what goes into the cell
  deck()         which cards to go through one by one for the chosen filters
  tap_choices()  the half-star buttons shown under each card
  autosave_due() when enough unsaved ratings have built up to save them without a click
  merge_edits()  keeps what the admin has typed so far while a table is filtered or redrawn
  plan()         pending edits -> ratings to set, ratings to clear, entries that cannot be read
  plan_writes()  those changes against the tab as it is right now -> the cells to write, and what was skipped and why

Typed ratings follow the same rules as the sheet itself (pll_logic.parse_rating): 4 or 3.5 are stars, 7/10 is out of 10, 85 or 85% or 85/100 is out of 100.
A rating is written as a number when it is a plain number, and as text otherwise, so the sheet can never turn 7/10 into a date.
"""
from __future__ import annotations

import pll_logic as L

KINDS = ("Skill", "Sponsor")
STAR_VALUES = ("0.5", "1", "1.5", "2", "2.5", "3", "3.5", "4", "4.5", "5")   # every one reads the same way the sheet reads it: 3.5 = 70/100
AUTOSAVE_EVERY = 5        # unsaved ratings that trigger a save by themselves (one batch write per tab, so the sheet is never hit once per card)
META = {"name", "rarity", "type", "use count", "rating"}
BAD_HINT = "Not a rating I can read. Use stars (4 or 3.5), out of 10 (7/10) or out of 100 (85)."
MAX_EFFECTS = 5


def _s(v) -> str:
    """A cell or typed value as clean text (None and NaN are empty)."""
    if v is None:
        return ""
    if isinstance(v, float) and v != v:
        return ""
    return str(v).strip()


def key_of(kind, name, rarity) -> str:
    return f"{kind}|{_s(name).lower()}|{_s(rarity)}"


def stars_text(score) -> str:
    """0-100 -> '3.5 stars' (to the nearest half star, never under half a star)."""
    h = max(0.5, round(float(score) / 10) / 2)
    return f"{h:g} star" + ("" if h == 1 else "s")


def effects_text(row) -> str:
    """The card's filled-in effect cells as one short line, so a card can be rated without opening the sheet."""
    parts = []
    for k, v in (row or {}).items():
        if _s(k).lower() in META or not _s(v):
            continue
        parts.append(f"{_s(k)} {_s(v)}")
    more = len(parts) - MAX_EFFECTS
    return "; ".join(parts[:MAX_EFFECTS]) + (f" (+{more} more)" if more > 0 else "")


def _r0(v):
    return None if v is None else int(round(v))


def table(skills, sponsors, scores=None) -> list[dict]:
    """One dict per card row, Skills first, in sheet order: key, Type, Card, Rarity, Effects, Auto, Counts as, Rating.
    Rating is the cell as it is now. Counts as is the score that applies to this rarity today (its own rating, or the card's first one).
    A card and rarity listed twice shows once, as in the score code."""
    out, seen = [], set()
    for kind, rows in (("Skill", skills), ("Sponsor", sponsors)):
        for r in rows or []:
            name, rar = _s(r.get("Name")), _s(r.get("Rarity"))
            if not name:
                continue
            k = key_of(kind, name, rar)
            if k in seen:
                continue
            seen.add(k)
            rec = (scores or {}).get((kind, name.lower(), rar)) or {}
            out.append({"key": k, "Type": kind, "Card": name, "Rarity": rar, "Effects": effects_text(r), "Auto": _r0(rec.get("Auto")),
                        "Counts as": _r0(rec.get("Manual")), "Rating": _s(r.get("Rating"))})
    return out


def _cell(t: str):
    """What to put in the cell: a plain number stays a number, anything else (7/10, 85%, stars) stays exactly the text typed."""
    try:
        v = float(t.replace(",", "."))
    except ValueError:
        return t
    return int(v) if v == int(v) else v


def read_rating(text) -> dict:
    """{'state': 'empty' | 'ok' | 'bad', 'score': 0-100 or None, 'cell': value to write or None, 'note': short text for the admin}."""
    t = _s(text)
    if not t:
        return {"state": "empty", "score": None, "cell": None, "note": ""}
    score = L.parse_rating(t)
    if score is None:
        return {"state": "bad", "score": None, "cell": None, "note": BAD_HINT}
    return {"state": "ok", "score": score, "cell": _cell(t), "note": f"{round(score, 1):g}/100, {stars_text(score)}"}


def same_rating(a, b) -> bool:
    """True when two cells say the same thing: the same text, or two readable ratings with the same score (4 and 80/100)."""
    a, b = _s(a), _s(b)
    if a == b:
        return True
    sa, sb = L.parse_rating(a), L.parse_rating(b)
    return sa is not None and sb is not None and abs(sa - sb) < 1e-9


def merge_edits(pending: dict, shown, edited: dict) -> dict:
    """pending {key: typed text}; shown = the table rows on screen; edited {key: text now in the editor}.
    A shown row whose text matches the sheet again drops out of pending, a different text is kept, rows that are not on screen stay as they were."""
    out = dict(pending)
    for r in shown:
        k = r["key"]
        if k not in edited:
            continue
        new = _s(edited[k])
        if same_rating(new, r["Rating"]):
            out.pop(k, None)
        else:
            out[k] = new
    return out


def plan(rows, pending: dict) -> dict:
    """Pending edits -> {'set': [...], 'clear': [...], 'bad': [...]} in table order. Every item: key, Type, Card, Rarity, Was, New, cell, score, note.
    An empty entry on a card that has a rating is a clear (listed apart, so it is never done by accident); on a blank card it is nothing."""
    sets, clears, bad = [], [], []
    for r in rows:
        k = r["key"]
        if k not in pending:
            continue
        text = _s(pending[k])
        rr = read_rating(text)
        item = {"key": k, "Type": r["Type"], "Card": r["Card"], "Rarity": r["Rarity"], "Was": r["Rating"], "New": text, "cell": rr["cell"], "score": rr["score"], "note": rr["note"]}
        if rr["state"] == "bad":
            bad.append(item)
        elif rr["state"] == "empty":
            if r["Rating"]:
                item["note"] = "rating removed"
                clears.append(item)
        elif not same_rating(r["Rating"], text):
            sets.append(item)
    return {"set": sets, "clear": clears, "bad": bad}


def plan_writes(grid, changes):
    """changes: plan items of ONE tab (set and clear). grid: that tab as read just now, header row first.
    Returns (updates, skipped): updates = [(row, column, value, item)] with 1-based sheet positions and value '' for a clear;
    skipped = [(item, why)]. A change is skipped when the card is no longer there, is listed twice, or the Rating cell no longer says what the admin saw."""
    grid = grid or []
    hdr = [_s(h).lower() for h in (grid[0] if grid else [])]
    if not all(h in hdr for h in ("name", "rarity", "rating")):
        return [], [(c, "the tab is missing its Name, Rarity or Rating column") for c in changes]
    cn, cr, cg = hdr.index("name"), hdr.index("rarity"), hdr.index("rating")
    at = lambda row, i: _s(row[i]) if i < len(row) else ""
    updates, skipped, claimed = [], [], set()
    for c in changes:
        hits = [i for i, row in enumerate(grid) if i > 0 and at(row, cn).lower() == _s(c["Card"]).lower() and at(row, cr) == _s(c["Rarity"])]
        if not hits:
            skipped.append((c, "the card is not in the sheet any more"))
        elif len(hits) > 1:
            skipped.append((c, "the card is listed more than once in the sheet"))
        elif hits[0] in claimed:
            skipped.append((c, "the same card was in this save twice"))
        else:
            now = at(grid[hits[0]], cg)
            if now != _s(c["Was"]):
                skipped.append((c, f"the sheet changed since this page loaded (it now says {now or 'nothing'})"))
                continue
            claimed.add(hits[0])
            updates.append((hits[0] + 1, cg + 1, "" if c["cell"] is None else c["cell"], c))
    return updates, skipped


def log_rows(applied, who, today):
    """Scan Log rows (Date, Team, Driver, Type, Name, Rarity, Action, Field, Value) for the ratings that were written."""
    out = []
    for _, _, value, c in applied:
        was = f" (was {c['Was']})" if _s(c["Was"]) else ""
        out.append([today, "admin", who, c["Type"], c["Card"], c["Rarity"], "rating cleared" if value == "" else "rating set", "Rating", (f"{value}" if value != "" else "") + was])
    return out


def deck(rows, kind="Both", show="Not rated yet", rarities=None, q="") -> list[str]:
    """The keys of the cards to rate one by one, in sheet order. kind: Both, Skills or Sponsors. show: Not rated yet, Rated or All.
    rarities: the rarities to keep (None = all; a rarity the app does not know is always kept). q: part of a card name."""
    q = _s(q).lower()
    keep = None if rarities is None else set(rarities)
    out = []
    for r in rows or []:
        if kind in ("Skills", "Sponsors") and r["Type"] != kind[:-1]:
            continue
        if keep is not None and r["Rarity"] in L.RARITY_ORDER and r["Rarity"] not in keep:
            continue
        if q and q not in r["Card"].lower():
            continue
        if (show == "Not rated yet" and r["Rating"]) or (show == "Rated" and not r["Rating"]):
            continue
        out.append(r["key"])
    return out


def tap_choices() -> list[tuple[str, str]]:
    """[(value to write, label on the button)] from half a star to five: 0.5 -> '½', 1.5 -> '1½', 3 -> '3'."""
    out = []
    for v in STAR_VALUES:
        f = float(v)
        out.append((v, ("½" if f < 1 else f"{int(f)}½") if f != int(f) else str(int(f))))
    return out


def autosave_due(n_unsaved: int, at: int = AUTOSAVE_EVERY) -> bool:
    """True once at least `at` ratings are waiting. After a failed save the page asks again only when `at` has been raised past the current count."""
    return int(n_unsaved or 0) >= max(1, int(at or AUTOSAVE_EVERY))
