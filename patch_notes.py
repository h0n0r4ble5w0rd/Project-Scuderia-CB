"""Short, player-facing patch notes shown in the sidebar. Newest first: (version, tag, date, items)."""
VERSION = "2.0"
PATCHES = [
    ("2.0", "NEW", "Dec 5", [
        "🔑 **Claim your profile:** make your own login, and link more than one game account if you play with several.",
        "🔄 **Race data scan:** pull your Daily and Vej results straight from the game. The game's numbers win over the sheet.",
        "⚖️ **Ballast:** enter your current ballast (before or after the Daily). Missing days ease down over 5 days, then 0.",
        "🆕 New drivers get full profiles, car planner and scans.",
        "🎨 New look: team-coloured header, stat tiles, standings podium, profile badge.",
        "⚡ Loads faster and handles busy times better.",
    ]),
    ("1.5", "", "Dec 4", [
        "🃏 **Loadout picks in 4 styles:** Complimentary, Supplementary, High Risk High Reward and Stockpile. They look at your build.",
        "⭐ Star ratings on every card, plus **sell prices** and advice by rarity.",
        "📦 Stash is now just card counts. Loadout and Stash menus are simpler.",
        "🧹 Tidied the sheets: fewer tabs, same data.",
    ]),
    ("1.1", "", "Dec 4", [
        "🔗 Combo board with progress bars and what to chase next.",
        "💎 Dev points for Mains past 10 (shared pool, 60 max).",
        "🧠 Driver Skills editor with a level estimate.",
        "💾 Save plans as *In progress* or *Completed* and reopen them.",
    ]),
    ("1.0", "LAUNCH", "Dec 4", [
        "👤 Profile with rank, composite, partner, stats and car.",
        "🔧 Car Planner with coin prices and a buy order.",
        "🏁 Ranked maps and 🏆 Standings with pair ranks.",
        "🔐 Team logins with their own colours and logos.",
    ]),
]
