"""Builds the Pit Lane Legends Discord structure: roles, categories, channels, permissions, and the rules and FAQ posts.
Safe to run more than once. A normal run only ADDS: anything that already exists (matched by name, ignoring case) is left exactly as it is, and nothing is deleted or renamed.
The only things that change or remove anything are the explicit flags below (--recolor, --delete-ids, --delete-team-lead), and none of them touches anything without --apply.

  export DISCORD_BOT_TOKEN=...        # Developer Portal > your app > Bot > Reset Token (never paste it into chat or commit it)
  export DISCORD_GUILD_ID=1568847162953965649
  python tools/discord_setup.py                 # dry run: prints what it would create
  python tools/discord_setup.py --apply         # creates it
  python tools/discord_setup.py --apply --webhooks   # also makes a webhook in each app channel and prints the URLs for Secrets
  python tools/discord_setup.py --apply --gate       # later, once members have the Driver role: members-only channels
  python tools/discord_setup.py --recolor            # dry run: which existing roles would change colour to the palette below (add --apply to do it)
  python tools/discord_setup.py --prune              # lists the channels renamed "zxy..." (id, category, webhooks) and does nothing else
  python tools/discord_setup.py --apply --delete-ids 123,456        # deletes ONLY those ids, and only if they are on the --prune list
  python tools/discord_setup.py --apply --delete-team-lead          # deletes the retired Team Lead role (leadership is per team now)

The bot needs these permissions on the server: Manage Roles, Manage Channels, Manage Webhooks (only with --webhooks), View Channels, Send Messages.
Its own role must sit ABOVE the roles it creates (drag it up in Server Settings > Roles)."""
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://discord.com/api/v10"
VIEW, SEND, HISTORY, REACT, CONNECT, SPEAK = 1 << 10, 1 << 11, 1 << 16, 1 << 6, 1 << 20, 1 << 21
THREADS, EMBED, ATTACH, MANAGE_MSG = 1 << 35 | 1 << 38, 1 << 14, 1 << 15, 1 << 13
READ = VIEW | HISTORY

# The palette follows the team emblems (Ferrari keeps its own yellow): Edge platinum, BMW blue, Carbon red, Snow ice blue. Staff roles use colours no team uses.
TEAMS = ["Edge", "BMW", "Carbon", "Ferrari", "Snow"]
TEAM_COLOURS = {"Edge": 0xC9D1DB, "BMW": 0x2D7FF9, "Carbon": 0xE0312F, "Ferrari": 0xF2C21B, "Snow": 0x7FD8FF}
LEAD = {t: f"{t} Leadership" for t in TEAMS}   # Principals and Engineers of that team (the role_sync bot hands these out from the game's team pages)

# name, colour, hoisted (shown separately in the member list)
ROLES = ([("Admin", 0xFF8A1F, True)] + [(LEAD[t], TEAM_COLOURS[t], True) for t in TEAMS] + [("Driver", 0x8FA3B8, False), ("App Tester", 0x8B5CF6, False)]
         + [(t, TEAM_COLOURS[t], True) for t in TEAMS])

