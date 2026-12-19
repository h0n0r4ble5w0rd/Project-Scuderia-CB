"""Keeps every driver's Discord roles in step with the league roster, so nobody has to hand them out.

Every member of the server whose nickname, display name or username equals a driver name in PLLStats (tab Driver: name, team) gets the Driver role and their team's role.
A team role the driver no longer belongs to (after a transfer) is taken away. The admin-kept tab "Discord Aliases" in PLLTrack (Driver | Discord ID or name) covers players
whose Discord name differs from their driver name. Members who match no driver are never touched, and no other role (Admin, App Tester, ...) is ever added or removed.

  python discord-bot/role_sync.py             sync now
  python discord-bot/role_sync.py --dry-run   print what would change and change nothing

Environment (set them as GitHub secrets, see .github/workflows/discord-role-sync.yml): DISCORD_BOT_TOKEN, DISCORD_GUILD_ID, GCP_SERVICE_ACCOUNT_JSON, PLLSTATS_ID and PLLTRACK_ID.
Needs in the Discord Developer Portal the "Server Members Intent" switched on, and on the server the bot's role above Driver and the five team roles, with Manage Roles.
The token is only ever read from the environment and is never printed."""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = "https://discord.com/api/v10"
DRIVER_ROLE = "Driver"
TEAM_ROLES = ("Edge", "BMW", "Carbon", "Ferrari", "Snow")
LEAD_ROLES = ("Principal", "Engineer")   # the game roles that count as leadership
MIN_DRIVERS = 3          # a roster smaller than this is a failed sheet read, not a league: nothing is changed
MAX_CHANGES = 250        # role changes in one run, at most (the next run carries on)
MAX_REMOVE_SHARE = 0.5   # more than this share of the matched drivers losing a team role at once looks like a broken roster: stop unless --force


def norm(s):
    return re.sub(r"\s+", " ", str(s or "").strip().lstrip("@")).lower()


def team_role(team):
    """The exact role name for a roster team cell ('bmw ' -> 'BMW'), or None."""
    t = norm(team)
    return next((r for r in TEAM_ROLES if r.lower() == t), None)


def member_names(m):
    """Every name a guild member goes by (nickname, display name, username), normalised. The same three names the /link claim code uses."""
    u = m.get("user") or {}
    return {n for n in (norm(m.get("nick")), norm(u.get("global_name")), norm(u.get("username"))) if n}


def lead_role(team):
    """'Edge' -> 'Edge Leadership'."""
    return f"{team} Leadership"


def parse_leaders(rows, roster):
    """Rows of the Team Handles tab (Our team | In-game team | Team page | Handle | Team role | Level | Roster driver | Handle status) -> (teams, {driver: team}).
    teams: every team that has at least one row, so its leadership roles may be changed. The dict holds each roster driver who is Principal or Engineer of the team
    the roster puts them in (a Principal row filed under another team does not count)."""
    by_name = {norm(d): d for d in roster}
    teams, leaders = set(), {}
    for r in rows or []:
        r = list(r) + [""] * (8 - len(r))
        team = team_role(r[0])
        if not team:
            continue
        teams.add(team)
        d = by_name.get(norm(r[6]))
        if d and str(r[4]).strip().title() in LEAD_ROLES and team_role(roster[d]) == team:
            leaders[d] = team
    return teams, leaders


