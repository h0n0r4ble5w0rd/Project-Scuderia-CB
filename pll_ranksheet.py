"""The alliance ranking sheet: one dark, portrait page (PNG, or the same page as a PDF) with every driver in order, to post or send around.
Each driver is a rounded row in their team's colour, so there is no team column; a small key under the list names the colours.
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
ROW_H = 52
GAP = 8
PITCH = ROW_H + GAP          # one row and the space under it
TOP = 360                    # where the first row starts

BG = "#0D1017"
BAND = "#222836"
NEUTRAL_ROW = "#1A1F2B"
TEXT = "#F1F4F9"
MUTED = "#A3ACBC"
ACCENT = "#2F7CF0"      # the crest's blue
TRIM = "#E3B341"        # the crest's gold trim
PODIUM = ("#E3B341", "#C9D1DB", "#C98B52")
TEAM_COLOUR = {"Edge": "#2ECC71", "BMW": "#2F6FDB", "Carbon": "#D8232A", "Snow": "#87CEEB", "Ferrari": "#FFD200"}
TEAM_ORDER = ("Edge", "BMW", "Carbon", "Snow", "Ferrari")
LEFT_SHARE = 1.0        # a row starts in the team's full colour ...
RIGHT_SHARE = 0.70      # ... and settles to this much of it by the right edge
DARK_INK = "#0D1017"    # the text on light team colours (Edge, Snow, Ferrari); the others take white

# (key, header, align, x). Right-aligned columns give the x of their right edge; the position is centred in its badge.
COLUMNS = [
    ("pos", "POS", "c", 124), ("driver", "DRIVER", "l", 190), ("comp", "COMP.", "r", 790),
    ("daily", "DAILY", "r", 936), ("ladder", "LADDER", "r", 1066), ("vej", "VEJ", "r", 1172),
    ("rr", "RR", "r", 1318), ("tier", "TIER", "r", 1440), ("level", "LVL", "r", 1532),
]
GROUPS = [("STANDINGS", 80, 810), ("PERFORMANCE", 830, 1190), ("RANKED", 1220, 1330), ("PROFILE", 1366, 1546)]   # name, left, right (the chip is centred between them)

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


def _blend(top, bottom, share):
    """The colour `share` of the way from `bottom` to `top` (both '#RRGGBB')."""
    a, b = (tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in (top, bottom))
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02X}" for x, y in zip(a, b))


def _lum(h):
    c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def row_ends(team):
    """The colours at the left and right end of a driver's row: the team's colour, a little deeper towards the right. Drivers with no team get one flat grey."""
    base = TEAM_COLOUR.get(team)
    if not base:
        return NEUTRAL_ROW, NEUTRAL_ROW
    return _blend(base, BG, LEFT_SHARE), _blend(base, BG, RIGHT_SHARE)


def row_colour(team):
    """The middle colour of a driver's row (used for the team key)."""
    a, b = row_ends(team)
    return _blend(a, b, 0.5)


def row_ink(team):
    """(text, quiet text) for a row: white or near-black, whichever reads better across the whole row, and a softer version of it for the dashes and place numbers."""
    ends = row_ends(team)
    text = max(("#FFFFFF", DARK_INK), key=lambda c: min(contrast(c, e) for e in ends))
    return text, _blend(text, row_colour(team), 0.9)


@functools.lru_cache(maxsize=16)
def _row_strip(team, width, height):
    """One row's fill as a rounded, anti-aliased picture (an RGBA strip), drawn once per team."""
    a, b = row_ends(team)
    strip = Image.new("RGB", (width, height))
    sd = ImageDraw.Draw(strip)
    for x in range(width):
        sd.line([x, 0, x, height], fill=_blend(b, a, x / max(width - 1, 1)))
    k = 4                                   # draw the corners big and shrink them for smooth edges
    mask = Image.new("L", (width * k, height * k), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, width * k - 1, height * k - 1], radius=14 * k, fill=255)
    strip.putalpha(mask.resize((width, height), Image.LANCZOS))
    return strip


def build_rows(ovr, rr=None, levels=None, hidden=()):
    """The OVR table (Driver, Team, Daily AVG, Ladder Skill, Vej, Composite, Tier) -> one dict per driver, best composite first, drivers with no composite last.
    rr = {driver: {'rr': 2100}} from the RR tab, levels = {driver: level}, hidden = teams to leave out. Positions run 1, 2, 3 ..."""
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
    for n, x in enumerate(rows, 1):
        x["pos"] = n
        del x["_i"]
    return rows


