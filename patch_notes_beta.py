"""Beta-only patch notes. patch_notes.py stays identical to the live app, so merging beta into main never touches the live version."""
BETA_VERSION = "2.1-beta"
BETA_PATCHES = [
    ("2.1-beta", "BETA", "Dec 5", [
        "🧪 Closed beta: admins only, for testing new things before they go live.",
        "🧭 **New menu (experimental):** Home, Build, Knowledge and Ranked are in the left menu, and a page opens its sections right under it. Build holds Car Planner, Driver Skills, Loadout and Stash.",
        "👤 **My profile:** tap your name at the top for Profile (Overview, Race data) and Account settings (password, link game accounts). Log out is there too.",
        "👁 **View as (admins):** pick a team login to see the app the way they do.",
        "🎨 **New art:** a matching icon set in the menu, medals for the top three and hexagon tier badges, racing header art, little pictures for empty pages, and a new tab icon. Icons and the header follow your team's colours, and the header has a faint copy of the team logo.",
        "📈 **Trends:** Vej and Ladder by day, who is improving or slipping, odd results, and builds vs results.",
    ]),
]
