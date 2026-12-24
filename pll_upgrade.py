"""What to work on next, and when each upgrade becomes affordable. Pure functions, no streamlit.

The order rules are the ones the alliance has settled on: the four main car parts in the order Handling, Engine, Aero, Reliability; driver stats one category at a time
(raise a category to 10, then the next one) in the order Pace, Nerve, Intel, Focus, Control, Craft.
"""
import pll_income as INC

MAIN_ORDER = ["Handling", "Engine", "Aero", "Reliability"]
DRIVER_ORDER = ["Pace", "Nerve", "Intel", "Focus", "Control", "Craft"]
CAP = 10


def _lv(levels, key):
    for k, v in (levels or {}).items():
        if str(k).strip().lower() == key.lower():
            try:
                return int(v)
            except (TypeError, ValueError):
                return None
    return None


def focus(levels, order, cap=CAP):
    """The first category in `order` that is below `cap` -> {"name", "level", "left", "next"} or None when all are done.
    left = levels still to go in that category; next = the category after it (or None). Categories with no level on file are skipped."""
    known = [(n, _lv(levels, n)) for n in order]
    known = [(n, v) for n, v in known if v is not None]
    for i, (n, v) in enumerate(known):
        if v < cap:
            rest = [m for m, w in known[i + 1:] if w < cap]
            return {"name": n, "level": v, "left": cap - v, "next": rest[0] if rest else None}
    return None


def eta_rows(steps, balance, est, n=5):
    """The first n steps of the buy list with the day each becomes affordable if the list is bought in order.
    steps = priority_plan steps ({"Upgrade", "Coins", "Running total"}); balance = coins in hand; est = income() result or None.
    -> [{"Upgrade", "Coins", "Running total", "Days": (soonest, latest) | None, "When": text}]"""
    out = []
    for s in (steps or [])[:n]:
        span = INC.days_to_afford(s["Running total"], balance, est)
        out.append({"Upgrade": s["Upgrade"], "Coins": s["Coins"], "Running total": s["Running total"], "Days": span, "When": INC.phrase(span)})
    return out


def eta_line(est, readings_n):
    """One honest sentence about the income the estimate rests on, or why there is none yet."""
    if not est:
        return f"Not enough balance history yet to estimate how long upgrades take ({readings_n} reading(s) so far; it needs a few days of syncs without a purchase)."
    return (f"About {est['per_day']:,.0f} coins a day (usually between {est['low']:,.0f} and {est['high']:,.0f}), from {est['n']} readings over {est['days']} days. "
            "Days with a purchase or a change over 500 are left out.")
