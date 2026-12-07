"""Instagram links for driver profiles. No streamlit imports. A link is opt-in: the handle only shows when a driver (or an admin) has filled it in.
Only a plain handle is ever stored; the link is rebuilt from it, so a pasted address cannot smuggle in anything else."""
import re

HANDLE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_](?:[A-Za-z0-9._]{0,28}[A-Za-z0-9_])?$")
_URL = re.compile(r"^(?:https?://)?(?:www\.|m\.)?instagram\.com/([A-Za-z0-9._]+)/?(?:[?#].*)?$", re.I)
RESERVED = {"p", "reel", "reels", "stories", "explore", "accounts", "direct", "tv", "about"}


def clean(text):
    """A handle from '@name', 'name' or an instagram.com address. '' when it is empty. Raises ValueError for anything else."""
    t = (text or "").strip()
    if not t:
        return ""
    m = _URL.match(t)
    h = (m[1] if m else t).lstrip("@")
    if h.lower() in RESERVED or not HANDLE.match(h):
        raise ValueError("That is not an Instagram handle. Use your @name or your profile link (instagram.com/yourname).")
    return h


def url(handle):
    h = (handle or "").lstrip("@")
    return f"https://www.instagram.com/{h}/" if h and HANDLE.match(h) else ""
