"""Compares what the game says with what the sheet holds, and plans the updates. No streamlit imports, nothing is written here."""


def driver_for_handle(handles, handle):
    """handles = {driver: {'handle': ...}}. The driver whose saved handle matches (case-insensitive), or None when none or several match."""
    h = (handle or "").strip().lstrip("@").lower()
    hits = [d for d, i in handles.items() if h and str((i or {}).get("handle", "")).strip().lstrip("@").lower() == h]
    return hits[0] if len(hits) == 1 else None


def car_diff(sheet_levels, game_parts, sheet_cols):
    """-> (rows for display, {part: level} to write). Only parts that exist as columns on the Car tab; only values that differ."""
    rows, write = [], {}
    for p in sheet_cols:
        if p not in game_parts:
            continue
        cur, new = (sheet_levels or {}).get(p), int(game_parts[p])
        rows.append({"Part": p, "Sheet": "" if cur is None else cur, "Game": new, "Change": "" if cur == new else "update"})
        if cur != new:
            write[p] = new
    return rows, write


def driver_diff(sheet_stats, sheet_level, game_driver):
    """-> (rows, new stats dict, new level, changed?). Needs all six stats from the game, otherwise nothing is planned."""
    stats = (game_driver or {}).get("stats") or {}
    if len(stats) != 6 or game_driver.get("level") is None:
        return [], {}, None, False
    rows = [{"Stat": k, "Sheet": (sheet_stats or {}).get(k, ""), "Game": v, "Change": "" if (sheet_stats or {}).get(k) == v else "update"} for k, v in stats.items()]
    lv_cur = str(sheet_level).strip()
    rows.append({"Stat": "Level", "Sheet": lv_cur, "Game": game_driver["level"], "Change": "" if lv_cur == str(game_driver["level"]) else "update"})
    return rows, stats, int(game_driver["level"]), any(r["Change"] for r in rows)


def stash_plan(held, game_cards):
    """held = {(Type, Name, Rarity): uses} from the sheet; game_cards = rows from parse_inventory.
    -> (entries [(Type, Name, Rarity, uses)] to write, display rows). Cards the sheet holds but the game does not are set to 0."""
    want = {(c["Type"], c["Name"], c["Rarity"]): int(c["Uses left"]) for c in game_cards}
    entries, rows = [], []
    for k, u in sorted(want.items()):
        if held.get(k) != u:
            entries.append((*k, u))
            rows.append({"Type": k[0], "Name": k[1], "Rarity": k[2], "Sheet": held.get(k, 0), "Game": u, "Change": "update" if k in held else "add"})
    for k, u in sorted(held.items()):
        if k not in want and u > 0:
            entries.append((*k, 0))
            rows.append({"Type": k[0], "Name": k[1], "Rarity": k[2], "Sheet": u, "Game": 0, "Change": "set to 0"})
    return entries, rows
