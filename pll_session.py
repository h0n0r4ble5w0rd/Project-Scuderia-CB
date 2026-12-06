"""Signed 'stay signed in' tokens kept in a browser cookie. Pure functions, no Streamlit."""
import base64
import hashlib
import hmac
import time

MAX_AGE = 30 * 24 * 3600


def fingerprint(secret_text):
    """Short fingerprint of a stored password hash, so changing a password signs old devices out."""
    return hashlib.sha256(str(secret_text).encode()).hexdigest()[:10]


def _b64(s):
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)).decode()


def _sig(secret, body):
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()[:32]


URL_MAX_AGE = 3 * 24 * 3600  # the copy that rides in the page address lives shorter, because an address gets shared and bookmarked


def make_token(secret, kind, ident, fp, now=None, max_age=None):
    """kind 't' = team or admin login, 'u' = personal account."""
    exp = int((now if now is not None else time.time()) + (max_age or MAX_AGE))
    body = f"{kind}.{_b64(ident)}.{exp}.{fp}"
    return f"{body}.{_sig(secret, body)}"


def parse_token(secret, token, now=None):
    """Returns (kind, ident, fingerprint) for a good, unexpired token, else None."""
    try:
        kind, ident, exp, fp, sig = str(token).split(".")
        body = f"{kind}.{ident}.{exp}.{fp}"
        if kind not in ("t", "u") or not hmac.compare_digest(sig, _sig(secret, body)):
            return None
        if int(exp) < (now if now is not None else time.time()):
            return None
        return kind, _unb64(ident), fp
    except Exception:
        return None
