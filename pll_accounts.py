"""Personal accounts for claimed profiles. No streamlit imports.
Accounts tab columns: Username | Credential | Driver | Team | Handle | Status | Created | Last login | Role | Discord name
One row per linked driver, so one player can own several game accounts under one login."""
import hashlib
import hmac
import re
import secrets

INDEPENDENT = "Independent"   # label for a tracked player outside the five teams: owned by a login, not a team
HEADER = ["Username", "Credential", "Driver", "Team", "Handle", "Status", "Created", "Last login", "Role", "Discord name"]
ITER = 200000
USER_OK = re.compile(r"^[A-Za-z0-9_.\-]{3,24}$")


def hash_password(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), ITER).hex()


def verify_password(pw: str, stored: str) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), ITER).hex(), digest)


def check_username(u: str, reserved, rows) -> str:
    """Returns an error message, or '' when the username is fine."""
    u = (u or "").strip()
    if not USER_OK.match(u):
        return "Usernames are 3 to 24 characters: letters, numbers, dots, dashes and underscores."
    if u.lower() in {str(r).lower() for r in reserved}:
        return "That username is reserved."
    if any(str(r[0]).strip().lower() == u.lower() for r in rows if r):
        return "That username is taken."
    return ""


def check_password(pw: str, pw2: str) -> str:
    if len(pw or "") < 8:
        return "Use at least 8 characters."
    if pw != pw2:
        return "The two passwords do not match."
    return ""


def _row(r):
    r = list(r) + [""] * (len(HEADER) - len(r))
    return dict(zip(HEADER, [str(x).strip() for x in r[:len(HEADER)]]))


def user_links(rows, username):
    """All linked-driver rows of one username (case-insensitive), as dicts with a 1-based sheet row in '_row'."""
    out = []
    for i, r in enumerate(rows):
        if i and r and str(r[0]).strip().lower() == (username or "").strip().lower():
            out.append({**_row(r), "_row": i + 1})
    return out


def claimed_by(rows, driver=None, handle=None):
    """The row that already holds this driver or this handle (any status), else None."""
    for i, r in enumerate(rows):
        if i and r:
            x = _row(r)
            if (driver and x["Driver"].lower() == driver.strip().lower()) or (handle and x["Handle"].lower() == handle.strip().lstrip("@").lower()):
                return {**x, "_row": i + 1}
    return None


def active_claim(rows, driver):
    """The Active account row that owns this driver, else None. A pending claim does not lock the driver."""
    for i, r in enumerate(rows):
        if i and r:
            x = _row(r)
            if x["Driver"].strip().lower() == str(driver).strip().lower() and x["Status"] == "Active":
                return {**x, "_row": i + 1}
    return None


def resolve_access(links, teams, roster=None):
    """What one username may see, worked out only from its Accounts rows.
    -> {"role": "admin" | a team | None, "own": {driver: handle}, "why": text}.
    Admin needs an Active row whose Role is exactly "admin" (any capitals); a pending, removed or mistyped row never counts.
    A team is the current roster team of the driver when the roster knows it, else the Team written on the row, and it must be one of `teams`."""
    roster = roster or {}
    active = [x for x in links if str(x.get("Status", "")).strip().lower() == "active"]

    def team_of(x):
        t = (roster.get(x["Driver"], {}) or {}).get("team") or x.get("Team", "")
        t = str(t).strip()
        if t.lower() == INDEPENDENT.lower():   # a tracked player outside our teams: owned, but never a team role
            return INDEPENDENT
        return next((c for c in teams if c.lower() == t.lower()), "")

    ok = [x for x in active if team_of(x)]
    if not ok:
        return {"role": None, "own": {}, "teams": [], "why": "no active claim"}
    own = {x["Driver"]: x["Handle"] for x in ok}
    real = [x for x in ok if team_of(x) != INDEPENDENT]
    teams_ok = []
    for x in real:
        if team_of(x) not in teams_ok:
            teams_ok.append(team_of(x))
    if not teams_ok:
        teams_ok = [INDEPENDENT]
    if any(str(x.get("Role", "")).strip().lower() == "admin" for x in active):
        return {"role": "admin", "own": own, "teams": teams_ok, "why": "Role column says admin"}
    lead = (real or ok)[0]
    return {"role": team_of(lead), "own": own, "teams": teams_ok, "why": "team of " + lead["Driver"]}


def audit(rows, teams, roster=None):
    """One line per username for the admin page: what access it gets and anything that looks wrong. -> list of dicts."""
    roster = roster or {}
    names = []
    for i, r in enumerate(rows):
        if i and r and str(r[0]).strip() and str(r[0]).strip().lower() not in [n.lower() for n in names]:
            names.append(str(r[0]).strip())
    out = []
    for n in names:
        links = user_links(rows, n)
        acc = resolve_access(links, teams, roster)
        flags = []
        for x in links:
            role = x["Role"].strip()
            if role and role.lower() not in ("admin", "driver"):
                flags.append(f"Role '{role}' is not admin, ignored (row {x['_row']})")
            elif role and x["Status"].strip().lower() != "active":
                flags.append(f"Role admin on a {x['Status'] or 'blank'} row, ignored (row {x['_row']})")
            if x["Driver"] not in roster and roster:
                flags.append(f"{x['Driver']} is not on the roster (row {x['_row']})")
            else:
                rt = (roster.get(x["Driver"], {}) or {}).get("team", "")
                if rt and rt.lower() != x["Team"].strip().lower():
                    flags.append(f"Row says team {x['Team'] or 'blank'}, roster says {rt} (row {x['_row']})")
        out.append({"Username": n, "Access": acc["role"] or "none (waiting)", "Drivers": ", ".join(acc["own"]) or "-", "Flags": "; ".join(flags)})
    return out


def fixes(rows, teams, roster):
    """Safe clean-ups for the Accounts tab: [(1-based row, column letter, new value, reason)].
    Team follows the roster; a blank or stray Role becomes driver; 'Admin' is written as 'admin'. Never makes anyone an admin."""
    out = []
    for i, r in enumerate(rows):
        if not (i and r and str(r[0]).strip()):
            continue
        x = _row(r)
        rt = (roster.get(x["Driver"], {}) or {}).get("team", "")
        rt = next((c for c in teams if c.lower() == rt.strip().lower()), "")
        if rt and rt != x["Team"]:
            out.append((i + 1, "D", rt, f"{x['Username']}: team {x['Team'] or 'blank'} to {rt}"))
        role = x["Role"]
        if not role:
            out.append((i + 1, "I", "driver", f"{x['Username']} ({x['Driver']}): Role filled in as driver"))
        elif role not in ("admin", "driver"):
            if role.lower() in ("admin", "driver"):
                out.append((i + 1, "I", role.lower(), f"{x['Username']}: '{role}' written as '{role.lower()}'"))
            else:
                out.append((i + 1, "I", "driver", f"{x['Username']}: stray Role '{role}' replaced with driver"))
    return out
