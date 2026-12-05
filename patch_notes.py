"""Short, player-facing patch notes shown in the sidebar. Newest first: (version, tag, date, items)."""
VERSION = "2.0"
PATCHES = [
    ("2.0", "NEW", "Dec 5", [
        "🔒 **Stay signed in:** tick the box at login and you stay in for 30 days on that device. Log out any time from the side menu.",
        "🔗 Quick links to the game leaderboard and your own game profile in the side menu, plus a note on how fresh the data is.",
        "🔑 **Claim your profile:** make your own login, and link more than one game account if you play with several.",
        "🔄 **Race data scan:** pull your Daily and Vej results straight from the game. The game's numbers win over the sheet.",
        "⚖️ **Ballast:** enter your current ballast (before or after the Daily). Missing days ease down over 5 days, then 0.",
        "🆕 New drivers get full profiles, car planner and scans.",
        "🎨 New look: team-coloured header, stat tiles, standings podium, profile badge.",
        "⚡ Loads faster and handles busy times better. Google's \"too many requests\" message now has a clear hint and retries by itself.",
        "✅ Scans show a simple success message, and fix sheet values that differ from the game.",
        "👤 Admins can switch between all drivers and just their own accounts.",
        "🛠️ Fixed a crash on the Loadout picks after an update, and a scoring error with blank card values.",
        "🔐 Login: one login screen for teams, admin and personal accounts, with a lock after too many wrong tries.",
    ]),
    ("1.5", "", "Dec 4", [
        "🃏 **Loadout picks in 4 styles:** Complimentary, Supplementary, High Risk High Reward and Stockpile. They look at your build.",
        "⭐ Star ratings on every card, plus **sell prices** and advice by rarity.",
        "📦 Stash is now just card counts. Loadout and Stash menus are simpler.",
        "🧹 Tidied the sheets: fewer tabs, same data.",
        "✏️ Edit your current loadout or save a new one, with a card picker.",
        "🔗 Combos tab with insights, and categories now read from the sheet.",
    ]),
    ("1.1", "", "Dec 4", [
        "🔗 Combo board with progress bars and what to chase next.",
        "💎 Dev points for Mains past 10 (shared pool, 60 max).",
        "🧠 Driver Skills editor with a level estimate.",
        "💾 Save plans as *In progress* or *Completed* and reopen them.",
        "🔧 Your car updates itself when you change current levels.",
        "📈 Level follows your stats and can only be raised at max stats.",
        "🖼️ Your car image and team logo show on your profile.",
    ]),
    ("1.0", "LAUNCH", "Dec 4", [
        "👤 Profile with rank, composite, partner, stats and car.",
        "🔧 Car Planner with coin prices and a buy order.",
        "🏁 Ranked maps and 🏆 Standings with pair ranks.",
        "🔐 Team logins with their own colours and logos.",
    ]),
]
