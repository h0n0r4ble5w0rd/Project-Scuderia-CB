"""One-time claim codes made by the Discord bot's /link command. No Streamlit. The code proves the person controls a Discord account whose
name matches the driver being claimed. Sheet tab 'Claim Codes': CodeHash | DiscordId | Names (lower-case, | separated) | Created | Expires | Used."""
import hashlib
import re
import time


def hash_code(code):
    return hashlib.sha256(re.sub(r"[^A-Z0-9]", "", str(code).upper()).encode()).hexdigest()


def check(rows, driver, code, now=None):
    """Returns (ok, message, sheet_row, discord_id). rows is the tab's values with the header first."""
    now = int(time.time()) if now is None else now
    h = hash_code(code)
    for i, r in enumerate(rows, start=1):
        if i == 1 or not r or r[0] != h:
            continue
        r = list(r) + [""] * (6 - len(r))
        if str(r[5]).strip():
            return False, "That code was already used. Type /link in Discord for a new one.", 0, ""
        try:
            if int(float(r[4])) < now:
                return False, "That code has expired. Type /link in Discord for a new one.", 0, ""
        except ValueError:
            return False, "That code is not valid.", 0, ""
        if str(driver).strip().lower() not in [n.strip() for n in str(r[2]).split("|")]:
            return False, "That code was made by a Discord account whose name does not match this driver.", 0, ""
        return True, "", i, str(r[1])
    return False, "That code is not valid. Type /link in the league Discord to get one.", 0, ""
