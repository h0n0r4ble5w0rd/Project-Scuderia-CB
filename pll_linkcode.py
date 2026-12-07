"""One-time codes that link a driver's Instagram or email to their profile. No streamlit imports.
An admin issues a code for one driver and one channel (Instagram or email) and sends it to the driver by that channel (a DM, an email).
The driver pastes it in the app; if it is right, still open and for that driver, the channel is verified. Only a keyed hash of the code is stored,
so the sheet never holds a usable code, and an email address is never stored in full (only a masked form)."""
import datetime as dt
import hashlib
import hmac
import re
import secrets

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O or 1/I, so a code is hard to mistype
CHANNELS = ("Instagram", "Email")
HEADER = ["Code hash", "Driver", "Channel", "Contact", "Issued (UTC)", "Expires (UTC)", "Status", "Used (UTC)"]
DAYS = 7
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")


def new_code():
    """8 characters in two groups: ABCD-EFGH."""
    c = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{c[:4]}-{c[4:]}"


def normalise(text):
    return re.sub(r"[^A-Z0-9]", "", str(text or "").upper())


def digest(code, key):
    return hmac.new((key or "pll-link-codes").encode(), normalise(code).encode(), hashlib.sha256).hexdigest()


def clean_email(text):
    t = (text or "").strip()
    if not _EMAIL.match(t):
        raise ValueError("That is not an email address.")
    return t


def mask_email(email):
    name, _, host = email.partition("@")
    return f"{name[:1]}{'*' * max(2, min(len(name) - 1, 6))}@{host}"


def stamp(now):
    return now.strftime("%Y-%m-%d %H:%M")


def issue_row(driver, channel, contact, key, now=None):
    """-> (code to give the driver, the row to store). contact is the Instagram handle (already cleaned) or the full email (stored masked)."""
    if channel not in CHANNELS:
        raise ValueError("Pick Instagram or Email.")
    if not str(driver or "").strip() or not str(contact or "").strip():
        raise ValueError("A driver and a " + ("handle" if channel == "Instagram" else "email address") + " are needed.")
    now = now or dt.datetime.now(dt.timezone.utc)
    shown = mask_email(clean_email(contact)) if channel == "Email" else str(contact).lstrip("@")
    code = new_code()
    return code, [digest(code, key), driver, channel, shown, stamp(now), stamp(now + dt.timedelta(days=DAYS)), "open", ""]


def match(rows, code, driver, key, now=None):
    """rows = the tab without its header. -> (index in rows, row) for an open, unexpired code made for this driver.
    Raises ValueError with one plain message whatever was wrong, so a guess learns nothing."""
    now = now or dt.datetime.now(dt.timezone.utc)
    bad = ValueError("That code is not valid. Check it, or ask for a new one.")
    if len(normalise(code)) != 8:
        raise bad
    h = digest(code, key)
    for i, r in enumerate(rows):
        r = list(r) + [""] * (8 - len(r))
        if hmac.compare_digest(str(r[0]), h):
            try:
                exp = dt.datetime.strptime(r[5], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
            except Exception:
                raise bad
            if r[6] != "open" or exp < now or str(r[1]).strip().lower() != str(driver).strip().lower():
                raise bad
            return i, r
    raise bad


def verified(rows):
    """rows without header -> {driver: {"Instagram": handle, "Email": masked}} for used codes (the latest per channel wins)."""
    out = {}
    for r in rows:
        r = list(r) + [""] * (8 - len(r))
        if r[6] == "used" and r[2] in CHANNELS:
            out.setdefault(r[1], {})[r[2]] = r[3]
    return out
