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


# ---------------------------------------------------------------- card names
def _toks(name):
    """Lower-case words of a card name with apostrophes dropped and hyphens read as spaces: "Prize-Money Backer" -> [prize, money, backer]."""
    s = str(name or "").lower().replace("’", "").replace("'", "").replace("-", " ")
    return [t for t in "".join(c if c.isalnum() or c == " " else " " for c in s).split() if t]


def match_card_name(game_name, sheet_names):
    """The sheet's short card name for a game card name, or None when none or several fit.
    The game writes "Turbocharger", "Daredevil's Charm", "Prize-Money Backer"; the sheet keeps "Turbo", "Daredevil", "Prize Money".
    A sheet name fits when its words appear in the game name in order and next to each other, and the last of them may be the start of a longer word."""
    g = _toks(game_name)
    best, score = [], 0
    for sn in sheet_names:
        s = _toks(sn)
        if not s or len(s) > len(g):
            continue
        for i in range(len(g) - len(s) + 1):
            win = g[i:i + len(s)]
            if win[:-1] != s[:-1]:
                continue
            last_ok = win[-1] == s[-1] or (len(s[-1]) >= 5 and win[-1].startswith(s[-1]))
            if last_ok:
                sc = sum(len(w) for w in s) * 2 + (1 if win == s else 0)
                if sc > score:
                    best, score = [sn], sc
                elif sc == score and sn not in best:
                    best.append(sn)
                break
    return best[0] if len(best) == 1 else None


def map_cards(game_cards, skill_names, sponsor_names):
    """game_cards from parse_inventory -> (cards with the sheet's names, aggregated; the game names that matched nothing).
    Each mapped card keeps the game's own name under 'Game name'."""
    out, left = {}, []
    for c in game_cards:
        names = skill_names if c["Type"] == "Skill" else sponsor_names
        sn = match_card_name(c["Name"], names)
        if sn is None:
            left.append(f"{c['Type']} {c['Name']}")
            continue
        k = (c["Type"], sn, c["Rarity"])
        a = out.setdefault(k, {**c, "Name": sn, "Game name": c["Name"], "Copies": 0, "Uses left": 0, "Uses total": 0, "Equipped": 0})
        for f in ("Copies", "Uses left", "Uses total", "Equipped"):
            a[f] += c[f]
    return sorted(out.values(), key=lambda a: (a["Type"], a["Name"], a["Rarity"])), sorted(set(left))


def map_equipped(equipped, skill_names, sponsor_names):
    res = []
    for e in equipped or []:
        sn = match_card_name(e["Name"], skill_names if e["Type"] == "Skill" else sponsor_names)
        res.append({**e, "Name": sn or e["Name"], "Known": sn is not None})
    return res


def handles_from_accounts(rows):
    """Accounts tab rows (header first) -> {driver: {'handle': ...}} for active claims. Used when Settings has no handle for a driver."""
    out = {}
    for r in rows[1:]:
        r = list(r) + [""] * 10
        if r[5].strip() == "Active" and r[2].strip() and r[4].strip():
            out.setdefault(r[2].strip(), {"handle": r[4].strip().lstrip("@")})
    return out
