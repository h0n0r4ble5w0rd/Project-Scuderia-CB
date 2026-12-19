"""Best comebacks, kept per driver so the Discord bot can show them.

A comeback is a ladder round where the driver finished ahead of where they qualified: the places gained are qualifying place minus finishing place.
Only rounds that show both numbers count (a round the driver did not finish has no finishing place and is skipped). The best one per driver is kept
on the "Comebacks" tab and only replaced by a bigger one. The Daily race is not tracked: the daily results the app reads carry no start position.
"""
KIND = "Ladder"
HEADER = ["Driver", "Team", "Kind", "Places gained", "From", "To", "Track", "Round", "Saved"]


def best(rounds):
    """The biggest places gained in a list of parse_league_rounds rounds -> {"gain","from","to","track","round"}, or None when nobody gained a place.
    On equal gains the later round wins."""
    top = None
    for r in rounds or []:
        q, f = r.get("quali"), r.get("race")
        if not (isinstance(q, int) and isinstance(f, int)) or q <= f:
            continue
        cand = {"gain": q - f, "from": q, "to": f, "track": str(r.get("track") or "")[:60], "round": r.get("round") or 0}
        if top is None or (cand["gain"], cand["round"]) > (top["gain"], top["round"]):
            top = cand
    return top


def find(grid, driver, kind=KIND):
    """(sheet row number, places gained) of this driver's saved comeback on the tab grid (header in row 1), or None."""
    for i, r in enumerate(grid or []):
        if i and len(r) > 3 and str(r[0]).strip().lower() == str(driver).strip().lower() and str(r[2]).strip().lower() == kind.lower():
            try:
                return i + 1, int(float(r[3]))
            except (TypeError, ValueError):
                return i + 1, 0
    return None


def row_for(driver, team, cand, today, kind=KIND):
    return [driver, team, kind, cand["gain"], cand["from"], cand["to"], cand["track"], cand["round"], str(today)]


def top(grid, kind=KIND, hidden=(), n=5):
    """The n biggest saved comebacks of one kind -> [dict], biggest first. grid = the tab as read (header row first)."""
    if not grid:
        return []
    head = [str(c).strip() for c in grid[0]]
    out = []
    for r in grid[1:]:
        row = dict(zip(head, list(r) + [""] * (len(head) - len(r))))
        if str(row.get("Kind", "")).strip().lower() != kind.lower() or not str(row.get("Driver", "")).strip():
            continue
        if str(row.get("Team", "")).strip().lower() in {h.lower() for h in hidden}:
            continue
        try:
            row["gain"] = int(float(row.get("Places gained")))
        except (TypeError, ValueError):
            continue
        out.append(row)
    out.sort(key=lambda x: -x["gain"])
    return out[:n]
