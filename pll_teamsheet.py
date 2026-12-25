"""The alliance teams sheet: the teams best first with their principal, engineers and scoring leader, then one card per team with its numbers and its bought team perks.
Same look and pieces as the alliance ranking sheet (pll_ranksheet); Pillow only, no streamlit imports.

parse_leadership() and parse_perks() read the two sheet tabs; build_teams() turns them, the team table and the OVR table into plain dicts; render_png() draws them.
Perks are whatever the "Team Perks" tab lists for a team; until it lists any, the card says so."""
import datetime as dt

from PIL import Image, ImageDraw

import pll_ranksheet as RS

TABLE_H = 64                 # a team's row in the table (the engineers may take two lines)
TABLE_PITCH = TABLE_H + RS.GAP
CARD_GAP = 22
COLUMNS = [
    ("pos", "POS", "c", 124), ("team", "TEAM", "l", 190), ("principal", "PRINCIPAL", "l", 372), ("engineers", "ENGINEERS", "l", 600),
    ("leader", "SCORING LEADER", "l", 940), ("comp", "TEAM COMP.", "r", 1410), ("top10", "TOP 10", "r", 1532),
]
GROUPS = [("STANDINGS", 80, 330), ("LEADERSHIP", 360, 1250), ("SCORE", 1300, 1546)]
LEADER_RIGHT = 1236          # where the scoring leader's composite ends
LABEL = "#C3CAD8"
PILL_LABEL = "#E2E7F0"       # the level on a perk pill


# ---- reading the tabs

def _norm(s):
    return " ".join(str(s or "").split()).lower()


def parse_leadership(rows):
    """Rows of the Team Handles tab (Our team | In-game team | Team page | Handle | Team role | Level | Roster driver | Handle status)
    -> {team: {"principal": [driver, ...], "engineers": [driver, ...]}}, in the tab's order. Only the roster driver's name is kept (never the game handle)."""
    out = {}
    for r in rows or []:
        r = [str(c or "").strip() for c in list(r) + [""] * (8 - len(r))]
        team, role, name = r[0], r[4].title(), r[6]
        if not team or team.lower() == "our team" or not name or role not in ("Principal", "Engineer"):
            continue
        slot = out.setdefault(team, {"principal": [], "engineers": []})["principal" if role == "Principal" else "engineers"]
        if name not in slot:
            slot.append(name)
    return out


def parse_perks(rows):
    """Rows of the Team Perks tab (Team | Perk | Level | Effect) -> {team: [{"perk", "level", "effect"}]}. A blank tab or a missing one gives {}."""
    out = {}
    for r in rows or []:
        r = [str(c or "").strip() for c in list(r) + [""] * (4 - len(r))]
        if not r[0] or not r[1] or r[0].lower() == "team":
            continue
        out.setdefault(r[0], []).append({"perk": r[1], "level": r[2], "effect": r[3]})
    return out


def _lookup(table, team):
    t = _norm(team)
    return next((v for k, v in table.items() if _norm(k) == t), None)


def _num(v):
    return RS._num(v)


# ---- the rows

