"""The alliance ranking sheet: one dark, portrait page (PNG, or the same page as a PDF) with every driver in order, to post or send around.
Drawn with Pillow only, so nothing else needs installing. No streamlit imports.

build_rows() turns the OVR table (plus the RR tab and the driver levels) into plain rows; render_png() draws them; to_pdf() wraps the picture in a PDF.
Fonts: Lato if the machine has it, else Liberation Sans or DejaVu Sans, else Pillow's own; the page looks the same shape either way."""
import datetime as dt
import functools
import io
import os

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1624
MARGIN = 64
ROW_H = 54

BG = "#0E1016"
BAND = "#232733"
ROW_A = "#0E1016"
ROW_B = "#171B25"
TEXT = "#EAEEF5"
MUTED = "#8E96A6"
LINE = "#2B3142"
ACCENT = "#2F7CF0"      # the crest's blue
TRIM = "#E3B341"        # the crest's gold trim
PODIUM = ("#E3B341", "#C9D1DB", "#C98B52")
TEAM_DOT = {"Edge": "#2ECC71", "BMW": "#2F6FDB", "Carbon": "#D8232A", "Snow": "#87CEEB", "Ferrari": "#FFD200"}

# (key, header, align, x). Right-aligned columns give the x of their right edge.
COLUMNS = [
    ("pos", "POS", "l", 80), ("driver", "DRIVER", "l", 160), ("team", "TEAM", "l", 560), ("comp", "COMP.", "r", 836),
    ("daily", "DAILY", "r", 972), ("ladder", "LADDER", "r", 1098), ("vej", "VEJ", "r", 1204),
    ("rr", "RR", "r", 1322), ("rrank", "R#", "r", 1402),
    ("tier", "TIER", "r", 1486), ("level", "LVL", "r", 1550),
]
GROUPS = [("STANDINGS", 80, 860), ("PERFORMANCE", 860, 1230), ("RANKED", 1230, 1422), ("PROFILE", 1422, 1562)]   # name, left edge, right edge (separators sit on the edges)

_FONT_DIRS = ("/usr/share/fonts/truetype/lato", "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/liberation2", "/usr/share/fonts/truetype/dejavu",
              "/usr/share/fonts/lato", "/usr/share/fonts/TTF", "/Library/Fonts", "C:/Windows/Fonts")
_FONT_FILES = {
    False: ("Lato-Regular.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf", "arial.ttf"),
    True: ("Lato-Bold.ttf", "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf", "arialbd.ttf"),
}


@functools.lru_cache(maxsize=64)
def font(size, bold=False):
    for name in _FONT_FILES[bold]:
        for folder in _FONT_DIRS:
            path = os.path.join(folder, name)
            if os.path.exists(path):
                try:
                    return ImageFont.truetype(path, size)
                except OSError:
                    pass
    return ImageFont.load_default(size)


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return None if x != x else x


def build_rows(ovr, rr=None, levels=None, hidden=()):
    """The OVR table (Driver, Team, Daily AVG, Ladder Skill, Vej, Composite, Tier) -> one dict per driver, best composite first, drivers with no composite last.
    rr = {driver: {'rr': 2100}} from the RR tab, levels = {driver: level}, hidden = teams to leave out. Positions run 1, 2, 3 ...; R# is the place by RR (highest first, ties share a place)."""
    rr, levels, hidden = rr or {}, levels or {}, set(hidden or ())
    rows = []
    if ovr is not None and len(ovr):
        for i, (_, r) in enumerate(ovr.iterrows()):
            name = str(r.get("Driver", "") or "").strip()
            team = str(r.get("Team", "") or "").strip()
            if not name or name.lower() == "nan" or team in hidden:
                continue
            tier = _num(r.get("Tier"))
            lvl = _num(levels.get(name))
            rows.append({"driver": name, "team": team if team.lower() != "nan" else "", "comp": _num(r.get("Composite")), "daily": _num(r.get("Daily AVG")),
                         "ladder": _num(r.get("Ladder Skill")), "vej": _num(r.get("Vej")), "rr": _num((rr.get(name) or {}).get("rr")),
                         "tier": int(tier) if tier is not None else None, "level": int(lvl) if lvl is not None else None, "_i": i})
    rows.sort(key=lambda x: (x["comp"] is None, x["comp"] if x["comp"] is not None else 0, x["_i"]))
    have = sorted((x["rr"] for x in rows if x["rr"] is not None), reverse=True)
    for n, x in enumerate(rows, 1):
        x["pos"] = n
        x["rrank"] = 1 + have.index(x["rr"]) if x["rr"] is not None else None
        del x["_i"]
    return rows


