"""Fills gaps in the Skills and Sponsors catalogs from cards players really hold. No streamlit imports.
A card's Use Count (uses on one copy) is the same at every rarity of a card, so a catalog row with no Use Count can take the count seen on any held
copy of that card, but only when every held copy agrees and the filled rows of the catalog show the rule holds. Nothing is guessed:
a card seen with disagreeing counts, or never held, is reported and left as it is."""
import pll_sync as PSY

RARITIES = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]


def _int(x):
    try:
        return int(float(str(x).strip()))
    except Exception:
        return None


def per_copy(cards, skill_names, sponsor_names):
    """PLL Cards rows (dicts with Type, Name, Rarity, Copies, Uses total; the game's own names) ->
    {(Type, sheet name): {rarity: set of uses per copy}}. Cards whose name matches no catalog name are returned separately as unknown."""
    out, unknown = {}, set()
    for c in cards:
        typ = str(c.get("Type", "")).strip()
        names = skill_names if typ == "Skill" else sponsor_names
        sn = PSY.match_card_name(str(c.get("Name", "")).strip(), names)
        cp, ut = _int(c.get("Copies")), _int(c.get("Uses total"))
        if sn is None:
            unknown.add((typ, str(c.get("Name", "")).strip(), str(c.get("Rarity", "")).strip()))
            continue
        if not cp or ut is None or cp < 1 or ut % cp:
            continue   # a count that does not split evenly over the copies is not a clean per-copy figure
        out.setdefault((typ, sn), {}).setdefault(str(c.get("Rarity", "")).strip(), set()).add(ut // cp)
    return out, sorted(unknown)


def plan(rows, held, unknown=(), kind="Skill"):
    """rows = catalog rows as (sheet row number, Name, Rarity, Use Count text); held = per_copy()'s first result.
    -> {"fill": [(row, value, why)], "conflicts": [text], "unseen": [card names with no Use Count and no held copy], "unknown": [...],
        "rule_holds": bool, "missing_rows": [(Name, Rarity)]}"""
    by_name = {}
    for r, name, rar, use in rows:
        by_name.setdefault(name, []).append((r, rar, _int(use)))
    # the rule only holds if every card that has Use Counts has the same one at all its rarities
    rule = all(len({u for _, _, u in v if u is not None}) <= 1 for v in by_name.values())
    fill, conflicts, unseen = [], [], []
    for name, v in by_name.items():
        have = {u for _, _, u in v if u is not None}
        seen = {u for rar, s in held.get((kind, name), {}).items() for u in s}
        if len(seen) > 1:
            conflicts.append(f"{name}: held copies show {sorted(seen)} uses per copy")
            continue
        if have and seen and have != seen:
            conflicts.append(f"{name}: catalog says {sorted(have)}, held copies show {sorted(seen)}")
            continue
        value = next(iter(have or seen), None)
        if value is None:
            if any(u is None for _, _, u in v):
                unseen.append(name)
            continue
        if not rule:
            continue
        for r, rar, u in v:
            if u is None:
                fill.append((r, value, "same at every rarity; seen on a held copy" if not have else "same at every rarity; the other rarities say so"))
    present = {(n, rar) for n, v in by_name.items() for _, rar, _ in v}
    missing = sorted((n, rar) for (t, n), rs in held.items() if t == kind for rar in rs if (n, rar) not in present)
    return {"fill": sorted(fill), "conflicts": conflicts, "unseen": sorted(unseen), "unknown": [list(u) for u in unknown if u[0] == kind], "rule_holds": rule, "missing_rows": missing}
