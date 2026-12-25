"""Team perks, read from the game's team page. No streamlit and no gspread.
A team's own members see a perk list on the team page (name, level, effects); a guest sees none. The game ships that list inside the page's data,
so it is read from the page a synced member already opens (/teams/<slug>). plan_rows() turns it into the edits for the PLLStats tab "Team Perks"
(Team | Perk | Level | Effect): rows that exist are updated, new perks are added, nothing is ever removed (a perk cannot be sold)."""
import json
import re

HEADER = ["Team", "Perk", "Level", "Effect"]

# key -> (name, effect with the parameters of the current level)
CATALOG = {
    "name-plate": ("Name plate", "Team tag in the race overlay"),
    "team-livery": ("Team livery", "Team colours unlocked in the garage"),
    "chat-emotes": ("Emote pack", "Extra chat emotes"),
    "team-trail": ("Team trail", "Team colours in the car's trail"),
    "sponsorship": ("Sponsorship deal", "Race coins +{pct}%"),
    "talent-academy": ("Talent academy", "Driver XP +{pct}%"),
    "race-engineers": ("Race engineers", "Race-day form swing -{pct}%"),
    "aero-department": ("Aero department", "Dirty-air loss -{pct}%, tow grip +{tow}%"),
    "pit-wall": ("Pit wall", "Crew +{n} on every pit stop"),
}

_MARK = '\\"perks\\":{\\"enabled\\"'                                       # the page's data is a string with escaped quotes
_JOIN = re.compile(r'"\]\)</script><script>self\.__next_f\.push\(\[1,"')   # where the page's data is split into chunks
_ESC = re.compile(r'\\(["\\/])')


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def describe(key, params):
    """(name, effect) of a perk at its current level. A perk this code does not know keeps its key as a name and has no effect text."""
    name, tpl = CATALOG.get(key, (str(key).replace("-", " ").capitalize(), ""))
    try:
        return name, tpl.format(**{k: v for k, v in (params or {}).items()})
    except (KeyError, IndexError, ValueError):
        return name, ""


def parse_team_perks(html):
    """A team page's HTML -> {"coins": int or None, "perks": [{"key", "name", "lane", "level", "max", "effect", "next_cost"}]} in the game's order,
    or None when the page shows no perk list (a guest view, no team, or the page changed)."""
    s = html or ""
    i = s.find(_MARK)
    if i < 0:
        return None
    j = s.find("{", i + len('\\"perks\\":'))
    chunk = _ESC.sub(r"\1", _JOIN.sub("", s[j:j + 60000]))
    try:
        obj, _ = json.JSONDecoder().raw_decode(chunk)
    except ValueError:
        return None
    if not isinstance(obj, dict) or obj.get("enabled") is not True or not isinstance(obj.get("perks"), list):
        return None
    out = []
    for p in obj["perks"]:
        if not isinstance(p, dict) or not p.get("key"):
            continue
        name, effect = describe(str(p["key"]), p.get("nowParams") if isinstance(p.get("nowParams"), dict) else {})
        out.append({"key": str(p["key"]), "name": name, "lane": str(p.get("lane") or ""), "level": max(_int(p.get("level")), 0),
                    "max": max(_int(p.get("maxLevel")), 0), "effect": effect if _int(p.get("level")) > 0 else "", "next_cost": p.get("nextCost")})
    return {"coins": obj.get("coins") if isinstance(obj.get("coins"), int) else None, "perks": out} if out else None


def bought(perks):
    """The perks a team has at least one level of."""
    return [p for p in perks or [] if p.get("level", 0) >= 1]


def level_text(p):
    return f"{p['level']}/{p['max']}" if p.get("max") else str(p.get("level", ""))


def signature(perks):
    """Changes whenever a bought perk or its level changes; used to skip a sheet read when nothing moved."""
    return tuple((p["key"], p["level"]) for p in bought(perks))


def _norm(s):
    return " ".join(str(s or "").split()).lower()


def plan_rows(existing, team, perks):
    """existing = the Team Perks tab as read (header in the first row). -> (updates {sheet row number: [team, perk, level, effect]}, appends [[...]]).
    Only perks the team has bought are written. A row already holding the same level and effect is left alone."""
    rows = [[str(c or "").strip() for c in list(r) + [""] * (4 - len(r))] for r in (existing or [])]
    where = {}
    for n, r in enumerate(rows, 1):
        if r[0] and _norm(r[0]) != "team" and _norm(r[0]) == _norm(team):
            where.setdefault(_norm(r[1]), n)
    updates, appends = {}, []
    for p in bought(perks):
        new = [team, p["name"], level_text(p), p["effect"]]
        n = where.get(_norm(p["name"]))
        if n is None:
            appends.append(new)
        elif rows[n - 1][2] != new[2] or rows[n - 1][3] != new[3]:
            updates[n] = new
    return updates, appends
