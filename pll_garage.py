"""Reads a player's own /garage and /inventory pages from the game. No streamlit imports.

The game builds both pages on its server and embeds their data in the page (Next.js 'flight' chunks). This module joins those chunks, pulls
out the pieces the app needs and turns them into the sheet's own vocabulary (part names, driver stats, card rarities).
Everything read is untrusted: numbers are range-checked, text is length-capped, and anything unexpected is skipped, never guessed.
"""
import json
import re

PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
HANDLE_OK = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")

# the game's branch names -> the sheet's part names (names not listed here are the same in both)
PART_ALIAS = {"Anti-Roll Bars": "Anti-Roll", "Low-Drag Bodywork": "Bodywork", "Impact Structure": "Impact", "Chassis Bracing": "Chassis",
              "Cooling Package": "Cooling", "Failsafe ECU": "ECU"}
MAIN_PART = {"engine": "Engine", "handling": "Handling", "aero": "Aerodynamics", "reliability": "Reliability"}
CREW_PART = {"tyreGun": "Tyre", "fuelRig": "Fuel", "mechanics": "Mechanic", "calm": "Composure"}
DRIVER_STAT = {"pace": "Pace", "focus": "Focus", "control": "Control", "racecraft": "Craft", "intellect": "Intel", "nerve": "Nerve"}
RARITY = {"bronze": "Bronze", "silver": "Silver", "gold": "Gold", "platinum": "Platinum", "diamond": "Diamond"}


def flight_text(html):
    """All the embedded page data, joined into one string."""
    out = []
    for m in PUSH.finditer(html or ""):
        try:
            out.append(json.loads(m.group(1)))
        except Exception:
            continue
    return "".join(out)


def obj_after(s, marker):
    """The JSON object or list that follows the first occurrence of marker (for example '"dev":'), or None."""
    i = s.find(marker)
    if i < 0:
        return None
    j = i + len(marker)
    if j >= len(s) or s[j] not in "{[":
        return None
    depth, in_str, esc = 0, False, False
    for k in range(j, min(len(s), j + 600_000)):
        c = s[k]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(s[j:k + 1])
                except Exception:
                    return None
    return None


def _int(x, lo=0, hi=10**9):
    try:
        v = int(float(x))
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def _txt(x, n=80):
    return re.sub(r"[\x00-\x1f]", " ", str(x))[:n] if x is not None else ""


