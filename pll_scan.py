"""Reads a driver's public profile page on racing.mdesigns.dk and turns its recent races into cells for the PLLTrack tabs.
No streamlit imports. Everything read from the web is treated as untrusted text: only whole numbers in a sane range are ever written,
only into empty cells, and only on the driver's own row."""
import datetime as dt
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

import pll_rr as RR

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
    return {"races": uniq, "tier": int(tier[1]) if tier else None, "ranked": ranked[1].strip() if ranked else "", "rr": RR.parse_text(text),
            "season_pos": f"P{season[1]} of {season[2]}" if season else ""}


def fetch_profile(handle: str, timeout=15) -> str:
    h = (handle or "").strip().lstrip("@")
    if not HANDLE_OK.match(h):
        raise ValueError("The handle can only use letters, numbers, dots, dashes and underscores.")
    req = urllib.request.Request(BASE + urllib.parse.quote(h), headers={"User-Agent": "PLLAssistant/1.0 (alliance tracker, on request)"})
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


def ballast_applies(next_race, now):
    """The day a ballast reading taken from the garage page counts for. The garage shows the ballast the NEXT race will carry, so it counts for today while
    that race is still ahead (a reading taken before the Daily counts for the same day) and for tomorrow once it has gone. now = a UTC datetime.
    When the race time is missing or unreadable, the same rule as a hand-typed reading applies: it goes in tomorrow's column."""
    today = now.date()
    m = re.match(r"^\s*(\d{1,2}):(\d{2})", str((next_race or {}).get("time_utc") or ""))
    if m and int(m[1]) < 24 and int(m[2]) < 60 and (int(m[1]), int(m[2])) > (now.hour, now.minute):
        return today
    return today + dt.timedelta(days=1)


def plan_ballast(rows, driver, today, new=None, old=None, auto=False):
    """Cells to write on the Ballast tab. rows = the tab as read; new/old = (value, applies_on date) records.
    A new reading goes in the column of its applies_on date (the day after the day it was read). Later blank days up to tomorrow get the eased value,
    or 0 when there is no reading. Cells that hold something other than the old easing chain are never touched.
    auto=True (a reading taken from the game's garage page): the new cell is only written when it is blank, equals the value already, or holds the easing
    chain of the old reading. A number someone typed by hand is never replaced.
    Returns (writes, notes) with writes = [{row, col, value}]."""
    if not rows:
        return [], ["The Ballast tab could not be read."]
    r = _row_of(rows, driver)
    if r is None:
        return [], [f"{driver} is not on the Ballast tab."]
    cols = {_hdr_date(h): i + 1 for i, h in enumerate(rows[0]) if _hdr_date(h)}
    writes, notes = [], []
    cur = lambda c: (str(rows[r - 1][c - 1]).strip() if len(rows[r - 1]) >= c else "")
    if new:
        c = cols.get((new[1].month, new[1].day))
        if c is None:
            return [], [f"No {new[1].month}-{new[1].day} column on the Ballast tab yet."]
        have = cur(c)
        chain = old and (new[1] - old[1]).days >= 1 and _same(have, ease(old[0], (new[1] - old[1]).days))
        if auto and have != "" and not _same(have, new[0]) and not chain:
            notes.append("Left the number already typed in for that day.")
            new = None   # the rest of the chain follows the old reading
        elif not (auto and _same(have, new[0])):
            writes.append({"row": r, "col": c, "value": new[0]})
    rec = new or old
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


# ---- team pages: find every member handle under our teams (admin sync) ----
TEAM_SLUGS = {"Edge": "name-locked", "BMW": "smazash-mbw-racing", "Carbon": "carbon", "Ferrari": "scuderia-ferrari-hp", "Snow": "the-snow-show"}
TEAM_TAGS = {"Edge": "EDGE", "BMW": "BMW", "Carbon": "CRBN", "Ferrari": "SF26", "Snow": "SNOW"}
SLUG_OK = re.compile(r"^[a-z0-9\-]{1,60}$")
_SITE = "https://racing.mdesigns.dk"