def build_teams(tr, ovr, leadership=None, perks=None, hidden=()):
    """tr: the team ranking (best first; columns Team, Median composite, Median Daily average, Best driver (Daily), Best Daily average, Drivers in composite top 10).
    ovr: the OVR table (Driver, Team, Composite). A principal or engineer only counts for the team the OVR table puts that driver in.
    -> one dict per team in the same order: pos, team, principal (text), engineers (list), leader, leader_comp, comp, top10, daily, best_daily, best_driver, drivers, perks."""
    leadership, perks, hidden = leadership or {}, perks or {}, {_norm(h) for h in (hidden or ())}
    team_of, comps = {}, {}
    drivers_by_team = {}
    if ovr is not None and len(ovr):
        for _, r in ovr.iterrows():
            name, team = str(r.get("Driver", "") or "").strip(), str(r.get("Team", "") or "").strip()
            if not name or name.lower() == "nan" or not team or team.lower() == "nan":
                continue
            team_of[name] = team
            drivers_by_team.setdefault(_norm(team), []).append(name)
            c = _num(r.get("Composite"))
            if c is not None:
                comps[name] = c
    out = []
    if tr is None or not len(tr):
        return out
    for _, r in tr.iterrows():
        team = str(r.get("Team", "") or "").strip()
        if not team or team.lower() == "nan" or _norm(team) in hidden:
            continue
        names = drivers_by_team.get(_norm(team), [])
        scored = sorted((comps[n], i, n) for i, n in enumerate(names) if n in comps)
        lead = _lookup(leadership, team) or {"principal": [], "engineers": []}
        mine = lambda lst: [n for n in lst if _norm(team_of.get(n, team)) == _norm(team)]
        top10 = _num(r.get("Drivers in composite top 10"))
        out.append({"pos": len(out) + 1, "team": team, "principal": ", ".join(mine(lead["principal"])), "engineers": mine(lead["engineers"]),
                    "leader": scored[0][2] if scored else "", "leader_comp": scored[0][0] if scored else None,
                    "comp": _num(r.get("Median composite")), "top10": int(top10) if top10 is not None else None,
                    "daily": _num(r.get("Median Daily average")), "best_daily": _num(r.get("Best Daily average")), "best_driver": str(r.get("Best driver (Daily)", "") or "").strip(),
                    "drivers": len(names), "perks": list(_lookup(perks, team) or [])})
    return out


def _perk_text(p):
    lv = p.get("level", "")
    if lv and (lv.replace(".", "", 1).isdigit() or (lv.count("/") == 1 and lv.replace("/", "", 1).isdigit())):   # "3" or "3/5" (level out of its top level)
        lv = f"Lv {lv}"
    return p["perk"], lv


def default_meta(teams, now=None, name="TEAM RANKING", subtitle="SCUDERIA CHARRED BEAMERS", prepared_by="SCB"):
    now = now or dt.datetime.now(dt.timezone.utc)
    with_perks = sum(1 for t in teams if t["perks"])
    return {"kicker": f"{now:%B %Y}".upper() + " / TEAM STANDINGS", "title": name, "subtitle": subtitle, "tag": "INTERNAL ONLY",
            "count": f"{len(teams)} TEAMS / {sum(t['drivers'] for t in teams)} DRIVERS", "teams": [t["team"] for t in teams], "no_key": True,
            "prepared_by": f"PREPARED BY {prepared_by}", "center": "INTERNAL DISTRIBUTION ONLY", "date": f"{now.day} {now:%b %Y}".upper(),
            "legend": ["TEAM COMP. = Median composite of the team (lower is better) / TOP 10 = Team drivers in the alliance's composite top 10",
                       "SCORING LEADER = The team's best composite / DAILY = Daily average / \u2014 = Not available",
                       "Team perks are the perks each team has bought; a team shows none until its perks are recorded."],
            "snapshot": f"Snapshot {now:%Y-%m-%d %H:%M} UTC \u00b7 perks recorded for {with_perks} of {len(teams)} teams"}


# ---- drawing

def _fits(d, text, f, width):
    return d.textlength(text, font=f) <= width


def _wrap(d, names, f, width, max_lines=2):
    """The names (a list) laid out on up to max_lines lines, comma-separated; the last line ends in an ellipsis if some do not fit."""
    lines, cur = [], ""
    for k, n in enumerate(names):
        piece = n + ("," if k < len(names) - 1 else "")
        trial = (cur + " " + piece).strip()
        if cur and not _fits(d, trial, f, width):
            lines.append(cur)
            cur = piece
        else:
            cur = trial
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = RS._fit(d, lines[-1].rstrip(",") + "\u2026", f, width)
    return [RS._fit(d, ln, f, width) for ln in lines]


def _perk_rows(d, perks, width):
    """The perks as pills laid out in rows: [[(x offset, pill width, perk, level)]] and the row count (at least one)."""
    fb, fr = RS.font(24, True), RS.font(22)
    rows, cur, x = [], [], 0
    for p in perks:
        name, lv = _perk_text(p)
        w = d.textlength(name, font=fb) + (d.textlength(lv, font=fr) + 14 if lv else 0) + 40
        if cur and x + w > width:
            rows.append(cur)
            cur, x = [], 0
        cur.append((x, w, name, lv))
        x += w + 12
    if cur:
        rows.append(cur)
    return rows or [[]]


