# PLL Assistant

Password-locked Streamlit app for Pit Lane Legends teams. Reads PLLTrack and PLLStats (Google Sheets).

Tabs: Profile, Knowledge, Ranked, Standings (admin: Teams, Synergy). See RELEASE_NOTES.md.

- **Car Planner** prices a set of target part levels from the Car tab of PLLStats and shows which car combos it unlocks. Plans save to the `Car Plans` tab.
- **Combos** ranks skill + sponsor pairs by logged placements. Entries save to the `Loadout Log` tab.
- **Prices** shows the upgrade price tables from the Car tab.
- Team logins see their own team; admin sees everything.

## Setup
See secrets format in `secrets_simple.toml` (not in this repo). The Google service account needs **Editor** access on PLLStats (to save plans and loadouts) and **Viewer** on PLLTrack.


## More docs
- `RELEASES.md`: release stages (Alpha, Public beta, Release candidate, 1.0) and the checklist.
- `DISCORD.md`: Discord server layout, how the app posts to it, and setup steps (`tools/discord_setup.py`, `tools/discord_alerts.py`).
- `tests/test_core.py`: pure-module tests (`python tests/test_core.py`).
