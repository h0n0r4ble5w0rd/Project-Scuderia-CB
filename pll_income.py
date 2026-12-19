"""Coin income from the balance history, and how long an upgrade will take to afford.

The app logs the wallet on every sync (the PLL Inventory tab, one row per change). Payouts need the player's input in the game, so the
balance itself is the record: the difference between two readings is what came in. A change of more than SPIKE coins per day is far more
likely to be a purchase or a chest hoard being opened than normal income, and a drop is always spending, so neither counts as income.

Everything here is a pure function of the rows, so it is tested with made-up numbers.
"""
import datetime as dt
import statistics

SPIKE = 500        # coins per day: a bigger change is a purchase or an opened chest hoard, not income
MIN_INTERVALS = 4  # clean readings needed before any estimate is shown
MIN_DAYS = 4       # and they must cover at least this many days


def _when(text):
    """'2026-12-19 08:30' (UTC, as the Inventory tab writes it) -> datetime, or None."""
    t = str(text or "").strip().replace(" UTC", "")[:16]
    try:
        return dt.datetime.strptime(t, "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def readings(rows, owner):
    """PLL Inventory rows [Time, Owner, Coins, ...] -> [(date, coins)] for one owner: the last reading of each UTC day, oldest first."""
    last = {}
    for r in rows or []:
        if len(r) < 3 or str(r[1]).strip() != owner:
            continue
        w = _when(r[0])
        try:
            coins = int(float(str(r[2]).replace(",", "")))
        except ValueError:
            continue
        if w is None or coins < 0:
            continue
        if w.date() not in last or w >= last[w.date()][0]:
            last[w.date()] = (w, coins)
    return [(d, c) for d, (_, c) in sorted(last.items())]


def for_driver(rows, driver):
    """PLL Inventory rows -> ([(date, coins)], newest (date, coins) or None) for the game account tracked as this driver (column R, 'Tracked as').
    If more than one account is tracked as the same driver, the one with the most rows is used."""
    want = str(driver or "").strip().lower()
    mine = [r for r in rows or [] if len(r) > 17 and str(r[17]).strip().lower() == want and want]
    if not mine:
        return [], None
    count = {}
    for r in mine:
        count[str(r[1]).strip()] = count.get(str(r[1]).strip(), 0) + 1
    owner = max(count, key=lambda k: (count[k], k))
    pts = readings(mine, owner)
    return pts, (pts[-1] if pts else None)


def clean_rates(points, spike=SPIKE):
    """[(date, coins)] -> [(per_day_rate, days)] for each stretch between two readings that looks like plain income.
    A drop is spending; a rise of more than `spike` coins a day is a purchase refund or a chest hoard opened; neither is used."""
    out = []
    for (d0, c0), (d1, c1) in zip(points, points[1:]):
        days = (d1 - d0).days
        if days < 1:
            continue
        rate = (c1 - c0) / days
        if 0 <= rate <= spike:
            out.append((rate, days))
    return out


def income(points, spike=SPIKE):
    """-> {"per_day", "low", "high", "n", "days"} or None while there is not enough clean history.
    per_day is the median daily income, low/high the middle half of the readings (25th to 75th percentile); n counts the readings it rests on."""
    rates = clean_rates(points, spike)
    days = sum(d for _, d in rates)
    if len(rates) < MIN_INTERVALS or days < MIN_DAYS:
        return None
    vals = sorted(r for r, _ in rates)
    q = statistics.quantiles(vals, n=4, method="inclusive")
    return {"per_day": statistics.median(vals), "low": q[0], "high": q[2], "n": len(rates), "days": days}


def days_to_afford(cost, balance, est):
    """Whole days until `cost` coins are in hand, as a range -> (soonest, latest) or None. latest is None when the slow end of the
    estimate earns nothing. 0 means it can be bought now."""
    if not est:
        return None
    need = max(0.0, float(cost) - float(balance))
    if need == 0:
        return (0, 0)
    fast = est["high"] if est["high"] > 0 else est["per_day"]
    if fast <= 0:
        return None
    lo = -(-need // fast)
    hi = None if est["low"] <= 0 else -(-need // est["low"])
    return (int(lo), None if hi is None else int(hi))


def phrase(span):
    """(soonest, latest) -> a short, honest sentence fragment."""
    if span is None:
        return ""
    lo, hi = span
    if hi == 0:
        return "you can buy it now"
    if hi is None:
        return f"in about {lo} day(s) at the fastest, and longer if income stays slow"
    if lo == hi:
        return f"in about {lo} day(s)"
    return f"in about {lo} to {hi} days"
