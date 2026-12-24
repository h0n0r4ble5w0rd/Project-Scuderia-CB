"""Slash-command brain for the PLL Discord bot. No network, no Discord library: it takes an interaction (the JSON Discord sends) and a data object, and returns the reply.
The web wrapper (api/interactions.py) checks Discord's signature, loads the sheets and calls handle()."""
import hashlib
import os
import re
import secrets
import time

PONG = {"type": 1}
EPHEMERAL = 64
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
COLORS = {"info": 0x3B8BFF, "good": 0x30A46C, "warn": 0xF5A524, "brand": 0xE10600}


def verify_signature(public_key_hex, signature_hex, timestamp, body):
    """True when Discord signed this request. Every real interaction carries X-Signature-Ed25519 and X-Signature-Timestamp."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex)).verify(bytes.fromhex(signature_hex), timestamp.encode() + body)
        return True
    except Exception:
        return False


def reply(content=None, embeds=None, private=False):
    d = {"allowed_mentions": {"parse": []}}
    if content:
        d["content"] = content[:1900]
    if embeds:
        d["embeds"] = embeds[:5]
    if private:
        d["flags"] = EPHEMERAL
    return {"type": 4, "data": d}


def _opts(interaction):
    return {o["name"]: o.get("value") for o in (interaction.get("data", {}).get("options") or [])}


def _num(x, nd=2):
    try:
        return f"{float(x):.{nd}f}"
    except (TypeError, ValueError):
        return "-"


ALL_TEAMS = ("Edge", "BMW", "Carbon", "Ferrari", "Snow")


def hidden_teams():
    """Teams kept out of the standings, the rank lookup and the team choice. PLL_HIDDEN_TEAMS is a comma list; missing means Ferrari, "none" means nothing is hidden.
    The same switch the app reads (HIDDEN_TEAMS). Discord roles are not touched by it."""
    raw = os.environ.get("PLL_HIDDEN_TEAMS")
    raw = "Ferrari" if raw is None else raw
    low = {t.lower(): t for t in ALL_TEAMS}
    return {low[p.strip().lower()] for p in raw.replace(";", ",").split(",") if p.strip().lower() in low}


def ovr_rows(grid):
    """The OVR tab as dicts (header row first), without drivers on a hidden team."""
    if not grid:
        return []
    head = [str(c).strip() for c in grid[0]]
    hid = {t.lower() for t in hidden_teams()}
    out = []
    for r in grid[1:]:
        row = dict(zip(head, list(r) + [""] * (len(head) - len(r))))
        if str(row.get("Driver", "")).strip() and str(row.get("Team", "")).strip().lower() not in hid:
            out.append(row)
    if hid:  # the sheet ranks the hidden teams' drivers too: close the holes they leave (ties still share a place)
        nums = []
        for row in out:
            try:
                nums.append(float(row.get("Rank")))
            except (TypeError, ValueError):
                nums.append(None)
        for row, n in zip(out, nums):
            if n is not None:
                row["Rank"] = 1 + sum(1 for m in nums if m is not None and m < n)
    return out


def _rank(r):
    try:
        return float(r.get("Rank"))
    except (TypeError, ValueError):
        return 1e9


def cmd_standings(opts, data):
    rows = sorted(ovr_rows(data.ovr()), key=_rank)
    team = str(opts.get("team") or "").strip()
    if team:
        rows = [r for r in rows if str(r.get("Team", "")).lower() == team.lower()]
        if not rows:
            return reply(f"No drivers found for team **{team}**.", private=True)
    lines = [f"`{int(_rank(r)):>2}` **{r['Driver']}** ({r.get('Team', '')}) · composite {_num(r.get('Composite'))}" for r in rows[:10] if _rank(r) < 1e9]
    emb = [{"title": f"Standings{' · ' + team if team else ''}", "description": "\n".join(lines) or "No ranked drivers yet.", "color": COLORS["brand"]}]
    if not team:
        t = data.teams()
        if len(t) > 1:
            head = [str(c).strip() for c in t[0]]
            body = [dict(zip(head, r)) for r in t[1:] if r and str(r[0]).strip() and str(r[0]).strip() not in hidden_teams()]
            body.sort(key=lambda x: float(x["Median composite"]) if str(x.get("Median composite", "")).replace(".", "", 1).isdigit() else 1e9)
            emb.append({"title": "Teams (median composite, lower is better)", "color": COLORS["info"],
                        "description": "\n".join(f"**{x['Team']}** · {_num(x.get('Median composite'))}" for x in body)})
    return reply(embeds=emb)


def cmd_rank(opts, data):
    name = str(opts.get("driver") or "").strip().lower()
    for r in ovr_rows(data.ovr()):
        if str(r["Driver"]).strip().lower() == name:
            fields = [{"name": k, "value": (str(int(float(r.get(k)))) if k in ("Rank", "Tier") and str(r.get(k, "")).replace(".", "", 1).isdigit() else _num(r.get(k))) if k != "Team" else str(r.get(k, "-")), "inline": True}
                      for k in ("Team", "Rank", "Composite", "Tier", "Daily AVG", "Vej") if k in r]
            return reply(embeds=[{"title": r["Driver"], "color": COLORS["good"], "fields": fields}])
    return reply(f"I could not find a driver called **{opts.get('driver')}**. Use the name from the alliance tables.", private=True)


def cmd_next_race(opts, data):
    now = int(time.time())
    hm = data.daily_time()
    lines = []
    if hm:
        day = 86400
        t = (now // day) * day + (hm[0] * 60 + hm[1]) * 60
        t = t if t > now else t + day
        lines.append(f"**Daily race:** <t:{t}:R> (<t:{t}:t> your time)")
    else:
        lines.append("**Daily race:** I could not read the time from the game right now.")
    return reply(embeds=[{"title": "Next races", "description": "\n".join(lines), "color": COLORS["warn"]}])


def _find_driver(name, rows):
    """One OVR row for a typed name: an exact match (any capitals), else the only name that starts with it. None when there is none or it is not unique."""
    n = str(name or "").strip().lower()
    if not n:
        return None
    exact = [r for r in rows if str(r["Driver"]).strip().lower() == n]
    if exact:
        return exact[0]
    part = [r for r in rows if str(r["Driver"]).strip().lower().startswith(n)]
    return part[0] if len(part) == 1 else None


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


# what the head-to-head scores: lower is better for all three (a better rank is a smaller number, a better composite and daily average are smaller too)
CHALLENGE_STATS = (("Rank", "Rank"), ("Composite", "Composite"), ("Daily AVG", "Daily average place"))


def cmd_challenge(opts, data):
    rows = ovr_rows(data.ovr())
    a, b = _find_driver(opts.get("driver1"), rows), _find_driver(opts.get("driver2"), rows)
    if not a or not b:
        which = opts.get("driver1") if not a else opts.get("driver2")
        return reply(f"I could not find one driver called **{which}**. Use the name from the alliance tables.", private=True)
    if a is b:
        return reply("Pick two different drivers for a head-to-head.", private=True)
    wins = {"a": 0, "b": 0}
    lines = []
    for key, label in CHALLENGE_STATS:
        x, y = _f(a.get(key)), _f(b.get(key))
        if x is None or y is None:
            continue
        digits = 0 if key == "Rank" else 2
        mark = "🤝"
        if x < y:
            wins["a"] += 1
            mark = "◀"
        elif y < x:
            wins["b"] += 1
            mark = "▶"
        lines.append(f"{mark} **{label}**: {_num(x, digits)} vs {_num(y, digits)}")
    if not lines:
        return reply("There is not enough data on those two drivers to compare yet.", private=True)
    na, nb = a["Driver"], b["Driver"]
    verdict = f"**{na}** takes it {wins['a']}-{wins['b']}!" if wins["a"] > wins["b"] else f"**{nb}** takes it {wins['b']}-{wins['a']}!" if wins["b"] > wins["a"] else "Dead level. A rematch is needed."
    return reply(embeds=[{"title": f"{na} vs {nb}", "description": "\n".join(lines) + "\n\n" + verdict + "\nA smaller number is better in each row.",
                          "color": COLORS["brand"], "footer": {"text": f"{a.get('Team', '')} vs {b.get('Team', '')}"}}])


def comeback_rows(grid, kind="Ladder", n=5):
    """The n biggest saved comebacks of one kind from the Comebacks tab (header row first), without a hidden team."""
    if not grid:
        return []
    head = [str(c).strip() for c in grid[0]]
    hid = {t.lower() for t in hidden_teams()}
    out = []
    for r in grid[1:]:
        row = dict(zip(head, list(r) + [""] * (len(head) - len(r))))
        gain = _f(row.get("Places gained"))
        if gain is None or str(row.get("Kind", "")).strip().lower() != kind.lower() or not str(row.get("Driver", "")).strip() or str(row.get("Team", "")).strip().lower() in hid:
            continue
        row["gain"] = int(gain)
        out.append(row)
    out.sort(key=lambda x: -x["gain"])
    return out[:n]


def cmd_comeback(opts, data):
    kind = str(opts.get("category") or "ladder").lower()
    if kind == "daily":
        return reply("Daily comebacks are not tracked yet: the daily results carry finishing places but no starting position. Ladder comebacks are.", private=True)
    top = comeback_rows(data.comebacks(), "Ladder")
    if not top:
        return reply("No ladder comebacks saved yet. They appear after drivers sync in the app.", private=True)
    medals = ["🥇", "🥈", "🥉"]
    lines = [f"{medals[i] if i < 3 else '`' + str(i + 1) + '`'} **{r['Driver']}** ({r.get('Team', '')}) · +{r['gain']} places · P{int(_f(r.get('From')) or 0)} to P{int(_f(r.get('To')) or 0)}" + (f" · {r['Track']}" if str(r.get("Track", "")).strip() else "")
             for i, r in enumerate(top)]
    return reply(embeds=[{"title": "Best ladder comebacks", "description": "\n".join(lines), "color": COLORS["good"], "footer": {"text": "Places gained in one round: qualifying place minus finishing place"}}])


# ------------------------------------------------------------ claim codes (/link)
def new_code():
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def hash_code(code):
    return hashlib.sha256(re.sub(r"[^A-Z0-9]", "", str(code).upper()).encode()).hexdigest()


def names_of(interaction):
    """Every name this person goes by on the server, lower-cased: nickname, display name, username. The app matches the driver name against these."""
    m = interaction.get("member") or {}
    u = m.get("user") or interaction.get("user") or {}
    return [n.strip().lower() for n in (m.get("nick"), u.get("global_name"), u.get("username")) if n and n.strip()]


def cmd_link(interaction, data):
    m = interaction.get("member") or {}
    u = m.get("user") or interaction.get("user") or {}
    uid = str(u.get("id") or "")
    if not uid:
        return reply("I could not tell who you are.", private=True)
    code = new_code()
    now = int(time.time())
    data.save_claim([hash_code(code), uid, "|".join(dict.fromkeys(names_of(interaction))), now, now + 15 * 60, ""])
    return reply(f"Your claim code is **`{code}`**. Open the PLL Assistant, tap *New here? Claim your profile*, and enter it with your driver name. "
                 f"It works once and expires in 15 minutes. Do not share it.\n"
                 f"If the app says your Discord name does not match your driver, send an admin this ID so they can add you: `{uid}`", private=True)


def handle(interaction, data):
    t = interaction.get("type")
    if t == 1:
        return PONG
    if t == 2:
        name = (interaction.get("data") or {}).get("name")
        opts = _opts(interaction)
        if name == "standings":
            return cmd_standings(opts, data)
        if name == "rank":
            return cmd_rank(opts, data)
        if name in ("next-race", "nextrace"):
            return cmd_next_race(opts, data)
        if name == "link":
            return cmd_link(interaction, data)
        if name == "challenge":
            return cmd_challenge(opts, data)
        if name == "comeback":
            return cmd_comeback(opts, data)
    return reply("I do not know that command.", private=True)


COMMANDS = [
    {"name": "standings", "description": "Top drivers and teams in the alliance", "options": [{"type": 3, "name": "team", "description": "Only this team", "required": False,
        "choices": [{"name": t, "value": t} for t in ALL_TEAMS if t not in hidden_teams()]}]},
    {"name": "rank", "description": "Look up one driver", "options": [{"type": 3, "name": "driver", "description": "Driver name as in the alliance tables", "required": True}]},
    {"name": "next-race", "description": "When the next daily race opens"},
    {"name": "link", "description": "Get a one-time code to claim your driver profile in the PLL Assistant app"},
    {"name": "challenge", "description": "Head-to-head: two drivers, scored on rank, composite and daily average", "options": [
        {"type": 3, "name": "driver1", "description": "First driver", "required": True}, {"type": 3, "name": "driver2", "description": "Second driver", "required": True}]},
    {"name": "comeback", "description": "The biggest places gained in one round", "options": [{"type": 3, "name": "category", "description": "Ladder (default) or Daily", "required": False,
        "choices": [{"name": "Ladder", "value": "ladder"}, {"name": "Daily", "value": "daily"}]}]},
]
