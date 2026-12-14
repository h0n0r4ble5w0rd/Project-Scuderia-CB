"""Card scores (pure, no Streamlit): one 0-100 score per card and rarity, a rank for every card, and the sell/keep line by rarity.

Where a score comes from
  Yours   the Rating cell in the Skills or Sponsors tab. Plain stars still work (4, 4/5, ★★★★), and it can now be finer: 3.5, 7/10, 85/100 or 85%.
          A rating on one rarity's row rates that rarity alone; a rating on any row of the card covers the rarities that have none of their own.
  Auto    worked out from the card's own numbers against the other cards of its kind and rarity: Power (what it adds), Safety (how little its
          drawbacks take back) and Uses (how many uses a stack gives). A card the sheet has no numbers for yet has no Auto score.
  Score   Yours and Auto blended (Yours counts for 65%), or whichever one exists.
  Overall Score with a little tier credit (80% score, 20% rarity), which is what the rank follows, so a Diamond of average quality still sits above a
          Gold of average quality while a standout Gold beats a weak Diamond.

Sell or keep
  Bronze and Silver  Sell, whatever the card is and whatever it scores.
  Gold               Sell below a score of 65 (under about 3 1/4 stars), otherwise keep.
  Platinum, Diamond  Sell only well below the line (35 and 25, about 1 star), so they are usually kept.
  Gold, Platinum and Diamond are only judged once you have rated the card. A card that has just an Auto score is ranked, but never sold on that alone
  (the Auto score is relative: it says where a card stands among its peers, not that it is poor).
  A card in the current loadout is always kept, and a stash size nudges the lines (a small stash sells less, a large one sells more).
"""
from __future__ import annotations

import pll_logic as L

TIER_BASE = {r: i * 25 for i, r in enumerate(L.RARITY_ORDER)}   # Bronze 0 ... Diamond 100
SELL_ALWAYS = ("Bronze", "Silver")
SELL_BELOW = {"Gold": 65, "Platinum": 35, "Diamond": 25}         # score under this line is sold (standard stash)
PROFILE_SHIFT = {"thin": -10, "standard": 0, "deep": 10}
MANUAL_WEIGHT = 0.65
TIER_WEIGHT = 0.20
SKILL_PARTS = {"Power": 0.55, "Safety": 0.25, "Uses": 0.20}
SPONSOR_PARTS = {"Power": 0.75, "Uses": 0.25}
MIN_PEERS = 4   # fewer cards than this in a kind and rarity: compare against every rarity of the kind instead


parse_rating, to_stars = L.parse_rating, L.to_stars   # kept in pll_logic so the older star helpers can use them too


def manual_scores(rows) -> dict:
    """Rating cells -> {(name, rarity): 0-100}, plus {(name, ""): 0-100} (the first rating found for the card) as the fallback for rarities without their own."""
    out = {}
    for r in rows or []:
        name = str(r.get("Name", "")).strip().lower()
        v = parse_rating(r.get("Rating", ""))
        if not name or v is None:
            continue
        out.setdefault((name, str(r.get("Rarity", "")).strip()), v)
        out.setdefault((name, ""), v)
    return out


def _pct(v, vals) -> float:
    """Where v sits among vals, 0-100 (a tie counts half)."""
    if not vals:
        return 50.0
    below = sum(1 for x in vals if x < v)
    same = sum(1 for x in vals if x == v)
    return (below + 0.5 * same) / len(vals) * 100.0


def _group(items, rar):
    """Peers to compare a card against: its own kind and rarity, or the whole kind when that is too few."""
    same = [x for x in items if x["Rarity"] == rar]
    return same if len(same) >= MIN_PEERS else items


def _blend(parts: dict, weights: dict):
    got = {k: v for k, v in parts.items() if v is not None and k in weights}
    if not got:
        return None
    w = sum(weights[k] for k in got)
    return sum(v * weights[k] for k, v in got.items()) / w


def _auto(kind, rows):
    """Auto components for every row that has card data: {(name, rarity): {Power, Safety, Uses, Auto}}."""
    items = []
    for r in rows or []:
        name, rar = str(r.get("Name", "")).strip(), str(r.get("Rarity", "")).strip()
        if not name:
            continue
        uses = L.stack_size(r) or None
        if kind == "Skill":
            p = L.skill_profile(r)
            if p:
                items.append({"Name": name, "Rarity": rar, "power": p["gain"], "gain": p["gain"], "drawback": p["drawback"], "uses": uses})
        else:
            p = L.sponsor_profile(r)
            if p:
                items.append({"Name": name, "Rarity": rar, "power": p["value"], "gain": p["value"], "drawback": 0.0, "uses": uses})
    out, weights = {}, (SKILL_PARTS if kind == "Skill" else SPONSOR_PARTS)
    for it in items:
        peers = _group(items, it["Rarity"])
        power = _pct(it["power"], [x["power"] for x in peers])
        safety = None
        if kind == "Skill":
            tot = it["gain"] + it["drawback"]
            safety = 100.0 * it["gain"] / tot if tot > 0 else None
        uses = None
        if it["uses"]:
            ups = [x["uses"] for x in peers if x["uses"]]
            uses = _pct(it["uses"], ups) if len(ups) >= 2 else None
        parts = {"Power": power, "Safety": safety, "Uses": uses}
        out[(it["Name"].lower(), it["Rarity"])] = {**parts, "Auto": _blend(parts, weights)}
    return out


