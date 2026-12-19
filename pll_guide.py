"""The first-login guide: its steps, and who has already seen it. No streamlit imports.
Seen flags live on their own tab ("PLL Guide": Username | Guide seen), so the Accounts tab is never touched."""
import re

HEADER = ["Username", "Guide seen"]
TAB = "PLL Guide"

from pll_upgrade import DRIVER_ORDER, MAIN_ORDER   # driver stats one category at a time (P/N/I/F/C/RC: RC is Racecraft, shown as Craft); mains Handling, Engine, Aero, Reliability


def _key(user):
    return re.sub(r"\s+", " ", str(user or "").strip().lower())


def has_seen(rows, user):
    """rows = the tab as read (header first, or not) -> True when this login is already listed."""
    k = _key(user)
    return bool(k) and any(r and _key(r[0]) == k for r in rows or [] if r and _key(r[0]) not in ("username", ""))


def steps(has_garage_page=True):
    """-> [{"title", "body"}] for the guide card. Plain words, no names of people, no sheet ids, nothing a stranger could use."""
    s = [
        {"title": "Welcome", "body": "This app keeps your build, your results and the ranked strategies in one place, and tells you what to buy next. It reads the game for you, "
                                      "so you type as little as possible."},
        {"title": "Link your game account fully", "body": "Open Profile, then Account, and connect your game account once. After that, Sync now copies your car, driver stats, cards, "
                                                          "coins, ballast and ladder results onto the sheets. Sync every day or two: the game only lists your last few races. "
                                                          "Never share a page address that has your sign-in in it."},
        {"title": "Manage your build", "body": ("Build has a My garage page for the car, driver, cards and daily setup, and the Car Planner for what to buy next. " if has_garage_page
                                                else "Build has the Car Planner for what to buy next, plus Driver Skills, Loadout and Stash. ")
                                               + "Upgrade the four main parts in this order: " + ", ".join(MAIN_ORDER) + ". Raise driver stats one category at a time: " + ", ".join(DRIVER_ORDER) + "."},
        {"title": "How the game uses your garage", "body": "Races that are not ranked run on your garage setup by themselves, working with your Subs. The Ladder, and ranked rounds that use "
                                                           "your garage car, also use your pit levels, which is why pit upgrades are only listed for drivers who are often in Group A. "
                                                           "Cards matter a lot: the Turbocharger and the DDC are among the most important."},
        {"title": "Ranked strategies", "body": "Ranked shows the best setup found for each map and weather, updated as more tests come in. Use it for ranked rounds; "
                                               "the garage setup is for everything else."},
        {"title": "Ballast", "body": "Ballast only matters in the Daily. The app reads it from the game when you sync and eases it off over five days, so there is nothing to type. "
                                    "If a number looks wrong, you can still enter it yourself on the garage page."},
        {"title": "Three house rules", "body": "Discretion: this project is top secret, so do not mention it to the rest of the gamers. Passwords are important: keep yours safe. "
                                               "Respect each other: different teams does not mean we argue."},
    ]
    return s
