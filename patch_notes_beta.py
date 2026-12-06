"""Beta-only patch notes. patch_notes.py stays identical to the live app, so merging beta into main never touches the live version."""
BETA_VERSION = "2.1-beta"
BETA_PATCHES = [
    ("2.1-beta", "BETA", "Dec 5", [
        "🧹 **Tables look the same everywhere** (decimals, dashes for empty cells, chart in rank order); the Teams page is now ranked like Standings.",
        "🔗 **Several game accounts per profile:** connect up to 6 PLL accounts under one login, each sealed and synced on its own (Game account 1, 2, 3 ...). Your first link keeps working.",
        "🤝 **Pair ranking uses your real pairs** (Current pairs tab), not the computer's best guess.",
        "🏆 **Leaderboards re-sort on their own:** the sheet is checked every minute; drivers, teams and pairs reorder when standings change. New Team ranking in Standings.",
        "🧪 Closed beta: admins only, for testing new things before they go live.",
        "🧭 **New menu (experimental):** Home, Build, Knowledge and Ranked are in the left menu, and a page opens its sections right under it. Build holds Car Planner, Driver Skills, Loadout and Stash.",
        "👤 **My profile:** tap your name at the top for Profile (Overview, Race data) and Account settings (password, link game accounts). Log out is there too.",
        "👁 **View as (admins):** pick a team login to see the app the way they do.",
        "🎨 **New art:** a matching icon set in the menu, medals for the top three and hexagon tier badges, racing header art, little pictures for empty pages, and a new tab icon. Icons and the header follow your team's colours, and the header has a faint copy of the team logo.",
        "🏁 **Ranked:** opens to a list of maps, each coloured by its priority (red Engine, green Handling, blue Aero, amber Reliability) with the car and driver combination used. New sections: Strategy (tire and fuel plans per map) and Basic knowledge (tire duration, systems, nitro usage).",
        "🎨 **More icons:** Log out, Refresh, View as, Patch notes and Account settings now have team-coloured icons, and so do the Ranked headings (Tires, Systems, Nitro, Push, Attack, Fuel, Pit) and the pit line on map cards. An empty search shows its own picture.",
        "🪙 **Coins and PB chip:** the header shows your coins and Pit Bucks, and it updates the moment you press Sync now. It remembers the last sync between visits.",
        "🔒 **Stay signed in:** if the browser will not keep the cookie, the same signed token now rides in the page address (the s= part). Sign in with Keep me signed in ticked, then bookmark or reload the page. Log out removes it. Account settings has a check panel.",
        "📦 **Stash and loadout match your sheet:** the game calls cards Turbocharger, Daredevil's Charm, Prize-Money Backer; your sheet says Turbo, Daredevil, Prize Money. Sync now matches them up, so cards land on the right rows instead of new ones. Cards with no match are listed, not written. The write also retries when Google rate-limits.",
        "💡 **Stash and Loadout are advice pages now (new menu):** Stash says which cards to sell, with the coins you get, and which to keep. Loadout says which skill and sponsor to use for each style (Complimentary, Supplementary, High Risk High Reward, Stockpile). Nothing to type: the cards come from your game sync.",
        "🔄 **Sync fills everything:** one press of Sync now updates the driver page, car levels, driver stats, the Stash tab and the Loadout Log, and says what it wrote or what failed.",
        "❄️ **Snow team:** the Snow Show has a login, a sky blue on black page and pair suggestions, and its 8 players are in the standings and race data.",
        "📊 **Recommendations lean on the data:** a part or stat is now scored by how many levels it sits below what the data asks: a blend of the better drivers, the league average and the Ranked maps, each weighted by how many drivers back it. Notes say what the data asks and who it comes from. Applies to the planner, the auto builds and Driver Skills.",
        "🔧 **Car planner, more views:** Best value now (coins per gain), Combos (cheapest way to finish each one, and what else it lifts), By section (engine, handling, aero and so on, with a verdict) and Side by side (the same budget spent four ways). The target box can start from any of these.",
        "🧠 **Driver Skills is advice now (new menu):** where your next stat points do the most good, from four angles: follow the better drivers, meet the Ranked maps, fix the weakest first, and a blend. Stats come from Sync.",
        "✏️ **Admins can edit Ranked:** on Strategy, Edit strategy changes a map's priority, pits, tire plans and notes straight in the Ranked tab. Under the basic knowledge notes, Edit team notes adds, changes and removes notes on the Ranked Basics tab."
        "📄 **Driver pages:** every sync writes that driver's own tab in the PLLDrivers sheet: wallet, car, crew, driver stats, combos, equipped loadout, cards and chests, plus a small history of coins and Pit Bucks. No race results. The driver is found from the handle on Settings or on the Accounts tab, or you pick one under Write to driver.",
        "🔗 **Connect my PLL account (admins, testing):** Profile, Account. The game emails a 6-digit code and the app keeps only a sealed session. Sync now reads your coins, car, driver, cards and ladder. Each tab shows what differs from the sheet, and a button copies it over: car parts, driver stats, stash, equipped loadout, and Daily/Vej/Ladder results. Ladder uses only your real ladder league rounds (for example Champions League), never friendly races. Disconnect deletes it.",
        "📈 **Trends:** Vej and Ladder by day, who is improving or slipping, odd results, and builds vs results.",
    ]),
]
