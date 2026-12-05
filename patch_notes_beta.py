"""Beta-only patch notes. patch_notes.py stays identical to the live app, so merging beta into main never touches the live version."""
BETA_VERSION = "2.1-beta"
BETA_PATCHES = [
    ("2.1-beta", "BETA", "Dec 5", [
        "🧪 Closed beta: admins only, for testing new things before they go live.",
        "🧭 **New menu (experimental):** Home, Profile, Knowledge and Ranked now live in the left menu. Home is the standings, with Teams inside it. Tap the Logged in as pill for Profile and Log out. Pages with sections (Home, Profile, Knowledge, Trends) open their sections right under them in the menu. Admin pages sit under their own heading. Switch it off at the bottom of the menu to get the old tabs back.",
        "📈 **Trends:** Vej and Ladder by day, who is improving or slipping, odd results, and builds vs results.",
    ]),
]