def plan(roster, members, role_ids, aliases=(), leaders=None):
    """What to change. roster: {driver: team}. members: Discord guild member objects. role_ids: {role name: id} for the server.
    aliases: rows (driver, Discord ID or name). Returns {add: [(user_id, driver, role)], remove: [...], matched, unmatched, ambiguous, unknown_team, missing_roles}.
    Nothing is decided for a member that fits two drivers, or a driver that two members claim (unless exactly one of them is named by Discord ID in the aliases).
    leaders: None (leadership roles are left alone) or (teams, {driver: team}) from parse_leaders."""
    out = {"add": [], "remove": [], "matched": 0, "unmatched": 0, "ambiguous": [], "unknown_team": [], "missing_roles": []}
    by_name = {}
    for d in roster:
        by_name.setdefault(norm(d), []).append(d)
    alias_id, alias_name = {}, {}
    for r in aliases:
        if len(r) < 2 or not str(r[0]).strip() or not str(r[1]).strip():
            continue
        d, v = str(r[0]).strip(), str(r[1]).strip()
        target = alias_id if re.fullmatch(r"\d{15,25}", v) else alias_name
        target.setdefault(v if target is alias_id else norm(v), set()).add(d)
    hits = {}        # driver -> [(member, by_id)]
    for m in members:
        u = m.get("user") or {}
        if u.get("bot"):
            continue
        uid = str(u.get("id") or "")
        names = member_names(m)
        ids = {d for d in alias_id.get(uid, ()) if d in roster}
        cands = ids or ({d for n in names for d in by_name.get(n, ())} | {d for n in names for d in alias_name.get(n, ()) if d in roster})
        if not cands:
            out["unmatched"] += 1
        elif len(cands) > 1:
            out["ambiguous"].append(sorted(cands))
        else:
            hits.setdefault(next(iter(cands)), []).append((m, bool(ids)))
    for d, ms in sorted(hits.items()):
        if len(ms) > 1:
            by_id = [x for x in ms if x[1]]
            if len(by_id) != 1:
                out["ambiguous"].append([d])
                continue
            ms = by_id
        m = ms[0][0]
        want_team = team_role(roster[d])
        if not want_team:
            out["unknown_team"].append(d)
            continue
        out["matched"] += 1
        have = {rid for rid in (m.get("roles") or [])}
        uid = str((m.get("user") or {}).get("id"))
        for role in (DRIVER_ROLE, want_team):
            if role not in role_ids:
                if role not in out["missing_roles"]:
                    out["missing_roles"].append(role)
            elif role_ids[role] not in have:
                out["add"].append((uid, d, role))
        for role in TEAM_ROLES:
            if role != want_team and role in role_ids and role_ids[role] in have:
                out["remove"].append((uid, d, role))
        if leaders is not None:
            lead_teams, lead_of = leaders
            want_lead = lead_role(want_team) if lead_of.get(d) == want_team and want_team in lead_teams else None
            if want_lead:
                if want_lead not in role_ids:
                    if want_lead not in out["missing_roles"]:
                        out["missing_roles"].append(want_lead)
                elif role_ids[want_lead] not in have:
                    out["add"].append((uid, d, want_lead))
            for t in TEAM_ROLES:
                lr = lead_role(t)
                if lr != want_lead and t in lead_teams and lr in role_ids and role_ids[lr] in have:
                    out["remove"].append((uid, d, lr))
    return out


