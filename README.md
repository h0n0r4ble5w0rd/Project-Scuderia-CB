# PLL Assistant

Streamlit app for the Pit Lane Legends alliance (teams Edge, BMW, Carbon, Ferrari, Snow). It reads PLLTrack and PLLStats (Google Sheets) through a service account, with one login per team and an admin login. Team logins see their own team; admin sees everything. Live at https://scuderia-charred-beamers.streamlit.app (reboot it from Manage app after a push).

## Pages
- **Home**: Standings (My team, Alliance and Pairs views with medals, one driver's numbers on request) and Teams (the team ranking).
- **Build**: My garage (a hub that shows what to work on next and opens each page), Car Planner (one upgrade list in a fixed priority order: Mains to 10, Handling/Engine/Aero combo parts, dev points on Handling and Engine together, then Pit if you are in Group A; prices target part levels, shows the combos they unlock, saves plans), Driver Skills, Loadout (log a skill and sponsor with placement), Stash (card counts and loadout recommendations), plus the driver account views.
- **Knowledge**: Cards, Combos (interactive map of parts to combos), Prices (upgrade price tables).
- **Ranked**: Maps (cards per map with the best known setup) and Strategy (what has been tested per run length).
- **Trends**: Vej, Ladder and Builds vs results, with alliance and per-driver charts.
- **Patch notes**, **Feedback**.
- **Admin only**: Announce, Synergy, Telemetry (recorded races: lap times, gaps, positions, speed, builds), Accounts, and the ranked test loop (plan, import, publish).

## The rest of the system
| Piece | Where | What it does |
|---|---|---|
| Recorder | `tools/pll_recorder.user.js` (Tampermonkey) | Records a race in the browser and uploads it. Also drives the optional test runner. Configure it from **Settings** in its panel. |
| Receiver | `tools/pll_upload.gs` (Apps Script) | Receives uploads into the **PLL Race Uploads** tab. In a test workbook (one that has the hidden `Template` tabs) it also writes run rows into per-map tabs and publishes a map to Ranked after 3 runs of the same setup. |
| Test loop | `pll_testloop.py`, `pll_rounds.py`, `pll_insights.py` | Plans the next setups to try per map and merges what the runs showed. |
| Discord bot | `discord-bot/` | Serverless slash commands (`/standings`, `/rank`, `/next-race`, `/link`). |
| Discord setup | `DISCORD.md`, `tools/discord_setup.py`, `tools/discord_alerts.py` | Server layout, how the app posts to it. |

The sheet to code map and the list of things that were cleaned up are in `AUDIT_NOTES.md`.

## Setup
See the secrets format in `secrets_simple.toml` (not in this repo). The service account needs **Editor** on PLLStats, PLLTrack and PLLDrivers (the app writes plans, loadouts, stash, handles and driver tabs). Python 3.14 and the packages in `requirements.txt`.

## Tests
```
cd tests && python3 -m pytest -q          # core modules
python3 tests/node_parity.py              # JS and Python agree (also node_plan_parity.py, publish_parity.py)
node tests/gs_mock_test.js                # the Apps Script, against a mock workbook
node tests/recorder_deliver_test.js       # recorder delivery paths (also recorder_connect_test.js)
node tests/runner_loop_test.js            # test runner (also runner_dom_test.js, runner_tactics_test.js)
```

## More docs
- `RELEASES.md`: release stages and checklist. `RELEASE_NOTES.md`, `BETA_NOTES.md`, `patch_notes.py`: what changed.
- `OWNER_NOTES.md`: early owner notes (older than the current page layout).
- `AUDIT_NOTES.md`: the full audit and cleanup list.