# channel: (name, kind, topic, mode)   kind: t text, v voice.   mode: "ro" read-only for members, "rw" members can talk, "gate" members-only (rw)
CATEGORIES = [
    ("START HERE", "open", [
        ("rules", "t", "Three easy house rules. Please read once.", "ro"),
        ("announcements", "t", "League news and app announcements. Read only.", "ro"),
        ("links-and-faq", "t", "The app, the game leaderboard, the sheets, and answers to common questions.", "ro")]),
    ("LEAGUE", "member", [
        ("ranked-chat", "t", "Ranked rounds: maps, modes, strategy.", "rw"),
        ("race-alerts", "t", "Automatic reminders for the daily race and ranked rounds. Read only.", "ro"),
        ("standings", "t", "Standings and rank updates.", "rw")]),
    ("GARAGE", "member", [
        ("car-builds", "t", "Car planner questions, dev points, part levels and combos.", "rw"),
        ("cards-and-stash", "t", "Cards, loadouts, what to keep and what to sell.", "rw"),
        ("screenshots", "t", "Show your car, results and best laps.", "rw")]),
    ("COMMUNITY", "member", [
        ("general", "t", "Everything else about the league.", "rw"),
        ("off-topic", "t", "Anything goes (be kind).", "rw"),
        ("Pit Lounge", "v", "", "rw"),
        ("Race Lobby", "v", "", "rw")]),
    ("PLL ASSISTANT", "member", [
        ("app-updates", "t", "What changed in the app. Read only; the app posts here.", "ro"),
        ("app-help", "t", "Stuck in the app? Ask here.", "rw"),
        ("bugs-and-ideas", "t", "Bug reports and ideas. The in-app Send feedback form lands here too.", "rw"),
        ("beta-testers", "t", "Testing the next version. App Tester role only.", "tester")]),
    ("STAFF", "staff", [
        ("admin-chat", "t", "Admins and the Principals and Engineers of every team.", "rw"),
        ("app-feedback-inbox", "t", "Feedback from the app's Send feedback form (webhook target).", "rw")]),
] + [(f"TEAM {t.upper()}", ("team", t), [(f"{t.lower()}-chat", "t", f"{t} team talk.", "rw"), (f"{t.lower()}-voice", "v", "", "rw"),
                                      (f"{t.lower()}-updates", "t", f"News for the {t} team. Everyone on the team reads; the team's Principal and Engineers post.", "updates"),
                                      (f"{t.lower()}-leadership", "t", f"{t} Principal and Engineers only.", "lead")]) for t in TEAMS]

WEBHOOK_CHANNELS = {"announcements": "announce_webhook", "app-updates": "updates_webhook", "app-feedback-inbox": "feedback_webhook",
                    "race-alerts": "DISCORD_ALERTS_WEBHOOK (GitHub secret)"}

POSTS = {
    "rules": """**The 3 house rules** (yep, only three)

🤫 **1. Keep it secret.** This project is top secret! Please don't tell the rest of the gamers about it.

🔐 **2. Guard your passwords.** They matter, so keep them to yourself. Never paste one in a chat, and no admin will ever ask you for yours.

🤝 **3. Be cool with each other.** Different teams doesn't mean we argue. Race hard, then high-five.

That's it. Have fun out there! 🏁""",
    "links-and-faq": """**Links**
• PLL Assistant app: (admin: edit this message and paste the app address)
• Game leaderboard: https://racing.mdesigns.dk/leaderboard

**FAQ**
**How do I get my Discord roles?** Nothing to do: they follow the league roster, within about 30 minutes. If your Discord name differs from your driver name, ask a team leader to add you.
**How do I log in to the app?** Use your team login, or tap *New here? Claim your profile* with your Discord name, game name and team password. Ask a team lead for the password.
**The app says too many attempts.** Wait about 15 minutes and try again.
**I found a bug / have an idea.** Use *Send feedback* in the app menu, or post in <#bugs-and-ideas>.
**Where do I see daily race reminders?** <#race-alerts>.""",
}


