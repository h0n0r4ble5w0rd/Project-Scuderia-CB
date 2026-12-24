"""Discord webhook helpers. Standard library only, no Streamlit, so the app, the scheduled alerts and the tests all share it.
A webhook is a private URL that lets the app post into one Discord channel. It cannot read anything and cannot do more than post there."""
import json
import re
import urllib.error
import urllib.request

HOOK_OK = re.compile(r"^https://(?:canary\.|ptb\.)?(?:discord|discordapp)\.com/api/(?:v\d+/)?webhooks/\d+/[\w\-]+/?(?:\?.*)?$")
COLORS = {"info": 0x3B8BFF, "good": 0x30A46C, "warn": 0xF5A524, "bad": 0xE5484D, "brand": 0xE10600}


def hook_ok(url):
    return bool(HOOK_OK.match(str(url or "").strip()))


def clip(text, n):
    t = str(text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def embed(title, description="", color="info", fields=None, footer=None, url=None):
    """One Discord embed (limits: title 256, description 4000, 25 fields)."""
    e = {"title": clip(title, 250), "description": clip(description, 3900), "color": COLORS.get(color, color) if isinstance(color, str) else color}
    if fields:
        e["fields"] = [{"name": clip(n, 250), "value": clip(v, 1000) or "-", "inline": bool(i)} for n, v, i in fields[:25]]
    if footer:
        e["footer"] = {"text": clip(footer, 200)}
    if url:
        e["url"] = url
    return e


def post(url, content=None, embeds=None, username="PLL Assistant", timeout=8):
    """Send to a webhook. Mentions are always switched off, so text typed by a player can never ping @everyone or a role. Returns (ok, message)."""
    if not hook_ok(url):
        return False, "That is not a Discord webhook address."
    body = {"username": username, "allowed_mentions": {"parse": []}}
    if content:
        body["content"] = clip(content, 1900)
    if embeds:
        body["embeds"] = embeds[:10]
    if not (content or embeds):
        return False, "Nothing to send."
    req = urllib.request.Request(url.strip().split("?")[0] + "?wait=false", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "PLL-Assistant (alliance helper)"}, method="POST")
    try:
        urllib.request.urlopen(req, timeout=timeout).read()
        return True, "Sent."
    except urllib.error.HTTPError as e:
        return False, {401: "Discord rejected the webhook (deleted or wrong).", 404: "That webhook no longer exists.", 429: "Discord says slow down; try again in a minute."}.get(e.code, f"Discord answered {e.code}.")
    except Exception as e:
        return False, f"Could not reach Discord ({type(e).__name__})."


def patch_embed(p, link=None):
    """A patch-notes dict (as in patch_notes.py) as an embed."""
    fields = []
    for key, label in (("new", "New"), ("added", "New"), ("better", "Better"), ("fixed", "Fixed")):
        items = p.get(key) or []
        if items:
            fields.append((label, "\n".join("• " + re.sub(r"\*\*(.+?)\*\*", r"**\1**", i) for i in items), False))
    return embed(f"PLL Assistant v{p['v']}: {p['title']}", "", "brand", fields, footer=f"{p.get('tag', '')} · {p.get('date', '')}".strip(" ·"), url=link)


def announcement_embed(title, message, author=None):
    return embed(title or "Announcement", message, "info", footer=f"Posted by {author}" if author else None)


def feedback_embed(kind, message, who, team, page, version):
    color = {"Bug": "bad", "Idea": "good", "Question": "info"}.get(kind, "warn")
    return embed(f"{kind} from {who}", message, color, [("Team", team or "-", True), ("Page", page or "-", True), ("Version", version or "-", True)])


def grant_roles(token, guild_id, user_id, role_names, timeout=10):
    """Give a member roles by name (e.g. Driver and their team). Needs the bot token and the Manage Roles permission, and the bot's role above those roles.
    Returns (ok, message). Never raises."""
    hdr = {"Authorization": f"Bot {token}", "User-Agent": "DiscordBot (pll, 1.0)", "Content-Type": "application/json"}
    base = "https://discord.com/api/v10"
    try:
        roles = json.load(urllib.request.urlopen(urllib.request.Request(f"{base}/guilds/{guild_id}/roles", headers=hdr), timeout=timeout))
        by = {r["name"].lower(): r["id"] for r in roles}
        done = []
        for n in role_names:
            rid = by.get(str(n).lower())
            if not rid:
                continue
            urllib.request.urlopen(urllib.request.Request(f"{base}/guilds/{guild_id}/members/{int(user_id)}/roles/{rid}", data=b"", headers=hdr, method="PUT"), timeout=timeout).read()
            done.append(n)
        return bool(done), ("Roles given: " + ", ".join(done)) if done else "No matching roles found on the server."
    except Exception as e:
        return False, f"Could not give roles ({type(e).__name__})."
