"""Who a game account is: the player's handle and the team they are in, read from the game's own pages. No streamlit imports.
Any player can be read, whether or not their team is one of ours. Nothing here creates a team; a team is only text (its name and tag)
copied from the game so a page can say where the player races.
The signed-in page header holds the handle (the @name at the top right) and a Teams link that points at the player's own team page
(/teams/<slug>), or at plain /teams when they have no team. The team page's heading reads 'Team name [TAG]' and lists its members."""
import re

import pll_scan as SC

SLUG = re.compile(r"^[a-z0-9][a-z0-9\-]{1,60}$")
HANDLE = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")


def _text(h):
    h = re.sub(r"<(script|style|svg).*?</\1>", " ", h or "", flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).replace("&amp;", "&").strip()


def parse_header(html):
    """The signed-in page header -> {"handle": str, "slug": str}; each is "" when the page does not show it."""
    h = re.search(r'class="hud-handle[^"]*"[^>]*>\s*@?\s*(?:<!--\s*-->)?\s*([A-Za-z0-9_.\-]{1,40})\s*<', html or "")
    s = re.search(r'<nav class="nav"[^>]*>.*?<a href="/teams/([a-z0-9\-]{2,61})"', html or "", re.S) or re.search(r'href="/teams/([a-z0-9\-]{2,61})"[^>]*>\s*Teams\s*<', html or "")
    slug = s.group(1) if s and SLUG.match(s.group(1)) else ""
    return {"handle": h.group(1) if h else "", "slug": slug}


def parse_team(html, handle=""):
    """A team page -> {"name", "tag", "role"}. role is the player's own role on that team ("Principal", "Engineer" or "Driver") when their handle is listed."""
    m = re.search(r'<h1[^>]*tm-name[^>]*>(.*?)</h1>', html or "", re.S)
    title = _text(m.group(1)) if m else ""
    t = re.match(r"^(.*?)\s*\[([^\]]{1,12})\]\s*$", title)
    name, tag = (t.group(1).strip(), t.group(2).strip()) if t else (title, "")
    role = ""
    for mem in SC.parse_team_members(html):
        if handle and mem["handle"].lower() == handle.lower():
            role = mem["role"]
    return {"name": name[:60], "tag": tag[:12], "role": role}


def ours(slug, tag=""):
    """Which of our five teams a game team is, by its page address or its tag; "" for any other team."""
    for team, s in SC.TEAM_SLUGS.items():
        if slug and s == slug:
            return team
    for team, tg in SC.TEAM_TAGS.items():
        if tag and tg.lower() == tag.lower():
            return team
    return ""


def read(garage_html, team_html="", handle=""):
    """-> {"handle", "name", "slug", "team", "tag", "role", "league_team"}.
    name is the handle (the game shows no other name); team and tag are the game's own text; league_team is one of our five teams or ""."""
    hd = parse_header(garage_html)
    h = handle if HANDLE.match(handle or "") else hd["handle"]
    tm = parse_team(team_html, h) if team_html else {"name": "", "tag": "", "role": ""}
    return {"handle": h, "name": h, "slug": hd["slug"], "team": tm["name"], "tag": tm["tag"], "role": tm["role"], "league_team": ours(hd["slug"], tm["tag"])}


def tracked_page(handle, taken):
    """The tab name for a player outside the roster. taken = names already used by roster drivers or existing tabs, so a player whose
    handle equals a roster driver's name can never overwrite that driver's page."""
    h = "".join(c for c in str(handle) if c not in "[]:*?/\\")[:80].strip() or "Player"
    low = {str(x).lower() for x in taken}
    return h if h.lower() not in low else f"{h} (game)"


_LEET = str.maketrans("013457", "oieast")
INDEPENDENT = "Independent"   # the plain label a tracked player carries in the Driver tab. It is not a team: nothing is created for it.


def short_name(handle, taken=()):
    """A short readable nickname made from a game handle: digits read back as letters (0 o, 1 i, 3 e, 4 a, 5 s, 7 t), letters only,
    the first 8, capitalised. 'H0n0r4ble5w0rd' -> 'Honorabl', 'Pr3cis1esleut3l' -> 'Precisie'. A nickname already in `taken` (any capitals)
    gets more of the handle, then a number, so two players never share one. The real handle is always kept next to it for matching."""
    base = re.sub(r"[^a-z]", "", str(handle or "").lower().lstrip("@").translate(_LEET))
    if not base:
        base = "player"
    used = {str(x).strip().lower() for x in taken}
    for n in range(min(8, len(base)), len(base) + 1):
        c = base[:n]
        if c.lower() not in used:
            return c.capitalize()
    k = 2
    while f"{base[:8]}{k}".lower() in used:
        k += 1
    return f"{base[:8].capitalize()}{k}"


def register_plan(handle, nickname, roster, handles, owner_rows):
    """What it takes for a tracked player to count as a driver of the login that linked them. Pure; the app does the writing.
    roster = driver names already in the Driver tab, handles = {driver: handle} from Settings, owner_rows = that login's Accounts rows (dicts).
    -> {"add_driver": bool, "add_handle": bool, "add_claim": bool, "credential": str, "skip": reason or ""}."""
    h = str(handle or "").strip().lstrip("@").lower()
    for drv, hh in (handles or {}).items():
        if h and str(hh or "").strip().lstrip("@").lower() == h:
            have = drv in roster
            claimed = any(str(x.get("Driver", "")).strip().lower() == drv.lower() and str(x.get("Status", "")).strip().lower() == "active" for x in owner_rows)
            return {"add_driver": not have, "add_handle": False, "add_claim": bool(owner_rows) and not claimed, "credential": owner_rows[0]["Credential"] if owner_rows else "",
                    "driver": drv, "skip": ""}
    if not h:
        return {"add_driver": False, "add_handle": False, "add_claim": False, "credential": "", "driver": "", "skip": "no handle"}
    return {"add_driver": True, "add_handle": True, "add_claim": bool(owner_rows), "credential": owner_rows[0]["Credential"] if owner_rows else "",
            "driver": nickname, "skip": ""}
