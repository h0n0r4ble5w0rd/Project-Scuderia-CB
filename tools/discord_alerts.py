"""Scheduled Discord alerts, run by GitHub Actions (see .github/workflows/discord-alerts.yml). No Streamlit, no Google.
  python tools/discord_alerts.py daily            post a reminder when the daily race starts in 5-15 minutes (run it every 10 minutes)
  python tools/discord_alerts.py ranked           post the next ranked round right now (manual run)
Needs the DISCORD_ALERTS_WEBHOOK environment variable (a webhook for the channel the reminders should post in; the schedule in the workflow is currently switched off). Prints what it did; never fails the run."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pll_discord as D
import pll_rounds as PR

APP_URL = os.environ.get("PLL_APP_URL", "")


def daily(now_ms, hm, lo=5, hi=15):
    """The embed for a daily race starting `lo` to `hi` minutes from now, else None."""
    when = PR.next_daily_ms(now_ms, hm)
    mins = (when - now_ms) / 60_000
    if not (lo <= mins < hi):
        return None
    return D.embed("Daily race starting soon", f"The daily race opens <t:{when // 1000}:R> (<t:{when // 1000}:t> your time).", "warn",
                   footer="PLL Assistant" + (f" · {APP_URL}" if APP_URL else ""))


def ranked(now_ms, r):
    sch = PR.schedule(r, now_ms)
    if not sch:
        return None
    nxt = sch[0]
    desc = f"**{nxt['mode'] or 'Ranked'}** on **{nxt['track'] or 'a map the game has not named yet'}**" + (f" · {nxt['laps']} laps" if nxt["laps"] else "")
    if nxt["when"]:
        desc += f"\nOpens <t:{nxt['when'] // 1000}:R>."
    if len(sch) > 1:
        desc += "\nThen: " + ", ".join(x["mode"] for x in sch[1:] if x["mode"])
    return D.embed("Ranked round", desc, "info")


def main(argv):
    hook = os.environ.get("DISCORD_ALERTS_WEBHOOK", "")
    what = argv[1] if len(argv) > 1 else "daily"
    now = int(time.time() * 1000)
    if what == "daily":
        hm = PR.fetch_daily_time()
        e = daily(now, hm) if hm else None
        print("daily time:", hm, "->", "posting" if e else "nothing to post")
    elif what == "ranked":
        r, why = PR.fetch_ranked()
        e = ranked(now, r) if r else None
        print("ranked:", "posting" if e else f"nothing to post ({why})")
    else:
        print("usage: discord_alerts.py daily|ranked")
        return 0
    if e:
        print(D.post(hook, embeds=[e], username="PLL Race Alerts") if hook else "no DISCORD_ALERTS_WEBHOOK set")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