def _rank(vals_by_key: dict, reverse=True) -> dict:
    """Competition ranking (1, 2, 2, 4): equal scores share a rank."""
    order = sorted(vals_by_key.items(), key=lambda kv: (-kv[1] if reverse else kv[1], kv[0]))
    out, last, pos = {}, None, 0
    for i, (k, v) in enumerate(order, 1):
        if v != last:
            pos, last = i, v
        out[k] = pos
    return out


def score_cards(skills, sponsors) -> dict:
    """Every card row of both sheets -> {(kind, name_lower, rarity): record}. kind is 'Skill' or 'Sponsor'.
    record: Name, Rarity, Score, Manual, Auto, Power, Safety, Uses, Source ('Yours' | 'Blend' | 'Auto' | ''), Overall, Rank (within the kind), Tier rank (within kind and rarity)."""
    out = {}
    for kind, rows in (("Skill", skills), ("Sponsor", sponsors)):
        rows = [r for r in (rows or []) if str(r.get("Name", "")).strip()]
        man, auto = manual_scores(rows), _auto(kind, rows)
        for r in rows:
            name, rar = str(r.get("Name", "")).strip(), str(r.get("Rarity", "")).strip()
            key = (kind, name.lower(), rar)
            if key in out:
                continue
            a = auto.get((name.lower(), rar), {})
            m = man.get((name.lower(), rar), man.get((name.lower(), "")))
            au = a.get("Auto")
            if m is not None and au is not None:
                score, src = MANUAL_WEIGHT * m + (1 - MANUAL_WEIGHT) * au, "Blend"
            elif m is not None:
                score, src = m, "Yours"
            elif au is not None:
                score, src = au, "Auto"
            else:
                score, src = None, ""
            overall = None if score is None else (1 - TIER_WEIGHT) * score + TIER_WEIGHT * TIER_BASE.get(rar, 0)
            out[key] = {"Kind": kind, "Name": name, "Rarity": rar, "Score": score, "Manual": m, "Auto": au, "Power": a.get("Power"), "Safety": a.get("Safety"),
                        "Uses": a.get("Uses"), "Source": src, "Overall": overall, "Rank": None, "Tier rank": None}
    for kind in ("Skill", "Sponsor"):
        scored = {k: round(v["Overall"], 1) for k, v in out.items() if k[0] == kind and v["Overall"] is not None}
        for k, n in _rank(scored).items():
            out[k]["Rank"] = n
        for rar in L.RARITY_ORDER:
            tier = {k: round(v["Score"], 1) for k, v in out.items() if k[0] == kind and k[2] == rar and v["Score"] is not None}
            for k, n in _rank(tier).items():
                out[k]["Tier rank"] = n
    return out


def decision_score(rec) -> float | None:
    """The score the sell/keep advice may use: the card's Score once you have rated it, otherwise None (Auto alone never decides)."""
    return rec.get("Score") if rec and rec.get("Manual") is not None else None


def line(rarity, prof="standard"):
    """The score below which a card of this rarity is sold; None for Bronze and Silver (always sold) and for an unknown rarity."""
    base = SELL_BELOW.get(rarity)
    if base is None:
        return None
    return max(5, base + PROFILE_SHIFT.get(prof, 0))


def advice(score, rarity, prof="standard") -> str:
    """'Sell', 'Keep' or '' (nothing to go on). Bronze and Silver are always Sell."""
    if rarity in SELL_ALWAYS:
        return "Sell"
    cut = line(rarity, prof)
    if cut is None or score is None:
        return ""
    return "Sell" if score < cut else "Keep"


def why(score, rarity, prof="standard") -> str:
    """One short reason for the advice."""
    if rarity in SELL_ALWAYS:
        return f"{rarity} cards are sold for coins, whatever the card"
    cut = line(rarity, prof)
    if cut is None or score is None:
        return ""
    s = f"{score:.0f}"
    if score < cut:
        return f"{rarity} scoring {s}, under the {cut:.0f} line" + (" (Platinum and Diamond are only sold when clearly weak)" if rarity != "Gold" else "")
    return f"{rarity} scoring {s}" + (": usually kept" if rarity != "Gold" else ": worth holding")
