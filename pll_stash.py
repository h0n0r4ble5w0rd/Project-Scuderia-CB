"""Stash-aware card advice (pure, no Streamlit): a small stash has to keep everything that performs, a big stash can sell the surplus.

Three profiles:
  thin      few distinct cards. Every card is probably in use or needed soon, so only clearly useless ones (1 star, Gold or lower) are sold,
            and the keep list is ranked by performance so the strongest cards are the ones protected.
  standard  the original rule (L.SELL_BELOW).
  deep      a large stash. Sells more low and mid tier cards, and sells copies beyond what is needed (the reserve) even of cards worth keeping.
"""
from __future__ import annotations

import pll_logic as L

PROFILES = ["thin", "standard", "deep"]
THIN_BELOW, DEEP_BELOW = 20, 60   # distinct cards in the stash
DEEP_COPIES = 150                 # or this many cards in total
SELL_BELOW_THIN = {1: 2}                        # 1 star, up to Gold
SELL_BELOW_DEEP = {1: 4, 2: 4, 3: 3, 4: 2}      # 5 stars: never sold for rating alone
RESERVE = {5: 3, 4: 2, 3: 1}                    # copies worth holding of a card worth keeping (deep stash only)


def profile(distinct: int, total: int = 0, override: str = "") -> str:
    """Pick the profile from the size of the stash; a manual choice wins."""
    o = (override or "").strip().lower()
    if o in PROFILES:
        return o
    if distinct < THIN_BELOW:
        return "thin"
    return "deep" if distinct >= DEEP_BELOW or total >= DEEP_COPIES else "standard"


def perf_score(rating, rarity) -> float:
    """How much a card is worth holding for performance: star rating first, rarity second (so a 5 star Bronze still beats a 3 star Diamond)."""
    return int(rating or 0) * 10 + L.rarity_index(rarity)


def advise(rating, rarity, prof="standard", copies=None, using=False):
    """-> (verdict, sell_count, why). verdict is Sell, Keep, Surplus (sell some copies) or '' (unrated).
    sell_count is how many copies to sell (None when the stack size is unknown or the whole thing goes)."""
    r = int(rating or 0)
    if using:
        return "Keep", 0, "In your current loadout"
    if not r:
        return "", 0, ""
    if prof == "thin":
        lim = SELL_BELOW_THIN.get(r)
        if lim is not None and L.rarity_index(rarity) <= lim:
            return "Sell", copies, f"{r} star {rarity}: your stash is small, so only clearly weak cards go"
        return "Keep", 0, "Small stash: every card that performs stays"
    if prof == "deep":
        lim = SELL_BELOW_DEEP.get(r)
        if lim is not None and L.rarity_index(rarity) <= lim:
            return "Sell", copies, f"{r} star {rarity}: a deep stash can sell this tier"
        keep_n = RESERVE.get(r)
        if keep_n and copies is not None and copies > keep_n:
            return "Surplus", copies - keep_n, f"Keep {keep_n} of this card, sell the other {copies - keep_n}"
        return "Keep", 0, "Rated well enough to keep"
    a = L.sell_advice(rating, rarity)
    if a == "Sell":
        return "Sell", copies, f"{r} star card, {rarity} is below the keep line"
    return ("Keep", 0, "Rated well enough to keep") if a else ("", 0, "")
