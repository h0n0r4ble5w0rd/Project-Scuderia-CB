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