def card_height(d, team):
    inner = RS.WIDTH - 2 * RS.MARGIN - 56
    return 60 + 22 + 84 + 26 + 26 + 10 + len(_perk_rows(d, team["perks"], inner)) * 54 + 20


def _fmt(key, v, digits=1):
    return "\u2014" if v is None or v == "" else f"{v:.{digits}f}"


def _draw_table(img, d, teams):
    for i, t in enumerate(teams):
        y0 = RS.TOP + i * TABLE_PITCH
        mid = y0 + TABLE_H / 2
        team = t["team"] if t["team"] in RS.TEAM_COLOUR else ""
        strip = RS._row_strip(team, RS.WIDTH - 2 * RS.MARGIN, TABLE_H)
        img.paste(strip, (RS.MARGIN, y0), strip)
        ink, quiet = RS.row_ink(team)
        for key, head, align, cx in COLUMNS:
            if key == "pos":
                if i < 3:
                    d.ellipse([cx - 22, mid - 22, cx + 22, mid + 22], fill=RS.PODIUM[i], outline=RS.BG, width=3)
                    d.text((cx, mid), str(t["pos"]), font=RS.font(26, True), fill="#14161C", anchor="mm")
                else:
                    d.text((cx, mid), str(t["pos"]), font=RS.font(27, True), fill=quiet, anchor="mm")
            elif key == "team":
                d.text((cx, mid), RS._fit(d, t["team"], RS.font(31, True), 170), font=RS.font(31, True), fill=ink, anchor="lm")
            elif key == "principal":
                f = RS.font(27, True)
                d.text((cx, mid), RS._fit(d, t["principal"], f, 215), font=f, fill=ink, anchor="lm") if t["principal"] else d.text((cx, mid), "\u2014", font=RS.font(27), fill=quiet, anchor="lm")
            elif key == "engineers":
                f = RS.font(25)
                lines = _wrap(d, t["engineers"], f, 320)
                if not lines:
                    d.text((cx, mid), "\u2014", font=RS.font(27), fill=quiet, anchor="lm")
                elif len(lines) == 1:
                    d.text((cx, mid), lines[0], font=f, fill=ink, anchor="lm")
                else:
                    for k, ln in enumerate(lines):
                        d.text((cx, mid - 14 + 28 * k), ln, font=f, fill=ink, anchor="lm")
            elif key == "leader":
                if t["leader"]:
                    d.text((cx, mid), RS._fit(d, t["leader"], RS.font(27, True), 200), font=RS.font(27, True), fill=ink, anchor="lm")
                    d.text((LEADER_RIGHT, mid), _fmt("c", t["leader_comp"], 2), font=RS.font(26), fill=quiet, anchor="rm")
                else:
                    d.text((cx, mid), "\u2014", font=RS.font(27), fill=quiet, anchor="lm")
            elif key == "comp":
                text = _fmt(key, t["comp"], 2)
                d.text((cx, mid), text, font=RS.font(30, text != "\u2014"), fill=quiet if text == "\u2014" else ink, anchor="rm")
            elif key == "top10":
                text = "\u2014" if t["top10"] is None else str(t["top10"])
                d.text((cx, mid), text, font=RS.font(28), fill=quiet if text == "\u2014" else ink, anchor="rm")


