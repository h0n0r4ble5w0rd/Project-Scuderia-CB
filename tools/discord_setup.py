"""Builds the Pit Lane Legends Discord structure: roles, categories, channels, permissions, and the welcome and rules posts.
Safe to run more than once. It only ADDS: anything that already exists (matched by name, ignoring case) is left exactly as it is, and nothing is ever deleted or renamed.

  export DISCORD_BOT_TOKEN=...        # Developer Portal > your app > Bot > Reset Token (never paste it into chat or commit it)
  export DISCORD_GUILD_ID=1568847162953965649
  python tools/discord_setup.py                 # dry run: prints what it would create
  python tools/discord_setup.py --apply         # creates it
  python tools/discord_setup.py --apply --webhooks   # also makes a webhook in each app channel and prints the URLs for Secrets
  python tools/discord_setup.py --apply --gate       # later, once members have the Driver role: members-only channels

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

# name, colour, hoisted (shown separately in the member list)
ROLES = [("Admin", 0xE10600, True), ("Team Lead", 0xF5A524, True), ("Driver", 0x3B8BFF, False), ("App Tester", 0x8B5CF6, False),
         ("Edge", 0x2ECC71, True), ("BMW", 0x1F5FDB, True), ("Carbon", 0x9A9A9A, True), ("Ferrari", 0xD01F1F, True), ("Snow", 0x87CEEB, True)]
TEAMS = ["Edge", "BMW", "Carbon", "Ferrari", "Snow"]

# channel: (name, kind, topic, mode)   kind: t text, v voice.   mode: "ro" read-only for members, "rw" members can talk, "gate" members-only (rw)
CATEGORIES = [
    ("START HERE", "open", [
        ("welcome", "t", "Start here: what this server is and how to get set up.", "ro"),
        ("rules", "t", "Short rules. Please read once.", "ro"),
        ("announcements", "t", "League news and app announcements. Read only.", "ro"),
        ("get-verified", "t", "Tell us your game name and team to get the Driver role.", "rw"),
        ("links-and-faq", "t", "The app, the game leaderboard, the sheets, and answers to common questions.", "ro")]),
    ("LEAGUE", "member", [
        ("daily-results", "t", "Daily race results and chat.", "rw"),
        ("vej-and-ladder", "t", "Vej and Ladder talk, results and rank changes.", "rw"),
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
        ("admin-chat", "t", "Admins and team leads.", "rw"),
        ("mod-log", "t", "Notes on role changes, verification and moderation.", "rw"),
        ("app-feedback-inbox", "t", "Feedback from the app's Send feedback form (webhook target).", "rw")]),
] + [(f"TEAM {t.upper()}", ("team", t), [(f"{t.lower()}-chat", "t", f"{t} team talk.", "rw"), (f"{t.lower()}-voice", "v", "", "rw")]) for t in TEAMS]

WEBHOOK_CHANNELS = {"announcements": "announce_webhook", "app-updates": "updates_webhook", "app-feedback-inbox": "feedback_webhook",
                    "race-alerts": "DISCORD_ALERTS_WEBHOOK (GitHub secret)"}

POSTS = {
    "welcome": """**Welcome to Pit Lane Legends**
A racing league for teams **Edge, BMW, Carbon, Ferrari and Snow**: Daily races, Vej, Ladder and Ranked.

**Get started in 3 steps**
1. Read <#rules> (it is short).
2. Go to <#get-verified> and post your **game name** and **team** so an admin can give you the Driver role.
3. Open the **PLL Assistant** app (link in <#links-and-faq>): plan car upgrades, build loadouts, see standings and ranked rounds.

Questions about the app go in <#app-help>. Everything else: <#general>.""",
    "rules": """**Rules**
1. **Be kind.** Competitive is fine, personal attacks are not.
2. **No cheating, exploits or account sharing.** Race clean.
3. **Keep it on topic** in league channels; <#off-topic> is for the rest.
4. **Never share passwords, game session links or app addresses that contain `?s=`.** Admins will never ask for your password.
5. **No spam, ads or invite links.**
6. **Spoilers and rank talk are fine**, but do not call people out by name for a bad result.
7. **Admins have the final say.** Disagree? Message an admin, not the channel.

Breaking the rules can lead to a warning, a mute, or removal.""",
    "get-verified": """**Get the Driver role**
Post one message in this format:
`Game name: ...  |  Team: ...  |  Discord name in the sheets: ...`
An admin will confirm and give you the Driver role and your team role. If you are new to the league, say so and a team lead will help.""",
    "links-and-faq": """**Links**
• PLL Assistant app: (admin: edit this message and paste the app address)
• Game leaderboard: https://racing.mdesigns.dk/leaderboard

**FAQ**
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
    """Permission overwrites for a channel. kind: the category kind; mode: ro/rw/tester; ids: role name -> id (plus '@everyone')."""
    ev, adm, lead, drv, tst = ids["@everyone"], ids.get("Admin"), ids.get("Team Lead"), ids.get("Driver"), ids.get("App Tester")
    staff = [ow(r, READ | SEND | REACT | EMBED | ATTACH | THREADS | MANAGE_MSG) for r in (adm, lead) if r]
    talk = READ | SEND | REACT | EMBED | ATTACH | THREADS
    if kind == "staff":
        return [ow(ev, 0, VIEW)] + staff
    if isinstance(kind, tuple):
        team = ids.get(kind[1])
        return [ow(ev, 0, VIEW)] + staff + ([ow(team, talk | CONNECT | SPEAK)] if team else [])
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
    if kind == "open":  # #get-verified: everyone can post
        return [ow(ev, READ | SEND | REACT)] + staff
    return []  # inherit the server defaults


def main(argv):
    apply, hooks, gate = "--apply" in argv, "--webhooks" in argv, "--gate" in argv
    token, guild = os.environ.get("DISCORD_BOT_TOKEN", ""), os.environ.get("DISCORD_GUILD_ID", "")
    if not (token and guild):
        print("Set DISCORD_BOT_TOKEN and DISCORD_GUILD_ID first (see the top of this file).")
        return 1
    api = Api(token, guild)
    roles = {r["name"].lower(): r for r in api.req("GET", f"/guilds/{guild}/roles")}
    chans = api.req("GET", f"/guilds/{guild}/channels")
    have = {(c["type"], c["name"].lower()): c for c in chans}
    ids = {"@everyone": guild}
    print(("APPLYING" if apply else "DRY RUN (nothing will be created; add --apply)"), f"| {len(chans)} channels and {len(roles)} roles already on the server\n")
    for name, colour, hoist in ROLES:
        r = roles.get(name.lower())
        if r:
            print(f"  role exists: {name}")
        else:
            print(f"  + role: {name}")
            r = api.req("POST", f"/guilds/{guild}/roles", {"name": name, "color": colour, "hoist": hoist, "mentionable": name in TEAMS + ["Admin", "Team Lead"]}) if apply else {"id": "0"}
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
