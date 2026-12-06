"""One tab per driver in the PLLDrivers sheet: what the game says about the account (wallet, car, crew, driver, combos, cards, loadout).
Race results are left out on purpose; they live in PLLTrack. Pure functions, no streamlit and no gspread."""

HIST_HEADER = ["Time (UTC)", "Coins", "Pit Bucks", "Level", "Cards", "Chests"]
HIST_COL = "H"          # history block starts here; the snapshot owns A:F
SNAP_COLS = "A1:F600"
HIST_MAX = 300
GROUP = {"Engine": "Main", "Handling": "Main", "Aerodynamics": "Main", "Reliability": "Main",
         "Tyre": "Crew", "Fuel": "Crew", "Mechanic": "Crew", "Composure": "Crew"}
STAT_ORDER = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]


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


def history_row(g, inv, now):
    return [now, g.get("coins"), g.get("pit_bucks"), (g.get("driver") or {}).get("level"),
            sum(c["Copies"] for c in (inv or {}).get("cards", [])), len((inv or {}).get("chests") or [])]


def merge_history(existing, row):
    """existing = rows read from the history block (header first or not). -> header + the newest HIST_MAX rows with `row` added."""
    old = [r for r in (existing or []) if r and r[0] and r[0] != HIST_HEADER[0]]
    return [HIST_HEADER] + (old + [row])[-HIST_MAX:]


def safe_tab_name(driver):
    n = "".join(c for c in str(driver) if c not in "[]:*?/\\")[:90].strip()
    return n or "Driver"