class Api:
    def __init__(self, token, guild):
        self.token, self.guild, self.calls = token, guild, 0

    def req(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        for _ in range(4):
            r = urllib.request.Request(API + path, data=data, method=method, headers={
                "Authorization": f"Bot {self.token}", "Content-Type": "application/json", "User-Agent": "DiscordBot (pll-setup, 1.0)"})
            try:
                with urllib.request.urlopen(r, timeout=20) as resp:
                    time.sleep(0.5)
                    raw = resp.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(float(json.loads(e.read() or b"{}").get("retry_after", 2)) + 0.2)
                    continue
                raise SystemExit(f"Discord said {e.code} for {method} {path}: {e.read().decode()[:300]}")
        raise SystemExit("Discord kept rate limiting; try again in a minute.")


def ow(role_id, allow=0, deny=0):
    return {"id": str(role_id), "type": 0, "allow": str(allow), "deny": str(deny)}


def overwrites(kind, mode, ids, gate):
    """Permission overwrites for a channel. kind: the category kind; mode: ro/rw/tester/updates/lead; ids: role name -> id (plus '@everyone').
    The staff are Admin. Each team's Principal and Engineers (the "<Team> Leadership" role) run their own team's channels and read the STAFF category."""
    ev, adm, drv, tst = ids["@everyone"], ids.get("Admin"), ids.get("Driver"), ids.get("App Tester")
    staff = [ow(r, READ | SEND | REACT | EMBED | ATTACH | THREADS | MANAGE_MSG) for r in (adm,) if r]
    talk = READ | SEND | REACT | EMBED | ATTACH | THREADS
    if kind == "staff":
        leads = [ow(ids[LEAD[t]], talk) for t in TEAMS if ids.get(LEAD[t])]
        return [ow(ev, 0, VIEW)] + staff + leads
    if isinstance(kind, tuple):
        team, lead = ids.get(kind[1]), ids.get(LEAD[kind[1]])
        if mode == "lead":     # only the team's leadership (and Admin)
            return [ow(ev, 0, VIEW)] + staff + ([ow(lead, talk)] if lead else [])
        if mode == "updates":  # the whole team reads, only the leadership posts (allow beats deny across roles, so leaders keep SEND)
            return [ow(ev, 0, VIEW)] + staff + ([ow(team, READ | REACT, SEND)] if team else []) + ([ow(lead, talk)] if lead else [])
        return [ow(ev, 0, VIEW)] + staff + ([ow(team, talk | CONNECT | SPEAK)] if team else []) + ([ow(lead, talk | CONNECT | SPEAK)] if lead else [])
    base = []
    if mode == "tester":
        return [ow(ev, 0, VIEW)] + staff + ([ow(tst, talk)] if tst else [])
    if kind == "member" and gate and drv:
        base = [ow(ev, 0, VIEW), ow(drv, talk | CONNECT | SPEAK)] + staff
        if mode == "ro":
            base = [ow(ev, 0, VIEW), ow(drv, READ | REACT)] + staff
        return base
    if mode == "ro":  # readable by everyone, only staff post (webhooks ignore permissions)
        return [ow(ev, READ | REACT, SEND)] + staff
    return []  # inherit the server defaults


def zxy_channels(chans):
    """The channels whose name starts with zxy: the ones that were renamed to mark them as not needed."""
    return [c for c in chans if str(c.get("name", "")).lower().startswith("zxy")]


def prune(api, chans, roles, apply, delete_ids, delete_team_lead):
    """Lists the zxy channels. Deletes only the ids the person typed AND that are on that list, and the Team Lead role only when asked."""
    cands = zxy_channels(chans)
    cat = {c["id"]: c["name"] for c in chans if c["type"] == 4}
    print(f"Channels renamed to zxy ({len(cands)}):")
    for c in cands:
        hooks = ""
        if c["type"] in (0, 5):   # a webhook lives on its channel: deleting the channel deletes it
            try:
                n = len(api.req("GET", f"/channels/{c['id']}/webhooks") or [])
                hooks = f" | {n} webhook(s): deleting it would stop whatever posts there" if n else ""
            except SystemExit:
                hooks = " | webhooks could not be checked"
        kind = {0: "text", 2: "voice", 4: "category", 5: "announcement"}.get(c["type"], str(c["type"]))
        print(f"  id {c['id']} | {kind} | in {cat.get(c.get('parent_id'), '(no category)')}{hooks}")
    want = [x.strip() for x in (delete_ids or "").split(",") if x.strip()]
    ok = {c["id"] for c in cands}
    for x in want:
        if x not in ok:
            print(f"  SKIPPED {x}: not on the zxy list above, so it is not deleted")
        elif apply:
            api.req("DELETE", f"/channels/{x}")
            print(f"  deleted channel {x}")
        else:
            print(f"  would delete channel {x} (add --apply)")
    if delete_team_lead:
        r = roles.get("team lead")
        if not r:
            print("  Team Lead role: not on the server")
        elif apply:
            api.req("DELETE", f"/guilds/{api.guild}/roles/{r['id']}")
            print("  deleted the Team Lead role")
        else:
            print("  would delete the Team Lead role (add --apply)")


def main(argv):
    apply, hooks, gate = "--apply" in argv, "--webhooks" in argv, "--gate" in argv
    recolor, do_prune, del_lead = "--recolor" in argv, "--prune" in argv, "--delete-team-lead" in argv
    del_ids = argv[argv.index("--delete-ids") + 1] if "--delete-ids" in argv and argv.index("--delete-ids") + 1 < len(argv) else ""
    token, guild = os.environ.get("DISCORD_BOT_TOKEN", ""), os.environ.get("DISCORD_GUILD_ID", "")
    if not (token and guild):
        print("Set DISCORD_BOT_TOKEN and DISCORD_GUILD_ID first (see the top of this file).")
        return 1
    api = Api(token, guild)
    roles = {r["name"].lower(): r for r in api.req("GET", f"/guilds/{guild}/roles")}
    chans = api.req("GET", f"/guilds/{guild}/channels")
    have = {(c["type"], c["name"].lower()): c for c in chans}
    ids = {"@everyone": guild}
    if do_prune or del_ids or del_lead:   # cleanup only: nothing else is created or changed in this run
        prune(api, chans, roles, apply, del_ids, del_lead)
        return 0
    print(("APPLYING" if apply else "DRY RUN (nothing will be created; add --apply)"), f"| {len(chans)} channels and {len(roles)} roles already on the server\n")
    for name, colour, hoist in ROLES:
        r = roles.get(name.lower())
        if r and recolor:
            if r.get("color") == colour:
                print(f"  colour already right: {name}")
            else:
                print(f"  {'recolouring' if apply else 'would recolour'}: {name} -> #{colour:06X}")
                if apply:
                    api.req("PATCH", f"/guilds/{guild}/roles/{r['id']}", {"color": colour})
        elif r:
            print(f"  role exists: {name}")
        else:
            print(f"  + role: {name}")
            r = api.req("POST", f"/guilds/{guild}/roles", {"name": name, "color": colour, "hoist": hoist, "mentionable": name in TEAMS + list(LEAD.values()) + ["Admin"]}) if apply else {"id": "0"}
        ids[name] = r["id"]
    made = {}
    for cat_name, kind, chs in CATEGORIES:
        cat = have.get((4, cat_name.lower()))
        if cat:
            print(f"\n[{cat_name}] exists")
            if gate and apply and kind == "member":  # gate mode re-applies permissions to the categories this script defines
                api.req("PATCH", f"/channels/{cat['id']}", {"permission_overwrites": overwrites(kind, "rw", ids, gate)})
                print("    gated the category")
        else:
            print(f"\n[{cat_name}] + category")
            cat = api.req("POST", f"/guilds/{guild}/channels", {"name": cat_name, "type": 4, "permission_overwrites": overwrites(kind, "rw", ids, gate)}) if apply else {"id": "0"}
        for name, ctype, topic, mode in chs:
            t = 0 if ctype == "t" else 2
            if (t, name.lower()) in have:
                ex = have[(t, name.lower())]
                made[name] = ex
                if gate and kind == "member" and ex.get("parent_id") == cat["id"]:  # only channels sitting in our own category, never an older channel of the same name
                    print(f"    {'gating' if apply else 'would gate'}: #{name}")
                    if apply:
                        api.req("PATCH", f"/channels/{ex['id']}", {"permission_overwrites": overwrites(kind, mode, ids, gate)})
                else:
                    print(f"    exists: #{name}")
                continue
            print(f"    + {'#' if t == 0 else 'voice '}{name}")
            body = {"name": name, "type": t, "parent_id": cat["id"], "permission_overwrites": overwrites(kind, mode, ids, gate)}
            if topic:
                body["topic"] = topic
            made[name] = api.req("POST", f"/guilds/{guild}/channels", body) if apply else {"id": "0", "new": True}
            made[name]["new"] = True
    if apply:
        print()
        for ch, text in POSTS.items():
            c = made.get(ch)
            if c and c.get("new"):  # only into channels this run created, never over existing content
                api.req("POST", f"/channels/{c['id']}/messages", {"content": text, "allowed_mentions": {"parse": []}})
                print(f"  posted the {ch} message")
        if hooks:
            print("\nWebhooks (paste into Secrets / GitHub; treat them like passwords):")
            for ch, use in WEBHOOK_CHANNELS.items():
                c = made.get(ch)
                if c and c.get("id") != "0":
                    w = api.req("POST", f"/channels/{c['id']}/webhooks", {"name": "PLL Assistant"})
                    print(f"  #{ch}  ->  {use}\n     https://discord.com/api/webhooks/{w['id']}/{w['token']}")
    print("\nDone." if apply else "\nThat is the plan. Run again with --apply to create it.")
    print("Next: give people the Driver and team roles, then run with --gate to make member channels members-only.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