def _fmt(key, v):
    if v is None or v == "":
        return "\u2014"
    if key in ("comp", "ladder"):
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
    teams = [t for t in TEAM_ORDER if any(x["team"] == t for x in rows)] + sorted({x["team"] for x in rows if x["team"] and x["team"] not in TEAM_ORDER})
    with_rr = sum(1 for x in rows if x["rr"] is not None)
    return {"kicker": f"{now:%B %Y}".upper() + " / CURRENT STANDINGS", "title": name, "subtitle": subtitle, "tag": "INTERNAL ONLY",
            "count": f"{len(rows)} DRIVERS / {len(teams)} TEAMS", "teams": teams, "prepared_by": f"PREPARED BY {prepared_by}", "center": "INTERNAL DISTRIBUTION ONLY",
            "date": f"{now.day} {now:%b %Y}".upper(),
            "legend": ["COMP. = Composite (lower is better) / DAILY = Daily average / LADDER = Ladder skill / VEJ = Vej result",
                       "RR = Ranked rating / TIER = League tier / LVL = Driver level / \u2014 = Not available",
                       "Drivers without a composite are listed last."],
            "snapshot": f"Snapshot {now:%Y-%m-%d %H:%M} UTC \u00b7 ranked rating on file for {with_rr} of {len(rows)} drivers"}


def _crest():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "crest", "pll_crest_1024.png")
    try:
        return Image.open(path).convert("RGBA")
    except (OSError, ValueError):
        return None


def tail_height(meta):
    """The height of everything under the rows: the team key, the notes, the snapshot line and the footer."""
    key_h = 70 if meta.get("teams") and not meta.get("no_key") else 0
    return key_h + 24 + 34 * len(meta["legend"]) + 56 + 96


def start_page(height, meta, crest=True):
    """A blank page with the heading drawn: the crest, the title, and the rule of team colours. -> (image, draw)."""
    img = Image.new("RGB", (WIDTH, height), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, WIDTH, 12], fill=ACCENT)
    d.rectangle([0, 12, WIDTH, 15], fill=TRIM)
    left = MARGIN
    logo = _crest() if crest else None
    if logo is not None:
        size = 184
        logo = logo.resize((size, size), Image.LANCZOS)
        img.paste(logo, (MARGIN - 8, 40), logo)
        left = MARGIN + size + 20
    d.text((left, 76), meta["kicker"], font=font(24), fill=MUTED, anchor="lm")
    d.text((left, 168), meta["title"], font=font(84, True), fill="#FFFFFF", anchor="ls")
    d.text((left, 208), meta["subtitle"], font=font(27), fill=TRIM, anchor="lm")
    d.text((WIDTH - MARGIN, 76), meta["tag"], font=font(24, True), fill=MUTED, anchor="rm")
    d.text((WIDTH - MARGIN, 208), meta["count"], font=font(24), fill=MUTED, anchor="rm")
    teams = [t for t in meta.get("teams", ()) if t in TEAM_COLOUR]
    if teams:                                   # the rule under the heading is one stretch of colour per team
        seg = (WIDTH - 2 * MARGIN - 8 * (len(teams) - 1)) / len(teams)
        for k, t in enumerate(teams):
            x0 = MARGIN + k * (seg + 8)
            d.rounded_rectangle([x0, 238, x0 + seg, 245], radius=3, fill=TEAM_COLOUR[t])
    else:
        d.rounded_rectangle([MARGIN, 240, WIDTH - MARGIN, 243], radius=2, fill=ACCENT)
    return img, d


def column_heads(d, groups, columns):
    """A chip per group, then one rounded band with the column names."""
    for g, gl, gr in groups:
        f = font(19, True)
        w = d.textlength(g, font=f)
        cx = (gl + gr) / 2
        d.rounded_rectangle([cx - w / 2 - 16, 258, cx + w / 2 + 16, 292], radius=17, fill=BAND)
        d.text((cx, 275), g, font=f, fill=MUTED, anchor="mm")
    d.rounded_rectangle([MARGIN, 302, WIDTH - MARGIN, 348], radius=14, fill=BAND)
    for key, head, align, x in columns:
        d.text((x, 325), head, font=font(21, True), fill="#C3CAD8", anchor={"l": "lm", "r": "rm", "c": "mm"}[align])


