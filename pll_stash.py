"""Stash-aware card advice (pure, no Streamlit). The sell/keep line itself lives in pll_cardscore:
  Bronze and Silver are always sold, Gold by score, Platinum and Diamond by score but usually kept (and a card in the current loadout is always kept).

The stash size only nudges the lines and the spare copies:
  thin      few distinct cards. Every card is probably in use or needed soon, so the Gold, Platinum and Diamond lines drop (fewer cards go),
            and the keep list is ranked by score so the strongest cards are the ones protected.
  standard  the usual lines.
  deep      a large stash. The lines rise (more go), and copies beyond what is needed (the reserve) are sold even of cards worth keeping.
"""
from __future__ import annotations

import pll_cardscore as CS
import pll_logic as L

PROFILES = ["thin", "standard", "deep"]
THIN_BELOW, DEEP_BELOW = 20, 60   # distinct cards in the stash
DEEP_COPIES = 150                 # or this many cards in total
RESERVE = [(80, 3), (65, 2), (0, 1)]   # (score at least, copies worth holding) of a card worth keeping (deep stash only)


def profile(distinct: int, total: int = 0, override: str = "") -> str:
    """Pick the profile from the size of the stash; a manual choice wins."""
    o = (override or "").strip().lower()
    if o in PROFILES:
        return o
    if distinct < THIN_BELOW:
        return "thin"
    return "deep" if distinct >= DEEP_BELOW or total >= DEEP_COPIES else "standard"


def perf_score(score, rarity) -> float:
    """How much a card is worth holding for performance: its score first, rarity second (so a card that scores 90 as a Bronze still beats a 60 Diamond)."""
    return float(score or 0) + L.rarity_index(rarity) / 10.0


def advise(score, rarity, prof="standard", copies=None, using=False):
    """-> (verdict, sell_count, why). verdict is Sell, Keep, Surplus (sell some copies) or '' (no score and not a Bronze or Silver).
    score is the card's 0-100 score (None when it has no rating or card data). sell_count is how many copies to sell (None when the stack size is unknown or the whole thing goes)."""
    if using:
        return "Keep", 0, "In your current loadout"
    a = CS.advice(score, rarity, prof)
    if not a:
        return "", 0, ""
    if a == "Sell":
        return "Sell", copies, CS.why(score, rarity, prof)
    if prof == "deep":
        keep_n = next(n for lo, n in RESERVE if score >= lo)
        if copies is not None and copies > keep_n:
            return "Surplus", copies - keep_n, f"Keep {keep_n} of this card, sell the other {copies - keep_n}"
    return "Keep", 0, CS.why(score, rarity, prof)
