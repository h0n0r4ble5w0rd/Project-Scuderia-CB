"""Reads a driver's public profile page on racing.mdesigns.dk and turns its recent races into cells for the PLLTrack tabs.
No streamlit imports. Everything read from the web is treated as untrusted text: only whole numbers in a sane range are ever written,
only into empty cells, and only on the driver's own row."""
import datetime as dt
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

BASE = "https://racing.mdesigns.dk/racers/"
HANDLE_OK = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
FINISH = re.compile(r"^(?:P\s*(\d{1,4})|(DNF))$", re.I)
MAX_PLACE = 5000


class _Cells(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.cur, self.cell, self.text, self.skip = [], None, None, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag == "tr":
            self.cur = []
        elif tag in ("td", "th") and self.cur is not None:
            self.cell = []
        elif tag in ("br", "p", "div", "li", "h1", "h2", "h3", "span"):
            self.text.append(" | " if tag == "span" else "\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag in ("td", "th") and self.cell is not None and self.cur is not None:
            self.cur.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.cur is not None:
            if self.cur:
                self.rows.append(self.cur)
            self.cur = None

    def handle_data(self, data):
        if self.skip:
            return
        if self.cell is not None:
            self.cell.append(data)
        self.text.append(data)


def _race_from_cells(cells):
    """[race name, date, finish, gap, points] in any column order -> dict, or None."""
    date = fin = None
    for c in cells:
        m = DATE.search(c)
        if m and not date:
            date = dt.date(int(m[1]), int(m[2]), int(m[3])) if 1 <= int(m[2]) <= 12 and 1 <= int(m[3]) <= 31 else None
        f = FINISH.match(c.strip())
        if f and not fin:
            fin = f[2].upper() if f[2] else int(f[1])
    name = next((c for c in cells if re.search(r"[A-Za-z]", c) and not FINISH.match(c.strip()) and not DATE.search(c)), "")
    if not (date and fin is not None and name):
        return None
    return {"race": name.strip(), "date": date, "finish": fin}


def parse_profile(html: str) -> dict:
    """Pull the recent races, league tier and ranked line out of a profile page (table rows first, flattened text as a backup)."""
    p = _Cells()
    try:
        p.feed(html or "")
    except Exception:
        pass
    text = "".join(p.text)
    races = [r for r in (_race_from_cells(c) for c in p.rows) if r]
    if not races:  # backup: "Daily Race #177 | 2026-12-04 | P24 | +3.44s | 420"
        for m in re.finditer(r"((?:[A-Z][A-Za-z0-9.'\-]*\s+){0,5}?Race\s*#\d+)\s*[|\s]*(\d{4}-\d{2}-\d{2})\s*[|\s]*(P\s*\d{1,4}|DNF)", text):
            r = _race_from_cells([m[1], m[2], m[3].replace(" ", "")])
            if r:
                races.append(r)
    seen, uniq = set(), []
    for r in races:
        k = (r["race"], r["date"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    tier = re.search(r"TIER\s*(\d{1,2})", text, re.I)
    ranked = re.search(r"((?:Bronze|Silver|Gold|Platinum|Diamond|Master|Legend)\w*\s*\d{3,5})\s*RR", text, re.I)
    season = re.search(r"Season\s*\d+\s*[·|]\s*P\s*(\d+)\s*of\s*(\d+)", text, re.I)
    return {"races": uniq, "tier": int(tier[1]) if tier else None, "ranked": ranked[1].strip() if ranked else "",
            "season_pos": f"P{season[1]} of {season[2]}" if season else ""}


def fetch_profile(handle: str, timeout=15) -> str:
    h = (handle or "").strip().lstrip("@")
    if not HANDLE_OK.match(h):
        raise ValueError("The handle can only use letters, numbers, dots, dashes and underscores.")
    req = urllib.request.Request(BASE + urllib.parse.quote(h), headers={"User-Agent": "PLLAssistant/1.0 (league tracker, on request)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        if r.status != 200:
            raise ValueError(f"The site answered {r.status}.")
        return r.read(2_000_000).decode("utf-8", "replace")


def classify(race: str) -> str:
    n = race.lower()
    if "vej" in n:
        return "Vej"
    if "daily" in n:
        return "Daily"
    if "ladder" in n:
        return "Ladder"
    return "other"


def _hdr_date(h):
    m = re.match(r"^\s*(\d{1,2})[-/](\d{1,2})\s*$", str(h))
    return (int(m[1]), int(m[2])) if m else None


def _same(cur, val) -> bool:
    try:
        return float(str(cur).replace(",", ".")) == float(val)
    except (TypeError, ValueError):
        return str(cur).strip().upper() == str(val).strip().upper()


def plan_updates(driver, prof, grids, today=None, max_age_days=45):
    """grids = {"Daily": rows, "Vej": rows, "Ladder": rows} (list of lists as read from the tab).
    Returns (writes, notes). A write is {tab, row, col, value, kind, date}; rows and columns are 1-based sheet positions.
    Empty cells are filled and cells that differ from the game are corrected (the game is the source of truth)."""
    today = today or dt.date.today()
    writes, notes = [], []
    for race in prof["races"]:
        kind = classify(race["race"])
        if kind == "other":
            notes.append(f"Not used (unknown race type): {race['race']} on {race['date']}")
            continue
        if not (0 <= (today - race["date"]).days <= max_age_days):
            continue
        rows = grids.get(kind) or []
        if not rows:
            notes.append(f"The {kind} tab could not be read.")
            continue
        cols = {_hdr_date(h): i + 1 for i, h in enumerate(rows[0]) if _hdr_date(h)}
        col = cols.get((race["date"].month, race["date"].day))
        r = next((i + 1 for i, row in enumerate(rows) if i > 0 and row and str(row[0]).strip().lower() == driver.strip().lower()), None)
        if r is None:
            notes.append(f"{driver} is not on the {kind} tab.")
            continue
        if col is None:
            notes.append(f"No {race['date'].month}-{race['date'].day} column on {kind} yet.")
            continue
        val = race["finish"]
        if isinstance(val, int) and not (1 <= val <= MAX_PLACE):
            notes.append(f"Ignored an odd placement ({val}) for {race['race']}.")
            continue
        cur = str(rows[r - 1][col - 1]).strip() if len(rows[r - 1]) >= col else ""
        if cur == "" or not _same(cur, val):  # the game is the source of truth: fill blanks and correct values that differ
            writes.append({"tab": kind, "row": r, "col": col, "value": val, "kind": kind, "date": race["date"], "race": race["race"],
                           "old": cur if cur != "" else None})
    seen = {}
    for w in writes:  # two races of one type on one day: keep the first, say so
        k = (w["tab"], w["row"], w["col"])
        if k in seen:
            notes.append(f"Two {w['kind']} races on {w['date']}; kept {seen[k]['race']}.")
        else:
            seen[k] = w
    writes = list(seen.values())
    if prof.get("tier"):  # ladder league tier
        lad = grids.get("Ladder") or []
        if lad:
            tc = next((i + 1 for i, h in enumerate(lad[0]) if str(h).lower().startswith("league")), None)
            r = next((i + 1 for i, row in enumerate(lad) if i > 0 and row and str(row[0]).strip().lower() == driver.strip().lower()), None)
            if tc and r:
                cur = str(lad[r - 1][tc - 1]).strip() if len(lad[r - 1]) >= tc else ""
                if cur != str(prof["tier"]):
                    writes.append({"tab": "Ladder", "row": r, "col": tc, "value": int(prof["tier"]), "kind": "tier", "date": today, "race": "League tier"})
    return writes, notes


# ---------------------------------------------------------------- ballast
EASE_DAYS = 5


def ease(v, k, days=EASE_DAYS):
    """Ballast k days after a reading of v: it eases off in equal steps and is back to 0 after `days` days. A reading of 0 stays 0."""
    if not v or v <= 0 or k >= days:
        return 0
    return round(v * (1 - k / days), 2)


def _row_of(rows, driver):
    return next((i + 1 for i, row in enumerate(rows) if i > 0 and row and str(row[0]).strip().lower() == driver.strip().lower()), None)


def plan_ballast(rows, driver, today, new=None, old=None):
    """Cells to write on the Ballast tab. rows = the tab as read; new/old = (value, applies_on date) records.
    A new reading goes in the column of its applies_on date (the day after the day it was read). Later blank days up to tomorrow get the eased value,
    or 0 when there is no reading. Cells that hold something other than the old easing chain are never touched.
    Returns (writes, notes) with writes = [{row, col, value}]."""
    if not rows:
        return [], ["The Ballast tab could not be read."]
    r = _row_of(rows, driver)
    if r is None:
        return [], [f"{driver} is not on the Ballast tab."]
    cols = {_hdr_date(h): i + 1 for i, h in enumerate(rows[0]) if _hdr_date(h)}
    rec = new or old
    writes, notes = [], []
    cur = lambda c: (str(rows[r - 1][c - 1]).strip() if len(rows[r - 1]) >= c else "")
    if new:
        c = cols.get((new[1].month, new[1].day))
        if c is None:
            return [], [f"No {new[1].month}-{new[1].day} column on the Ballast tab yet."]
        writes.append({"row": r, "col": c, "value": new[0]})
    end = today + dt.timedelta(days=1)
    for (m, d_), c in sorted(cols.items(), key=lambda kv: kv[1]):
        try:
            x = dt.date(end.year if (m, d_) <= (end.month, end.day) else end.year - 1, m, d_)
        except ValueError:
            continue
        if x > end or (end - x).days > 60 or any(w["col"] == c for w in writes):
            continue
        k = (x - rec[1]).days if rec else None
        target = ease(rec[0], k) if (rec and k is not None and k >= 1) else (None if (rec and k is not None and k < 1) else 0)
        if target is None:  # before the reading's own day: leave it
            continue
        now = cur(c)
        was_chain = old and (x - old[1]).days >= 1 and now not in ("",) and _same(now, ease(old[0], (x - old[1]).days))
        if now == "" or (new and was_chain):
            if now == "" or not _same(now, target):
                writes.append({"row": r, "col": c, "value": target})
    return writes, notes
