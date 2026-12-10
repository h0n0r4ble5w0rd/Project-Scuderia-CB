# Discord: server plan and app link

I could not open the server link (Discord needs a login), so this is a **blueprint**, plus a script that adds it without touching anything that already exists.
Nothing here deletes, renames or moves your current channels. Compare the plan with what you have, then run the script.

## Server layout
| Category | Channels | Who sees it |
|---|---|---|
| **START HERE** | #welcome, #rules, #announcements (read only), #get-verified, #links-and-faq | everyone |
| **LEAGUE** | #daily-results, #vej-and-ladder, #ranked-chat, #race-alerts (read only), #standings | members |
| **GARAGE** | #car-builds, #cards-and-stash, #screenshots | members |
| **COMMUNITY** | #general, #off-topic, voice: Pit Lounge, Race Lobby | members |
| **PLL ASSISTANT** | #app-updates (read only), #app-help, #bugs-and-ideas, #beta-testers | members (testers: App Tester role) |
| **STAFF** | #admin-chat, #mod-log, #app-feedback-inbox | Admin, Team Lead |
| **TEAM EDGE / BMW / CARBON / FERRARI / SNOW** | text and voice each | that team's role (plus staff) |

Why this shape: new people land in four channels (welcome, rules, verify, links) and cannot be overwhelmed. Race talk is split by activity (Daily, Vej and Ladder, Ranked). Anything about
the tool has its own category, so app questions do not bury race chat. Team areas are private and match the app's five teams.

## Roles
`Admin` · `Team Lead` · `Driver` (verified league member) · `App Tester` · one role per team (`Edge`, `BMW`, `Carbon`, `Ferrari`, `Snow`, in the team colours).
New members have no role until someone verifies them in #get-verified. By default the script leaves member channels open to everyone; run it with `--gate` once people have the
Driver role and member channels become members-only.

## How the app talks to Discord
| Direction | What | How it is set up |
|---|---|---|
| App → Discord | **Announcements** an admin writes (Announce page) | `announce_webhook` for #announcements |
| App → Discord | **Patch notes** (button on the Patch notes page) | `updates_webhook` for #app-updates (falls back to the announce one) |
| App → Discord | **Player feedback** (Send feedback form) | `feedback_webhook` for #app-feedback-inbox |
| Discord → App users | **Join button** in the side menu | `invite_url` (a permanent invite, never expiring) |
| Scheduled | **Daily race reminder** 5 to 15 minutes before it opens | GitHub Action + `DISCORD_ALERTS_WEBHOOK` for #race-alerts |

Webhooks only let the app *post* into one channel. They cannot read messages or see members. Treat each URL like a password: anyone holding it can post as the app.
Mentions are switched off on everything the app sends, so a typed `@everyone` never pings.

Secrets (Streamlit Cloud, app settings, **Secrets**):
```toml
[discord]
announce_webhook = "https://discord.com/api/webhooks/.../..."
updates_webhook  = "https://discord.com/api/webhooks/.../..."
feedback_webhook = "https://discord.com/api/webhooks/.../..."
invite_url       = "https://discord.gg/yourcode"
```
GitHub (repo Settings > Secrets and variables > Actions): secret `DISCORD_ALERTS_WEBHOOK`, optional variable `PLL_APP_URL`. Then Actions > "Discord race alerts" > Run workflow
with `ranked` to test it.

## Setting it up (about 15 minutes)
1. discord.com/developers/applications > New Application > **Bot**. Copy the token (keep it private).
2. Invite it: OAuth2 > URL Generator > scope `bot` > permissions Manage Roles, Manage Channels, Manage Webhooks, View Channels, Send Messages.
3. In Server Settings > Roles, drag the bot's role **above** the roles it will create.
4. On a computer with Python: set `DISCORD_BOT_TOKEN` and `DISCORD_GUILD_ID=1568847162953965649`, then
   `python tools/discord_setup.py` (dry run), read it, then `python tools/discord_setup.py --apply --webhooks`.
5. Paste the printed webhook URLs into Secrets and GitHub as above. Edit the pinned #links-and-faq post to include the app address.
6. Give people their roles. Then `python tools/discord_setup.py --apply --gate`.
7. Reset the bot token afterwards if you pasted it anywhere by mistake.

## Role sync (automatic)
`discord-bot/role_sync.py` runs every 30 minutes (GitHub Action "Discord role sync") and keeps every driver's roles right: **Driver** plus their **team role**, and it takes away an old team role after a transfer.
A member counts as a driver when their server nickname, display name or username equals a driver name in PLLStats (tab Driver). Players whose Discord name is different go in the
PLLTrack tab **Discord Aliases** (Driver | Discord ID or name). It never touches anyone who is not a driver, and never touches Admin, App Tester or any other role.
Set once: in the Developer Portal > Bot switch on **Server Members Intent**; on the server keep the bot's role above Driver and the five team roles; in GitHub secrets add
`DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`, `GCP_SERVICE_ACCOUNT_JSON`, `PLLSTATS_ID` and (for aliases) `PLLTRACK_ID`. Test it first: Actions > Discord role sync > Run workflow (dry run is the default and changes nothing).
It stops by itself if the roster looks broken (fewer than 3 drivers, or most team roles about to be removed at once).

## Phase 2 (not built yet)
- **Slash commands** (`/standings`, `/rank <name>`, `/next-race`): needs a small always-on bot process (a free host is enough). It can read the same Google sheets.
- **Sign in with Discord** in the app, to prove who owns a profile (replaces the shared team password claim). Needs a Discord OAuth application and one more secret.
