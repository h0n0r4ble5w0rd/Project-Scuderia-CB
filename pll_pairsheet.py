"""The alliance pairs sheet: every current pair best first, one rounded row per pair in its team's colour, as a dark portrait page (PNG, or a PDF of the same page).
Same look and pieces as the alliance ranking sheet (pll_ranksheet); Pillow only, no streamlit imports.

build_rows() turns the pairs table and the OVR table into plain rows; render_png() draws them."""
import datetime as dt

import pll_ranksheet as RS

COLUMNS = [
    ("pos", "POS", "c", 124), ("a", "DRIVER A", "l", 190), ("b", "DRIVER B", "l", 520),
    ("a_comp", "A COMP.", "r", 930), ("b_comp", "B COMP.", "r", 1066), ("avg", "AVG COMP.", "r", 1222),
    ("synergy", "SYNERGY", "r", 1532),
]
GROUPS = [("PAIR", 80, 830), ("COMPOSITE", 850, 1236), ("IN-GAME", 1320, 1546)]
NAMES = {"a": 300, "b": 300}
QUIET = ("\u2014", "Not tested")


def build_rows(pairs, ovr, hidden=()):
    """pairs: the app's pairs table (Team, Driver A, Driver B, Avg composite, Known synergy); ovr: the OVR table (Driver, Composite).
    -> one dict per pair, best average composite first, pairs without an average last (ties keep the order of the pairs table). Positions run 1, 2, 3 ..."""
    hidden = set(hidden or ())
    comp = {}
    if ovr is not None and len(ovr):
        for _, r in ovr.iterrows():
            name = str(r.get("Driver", "") or "").strip()
            c = RS._num(r.get("Composite"))
            if name and c is not None:
                comp[name] = c
    rows = []
    if pairs is not None and len(pairs):
        for i, (_, r) in enumerate(pairs.iterrows()):
            a, b = str(r.get("Driver A", "") or "").strip(), str(r.get("Driver B", "") or "").strip()
            team = str(r.get("Team", "") or "").strip()
            if not a or not b or a.lower() == "nan" or b.lower() == "nan" or b == "(unpaired)" or team in hidden:
                continue
            syn = str(r.get("Known synergy", "") or "").strip()
            rows.append({"team": team if team.lower() != "nan" else "", "a": a, "b": b, "a_comp": comp.get(a), "b_comp": comp.get(b),
                         "avg": RS._num(r.get("Avg composite")), "synergy": "" if syn.lower() == "nan" else syn, "_i": i})
    rows.sort(key=lambda x: (x["avg"] is None, x["avg"] if x["avg"] is not None else 0, x["_i"]))
    for n, x in enumerate(rows, 1):
        x["pos"] = n
        del x["_i"]
    return rows


def _fmt(key, v):
    if v is None or v == "":
        return "\u2014"
    if key in ("a_comp", "b_comp", "avg"):
        return f"{v:.2f}"
    return str(v)


def default_meta(rows, now=None, name="ALLIANCE PAIRS", subtitle="SCUDERIA CHARRED BEAMERS", prepared_by="SCB"):
    now = now or dt.datetime.now(dt.timezone.utc)
    teams = [t for t in RS.TEAM_ORDER if any(x["team"] == t for x in rows)] + sorted({x["team"] for x in rows if x["team"] and x["team"] not in RS.TEAM_ORDER})
    known = sum(1 for x in rows if x["synergy"] and x["synergy"].lower() != "not tested")
    return {"kicker": f"{now:%B %Y}".upper() + " / CURRENT PAIRS", "title": name, "subtitle": subtitle, "tag": "INTERNAL ONLY",
            "count": f"{len(rows)} PAIRS / {len(teams)} TEAMS", "teams": teams, "prepared_by": f"PREPARED BY {prepared_by}", "center": "INTERNAL DISTRIBUTION ONLY",
            "date": f"{now.day} {now:%b %Y}".upper(),
            "legend": ["AVG COMP. = Average composite of the pair (lower is better) / A COMP. and B COMP. = each driver's own composite",
                       "SYNERGY = In-game synergy of the pair, once tested / \u2014 = Not available",
                       "Pairs with a driver who has no composite are listed last."],
            "snapshot": f"Snapshot {now:%Y-%m-%d %H:%M} UTC \u00b7 synergy known for {known} of {len(rows)} pairs"}


def render_png(rows, meta=None, crest=True):
    """The pairs sheet as PNG bytes."""
    return RS.render_table(rows, meta or default_meta(rows), COLUMNS, GROUPS, _fmt, names=NAMES, bold=("avg",), quiet_texts=QUIET, crest=crest)


to_pdf = RS.to_pdf


def file_stem(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return f"SCB Alliance Pairs {now:%Y-%m-%d}"