def draw_rows(img, d, rows, columns, fmt, top=TOP, names=None, bold=("comp",), quiet_texts=("\u2014",)):
    """One rounded row per entry, filled in the team's colour (strongest on the left, a little deeper to the right).
    names maps a column key to the width its text may take (those columns are bold names, left-aligned); a "pos" column is the place, with round badges for the top three."""
    names = names if names is not None else {"driver": 480}
    for i, x in enumerate(rows):
        y0 = top + i * PITCH
        mid = y0 + ROW_H / 2
        team = x["team"] if x.get("team") in TEAM_COLOUR else ""
        strip = _row_strip(team, WIDTH - 2 * MARGIN, ROW_H)
        img.paste(strip, (MARGIN, y0), strip)
        ink, quiet = row_ink(team)
        for key, head, align, cx in columns:
            v = x.get(key)
            if key == "pos":
                if i < 3:
                    d.ellipse([cx - 22, mid - 22, cx + 22, mid + 22], fill=PODIUM[i], outline=BG, width=3)
                    d.text((cx, mid), str(v), font=font(26, True), fill="#14161C", anchor="mm")
                else:
                    d.text((cx, mid), str(v), font=font(27, True), fill=quiet, anchor="mm")
                continue
            if key in names:
                f = font(29, True)
                d.text((cx, mid), _fit(d, str(v), f, names[key]), font=f, fill=ink, anchor="lm")
                continue
            text = fmt(key, v)
            dash = text in quiet_texts
            d.text((cx, mid), text, font=font(28, key in bold and not dash), fill=quiet if dash else ink, anchor="rm" if align == "r" else "lm")


def finish_page(img, d, y, meta, height):
    """Under the rows (which end at y): the team key, the notes, the snapshot line and the footer. -> the PNG bytes."""
    y += 18
    if meta.get("teams") and not meta.get("no_key"):
        d.text((MARGIN, y + 20), "TEAMS", font=font(19, True), fill=MUTED, anchor="lm")
        cx = MARGIN + 100
        for t in meta["teams"]:
            f = font(23, True)
            w = d.textlength(t.upper(), font=f)
            d.rounded_rectangle([cx, y + 4, cx + w + 44, y + 36], radius=16, fill=TEAM_COLOUR.get(t, NEUTRAL_ROW))
            d.text((cx + 22, y + 20), t.upper(), font=f, fill=row_ink(t if t in TEAM_COLOUR else "")[0], anchor="lm")
            cx += w + 44 + 14
        y += 70
    y += 18
    for line in meta["legend"]:
        d.text((MARGIN, y), line, font=font(22), fill="#C3C9D5", anchor="lm")
        y += 34
    y += 6
    d.text((MARGIN, y), meta["snapshot"], font=font(20), fill=MUTED, anchor="lm")
    fy = height - 96
    d.rounded_rectangle([MARGIN, fy, WIDTH - MARGIN, fy + 3], radius=2, fill=ACCENT)
    d.text((MARGIN, fy + 52), meta["prepared_by"], font=font(25, True), fill="#FFFFFF", anchor="lm")
    d.text((WIDTH / 2, fy + 52), meta["center"], font=font(25), fill="#C3C9D5", anchor="mm")
    d.text((WIDTH - MARGIN, fy + 52), meta["date"], font=font(25), fill="#C3C9D5", anchor="rm")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def render_table(rows, meta, columns, groups, fmt, names=None, bold=("comp",), quiet_texts=("\u2014",), crest=True):
    """A ranking page of team-coloured rows with the given columns, as PNG bytes."""
    n = max(len(rows), 1)
    height = TOP + n * PITCH + tail_height(meta)
    img, d = start_page(height, meta, crest)
    column_heads(d, groups, columns)
    draw_rows(img, d, rows, columns, fmt, TOP, names, bold, quiet_texts)
    return finish_page(img, d, TOP + n * PITCH, meta, height)


def render_png(rows, meta=None, crest=True):
    """The alliance ranking sheet as PNG bytes."""
    return render_table(rows, meta or default_meta(rows), COLUMNS, GROUPS, _fmt, crest=crest)


def to_pdf(png_bytes):
    """The same page as a one-page PDF."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=150.0)
    return buf.getvalue()


def file_stem(now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return f"SCB Alliance Ranking {now:%Y-%m-%d}"