def parse_garage(html):
    """-> dict, or None when the page does not look like a logged-in garage."""
    s = flight_text(html)
    m = re.search(r'"coins":(\d+),"pitBucks":(\d+)', s)
    car_m = re.search(r'"engine":(\d+),"handling":(\d+),"aero":(\d+),"reliability":(\d+),"nitro":(\d+),"nitroScope":"[^"]*","nitroCap":(\d+)', s)
    if not (m and car_m):
        return None
    out = {"coins": int(m.group(1)), "pit_bucks": int(m.group(2))}
    h = re.search(r'"pitBucksOn":(?:true|false),"handle":"([^"]+)"', s)
    out["handle"] = h.group(1) if h and HANDLE_OK.match(h.group(1)) else ""
    e, hd, a, r, n, nc = (int(x) for x in car_m.groups())
    mdl = re.search(r'"nitroStyle":"[^"]*","model":"([^"]+)"', s)
    out["car"] = {"engine": e, "handling": hd, "aero": a, "reliability": r, "nitro": n, "nitro_cap": nc, "model": _txt(mdl.group(1), 30) if mdl else ""}

    parts = {}
    crew = obj_after(s, '"crew":') or {}
    for k, name in CREW_PART.items():
        v = _int(crew.get(k), 0, 50)
        if v is not None:
            parts[name] = v
    dev = obj_after(s, '"dev":') or {}
    for t in dev.get("trees") or []:
        stat = t.get("stat")
        base, spent = _int(t.get("statLevel"), 0, 40), _int(t.get("devSpent"), 0, 40) or 0
        if stat in MAIN_PART and base is not None:
            parts[MAIN_PART[stat]] = min(base + spent, _int(t.get("statMaxDev"), 0, 40) or 40)
        for b in t.get("branches") or []:
            lab, lv = _txt(b.get("label"), 40), _int(b.get("level"), 0, 40)
            if lab and lv is not None:
                parts[PART_ALIAS.get(lab, lab)] = lv
    out["parts"] = parts
    out["combos"] = [{"name": _txt(c.get("label"), 40).title(), "pct": _int(c.get("pct"), 0, 100)} for c in (obj_after(s, '"combos":') or []) if isinstance(c, dict)]

    drv = None
    i = s.find('"driver":{"level":')
    if i >= 0:
        drv = obj_after(s[i:], '"driver":')
    if isinstance(drv, dict):
        sk = drv.get("skills") or {}
        stats = {DRIVER_STAT[k]: _int(sk.get(k) if k in sk else drv.get(k), 0, 100) for k in DRIVER_STAT}
        out["driver"] = {"level": _int(drv.get("level"), 0, 1000), "stats": {k: v for k, v in stats.items() if v is not None}}

    lb = obj_after(s, '"leagueBoards":') or {}
    lad = lb.get("ladder") if isinstance(lb, dict) else None
    if isinstance(lad, dict):
        out["ladder"] = {"name": _txt(lad.get("name"), 40), "rank": _int(lad.get("rank"), 1, 100000), "of": _int(lad.get("of"), 1, 100000), "tier": _int(lad.get("tier"), 0, 99)}
    j = s.find('"season":{"name":')
    if j >= 0:
        ss = obj_after(s[j:], '"season":')
        if isinstance(ss, dict):
            out["season"] = {"name": _txt(ss.get("name"), 30), "points": _int(ss.get("points")), "rank": _int(ss.get("rank"), 1, 10**6), "of": _int(ss.get("drivers"), 1, 10**6)}
    nr = obj_after(s, '"nextRace":') or {}
    bal = nr.get("ballast") if isinstance(nr, dict) else None
    if isinstance(bal, dict):
        try:
            out["ballast"] = {"pct": float(bal.get("pct")), "eases_in": _int(bal.get("easesIn"), 0, 60)}
        except (TypeError, ValueError):
            pass
    if isinstance(nr, dict) and nr.get("trackName"):
        out["next_race"] = {"track": _txt(nr.get("trackName"), 60), "time_utc": _txt(nr.get("timeUtc"), 8)}

    ps = obj_after(s, '"profileStats":') or {}
    races = []
    for rc in (ps.get("recent") if isinstance(ps, dict) else None) or []:
        d = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", str(rc.get("date", "")))
        pos = "DNF" if rc.get("dnf") else _int(rc.get("pos"), 1, 5000)
        if d and pos is not None and rc.get("title"):
            import datetime as dt
            try:
                races.append({"race": _txt(rc["title"], 80), "date": dt.date(int(d[1]), int(d[2]), int(d[3])), "finish": pos})
            except ValueError:
                pass
    out["races"] = races
    if isinstance(ps, dict):
        out["career"] = {k: _int(ps.get(k)) for k in ("races", "wins", "podiums", "points", "bestFinish")}
    return out


def to_profile(g):
    """The garage as the same 'profile' shape the public-page scanner uses, so the same sheet updater can take it."""
    return {"races": g.get("races", []), "tier": (g.get("ladder") or {}).get("tier"), "ranked": "",
            "season_pos": (f"P{g['season']['rank']} of {g['season']['of']}" if g.get("season") and g["season"].get("rank") else "")}


def parse_inventory(html):
    """-> dict with coins, pit_bucks, slots, cards (one row per card name and rank) and chests, or None."""
    s = flight_text(html)
    ini = obj_after(s, '"initial":')
    if not isinstance(ini, dict) or "collection" not in ini:
        return None
    agg = {}
    for c in ini.get("collection") or []:
        if not isinstance(c, dict):
            continue
        typ = {"skill": "Skill", "sponsor": "Sponsor"}.get(str(c.get("type")).lower())
        name, rk = _txt(c.get("name"), 60), RARITY.get(str(c.get("rank")).lower())
        if not (typ and name and rk):
            continue
        k = (typ, name, rk)
        a = agg.setdefault(k, {"Type": typ, "Name": name, "Rarity": rk, "Copies": 0, "Uses left": 0, "Uses total": 0, "Equipped": 0})
        a["Copies"] += 1
        a["Uses left"] += _int(c.get("uses_left"), 0, 10**6) or 0
        a["Uses total"] += _int(c.get("uses_total"), 0, 10**6) or 0
        a["Equipped"] += 1 if c.get("equipped") else 0
    cards = sorted(agg.values(), key=lambda a: (a["Type"], a["Name"], a["Rarity"]))
    chests = [{"Chest": _txt(c.get("name"), 40), "Status": _txt(c.get("status"), 20), "Source": _txt(c.get("source"), 30)} for c in (ini.get("chests") or []) if isinstance(c, dict)]
    slots = ini.get("slots") if isinstance(ini.get("slots"), dict) else {}
    return {"coins": _int(ini.get("coins")), "pit_bucks": _int(ini.get("pitBucks")), "slots": {k: _int(v, 0, 20) for k, v in slots.items()},
            "cards": cards, "chests": chests, "loadout": len(ini.get("loadout") or [])}
