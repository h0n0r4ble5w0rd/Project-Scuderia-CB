"""Beta-only patch notes. patch_notes.py stays identical to the live app, so merging beta into main never touches the live version."""
BETA_VERSION = "2.1-beta"
BETA_PATCHES = [
    ("2.1-beta", "BETA", "Dec 5", [
        "🧪 Closed beta: admins only, for testing new things before they go live.",
        "🧭 **New menu (experimental):** Home, Build, Knowledge and Ranked are in the left menu, and a page opens its sections right under it. Build holds Car Planner, Driver Skills, Loadout and Stash.",
        "👤 **My profile:** tap your name at the top for Profile (Overview, Race data) and Account settings (password, link game accounts). Log out is there too.",
        "👁 **View as (admins):** pick a team login to see the app the way they do.",
        "🎨 **New art:** a matching icon set in the menu, medals for the top three and hexagon tier badges, racing header art, little pictures for empty pages, and a new tab icon. Icons and the header follow your team's colours, and the header has a faint copy of the team logo.",
        "🏁 **Ranked:** opens to a list of maps, each coloured by its priority (red Engine, green Handling, blue Aero, amber Reliability) with the car and driver combination used. New sections: Strategy (tire and fuel plans per map) and Basic knowledge (tire duration, systems, nitro usage).",
        "🎨 **More icons:** Log out, Refresh, View as, Patch notes and Account settings now have team-coloured icons, and so do the Ranked headings (Tires, Systems, Nitro, Push, Attack, Fuel, Pit) and the pit line on map cards. An empty search shows its own picture.",
        "🪙 **Coins and PB chip:** the header shows your coins and Pit Bucks, and it updates the moment you press Sync now. It remembers the last sync between visits.",
        "🔒 **Stay signed in fixed up:** the sign-in cookie is now refreshed on every page draw, so a quick reload right after logging in can no longer lose it, and it renews as you use the app. Account settings has a small check that says whether the cookie reached the app.",
        "📦 **Stash update:** writes in one go below the last row, waits and retries when Google rate-limits, and shows the exact error if it still fails.",
        "🔗 **Connect my PLL account (admins, testing):** Profile, Account. The game emails a 6-digit code and the app keeps only a sealed session. Sync now reads your coins, car, driver, cards and ladder. Each tab shows what differs from the sheet, and a button copies it over: car parts, driver stats, stash, equipped loadout, and Daily/Vej/Ladder results. Ladder uses only your real ladder league rounds (for example Champions League), never friendly races. Disconnect deletes it.",
        "📈 **Trends:** Vej and Ladder by day, who is improving or slipping, odd results, and builds vs results.",
    ]),
]
