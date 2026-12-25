"""One tab per driver in the PLLDrivers sheet: what the game says about the account (wallet, car, crew, driver, combos, cards, loadout).
Race results are left out on purpose; they live in PLLTrack. Pure functions, no streamlit and no gspread."""
import pll_sheetstyle as SS

HIST_HEADER = ["Time (UTC)", "Coins", "Pit Bucks", "Level", "Cards", "Chests"]
HIST_COL = "H"          # history block starts here; the snapshot owns A:F
SNAP_COLS = "A1:F600"
HIST_MAX = 300
GROUP = {"Engine": "Main", "Handling": "Main", "Aerodynamics": "Main", "Reliability": "Main",
         "Tyre": "Crew", "Fuel": "Crew", "Mechanic": "Crew", "Composure": "Crew"}
STAT_ORDER = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]

HEADER_GREY = {"red": 0.847, "green": 0.847, "blue": 0.847}   # the house header fill used on every sheet the app makes
COL_WIDTHS = [(0, 1, 150), (1, 2, 170), (2, 3, 110), (3, 4, 200), (7, 8, 150), (8, 13, 85)]   # (first column, end column, pixels); H is the history time


def _rgb(hex_color):
    h = str(hex_color or "#9C9C9C").lstrip("#")
    if len(h) != 6:
        h = "9C9C9C"
    return {"red": round(int(h[0:2], 16) / 255, 3), "green": round(int(h[2:4], 16) / 255, 3), "blue": round(int(h[4:6], 16) / 255, 3)}


def format_requests(sheet_id, color_hex="#9C9C9C"):
    """The house look for a new driver tab as sheet requests: a grey bold header row over A:M, the top row frozen, set column widths and the team's tab colour."""
    reqs = [
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 13},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True, "foregroundColor": dict(SS.HEAD_TEXT)}, "backgroundColorStyle": {"rgbColor": HEADER_GREY}, "verticalAlignment": "MIDDLE"}},
                        "fields": "userEnteredFormat.textFormat.bold,userEnteredFormat.textFormat.foregroundColor,userEnteredFormat.backgroundColorStyle,userEnteredFormat.verticalAlignment"}},
        {"updateSheetProperties": {"properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 1}, "tabColorStyle": {"rgbColor": _rgb(color_hex)}},
                                   "fields": "gridProperties.frozenRowCount,tabColorStyle"}},
    ]
    for a, b, px in COL_WIDTHS:
        reqs.append({"updateDimensionProperties": {"range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": a, "endIndex": b}, "properties": {"pixelSize": px}, "fields": "pixelSize"}})
    # the wallet history block (H:M) reads as numbers with separators and light row banding; the snapshot beside it stays as written
    reqs.append(SS.number_format_request(sheet_id, 1, HIST_MAX + 1, 8, 13))
    reqs.append(SS.banding_request(sheet_id, 7, 13, HIST_MAX + 1))
    return reqs


def build_snapshot(driver, team, handle, g, inv, cards, equipped, unmapped, now):
    """-> (rows, header_rows). Rows are lists of up to 6 cells; header_rows are the 1-based row numbers to show in bold."""
    rows, heads = [], []

    def title(t):
        if rows:
            rows.append([])
        rows.append([t])
        heads.append(len(rows))

    def add(*cells):
        rows.append(list(cells))

    add("Driver", driver, "Team", team, "Handle", handle)
    heads.append(1)
    add("Last synced", now, "Source", "PLL game sync (garage and inventory pages)")
    add("Race results are not kept here. They stay in PLLTrack.")

    title("Wallet and level")
    add("Coins", g.get("coins"))
    add("Pit Bucks", g.get("pit_bucks"))
    add("Driver level", (g.get("driver") or {}).get("level"))

    car = g.get("car") or {}
    title("Car")
    add("Model", car.get("model"))
    add("Nitro", car.get("nitro"), "of", car.get("nitro_cap"))
    rows.append([])
    add("Group", "Part", "Level")
    heads.append(len(rows))
    parts = g.get("parts") or {}
    for p in [k for k in GROUP if k in parts] + [k for k in parts if k not in GROUP]:
        add(GROUP.get(p, "Branch"), p, parts[p])

    title("Driver stats")
    stats = (g.get("driver") or {}).get("stats") or {}
    for k in STAT_ORDER:
        if k in stats:
            add(k, stats[k])

    if g.get("combos"):
        title("Combos found in the game")
        add("Combo", "Strength %")
        heads.append(len(rows))
        for c in g["combos"]:
            add(c["name"], c["pct"])

    title("Equipped loadout")
    sk = next((e for e in equipped or [] if e["Type"] == "Skill"), None)
    sp = next((e for e in equipped or [] if e["Type"] == "Sponsor"), None)
    add("Skill", sk["Name"] if sk else "none", sk["Rarity"] if sk else "")
    add("Sponsor", sp["Name"] if sp else "none", sp["Rarity"] if sp else "")
    sl = (inv or {}).get("slots") or {}
    add("Slots", f"skill {sl.get('skill', '-')}", f"sponsor {sl.get('sponsor', '-')}")

    title("Cards")
    add("Type", "Name", "Rarity", "Copies", "Uses left", "Uses total")
    heads.append(len(rows))
    for c in cards or []:
        add(c["Type"], c["Name"], c["Rarity"], c["Copies"], c["Uses left"], c["Uses total"])
    if not cards:
        add("No cards read.")
    if unmapped:
        rows.append([])
        add("Not on the Skills or Sponsors tab yet:", ", ".join(unmapped))

    ch = (inv or {}).get("chests") or []
    title("Chests waiting")
    if ch:
        add("Chest", "Status", "Source")
        heads.append(len(rows))
        for c in ch:
            add(c["Chest"], c["Status"], c["Source"])
    else:
        add("None")
    return rows, heads


