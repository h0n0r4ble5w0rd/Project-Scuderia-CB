"""Where Pit Bucks (PB) go. One rule: the Legendary chest at 100 PB is always the recommendation. Pure functions, no streamlit."""
LEGENDARY_PB = 100
LEGENDARY = "Legendary chest: 3 cards, gold 30% · platinum 45% · diamond 25% (400-1000 coins inside)"


def _pb(x) -> int:
    """A Pit Bucks figure from whatever the sheet or the game gave: 1,234 / '52' / 52.0 / blank / junk -> a whole number, never an error."""
    try:
        if isinstance(x, str):
            x = x.replace(",", "").replace(" ", "").strip()
        return max(0, int(float(x or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def _slot_no(slot) -> int:
    try:
        return int(str(slot).split("#")[1]) if "#" in str(slot) else 1
    except (IndexError, ValueError):
        return 1


def pb_advice(pb: int, label: str = "") -> dict:
    """What to do with `pb` Pit Bucks -> {'headline', 'detail', 'chests', 'left', 'need'}.
    Buy as many Legendary chests as the balance covers; below 100, save toward the next one and spend nothing else."""
    pb = _pb(pb)
    n, left = divmod(pb, LEGENDARY_PB)
    who = f"{label}: " if label else ""
    if n:
        head = f"{who}buy {n} Legendary chest{'s' if n > 1 else ''} for {n * LEGENDARY_PB} PB"
        det = LEGENDARY + (f". {left} PB left; {LEGENDARY_PB - left} more for the next one." if left else ".")
    else:
        head = f"{who}save, {LEGENDARY_PB - pb} PB to your next Legendary chest"
        det = f"You have {pb} PB. Do not spend Pit Bucks on anything else: the Legendary chest at {LEGENDARY_PB} PB is the one worth saving for. " + LEGENDARY + "."
    return {"headline": head, "detail": det, "chests": n, "left": left, "need": 0 if n else LEGENDARY_PB - pb}


def pb_rows(wallets: dict) -> list[dict]:
    """{slot: pb} -> table rows, one per linked account."""
    out = []
    for slot in sorted(wallets or {}, key=_slot_no):
        a = pb_advice(wallets[slot])
        out.append({"Account": str(_slot_no(slot)), "Pit Bucks": _pb(wallets[slot]), "Legendary chests": a["chests"],
                    "PB left": a["left"], "Recommendation": a["headline"].replace("buy", "Buy", 1) if a["chests"] else a["headline"].capitalize()})
    return out
