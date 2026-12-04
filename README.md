# PLL Assistant

Password-locked Streamlit app for Pit Lane Legends teams. Reads PLLTrack and PLLStats (Google Sheets).

Tabs: My Driver, Car Planner, Cards, Combos, Prices, Rankings, Pairs, Teams, Synergy, Assistant.

- **Car Planner** prices a set of target part levels from the Car tab of PLLStats and shows which car combos it unlocks. Plans save to the `Car Plans` tab.
- **Combos** ranks skill + sponsor pairs by logged placements. Entries save to the `Loadout Log` tab.
- **Prices** shows the upgrade price tables from the Car tab.
- Team logins see their own team; admin sees everything.

## Setup
See secrets format in `secrets_simple.toml` (not in this repo). The Google service account needs **Editor** access on PLLStats (to save plans and loadouts) and **Viewer** on PLLTrack.
