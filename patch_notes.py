"""Player-facing patch notes, newest first. One format for every release so they read the same.

Each patch is a dict:
  v      version, e.g. "2.0.1"
  tag    LAUNCH / NEW / UPDATE / HOTFIX / EARLY
  date   short date
  title  a few words on what the patch is about
  new / better / fixed   short lines: "**Topic:** one plain sentence." Leave a list empty (or out) when there is nothing for it.
Series (2.x, 1.x, Before 1.0) are worked out from the version number.
"""
VERSION = "2.0.1"

PATCHES = [
    # ------------------------------------------------------------ 2.x
    dict(v="2.0.1", tag="HOTFIX", date="Dec 5", title="Snow joins the alliance",
         new=[
             "**The Snow Show:** the fifth team is added across Daily, Vej, Ladder and Standings (backend data updates).",
             "**Snow team page:** its own login, a sky blue header on black, and pairs like every other team.",
             "**Team ranking:** Standings now ranks the teams by median composite, best first.",
             "**Patch notes tab:** every patch since the first build, in one place.",
         ],
         better=[
             "**Leaderboards keep themselves in order:** the app checks the sheet every minute and re-sorts drivers, teams and pairs when anything changes.",
             "**Pair ranking uses your real pairs,** the ones you race, not the computer's best guess. A pair waiting on a first result is listed last.",
             "**Car planner:** four ways to decide (Best value now, Combos, By section, Side by side). Start your targets from any of them.",
             "**Recommendations lean on the data:** parts and stats are scored against the better drivers, the alliance average and the Ranked maps.",
             "**Tables match everywhere:** the same decimals for the same column, and a dash where there is no value yet.",
             "**Faster and lighter:** fewer Google requests, so fewer \"too many requests\" waits.",
         ],
         fixed=[
             "**Ties in the pair ranking** now go to the closer pair.",
             "**Top-15 chart** is in rank order, not alphabetical.",
         ]),
    dict(v="2.0", tag="NEW", date="Dec 5", title="Your own login",
         new=[
             "**Claim your profile:** make your own login and link more than one game account if you play with several.",
             "**Race data scan:** pull your Daily and Vej results straight from the game. The game's numbers win over the sheet.",
             "**Ballast:** enter your current ballast before or after the Daily. Missing days ease down over 5 days, then 0.",
             "**Stay signed in:** tick the box at login and stay in for 30 days on that device.",
             "**Change your own password** from the side menu. Your other devices ask you to log in again.",
             "**Scan reminder:** a nudge when your last scan is 4+ days old, and one button to scan all your accounts.",
             "**Quick links** to the game leaderboard and your own game profile, plus how fresh the data is.",
             "**New drivers** get full profiles, car planner and scans.",
         ],
         better=[
             "**New look:** team-coloured header, stat tiles, a standings podium and a profile badge.",
             "**Claimed drivers are protected:** team logins can look but not change. Only the owner or an admin can edit.",
             "**One login screen** for teams, admin and personal accounts, with a lock after too many wrong tries.",
             "**Your drivers are marked** with a star in Standings, and admins can switch between all drivers and their own.",
             "**Ballast** starts from your last reading and shows the day it applied.",
             "**Busy times:** pages load faster, and Google's \"too many requests\" message has a hint and retries by itself.",
             "**Scans** show a simple success message and fix sheet values that differ from the game.",
         ],
         fixed=[
             "**Loadout picks** no longer crash after an update.",
             "**Scoring** no longer breaks on blank card values.",
         ]),

    # ------------------------------------------------------------ 1.x
    dict(v="1.9", tag="UPDATE", date="Dec 4", title="Ballast and a livelier look",
         new=[
             "**Ballast entry:** log a reading and say whether it was before or after the Daily.",
             "**Gap filling:** days with no reading ease down over 5 days to 0. Admins can fill gaps in one click.",
             "**Header and tiles:** a checkered flag strip, a stat ribbon, a standings podium and a profile card in the side menu.",
         ],
         better=["**Scans** correct sheet values to match the game, and \"My accounts\" filters the lists."]),
    dict(v="1.8", tag="UPDATE", date="Dec 4", title="A new look and fewer waits",
         new=[
             "**New look:** themed gradients, pill tabs, a hero banner and a driver header card.",
             "**Login page:** a short tour of what the site does.",
         ],
         better=[
             "**Sheets are read in one request per workbook,** and accounts are kept for a moment, so the site loads faster.",
             "**Google's \"too many requests\" message** is friendlier.",
         ]),
    dict(v="1.7", tag="UPDATE", date="Dec 4", title="Claim your profile",
         new=[
             "**Claim a profile:** make a personal login for your drivers, with admin approval for handles that do not match.",
             "**Several game accounts** can sit under one login.",
             "**Claim form** asks for your Discord name and in-game username, plus your team password.",
             "**Personal admin accounts** through a Role column on the Accounts tab.",
         ]),
    dict(v="1.6", tag="UPDATE", date="Dec 4", title="Race data from the game",
         new=[
             "**Scan on request:** fill Daily, Vej and your league tier from the game site.",
             "**Your own handle:** set it once and scan from your profile.",
         ],
         better=["**Google busy?** The app retries on its own and explains what happened."]),
    dict(v="1.5", tag="UPDATE", date="Dec 4", title="Ratings and sell prices",
         new=[
             "**Star ratings** on every card, with sell prices and advice by rarity.",
             "**Loadout picks in 4 styles:** Complimentary, Supplementary, High Risk High Reward and Stockpile. Each looks at your build.",
         ],
         better=[
             "**Stash is just card counts.** Loadout and Stash menus are simpler.",
             "**Backend tidy-up:** fewer tabs in the sheets.",
         ]),
    dict(v="1.4", tag="UPDATE", date="Dec 4", title="Edit loadouts, combos tab",
         new=[
             "**Edit your current loadout** or save a new one, with a card picker.",
             "**Combos tab** with insights on what the alliance runs.",
         ],
         better=["**Combo categories** are read from the sheet."]),
    dict(v="1.3", tag="UPDATE", date="Dec 4", title="Simple logins",
         new=["**Username and password login** with the same names as before."],
         better=[
             "**AI features** are paused and hidden for now.",
             "**Release notes** for drivers, in plain language.",
         ]),
    dict(v="1.2", tag="UPDATE", date="Dec 4", title="Stash and combo map",
         new=[
             "**Stash:** track how many of each card you own.",
             "**First loadout picks:** suggestions built around your car.",
             "**Interactive combo map:** see how parts connect.",
         ]),
    dict(v="1.1", tag="UPDATE", date="Dec 4", title="Plans and driver skills",
         new=[
             "**Combo board** with progress bars and what to chase next.",
             "**Dev points** for Mains past 10 (one shared pool, 60 max).",
             "**Driver Skills editor** with a level estimate.",
             "**Saved plans:** keep a plan as In progress or Completed and reopen it.",
             "**Car image and team logo** on your profile.",
         ],
         better=[
             "**Your car updates itself** when you change current levels.",
             "**Level follows your stats** and can only be raised at max stats.",
         ]),
    dict(v="1.0", tag="LAUNCH", date="Dec 4", title="PLL Assistant opens",
         new=[
             "**Profile:** rank, composite, partner, stats and car in one place.",
             "**Car Planner:** coin prices and a buy order.",
             "**Ranked maps** and **Standings** with pair ranks.",
             "**Team logins** with their own colours and logos.",
         ]),

    # ------------------------------------------------------------ before 1.0
    dict(v="0.5", tag="EARLY", date="Dec 4", title="AI assistant (since paused)",
         new=[
             "**Assistant:** answers alliance questions with your data, with scenarios and tools.",
             "**Auto builds:** optional car and driver suggestions.",
             "**Card screenshot scanning,** for stash and charts.",
         ],
         better=["**Team logins** could use the assistant for their own drivers, with a cap on questions per session."]),
    dict(v="0.4", tag="EARLY", date="Dec 4", title="Team colours",
         new=[
             "**Team themes:** each team gets its own colours.",
             "**Team logos** and a driver car image on the profile.",
         ],
         better=["**Edge** went green and **Carbon** went black."]),
    dict(v="0.3", tag="EARLY", date="Dec 4", title="Dark racing look",
         new=[
             "**Dark racing theme** with a hero header and metric cards.",
             "**Level bars,** rarity and status icons, and medals.",
         ]),
    dict(v="0.2", tag="EARLY", date="Dec 4", title="Tabs regrouped",
         new=[
             "**Profile** now holds overview, planner and loadout.",
             "**Knowledge,** a standalone **Ranked** tab with search, and **Standings.**",
             "**Apply car:** send planner levels to the Car tab.",
         ],
         better=["**Recommendations** and an always-on combos table."]),
    dict(v="0.1", tag="EARLY", date="Dec 4", title="First build",
         new=[
             "**Password-protected site** reading the PLLTrack and PLLStats sheets.",
             "**My driver** page and a **Car Planner.**",
             "**Ranked maps,** and Cards, Combos and Prices pages.",
         ]),
]

SECTIONS = (("new", "New"), ("better", "Better"), ("fixed", "Fixed"))
ALIASES = {"new": ("new", "added"), "better": ("better", "improved", "changed"), "fixed": ("fixed",)}   # newer notes use added / improved / changed


def section_items(patch, key):
    """The lines of one section (New / Better / Fixed) of a patch, whichever of the names its notes use."""
    return [i for k in ALIASES.get(key, (key,)) for i in (patch.get(k) or [])]


def series_of(version):
    """'2.0.1' -> '2.x', '1.5' -> '1.x', '0.3' -> 'Before 1.0'."""
    try:
        major = int(str(version).split(".")[0])
    except ValueError:
        return "Beta"
    return "Before 1.0" if major == 0 else f"{major}.x"
