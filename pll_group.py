"""Group A, worked out from the player's own ladder rounds instead of asking.

Group A is the main group of a ladder round, often the one that decides promotion each week. Pit upgrades only pay off for a driver who is
in it round after round, so the planner leaves them out for anyone who is not. Edge's team perks make pit upgrades worth more there, so the
bar for Edge is lower.
"""
import re

WINDOW = 8          # the most recent rounds that show a group
MIN_KNOWN = 3       # fewer than this and the answer is "not enough rounds", never a guess
SHARE = 0.5         # share of those rounds in Group A that counts as consistently
SHARE_EDGE = 0.25
_GROUP = re.compile(r"^(?:GROUP|GRP|GR)?[\s.\-:]*([A-Z])(?:\b|\d|$)")


def letter(text):
    """'Group A' / 'A' / 'Grp. A' / 'a' -> 'A'; anything else -> ''."""
    m = _GROUP.match(str(text or "").strip().upper())
    return m.group(1) if m else ""


def assess(rounds, team=""):
    """rounds = parse_league_rounds output -> {"known", "a", "share", "bar", "qualifies"}.
    qualifies is True / False, or None when fewer than MIN_KNOWN of the latest rounds show a group."""
    seen = sorted((r for r in rounds or [] if letter(r.get("group"))), key=lambda r: r.get("round") or 0)[-WINDOW:]
    a = sum(1 for r in seen if letter(r.get("group")) == "A")
    bar = SHARE_EDGE if str(team).strip().lower() == "edge" else SHARE
    out = {"known": len(seen), "a": a, "share": (a / len(seen)) if seen else 0.0, "bar": bar, "qualifies": None}
    if len(seen) >= MIN_KNOWN:
        out["qualifies"] = out["share"] >= bar
    return out


def stored(text):
    """'5/8' -> (5, 8) or None."""
    m = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{1,2})\s*", str(text or ""))
    return (int(m[1]), int(m[2])) if m and int(m[2]) >= int(m[1]) else None


def from_stored(a, known, team=""):
    """The saved 'a of known' -> the same answer assess gives."""
    bar = SHARE_EDGE if str(team).strip().lower() == "edge" else SHARE
    out = {"known": known, "a": a, "share": (a / known) if known else 0.0, "bar": bar, "qualifies": None}
    if known >= MIN_KNOWN:
        out["qualifies"] = out["share"] >= bar
    return out


def sentence(res):
    """One line saying what was found, for the planner and the garage page."""
    if res["qualifies"] is None:
        return f"Not enough ladder rounds to tell yet ({res['known']} with a group shown, {MIN_KNOWN} needed)."
    pct = f"{round(res['bar'] * 100)}%"
    if res["qualifies"]:
        return f"You were in Group A in {res['a']} of your last {res['known']} rounds, so pit upgrades are included (the bar is {pct})."
    return f"You were in Group A in {res['a']} of your last {res['known']} rounds, under the {pct} bar, so pit upgrades are left out for now."
