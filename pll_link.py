"""Direct link to a player's Pit Lane Legends account. No streamlit imports.

PLL has no passwords. Its email sign-in is two calls: POST /api/auth/email/start {email} (the game emails a 6-digit code), then
POST /api/auth/email/verify {email, code}, which answers with a session cookie. This module does exactly that, keeps only the cookie
(sealed with a key from the app's secrets), and reads the player's own data with it. The email address and the code are never stored.

Safety rules kept here:
- nothing from the game is trusted: numbers are range-checked, text is length-capped
- cookies and codes never appear in errors or logs
- only the fixed PLL host is ever contacted
"""
import base64
import hashlib
import hmac
import http.cookies
import json
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://racing.mdesigns.dk"
UA = "PLLAssistant/2.1 (own-account link, on request)"
EMAIL_OK = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")
CODE_OK = re.compile(r"^\d{6}$")
MAX_BODY = 2_000_000


# ------------------------------------------------------------------ sealing (encrypt then MAC, standard library only)
def _k(key, label):
    return hmac.new(key.encode(), label, hashlib.sha256).digest()


def seal(key, text, ad=""):
    """Encrypts text so it can sit in a sheet. ad (for example the username) is bound in: a blob copied to another row will not open."""
    if len(key or "") < 24:
        raise ValueError("The link key is missing or too short")
    nonce = secrets.token_bytes(16)
    ek, mk = _k(key, b"enc"), _k(key, b"mac")
    data = text.encode()
    stream = b"".join(hmac.new(ek, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest() for i in range(len(data) // 32 + 1))
    ct = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(mk, ad.encode() + b"|" + nonce + ct, hashlib.sha256).digest()
    return "v1." + ".".join(base64.urlsafe_b64encode(x).decode().rstrip("=") for x in (nonce, ct, tag))


def unseal(key, blob, ad=""):
    """The original text, or None if the blob is damaged, was made with another key, or belongs to another user."""
    try:
        v, n, c, t = str(blob).split(".")
        if v != "v1":
            return None
        pad = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
        nonce, ct, tag = pad(n), pad(c), pad(t)
        ek, mk = _k(key, b"enc"), _k(key, b"mac")
        if not hmac.compare_digest(tag, hmac.new(mk, ad.encode() + b"|" + nonce + ct, hashlib.sha256).digest()):
            return None
        stream = b"".join(hmac.new(ek, nonce + i.to_bytes(8, "big"), hashlib.sha256).digest() for i in range(len(ct) // 32 + 1))
        return bytes(a ^ b for a, b in zip(ct, stream)).decode()
    except Exception:
        return None


# ------------------------------------------------------------------ HTTP
def _request(path, payload=None, cookies=None, timeout=15, base=None):
    """Returns (status, parsed json or None, text, set-cookie header list)."""
    url = (base or BASE) + path
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.8"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed host
            body, status, sc = r.read(MAX_BODY).decode("utf-8", "replace"), r.status, r.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as e:
        body, status, sc = (e.read(MAX_BODY).decode("utf-8", "replace") if e.fp else ""), e.code, (e.headers.get_all("Set-Cookie") or [])
    except Exception:
        return 0, None, "", []
    try:
        parsed = json.loads(body)
    except Exception:
        parsed = None
    return status, parsed, body, sc


def _cookies(set_cookie_headers):
    out = {}
    for h in set_cookie_headers:
        c = http.cookies.SimpleCookie()
        try:
            c.load(h)
        except Exception:
            continue
        for k, m in c.items():
            if m.value:
                out[k] = m.value
    return out


def _err(parsed, status):
    """A short, safe message for the player."""
    if status == 0:
        return "Could not reach the game right now. Try again in a minute."
    if status == 429:
        return "The game says too many tries. Wait a few minutes."
    code = (parsed or {}).get("code", "") if isinstance(parsed, dict) else ""
    return {"errors.notLoggedIn": "The game session has ended.",
            "errors.login.codeNotFound": "The game did not find that code. It may already have been used, or it has expired. Ask for a new one."}.get(code, f"The game said no (code {status}).")


def start_login(email, base=None):
    """Asks the game to email a 6-digit code. Returns (ok, message)."""
    email = (email or "").strip()
    if not EMAIL_OK.match(email):
        return False, "That does not look like an email address."
    st, js, _, _ = _request("/api/auth/email/start", {"email": email}, base=base)
    return (True, "Code sent. Check your email.") if 200 <= st < 300 else (False, _err(js, st))


def verify_login(email, code, base=None):
    """Swaps the emailed code for a session. Returns (ok, cookies dict or None, message)."""
    code = (code or "").strip().replace(" ", "")
    if not CODE_OK.match(code):
        return False, None, "The code is 6 digits."
    st, js, _, sc = _request("/api/auth/email/verify", {"email": (email or "").strip(), "code": code}, base=base)
    ck = _cookies(sc)
    if 200 <= st < 300 and ck:
        return True, ck, "Connected."
    return False, None, _err(js, st) if not (200 <= st < 300) else "The game did not start a session."


CLAIM_OK = re.compile(r"^[A-Za-z0-9_\-]{4,200}$")


def clean_claim(text):
    """The code from what a player pasted: the bare code, or the login link the game sent in an Instagram message (the code is read out of its
    ?code= / ?token= part, or its last path piece). Raises ValueError with a plain message."""
    t = (text or "").strip().strip("<>\"' ")
    if not t:
        raise ValueError("Paste the code or link you were sent.")
    if re.match(r"^https?://", t, re.I):
        u = urllib.parse.urlparse(t)
        if (u.hostname or "").lower() != urllib.parse.urlparse(BASE).hostname:
            raise ValueError("That link is not from Pit Lane Legends. Only paste the one the game sent you.")
        q = urllib.parse.parse_qs(u.query)
        t = (q.get("code") or q.get("token") or q.get("c") or [""])[0] or u.path.rstrip("/").rsplit("/", 1)[-1]
    t = t.replace(" ", "")
    if not CLAIM_OK.match(t):
        raise ValueError("That does not look like a login code. Paste it exactly as the game sent it.")
    return t


def claim_login(text, base=None):
    """Swaps an Instagram (or league admin) login code for a session, the same as the email code. Returns (ok, cookies dict or None, message)."""
    try:
        code = clean_claim(text)
    except ValueError as e:
        return False, None, str(e)
    st, js, _, sc = _request("/api/auth/claim", {"code": code}, base=base)
    ck = _cookies(sc)
    if 200 <= st < 300 and ck:
        return True, ck, "Connected."
    return False, None, _err(js, st) if not (200 <= st < 300) else "The game did not start a session."


def pack(cookies):
    return json.dumps({"c": cookies, "t": int(time.time())})


def unpack(text):
    try:
        d = json.loads(text)
        c = d["c"]
        return {str(k): str(v) for k, v in c.items()} if isinstance(c, dict) and c else None
    except Exception:
        return None


# ------------------------------------------------------------------ reading the player's own data
def _num(x, lo=0, hi=10**12):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return int(v) if v == int(v) and lo <= v <= hi else (v if lo <= v <= hi else None)


def get_hud(cookies, base=None):
    """(status, {'coins','pit_bucks','raw': dict}) from /api/hud. status 401 means the session ended."""
    st, js, _, _ = _request("/api/hud", cookies=cookies, base=base)
    if st != 200 or not isinstance(js, dict):
        return st, None
    return st, {"coins": _num(js.get("coins")), "pit_bucks": _num(js.get("pitBucks")),
                "raw": {k: v for k, v in js.items() if isinstance(v, (int, float, str, bool)) and len(str(v)) < 200}}


def get_page(path, cookies, base=None):
    """(status, html) for one of the player's own pages, for example /garage. Text is capped."""
    if not path.startswith("/") or ".." in path or "//" in path:
        return 0, ""
    st, _, body, _ = _request(path, cookies=cookies, base=base)
    return st, body


def get_garage(cookies, base=None):
    """The player's own garage, parsed (see pll_garage), or None when the session has ended or the page changed."""
    import pll_garage
    import pll_identity
    st, html = get_page("/garage", cookies, base)
    g = pll_garage.parse_garage(html) if st == 200 else None
    if g is not None:   # who this is: the handle and the game team (any team, ours or not), read from the same page plus the team page it links to
        t_html = ""
        try:
            slug = pll_identity.parse_header(html)["slug"]
            t_html = get_page("/teams/" + slug, cookies, base)[1] if slug else ""
            g["identity"] = pll_identity.read(html, t_html, g.get("handle", ""))
        except Exception:
            g["identity"] = {}
        try:   # the team's perk list, which the game shows to the team's own members only
            import pll_perks
            g["team_perks"] = pll_perks.parse_team_perks(t_html)
        except Exception:
            g["team_perks"] = None
        if not g.get("rr"):   # the garage page did not carry it: the profile page shows it
            try:
                g["rr"] = get_rr(cookies, g.get("handle"), base)
            except Exception:
                g["rr"] = None
    return g


def get_rr(cookies, handle, base=None):
    """The player's ranked rating from their own profile page (the line 'Gold 2110 RR'), as {'rr', 'tier'}, or None."""
    import pll_scan
    h = str(handle or "").strip().lstrip("@")
    if not pll_scan.HANDLE_OK.match(h):
        return None
    st, html = get_page("/racers/" + h, cookies, base)
    return pll_scan.parse_profile(html)["rr"] if st == 200 else None


def get_inventory(cookies, base=None):
    """The player's own card inventory, parsed, or None."""
    import pll_garage
    st, html = get_page("/inventory", cookies, base)
    return pll_garage.parse_inventory(html) if st == 200 else None


def get_league_rounds(cookies, href, base=None, pause=0.3):
    """The player's own rounds in their ladder league, each with its date. href comes from the garage (for example /leagues/champions)."""
    import time
    import pll_garage
    if not re.fullmatch(r"/leagues/[a-z0-9\-]{2,40}", href or ""):
        return []
    st, html = get_page(href, cookies, base)
    rounds = pll_garage.parse_league_rounds(html) if st == 200 else []
    for r in rounds:
        r["date"] = None
        if r.get("race_id"):
            time.sleep(pause)
            st2, h2 = get_page(f"/races/{r['race_id']}", cookies, base)
            r["date"] = pll_garage.parse_race_date(h2) if st2 == 200 else None
    return rounds
