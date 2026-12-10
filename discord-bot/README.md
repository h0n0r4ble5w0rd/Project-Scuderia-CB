# PLL Discord bot

Slash commands for the league server: `/standings [team]`, `/rank <driver>`, `/next-race`, and `/link` (a one-time code to claim your driver profile in the app).
It is a **serverless endpoint**: Discord sends each command to a web address, the code answers, and nothing has to stay running. Free on Vercel.

## One-time setup
1. **Discord Developer Portal** > your application (the one you made for the server setup).
   - General Information: copy **Application ID** and **Public Key**.
2. **Put the code on Vercel** (vercel.com, sign up with GitHub, free plan):
   - Add New > Project > import the repo, pick branch `beta` (or `main` after the merge).
   - **Root Directory: `discord-bot`**. Framework: leave it on automatic (it finds `app.py`, a small Flask app).
   - Environment Variables:
     - `DISCORD_PUBLIC_KEY` = the Public Key
     - `GCP_SERVICE_ACCOUNT_JSON` = the same service account JSON the app uses, pasted whole
     - `PLLTRACK_ID` and `PLLSTATS_ID` = the two spreadsheet IDs (the long part of each sheet's address)
   - Deploy. Copy the address, for example `https://pll-bot.vercel.app`.
3. **Discord Developer Portal > General Information > Interactions Endpoint URL**: paste the Vercel address and Save.
   Discord sends a test request; it saves only if the bot answers correctly.
4. **Register the commands** (on your computer, once):
   ```
   export DISCORD_BOT_TOKEN=...   DISCORD_APP_ID=...   DISCORD_GUILD_ID=1568847162953965649
   python3 register_commands.py
   ```
5. In Discord, type `/` in any channel. The four commands appear.

## Turning on the secure claim
In the app's Secrets:
```toml
[app]
CLAIM_MODE = "discord"

[discord]
bot_token = "..."     # lets the app give the Driver and team roles after a claim
guild_id  = "1568847162953965649"
```
With `CLAIM_MODE = "discord"` the claim form asks for the code from `/link` instead of the shared team password. The code is made by the bot, works once, expires in 15 minutes,
and only matches a driver whose name equals the person's Discord nickname, display name or username. After a successful claim the app gives them the `Driver` and team roles.

Keep the bot's own permissions small once everything is set: Manage Roles is all the app needs from the token above.

## Role sync
`role_sync.py` gives every driver the **Driver** role and their team role, and removes an old team role after a transfer. It reads the roster from PLLStats (tab Driver) and matches members by
nickname, display name or username (or by the PLLTrack tab Discord Aliases). It runs from GitHub Actions every 30 minutes (`.github/workflows/discord-role-sync.yml`), or by hand:
`python discord-bot/role_sync.py --dry-run`. It needs the **Server Members Intent** (Developer Portal > Bot), the bot's role above the Driver and team roles, and the secrets
`DISCORD_BOT_TOKEN`, `DISCORD_GUILD_ID`, `GCP_SERVICE_ACCOUNT_JSON`, `PLLSTATS_ID`, `PLLTRACK_ID`. Keep the token in secrets only.