def _fmt(key, v):
    if v is None or v == "":
        return "\u2014"
    if key == "comp":
        return f"{v:.2f}"
    if key == "ladder":
        return f"{v:.2f}"
    if key in ("daily", "vej"):
        return f"{v:.1f}"
    if key == "rr":
        return f"{int(round(v)):,}"
    return str(int(v)) if isinstance(v, (int, float)) else str(v)


def _fit(draw, text, f, width):
    if draw.textlength(text, font=f) <= width:
        return text
    while text and draw.textlength(text + "\u2026", font=f) > width:
        text = text[:-1]
    return text + "\u2026"


def default_meta(rows, now=None, name="ALLIANCE RANKING", subtitle="SCUDERIA CHARRED BEAMERS", prepared_by="SCB"):
    now = now or dt.datetime.now(dt.timezone.utc)
    teams = sorted({x["team"] for x in rows if x["team"]})
    with_rr = sum(1 for x in rows if x["rr"] is not None)
    return {"kicker": f"{now:%B %Y}".upper() + " / CURRENT STANDINGS", "title": name, "subtitle": subtitle, "tag": "INTERNAL ONLY",
            "count": f"{len(rows)} DRIVERS / {len(teams)} TEAMS", "prepared_by": f"PREPARED BY {prepared_by}", "center": "INTERNAL DISTRIBUTION ONLY",
            "date": f"{now.day} {now:%b %Y}".upper(),
            "legend": ["COMP. = Composite (lower is better) / DAILY = Daily average / LADDER = Ladder skill / VEJ = Vej result",
                       "RR = Ranked rating / R# = Ranked place / TIER = League tier / LVL = Driver level / \u2014 = Not available",
                       "Drivers without a composite are listed last."],
            "snapshot": f"Snapshot {now:%Y-%m-%d %H:%M} UTC \u00b7 ranked rating on file for {with_rr} of {len(rows)} drivers"}


def _crest():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "crest", "pll_crest_1024.png")
    try:
        return Image.open(path).convert("RGBA")
    except (OSError, ValueError):
        return None


