"""Where Pit Bucks (PB) go. One rule: the Legendary chest at 100 PB is always the recommendation. Pure functions, no streamlit."""
LEGENDARY_PB = 100
LEGENDARY = "Legendary chest: 3 cards, gold 30% · platinum 45% · diamond 25% (400-1000 coins inside)"


def pb_advice(pb: int, label: str = "") -> dict:
    """What to do with `pb` Pit Bucks -> {'headline', 'detail', 'chests', 'left', 'need'}.
    Buy as many Legendary chests as the balance covers; below 100, save toward the next one and spend nothing else."""
    pb = max(0, int(pb or 0))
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
    for slot in sorted(wallets, key=lambda x: int(x.split("#")[1]) if "#" in x else 1):
        a = pb_advice(wallets[slot])
        out.append({"Account": slot.split("#")[1] if "#" in slot else "1", "Pit Bucks": int(wallets[slot] or 0), "Legendary chests": a["chests"],
                    "PB left": a["left"], "Recommendation": a["headline"].replace("buy", "Buy", 1) if a["chests"] else a["headline"].capitalize()})
    return out
