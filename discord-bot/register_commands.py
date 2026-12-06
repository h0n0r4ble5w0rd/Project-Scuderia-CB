"""Registers the slash commands with Discord (run once, and again whenever commands change).
  export DISCORD_BOT_TOKEN=...  DISCORD_APP_ID=...  DISCORD_GUILD_ID=...
  python3 register_commands.py
Guild commands show up instantly (global ones can take an hour)."""
import json
import os
import sys
import urllib.request

import bot_core

app, guild, token = os.environ.get("DISCORD_APP_ID"), os.environ.get("DISCORD_GUILD_ID"), os.environ.get("DISCORD_BOT_TOKEN")
if not (app and guild and token):
    sys.exit("Set DISCORD_APP_ID, DISCORD_GUILD_ID and DISCORD_BOT_TOKEN first.")
req = urllib.request.Request(f"https://discord.com/api/v10/applications/{app}/guilds/{guild}/commands", data=json.dumps(bot_core.COMMANDS).encode(), method="PUT",
                             headers={"Authorization": f"Bot {token}", "Content-Type": "application/json", "User-Agent": "DiscordBot (pll, 1.0)"})
print([c["name"] for c in json.load(urllib.request.urlopen(req, timeout=20))], "registered")