def _draw_card(img, d, t, y0):
    """One team's section: a band in the team's colour, five numbers, and the perks it has bought. -> the card's height."""
    team = t["team"] if t["team"] in RS.TEAM_COLOUR else ""
    base = RS.TEAM_COLOUR.get(team)
    h = card_height(d, t)
    x0, x1 = RS.MARGIN, RS.WIDTH - RS.MARGIN
    body = RS._blend(base, RS.BG, 0.16) if base else RS.NEUTRAL_ROW
    tile = RS._blend(base, RS.BG, 0.30) if base else "#262C3A"
    pill = RS._blend(base, RS.BG, 0.38) if base else "#2E3544"
    d.rounded_rectangle([x0, y0, x1, y0 + h], radius=18, fill=body)
    band = RS._row_strip(team, x1 - x0, 60)
    img.paste(band, (x0, y0), band)
    ink, quiet = RS.row_ink(team)
    d.text((x0 + 34, y0 + 30), f"#{t['pos']}", font=RS.font(30, True), fill=quiet, anchor="lm")
    d.text((x0 + 104, y0 + 30), t["team"].upper(), font=RS.font(34, True), fill=ink, anchor="lm")
    d.text((x1 - 28, y0 + 30), f"{t['drivers']} DRIVERS", font=RS.font(24, True), fill=quiet, anchor="rm")

    tiles = [("TEAM COMP.", _fmt("c", t["comp"], 2), ""), ("MEDIAN DAILY", _fmt("d", t["daily"], 1), ""),
             ("BEST DAILY", _fmt("b", t["best_daily"], 1), t["best_driver"] if t["best_daily"] is not None else ""),
             ("TOP 10", "\u2014" if t["top10"] is None else str(t["top10"]), ""), ("DRIVERS", str(t["drivers"]), "")]
    gap, inner = 16, (x1 - x0) - 56
    tw = (inner - gap * (len(tiles) - 1)) / len(tiles)
    ty = y0 + 60 + 22
    for k, (label, value, sub) in enumerate(tiles):
        tx = x0 + 28 + k * (tw + gap)
        d.rounded_rectangle([tx, ty, tx + tw, ty + 84], radius=14, fill=tile)
        d.text((tx + 20, ty + 24), label, font=RS.font(19, True), fill=LABEL, anchor="lm")
        d.text((tx + 20, ty + 58), value, font=RS.font(36, True), fill=RS.TEXT, anchor="lm")
        if sub:
            d.text((tx + tw - 18, ty + 58), RS._fit(d, sub, RS.font(23), tw - 40 - d.textlength(value, font=RS.font(36, True))), font=RS.font(23), fill=LABEL, anchor="rm")

    py = ty + 84 + 26
    d.text((x0 + 28, py + 10), "TEAM PERKS", font=RS.font(19, True), fill=LABEL, anchor="lm")
    py += 36
    fb, fr = RS.font(24, True), RS.font(22)
    if not t["perks"]:
        text = "No perks recorded yet"
        w = d.textlength(text, font=fr) + 40
        d.rounded_rectangle([x0 + 28, py, x0 + 28 + w, py + 44], radius=22, outline=pill, width=2)
        d.text((x0 + 48, py + 22), text, font=fr, fill=LABEL, anchor="lm")
        return h
    for r, row in enumerate(_perk_rows(d, t["perks"], inner)):
        for px, pw, name, lv in row:
            x = x0 + 28 + px
            y = py + r * 54
            d.rounded_rectangle([x, y, x + pw, y + 44], radius=22, fill=pill)
            d.text((x + 20, y + 22), name, font=fb, fill=RS.TEXT, anchor="lm")
            if lv:
                d.text((x + 20 + d.textlength(name, font=fb) + 14, y + 22), lv, font=fr, fill=PILL_LABEL, anchor="lm")
    return h


def render_png(teams, meta=None, crest=True):
    """The teams sheet as PNG bytes."""
    meta = meta or default_meta(teams)
    probe = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    n = max(len(teams), 1)
    table_h = n * TABLE_PITCH
    cards_h = 60 + sum(card_height(probe, t) + CARD_GAP for t in teams)       # 60 = the "TEAM DETAILS" heading above the cards
    height = RS.TOP + table_h + cards_h + RS.tail_height(meta)
    img, d = RS.start_page(height, meta, crest)
    RS.column_heads(d, GROUPS, COLUMNS)
    _draw_table(img, d, teams)
    y = RS.TOP + table_h
    if teams:
        d.text((RS.MARGIN, y + 36), "TEAM DETAILS", font=RS.font(21, True), fill=RS.MUTED, anchor="lm")
        y += 60
        for t in teams:
            y += _draw_card(img, d, t, y) + CARD_GAP
    return RS.finish_page(img, d, y, meta, height)


to_pdf = RS.to_pdf


def file_stem(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return f"SCB Team Ranking {now:%Y-%m-%d}"
