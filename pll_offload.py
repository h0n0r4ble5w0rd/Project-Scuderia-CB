"""Teams that are offloaded from the app.

A hidden team keeps its place in the sheets but disappears from every table, ranking, pair list, roster and login in the app.
An admin can still pick it as a team to look at, and sees it empty. The switch is the HIDDEN_TEAMS value under [app] in the
secrets: a comma list of team names, "none" to show every team again. When the value is missing, DEFAULT_HIDDEN applies.

Pure functions only (no Streamlit), so the rules are tested in tests/test_offload.py.
"""
from __future__ import annotations

TEAMS_ALL = ["Edge", "BMW", "Carbon", "Ferrari", "Snow"]
DEFAULT_HIDDEN = "Ferrari"


def parse_hidden(raw=None, all_teams=None) -> set:
    """The set of hidden team names from the setting text. None means the default; "none" or an empty-looking value means nothing is hidden."""
    teams = list(all_teams or TEAMS_ALL)
    text = DEFAULT_HIDDEN if raw is None else str(raw)
    by_lower = {t.lower(): t for t in teams}
    out = set()
    for part in text.replace(";", ",").split(","):
        p = part.strip().lower()
        if p in by_lower:
            out.add(by_lower[p])
    return out


def public_teams(hidden, all_teams=None) -> list:
    """The teams the app shows and signs in: every team that is not hidden, in the usual order."""
    return [t for t in (all_teams or TEAMS_ALL) if t not in set(hidden or ())]


def _col(df, name):
    return name in getattr(df, "columns", ())


def _names(df, col):
    return {str(x).strip() for x in df[col].tolist()} if _col(df, col) else set()


def hidden_drivers(drivers, hidden) -> set:
    """Names of the drivers whose team is hidden, from the driver table (Driver and Team columns)."""
    if not hidden or drivers is None or not _col(drivers, "Team") or not _col(drivers, "Driver"):
        return set()
    hid = set(hidden)
    rows = drivers[drivers["Team"].astype(str).str.strip().isin(hid)]
    return {str(x).strip() for x in rows["Driver"].tolist() if str(x).strip()}


def _drop_team(df, hidden):
    if df is None or not _col(df, "Team") or not hidden:
        return df
    return df[~df["Team"].astype(str).str.strip().isin(set(hidden))].copy()


def _drop_drivers(df, names, cols=("Driver",)):
    if df is None or not names:
        return df
    keep = None
    for c in cols:
        if _col(df, c):
            m = ~df[c].astype(str).str.strip().isin(names)
            keep = m if keep is None else (keep & m)
    return df if keep is None else df[keep].copy()


def strip(d: dict, hidden) -> dict:
    """A copy of the loaded data without the hidden teams: their drivers, rows, handles and pair partners. The input is not changed.
    Tables are matched by their Team column where they have one and by driver name otherwise, so a hidden driver cannot come back through the car or loadout tables."""
    if not hidden:
        return d
    out = dict(d)
    names = hidden_drivers(d.get("drivers"), hidden)
    for key in ("drivers", "ovr", "teams", "log", "stash", "syn"):
        if key in out:
            out[key] = _drop_team(out[key], hidden)
    for key in ("ovr", "car", "log", "stash"):
        if key in out:
            out[key] = _drop_drivers(out[key], names)
    if "syn" in out:
        out["syn"] = _drop_drivers(out["syn"], names, ("Driver 1", "Driver 2"))
    for key in ("handles", "ballast_rec", "assign", "rr"):
        if isinstance(out.get(key), dict):
            out[key] = {k: v for k, v in out[key].items() if str(k).strip() not in names}
    if "ovr" in out:
        out["ovr"] = renumber_ranks(out["ovr"])
    if "teams" in out:
        out["teams"] = recount_top10(out["teams"], out.get("ovr"))
    return out


def renumber_ranks(ovr, col="Rank"):
    """The sheet ranks every driver, hidden ones too, so once a team is gone the places have holes (1, 2, 4, 5 ...). This closes them: the order the sheet gave is kept,
    ties still share a place, and a driver with no rank stays without one. A table with no Rank column comes back unchanged."""
    if ovr is None or not _col(ovr, col):
        return ovr
    import pandas as pd
    out = ovr.copy()
    out[col] = pd.to_numeric(out[col], errors="coerce").rank(method="min")
    return out


def recount_top10(teams, ovr, col="Drivers in composite top 10", top=10):
    """The Teams tab counts a team's drivers in the alliance top 10 from the full field. Counted again here from the ranks that are left (see renumber_ranks)."""
    if teams is None or not _col(teams, col) or not _col(teams, "Team") or ovr is None or not _col(ovr, "Rank") or not _col(ovr, "Team"):
        return teams
    import pandas as pd
    r = pd.to_numeric(ovr["Rank"], errors="coerce")
    inside = ovr[r <= top]["Team"].astype(str).str.strip().value_counts()
    out = teams.copy()
    out[col] = [int(inside.get(str(t).strip(), 0)) for t in out["Team"]]
    return out


def strip_roster(roster: dict, hidden) -> dict:
    """The roster (driver -> {team, handle}) without drivers on a hidden team."""
    if not hidden:
        return roster
    hid = set(hidden)
    return {k: v for k, v in roster.items() if str((v or {}).get("team", "")).strip() not in hid}