def render_png(rows, meta=None, crest=True):
    """The ranking sheet as PNG bytes."""
    meta = meta or default_meta(rows)
    n = max(len(rows), 1)
    top = 336                                  # everything above the first row
    rows_h = n * ROW_H
    legend_h = 40 + 34 * len(meta["legend"]) + 52
    foot_h = 96
    height = top + rows_h + legend_h + foot_h
    img = Image.new("RGB", (WIDTH, height), BG)
    d = ImageDraw.Draw(img)

    d.rectangle([0, 0, WIDTH, 12], fill=ACCENT)
    d.rectangle([0, 12, WIDTH, 15], fill=TRIM)
    d.text((MARGIN, 66), meta["kicker"], font=font(25), fill=MUTED, anchor="lm")
    d.text((WIDTH - MARGIN, 66), meta["tag"], font=font(25), fill=MUTED, anchor="rm")
    d.text((MARGIN, 160), meta["title"], font=font(96, True), fill="#FFFFFF", anchor="ls")
    d.text((MARGIN, 200), meta["subtitle"], font=font(28), fill="#C3C9D5", anchor="lm")
    d.text((WIDTH - MARGIN, 200), meta["count"], font=font(25), fill=MUTED, anchor="rm")
    logo = _crest() if crest else None
    if logo is not None:
        size = 168
        logo = logo.resize((size, size), Image.LANCZOS)
        img.paste(logo, (WIDTH - MARGIN - 300 - size, 44), logo)
    d.rectangle([MARGIN, 236, WIDTH - MARGIN, 238], fill=ACCENT)

    for g, left, right in GROUPS:
        d.text(((left + right) / 2 if g != "STANDINGS" else MARGIN + 16, 268), g, font=font(20), fill=MUTED, anchor="mm" if g != "STANDINGS" else "lm")
    d.rectangle([MARGIN, 286, WIDTH - MARGIN, 336], fill=BAND)
    for key, head, align, x in COLUMNS:
        d.text((x, 311), head, font=font(21, True), fill="#AEB6C5", anchor="lm" if align == "l" else "rm")

    for i, x in enumerate(rows):
        y0 = top + i * ROW_H
        mid = y0 + ROW_H / 2
        d.rectangle([MARGIN, y0, WIDTH - MARGIN, y0 + ROW_H], fill=ROW_A if i % 2 == 0 else ROW_B)
        podium = PODIUM[i] if i < 3 else None
        for key, head, align, cx in COLUMNS:
            v = x.get(key)
            if key == "team":
                if x["team"]:
                    d.ellipse([cx - 4, mid - 6, cx + 8, mid + 6], fill=TEAM_DOT.get(x["team"], MUTED))
                    d.text((cx + 24, mid), x["team"].upper(), font=font(27), fill=TEXT, anchor="lm")
                else:
                    d.text((cx, mid), "\u2014", font=font(27), fill=MUTED, anchor="lm")
                continue
            if key == "driver":
                d.text((cx, mid), _fit(d, v, font(28, True), 380), font=font(28, True), fill=TEXT, anchor="lm")
                continue
            text = _fmt(key, v)
            dash = text == "\u2014"
            colour = MUTED if dash else (podium if key == "pos" and podium else TEXT)
            f = font(28, key in ("pos", "comp") and not dash)
            d.text((cx, mid), text, font=f, fill=colour, anchor="lm" if align == "l" else "rm")
    for place in (3, 10, 20, 30, 40, 50):     # a line under the podium, then under every ten
        if place < len(rows):
            d.line([MARGIN, top + place * ROW_H, WIDTH - MARGIN, top + place * ROW_H], fill="#4A5266", width=2)
    for _, left, right in GROUPS[1:]:
        d.line([left, 286, left, top + rows_h], fill=LINE, width=2)
    d.line([MARGIN, top + rows_h, WIDTH - MARGIN, top + rows_h], fill="#4A5266", width=2)

    y = top + rows_h + 44
    for line in meta["legend"]:
        d.text((MARGIN, y), line, font=font(22), fill="#C3C9D5", anchor="lm")
        y += 34
    y += 8
    d.text((MARGIN, y), meta["snapshot"], font=font(20), fill=MUTED, anchor="lm")

    fy = height - foot_h
    d.rectangle([MARGIN, fy, WIDTH - MARGIN, fy + 2], fill=ACCENT)
    d.text((MARGIN, fy + 52), meta["prepared_by"], font=font(25, True), fill="#FFFFFF", anchor="lm")
    d.text((WIDTH / 2, fy + 52), meta["center"], font=font(25), fill="#C3C9D5", anchor="mm")
    d.text((WIDTH - MARGIN, fy + 52), meta["date"], font=font(25), fill="#C3C9D5", anchor="rm")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def to_pdf(png_bytes):
    """The same page as a one-page PDF."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=150.0)
    return buf.getvalue()


def file_stem(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return f"SCB Alliance Ranking {now:%Y-%m-%d}"