def _get(path, timeout=15):
    req = urllib.request.Request(_SITE + path, headers={"User-Agent": "PLLAssistant/1.0 (alliance tracker, on request)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
        if r.status != 200:
            raise ValueError(f"The site answered {r.status}.")
        return r.read(3_000_000).decode("utf-8", "replace")


def find_team_slug(tag, get=_get):
    """The team page slug for an in-game tag such as SF26, from the site's team search. '' if not found."""
    import json
    t = re.sub(r"[^A-Za-z0-9]", "", tag or "")
    if not t:
        return ""
    try:
        teams = json.loads(get("/api/teams?q=" + urllib.parse.quote(t))).get("teams", [])
    except Exception:
        return ""
    for x in teams:
        if str(x.get("tag", "")).upper() == t.upper() and SLUG_OK.match(str(x.get("slug", ""))):
            return x["slug"]
    return ""


def parse_team_members(html):
    """[{handle, role, level}] from a team page. Principal and Engineer come from the member line; the rest are Drivers."""
    out = []
    for blk in re.findall(r"<li[^>]*tm-member[^>]*>(.*?)</li>", html or "", re.S):
        m = re.search(r'href="/racers/([A-Za-z0-9_.\-]{1,40})"', blk)
        if not m:
            continue
        txt = re.sub(r"<(style|svg|script).*?</\1>", " ", blk, flags=re.S)
        txt = re.sub(r"<[^>]+>", " ", txt)
        txt = re.sub(r"\s+", " ", txt)
        role = re.search(r"(Principal|Engineer)\s*Driver level", txt)
        lvl = re.search(r"Driver level\s*(\d{1,3})", txt)
        out.append({"handle": m[1], "role": role[1] if role else "Driver", "level": int(lvl[1]) if lvl else None})
    seen, uniq = set(), []
    for x in out:
        if x["handle"].lower() not in seen:
            seen.add(x["handle"].lower())
            uniq.append(x)
    return uniq


def fetch_team(team, get=_get):
    """(slug, members) for one of our teams. Tries the known slug, then the tag search."""
    for slug in [TEAM_SLUGS.get(team, ""), None]:
        if slug is None:
            slug = find_team_slug(TEAM_TAGS.get(team, ""), get)
        if slug and SLUG_OK.match(slug):
            try:
                mem = parse_team_members(get("/teams/" + slug))
            except Exception:
                mem = []
            if mem:
                return slug, mem
    return "", []


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def plan_handles(roster, found):
    """Match team-page members to roster drivers.
    roster = {driver: {team, handle}}, found = {team: [members]}. Returns rows:
    {team, driver, handle, status, role, level}. Status: Known (already saved), Fill (name matches), Guess (only one left on each side),
    Not in roster (member with no driver), No match (driver with no member). Only Fill rows are safe to write without a look."""
    rows = []
    for team, mem in found.items():
        drivers = [d for d, v in roster.items() if v.get("team") == team]
        left = {m["handle"].lower(): m for m in mem}
        todo = []
        for d in drivers:
            h = (roster[d].get("handle") or "").lstrip("@")
            if h and h.lower() in left:
                m = left.pop(h.lower())
                rows.append(dict(team=team, driver=d, handle=m["handle"], status="Known", role=m["role"], level=m["level"]))
            else:
                todo.append(d)
        todo2 = []
        for d in todo:
            n = _norm(d)
            c = [m for m in left.values() if n and len(n) >= 3 and (n in _norm(m["handle"]) or _norm(m["handle"]) in n)] if n else []
            if len(c) == 1 and not (roster[d].get("handle") or "").strip():
                m = left.pop(c[0]["handle"].lower())
                rows.append(dict(team=team, driver=d, handle=m["handle"], status="Fill", role=m["role"], level=m["level"]))
            else:
                todo2.append(d)
        if len(todo2) == 1 and len(left) == 1 and not (roster[todo2[0]].get("handle") or "").strip():
            m = left.popitem()[1]
            rows.append(dict(team=team, driver=todo2[0], handle=m["handle"], status="Guess", role=m["role"], level=m["level"]))
            todo2 = []
        for d in todo2:
            rows.append(dict(team=team, driver=d, handle=(roster[d].get("handle") or ""), status="No match", role="", level=None))
        for m in left.values():
            rows.append(dict(team=team, driver="", handle=m["handle"], status="Not in roster", role=m["role"], level=m["level"]))
    return rows


def _clean(h):
    return (h or "").strip().lstrip("@").lower()


def _alike(old, new, driver):
    """True when a new handle plainly belongs to the same person: it holds the driver's name, or shares a long start/end with the old handle."""
    o, n, d = _norm(old), _norm(new), _norm(driver)
    if d and len(d) >= 3 and (d in n or n in d):
        return True
    if len(o) >= 4 and len(n) >= 4 and (o in n or n in o):
        return True
    return len(o) >= 5 and len(n) >= 5 and (o[:5] == n[:5] or o[-5:] == n[-5:])


def plan_renames(roster, found):
    """Drivers whose saved handle is no longer on their team page, matched to a team member nobody has saved.
    roster = {driver: {team, handle}}, found = {team: [members]} (every team read must have come back, else its drivers are skipped).
    Rows: {team, driver, old, new, status, why}. Status: Rename (name or handle clearly alike, safe to apply),
    Suggest (only one left on each side, needs a tick), Unresolved (gone from the page, nothing fits), Moved (saved handle is on another team's page)."""
    every = {_clean(m["handle"]): t for t, mem in found.items() for m in mem}
    saved = {_clean(v.get("handle")) for v in roster.values() if v.get("handle")}
    rows = []
    for team, mem in found.items():
        here = {_clean(m["handle"]) for m in mem}
        spare = [m for m in mem if _clean(m["handle"]) not in saved]
        lost = [d for d, v in roster.items() if v.get("team") == team and _clean(v.get("handle")) and _clean(v.get("handle")) not in here]
        todo = []
        for d in lost:
            old = _clean(roster[d]["handle"])
            if old in every:
                rows.append(dict(team=team, driver=d, old=roster[d]["handle"].lstrip("@"), new=every[old], status="Moved",
                                 why=f"The saved handle is on the {every[old]} page now."))
                continue
            c = [m for m in spare if _alike(old, m["handle"], d)]
            if len(c) == 1:
                m = c[0]
                spare.remove(m)
                rows.append(dict(team=team, driver=d, old=roster[d]["handle"].lstrip("@"), new=m["handle"], status="Rename",
                                 why="The new handle holds the driver's name or the old handle."))
            else:
                todo.append(d)
        if len(todo) == 1 and len(spare) == 1:
            d, m = todo[0], spare[0]
            rows.append(dict(team=team, driver=d, old=roster[d]["handle"].lstrip("@"), new=m["handle"], status="Suggest",
                             why="The only driver and the only member left on this team. Names do not match, so tick to accept."))
        else:
            for d in todo:
                rows.append(dict(team=team, driver=d, old=roster[d]["handle"].lstrip("@"), new="", status="Unresolved",
                                 why="Not on the team page and no member fits."))
    return rows


def rename_cells(rows, col, old, new, first_row=1):
    """Cell updates [(row_number, new_value)] for every row whose column `col` (0-based) holds the old handle (any case, with or without @).
    first_row is the sheet row number of rows[0]. Cells that already hold the new handle are left alone."""
    o = _clean(old)
    out = []
    for i, r in enumerate(rows):
        if len(r) > col and _clean(r[col]) == o and o != _clean(new):
            out.append((first_row + i, new))
    return out


def redirect_target(handle, timeout=15):
    """The handle the game redirects an old profile URL to, or '' when it does not redirect (or the page is gone)."""
    h = (handle or "").strip().lstrip("@")
    if not HANDLE_OK.match(h):
        return ""
    req = urllib.request.Request(_SITE + "/racers/" + urllib.parse.quote(h), headers={"User-Agent": "PLLAssistant/1.0 (alliance tracker, on request)"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https host
            m = re.match(r"^/racers/([A-Za-z0-9_.\-]{1,40})/?$", urllib.parse.urlparse(r.geturl()).path)
    except Exception:
        return ""
    return m[1] if m and m[1].lower() != h.lower() else ""


def with_redirects(rows, redirect=redirect_target):
    """Upgrade Suggest/Unresolved rows: when the old profile URL redirects to another handle, that is the renamed account (status Rename)."""
    out = []
    for r in rows:
        if r["status"] in ("Suggest", "Unresolved"):
            t = redirect(r["old"])
            if t:
                r = dict(r, new=t, status="Rename", why="The game redirects the old profile to the new handle.")
        out.append(r)
    return out
