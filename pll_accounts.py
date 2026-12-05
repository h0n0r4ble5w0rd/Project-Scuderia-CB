"""Personal accounts for claimed profiles. No streamlit imports.
Accounts tab columns: Username | Credential | Driver | Team | Handle | Status | Created | Last login | Role | Discord name
One row per linked driver, so one player can own several game accounts under one login."""
import hashlib
import hmac
import re
import secrets

HEADER = ["Username", "Credential", "Driver", "Team", "Handle", "Status", "Created", "Last login", "Role", "Discord name"]
ITER = 200000
USER_OK = re.compile(r"^[A-Za-z0-9_.\-]{3,24}$")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def hash_password(pw: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), ITER).hex()


def verify_password(pw: str, stored: str) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), ITER).hex(), digest)


def new_code() -> str:
    return "PLL-" + "".join(secrets.choice(ALPHABET) for _ in range(6))


def code_in_page(code: str, html: str) -> bool:
    return bool(code) and code.upper() in (html or "").upper()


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