PART_ORDER = ["Engine", "Handling", "Aerodynamics", "Reliability", "Tyre", "Fuel", "Mechanic", "Composure"]


def build_starter(driver, team, handle, car=None, stats=None, level=""):
    """The page a driver has before their first game sync: same layout as build_snapshot, filled only with what the PLLStats sheet already holds.
    -> (rows, header_rows). The first sync replaces everything in A:F, so nothing here has to be kept."""
    rows, heads = [], []

    def title(t):
        if rows:
            rows.append([])
        rows.append([t])
        heads.append(len(rows))

    rows.append(["Driver", driver, "Team", team, "Handle", handle or ""])
    heads.append(1)
    rows.append(["Last synced", "never", "Source", "Waiting for this driver's first game sync. Until then this page shows what the stats sheet holds."])
    rows.append(["Race results are not kept here. They stay in PLLTrack."])
    title("Wallet and level")
    rows += [["Coins", "-"], ["Pit Bucks", "-"], ["Driver level", level if str(level) != "" else "-"]]
    title("Car")
    if car:
        rows.append(["Group", "Part", "Level"])
        heads.append(len(rows))
        for p in [k for k in PART_ORDER if k in car] + [k for k in car if k not in PART_ORDER]:
            rows.append([GROUP.get(p, "Branch"), p, car[p]])
    else:
        rows.append(["No car levels on the stats sheet yet."])
    title("Driver stats")
    got = [k for k in STAT_ORDER if k in (stats or {})]
    rows += [[k, stats[k]] for k in got] or [["No driver stats on the stats sheet yet."]]
    title("Equipped loadout")
    rows += [["Skill", "none", ""], ["Sponsor", "none", ""]]
    title("Cards")
    rows.append(["Type", "Name", "Rarity", "Copies", "Uses left", "Uses total"])
    heads.append(len(rows))
    rows.append(["No cards read."])
    title("Chests waiting")
    rows.append(["None"])
    return rows, heads


def history_row(g, inv, now):
    return [now, g.get("coins"), g.get("pit_bucks"), (g.get("driver") or {}).get("level"),
            sum(c["Copies"] for c in (inv or {}).get("cards", [])), len((inv or {}).get("chests") or [])]


def merge_history(existing, row):
    """existing = rows read from the history block (header first or not). -> header + the newest HIST_MAX rows with `row` added."""
    old = [r for r in (existing or []) if r and r[0] and r[0] != HIST_HEADER[0]]
    return [HIST_HEADER] + (old + [row])[-HIST_MAX:]


def find_tab_title(titles, name):
    """The tab already in the workbook that Google counts as `name`. Google keeps tab names unique without regard to capital letters,
    so asking for "Gregory" when the tab is "gregory" finds nothing by exact match, yet adding it is refused. Returns the real title, or None."""
    want = str(name or "").strip().casefold()
    exact = [t for t in titles if t == name]
    if exact:
        return exact[0]
    for t in titles:
        if str(t).strip().casefold() == want:
            return t
    return None


def safe_tab_name(driver):
    n = "".join(c for c in str(driver) if c not in "[]:*?/\\")[:90].strip()
    return n or "Driver"