class Discord:
    """The few REST calls the sync needs. `send(method, path, body)` returns parsed JSON or None; it is replaced in the tests."""

    def __init__(self, token, guild, send=None, sleep=time.sleep):
        self.token, self.guild, self.sleep = token, guild, sleep
        self.send = send or self._send

    def _send(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(4):
            req = urllib.request.Request(API + path, data=data, method=method, headers={
                "Authorization": f"Bot {self.token}", "User-Agent": "DiscordBot (pll-role-sync, 1.0)", "Content-Type": "application/json",
                "X-Audit-Log-Reason": "PLL role sync"})
            try:
                raw = urllib.request.urlopen(req, timeout=15).read()
                return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:
                    try:
                        wait = float(json.loads(e.read() or b"{}").get("retry_after", 1))
                    except Exception:
                        wait = 1.0
                    self.sleep(min(max(wait, 0.2), 10))
                    continue
                raise
        return None

    def roles(self):
        return {r["name"]: r["id"] for r in (self.send("GET", f"/guilds/{self.guild}/roles") or [])}

    def members(self):
        out, after = [], "0"
        while True:
            page = self.send("GET", f"/guilds/{self.guild}/members?limit=1000&after={after}") or []
            out += page
            if len(page) < 1000:
                return out
            after = page[-1]["user"]["id"]

    def add_role(self, uid, rid):
        self.send("PUT", f"/guilds/{self.guild}/members/{uid}/roles/{rid}")

    def remove_role(self, uid, rid):
        self.send("DELETE", f"/guilds/{self.guild}/members/{uid}/roles/{rid}")


def apply(api, changes, role_ids, dry_run=False, limit=MAX_CHANGES):
    """Do the changes, removals first so a transfer never leaves two team roles. Returns {added, removed, failed, deferred}.
    A refusal on one member (their top role is above the bot's) does not stop the rest. In a dry run nothing is sent and the counts are what would happen."""
    todo = [("remove",) + c for c in changes["remove"]] + [("add",) + c for c in changes["add"]]
    n = {"added": 0, "removed": 0, "failed": 0, "deferred": max(len(todo) - limit, 0)}
    for kind, uid, driver, role in todo[:limit]:
        try:
            if not dry_run:
                (api.remove_role if kind == "remove" else api.add_role)(uid, role_ids[role])
            n["removed" if kind == "remove" else "added"] += 1
        except Exception:
            n["failed"] += 1
    return n


def check_safe(roster, result, force=False):
    """Returns a reason to stop, or ''. A near-empty roster or a roster that would strip most drivers' team roles is not trusted."""
    if len(roster) < MIN_DRIVERS:
        return f"the roster has only {len(roster)} driver(s): that looks like a failed sheet read, nothing changed"
    if not force and result["matched"] and len(result["remove"]) > MAX_REMOVE_SHARE * result["matched"] and len(result["remove"]) >= 3:
        return f"{len(result['remove'])} team roles would be removed from {result['matched']} matched drivers: that looks like a changed roster layout, nothing changed (use --force if it is real)"
    return ""


def sync(api, roster, aliases=(), dry_run=False, force=False, leaders=None):
    """One full pass. Returns a summary dict (no Discord ids, no tokens)."""
    role_ids = api.roles()
    result = plan(roster, api.members(), role_ids, aliases, leaders)
    why = check_safe(roster, result, force)
    summary = {"matched": result["matched"], "unmatched": result["unmatched"], "ambiguous": result["ambiguous"], "unknown_team": result["unknown_team"],
               "missing_roles": result["missing_roles"], "to_add": len(result["add"]), "to_remove": len(result["remove"]), "stopped": why, "dry_run": dry_run,
               "added": 0, "removed": 0, "failed": 0, "deferred": 0, "changes": [(d, "+" + r) for _, d, r in result["add"]] + [(d, "-" + r) for _, d, r in result["remove"]]}
    if why:
        return summary
    summary.update(apply(api, result, role_ids, dry_run))
    return summary


# ------------------------------------------------------------ sheets (kept apart from the pure parts above)
def read_sheets(env=os.environ):
    import gspread
    gc = gspread.service_account_from_dict(json.loads(env["GCP_SERVICE_ACCOUNT_JSON"]))
    drv = gc.open_by_key(env["PLLSTATS_ID"]).values_batch_get(["Driver!A2:B400"])["valueRanges"][0].get("values", [])
    roster = {r[0].strip(): (r[1].strip() if len(r) > 1 else "") for r in drv if r and r[0].strip()}
    aliases = []
    if env.get("PLLTRACK_ID"):
        try:
            aliases = gc.open_by_key(env["PLLTRACK_ID"]).values_batch_get(["'Discord Aliases'!A2:B500"])["valueRanges"][0].get("values", [])
        except Exception:
            aliases = []   # the tab is optional
    return roster, aliases


def read_leaders(roster, env=os.environ):
    """(teams, {driver: team}) from the Team Handles tab of PLLStats, or None when the tab cannot be read (leadership roles are then left alone)."""
    try:
        import gspread
        gc = gspread.service_account_from_dict(json.loads(env["GCP_SERVICE_ACCOUNT_JSON"]))
        rows = gc.open_by_key(env["PLLSTATS_ID"]).values_batch_get(["'Team Handles'!A2:H400"])["valueRanges"][0].get("values", [])
    except Exception:
        return None
    teams, leaders = parse_leaders(rows, roster)
    return (teams, leaders) if teams else None


def main(argv, env=os.environ):
    dry, force = "--dry-run" in argv, "--force" in argv
    for k in ("DISCORD_BOT_TOKEN", "DISCORD_GUILD_ID", "GCP_SERVICE_ACCOUNT_JSON", "PLLSTATS_ID"):
        if not env.get(k):
            print(f"Role sync not run: {k} is not set.")
            return 0
    try:
        roster, aliases = read_sheets(env)
        s = sync(Discord(env["DISCORD_BOT_TOKEN"], env["DISCORD_GUILD_ID"]), roster, aliases, dry, force, read_leaders(roster, env))
    except urllib.error.HTTPError as e:
        hint = {401: "the bot token was refused", 403: "the bot may not read the member list: switch on the Server Members Intent in the Developer Portal"}.get(e.code, f"Discord answered {e.code}")
        print(f"Role sync failed: {hint}.")
        return 1
    except Exception as e:
        print(f"Role sync failed: {type(e).__name__}.")
        return 1
    print(("DRY RUN: " if dry else "") + f"{s['matched']} drivers matched to Discord members, {s['unmatched']} members are not drivers.")
    if s["stopped"]:
        print("Stopped: " + s["stopped"])
        return 1
    print(f"Roles added: {s['added']}, removed: {s['removed']}, failed: {s['failed']}, left for the next run: {s['deferred']}.")
    for d, c in s["changes"][:40]:
        print(f"  {d}: {c}")
    if s["ambiguous"]:
        print("Skipped, fits more than one driver or member: " + "; ".join("/".join(a) for a in s["ambiguous"][:10]) + ". Add the player to the Discord Aliases tab by Discord ID.")
    if s["unknown_team"]:
        print("Skipped, the roster has no valid team for: " + ", ".join(s["unknown_team"][:10]))
    if s["missing_roles"]:
        print("These roles do not exist on the server: " + ", ".join(s["missing_roles"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
