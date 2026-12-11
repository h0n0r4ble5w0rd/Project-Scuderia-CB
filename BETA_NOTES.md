# 🧪 PLL Assistant closed beta

The beta is the `beta` branch of this repo. The live app keeps running from `main`, so nothing here changes it.

## What is different in the beta
- **Admins only.** Anyone else who logs in sees a "closed beta" page and no data is loaded for them.
- **BETA chip** in the header, a warning on the login page, and the browser tab says "(beta)".
- **🧭 Menu layout (experimental):** the left menu holds Home, Build, Knowledge and Ranked (plus an Admin group for admins: Synergy, Accounts, Trends). A page with sections opens them right under it, and the page and section are kept in the address (`?page=Knowledge&sub=Combos`).
  - Home: Standings, Teams (admins see every team, a team login sees its own).
  - Build: Car Planner, Driver Skills, Loadout, Stash. A claimed driver is view-only for team logins.
  - Knowledge: Cards, Combos, Prices. Trends: Vej, Ladder, Builds vs results.
  - Ranked: Maps (opens first: a card per map coloured by priority, red Engine, green Handling, blue Aero, amber Reliability, with the car split, the driver stats used, pit plan and notes; search and a priority filter), Strategy (tire and fuel plans per map for 4, 6, 8 and 10 laps) and Basic knowledge (tire duration, systems, nitro usage, built from the sheet).
  - Optional: a PLLStats tab named `Ranked Basics` (Topic, Text) adds team notes under Tire duration, Systems and Nitro usage. Any other topic shows under More notes. No tab, no notes.
  - **Round timers banner** (`pll_rounds.py`): under the header, the next ranked round (map, type, countdown), the two after it (type only, the game publishes no map yet) and the daily race countdown. Reads the game's live socket (`/rt`, the same feed its own Live page uses) and the daily time on its home page (UTC). It tries without a sign-in first, then with the owner's linked session if there is one. Refreshes every 20 s; timers tick in the browser.
- **👤 My profile** is not in the menu. Tap the avatar card at the top: it drops down with My profile (Overview, Race data), Account settings (change password, link another game account; personal accounts only) and Log out. The admin panel is still Admin, Accounts.
- **👁 View as (admins, beta only):** a selector under the pill shows the app as the Edge, BMW, Carbon or Ferrari team login (their theme, their drivers, claimed drivers view-only). Anything saved while viewing is saved for real. Pick Admin to go back. A team login can never switch.
- A toggle at the bottom of the menu switches back to the old tabs.
- **🎨 Art (beta only):** all drawn in code in `pll_art.py` (nothing to download, nothing copied from a real logo). Menu and section icons use the team's accent colour (the picked item flips to readable text), and the header carries a faint, feathered copy of the team logo. Medals for 1st to 3rd on the Standings podium, a tier hexagon and a top-10 medal on the driver card, racing header art on every page and the login, small pictures for empty pages (no drivers, no data, closed beta), and a favicon (`assets/art/`). Your four team logos are untouched. The menu icons are drawn by CSS and matched to each menu item by its text (a tiny script in the sidebar tags the items), so they don't depend on widget keys.
- **🟣 Admin colours (beta only):** admin is violet instead of red on black, so it no longer looks like Carbon. The live app keeps the old red until this is merged.
- **📈 Trends tab (admin):** Vej and Ladder by day, who is improving or slipping, odd results (you pick how odd), team medians, driver comparison lines, and builds vs results.
- Version shows as **2.1-beta** in the patch notes (kept in `patch_notes_beta.py`, so `patch_notes.py` is identical on both branches).

## Set it up on Streamlit Cloud (one time, about 5 minutes)
1. Streamlit Community Cloud, **Create app**, same repo `h0n0r4ble5w0rd/Project-Scuderia-CB`.
2. **Branch:** `beta`. **Main file:** `streamlit_app.py`.
3. Pick a different web address, for example `pll-beta`.
4. **Advanced settings, Secrets:** paste the same secrets as the live app, then change/add:
   - `BETA = "true"` under `[app]`
   - a different, long random `SESSION_SECRET` under `[app]`
5. Optional extra lock: in the app's **Share** settings, set it to private and invite only your own email. Then people need both that and an admin login.

## Things to know
- The beta uses the **same Google Sheets** as the live app, so anything you save there is real. For a safe sandbox, make copies of PLLTrack and PLLStats, share them with the service account, and put the copies' IDs in the beta's secrets.
- AI features stay off unless you set `AI_FEATURES = "true"` in the beta's secrets.
- Updating the beta: any push to `beta` redeploys it.

## Branch workflow
- **Live fixes** go on `main`. Then bring them into the beta: `git checkout beta && git merge main`.
- **New features** go on `beta` first. Everything beta-only sits behind the `BETA` flag, so merging `beta` into `main` is safe: the live app looks the same until a feature is opened up.
- **Going live:** `git checkout main && git merge beta`, then in `patch_notes.py` bump `VERSION` and add the new entry, and open up any tab you want live (remove its `beta_on()` check).
- Beta-only files: `patch_notes_beta.py`, `BETA_NOTES.md`. `pll_trends.py` is only used when `BETA` is on.


## PLL account link (admins, beta only)

- **Several game accounts per profile:** the panel shows one box per game account (up to 6). The first keeps the profile's name; the others are saved as `name#2`, `name#3` on the PLL Links tab. Each syncs on its own and goes to whichever driver its game handle matches.

Turns on when `LINK_KEY` is set under `[app]` in the **beta's** Secrets: a long random value of 24+ characters you make up yourself (a different one from SESSION_SECRET and from the live app). Keep it out of chat and the repo.

- Sign-in uses the game's own email code. Only the session cookie is kept, sealed with LINK_KEY and tied to the owner, on a `PLL Links` tab in PLLTrack. The email and the code are never stored.
- **Sync now** reads your garage and card pages (the data the game embeds in them): coins, Pit Bucks, car and part levels, driver stats, cards, ladder rank and tier, ballast and recent races. It adds a row to `PLL Inventory` and keeps your latest card list on `PLL Cards`. Nothing touches the main sheet tabs until you press an Update button, and each shows what will change first. It needs your handle saved on the Settings tab so it knows which driver you are.
- **Disconnect and delete** removes the row. Changing LINK_KEY makes every saved session unreadable, which is the quick way to cut everything off.
- The game has no public API. These calls are the ones its own login page makes, so they can change without warning.

- **Ladder:** Sync reads your own rounds from your ladder league page (the one the garage links to, for example Champions League), looks up each round's date, and fills the Ladder tab with the race finish for that day. Friendly leagues are skipped. Qualifying place and points are shown but not written.
- **Cards and loadout:** the stash update and the Log this as my loadout button write to the Stash and Loadout Log tabs, so the assistant's driver_overview tool now sees the cards held and the latest loadout.

- **Driver pages (PLLDrivers sheet):** one tab per driver, rewritten at every Sync (wallet, car, crew, stats, combos, equipped loadout, cards, chests) with a coins and Pit Bucks history at H:M. Race results are not included. The sheet ID defaults to the PLLDrivers sheet; override with `PLLDRIVERS_ID` under [app]. Share the sheet with the app's service account as Editor.
- **Card names:** `pll_sync.match_card_name` maps the game's names to the Skills and Sponsors tab names (words in order, last word may be a longer word). Names with no match are listed and never written.
- **Stay signed in:** the signed token is kept in a cookie and in the page address (`?s=`) for browsers that refuse the cookie. Treat the address like a password.
- **Advice pages:** with the new menu on, Stash and Loadout only advise (`reco_stash`, `reco_loadout`); the old edit pages stay for the tab layout. Sync writes the Stash tab and Loadout Log itself (`apply_sync`).

- **Planner takes (`pll_advice.py`):** value steps, combo takes, section rows and a side-by-side of the four ways to spend the same coins. Pit is weighted lower because few maps lean on it.
- **Driver Skills advice:** `reco_skills` with four takes. The stats are written by Sync (`apply_sync` now also writes car levels and driver stats when they differ).
- **Ranked admin editing:** `ranked_write_map` (Ranked tab row by map name, adds the map if new) and `ranked_notes_save` (rewrites the Ranked Basics tab, creating it if missing). Both refuse non-admins. The service account needs Editor on PLLStats, which it already has.

- **Data-driven recommendations:** `pll_logic.league_trends` also returns the league-wide averages (`car_all_avg`, `stat_all_avg`) and `ranked_maps`. `want_level` blends better drivers, league average and Ranked maps (weights n/(n+3), half weight for the league average, maps n/(n+2)); `data_value` scores a step by levels closed toward that target. Used by `pll_advice`, `auto_car_plan` and `auto_driver_build`.

- **Patch notes** have their own page in the menu (own tab in the old layout). Every patch uses one format: New, Better, Fixed. Live notes are in `patch_notes.py`, beta-only ones in `patch_notes_beta.py`.

- Combo page: `combo_visual.py` + `pll_car.py` draw a plain car with part-level pins and one card per combo (replaces the old map with crossing lines).

## Ranked test rig: script-to-sheet (alpha.51)
Recorder 2.5 (`tools/pll_recorder.user.js`) set `DIRECT_RUNS = true`, with UPLOAD_URL/UPLOAD_KEY of the Apps Script installed in **PLLRanked** (`tools/pll_upload.gs`, redeploy as a new version after pasting). The recorder computes the run rows (`tools/pll_ranked_core.js`, embedded in the recorder, parity-tested against `pll_testloop.py` by `tests/node_parity.py`) and posts them (`action: "runs"`); the script writes the map tab, Plan tick, Map intel and a hidden "Run sigs" tab for duplicate detection. Needs the PLLRanked tabs Template, Findings template, Plan, Map intel.

## Test runner (alpha.53)
Recorder 2.6: set `DIRECT_RUNS = true`, `RUNNER_MAP` (the map tab name), `RUNNER_START_KEY` (calibration setup for a map with no runs) and UPLOAD_URL/KEY; the Tampermonkey menu then offers "Test runner: dry run / start / stop". The runner asks the PLLRanked script (`action: "next"`) for the oldest Pending Plan row, builds the room and lobby via the game's labelled buttons (`tools/pll_runner_core.js`, embedded), starts, and lets the recorder write the run. Tests: `tests/runner_dom_test.js`, `tests/runner_loop_test.js` (need playwright; run with `NODE_PATH=/opt/node22/lib/node_modules`). Not verified on the live game: the real Create room submit button (the page has two "Create room" buttons; the runner takes the last one) and the Start button's exact label for a host.

## Recorder 3.3 (alpha.65): the auto runner and the sheet connection
- **On-page controls:** a small "PLL auto runner" box (bottom left of the game page) has Start, Dry run, Stop, Settings and Test sheet, so nothing depends on finding the Tampermonkey menu. Settings is one form (sheet URL and key, map, start key, chassis, in-race changes, seats, bots, race limit) saved in the userscript manager; the values at the top of the file are only the fallback.
- **Test sheet** sends `{action:"ping"}` and says in words what is wrong: not a script.google.com /exec URL, Google asking for a sign-in (access must be Anyone), a wrong key, a removed deployment, or an older script. `tools/pll_upload.gs` answers `ping` with its version and the workbook name once redeployed as a new version.
- **Transport:** the userscript manager's request first (allow script.google.com and script.googleusercontent.com when it asks), then the page's own `fetch` if the manager refuses or loses it. Google Workspace addresses (`/a/macros/<domain>/s/<id>/exec`) are accepted.
- **Late connection:** the script listens to the race socket from the moment it is created. If the page opened it before the script ran, the script adopts it the first time the page sends on it; with no message heard 90 s after Start the runner stops and says why (Tampermonkey: Settings > Config mode Advanced > Inject mode Instant).
- **Own buttons:** the runner's button search ignores anything marked `data-pll-ui`, so it never presses the recorder's own Start.
- Tests: `tests/recorder_connect_test.js` (connection, fallback, diagnosis, settings, late socket, no GM_ functions, stale runner), plus the runner loop, tactics and DOM tests.

## Recorder 3.4 (alpha.66): a race on any map updates the sheet
- **Cause:** a manual run only wrote into the map tabs when a test-runner map was set in Settings (`DIRECT_RUNS`). Otherwise the race went to the "PLL Race Uploads" tab and waited for the app's Sync button, so a map the workbook had never seen got no tab, Map intel row or plan rows.
- **Now:** `deliver()` always uploads the recording, then asks the script once (`ping` answers `rig: true` when the workbook has the hidden Template and Findings template tabs) and, if so, also sends `action:"runs"`. The script makes the map's tabs, the Map intel row and the first plan rows. A league workbook (`rig:false`) or an older script (no `rig`) is sent nothing; `writeRuns_` refuses a non-test workbook before it creates anything. Runner mode is unchanged (runs only).
- **Script:** `ensureMapTab_` is all-or-nothing and `ensureFindings_` repairs a map tab whose Findings tab is missing; helper tabs (Run sigs, Changes) are reserved names in the script and the app.
- **Sync button:** a race whose runs are all on the sheet already (written by the direct link) is stamped as handled and not counted again in Map intel.
- Tests: `tests/recorder_deliver_test.js` (test workbook, league workbook, older script, refused runs, runner mode), `tests/gs_mock_test.js` (new map end to end, repeat, failed Findings copy, no stray copy, rig flag), `tests/test_core.py::test_new_map_race_end_to_end_through_the_core`.
- Redeploy: paste `tools/pll_upload.gs` into the PLLRanked Apps Script and Deploy > Manage deployments > edit > New version; install `PLL Recorder 3.4.user.js`.


## Charts and cleanup (alpha.67)
- Every chart is now drawn by `pll_charts.py`: axis titles, legend, hover tooltip for every series, colours that stay with a driver. Trends, the Standings composite bars (admin) and Telemetry use it; Telemetry gains Lap time and Running order charts.
- The Car Planner reads saved plans at most every two minutes instead of on every click.
- Dead code, unused recorder menu items and the old Ranked notes editor are gone (recorder 3.5). Full list: `AUDIT_NOTES.md`.


## One upgrade list, ladder sync, tables (alpha.68)
- **Car Planner** (`pll_advice.priority_plan`): one list instead of four views. Order: every Main to 10 (Handling, Engine, Aero, Reliability) -> parts of Handling, then Engine, then Aero combos (any other combo last) -> Pit parts, only when the player says they are in Group A consistently (otherwise the stage is shown as ignored) -> dev points on Handling, then Engine, up to the 60-point cap. Inside a step the pick is always the cheapest single level of one part. The page shows the next buy as a card and the stages as a strip; "Start the targets from" takes the next 3, 10, 25 or all upgrades. The answer to the Group A question is kept for the session only.
- **Account sync** (`apply_results` in `streamlit_app.py`): a sync of a roster driver's game account also writes the Daily, Vej and Ladder finishes, the real ladder rounds (each round's race finish, on its date) and the league tier through the same updater the profile scan uses. Only blank cells and cells that differ from the game change. A manual "Copy this" does the same. Sync all connected shows a "Results and ladder" column.
- **Admin sync controls:** "Sync all my accounts" for anyone with connected accounts; the admin's "sync every account" button is replaced by a picker (up to 8 per run, oldest sync first). The handle-sync panel's results scan takes the 12 drivers scanned longest ago, off by default (`SYNC_BATCH`, `SCAN_BATCH`).
- **Tables** (`pll_tables.py`): Standings and Teams are drawn as styled HTML tables (medal chips, team pills and edge colour, bars where lower is better, a star and tint on your drivers, sticky header); every cell is escaped and a failure falls back to the plain table.
- **Recorder 3.6, macro loop** (found and checked by running it live in the game, 3 races, then 4): after a race the page stays where it is and the runner presses the results screen's green **Back to lobby** button, which the game draws on its canvas (the pair of buttons is centred in the bottom strip, so the press point is computed from the canvas size, `RUN.lobbyPoint`). The "< Back" at the top and Leave both close the room, and opening the room's link after its race is over is refused by the game (the page sees a finished room, leaves it and shows the landing page), so the link is never used. The press is repeated every 3 seconds until the lobby is back (the game queues it until the room resets) and is never made while a race is being recorded. The loadout in the lobby is kept. The same lobby is reused when the next test has the same lap count (laps are fixed when a room is made); a different lap count leaves it and builds a new room; if the lobby does not come back within a minute the runner carries on from the Ranked screen. When a run ends the runner goes back to the lobby and leaves the room.
- Setting up a plan in a reused lobby: every stat is reset to 1 first, then every stat is raised (`applyLobby`). One stat at a time ran out of points when the lobby still held the last test's points (8/6 to 9/5).
- Because the page is no longer reloaded between races, the last race's finished recording is still held when the next race starts: the runner remembers its id at Start (`r.prev`) and only counts a race whose recording is a different one.
- Tests: `tests/runner_loop_test.js` (mock lobby with a canvas results screen using the game's own button geometry: same room, different laps, last race of a run, no way back, two races in one page), `tests/runner_dom_test.js` (helpers `roomOf`, `backStep`, `lobbyPoint`, `sameRoom`).
- Redeploy: install `PLL Recorder 3.6.user.js`; the app redeploys from the push.


## Two runners at once, standard setup points (alpha.69)
Found on a real two-browser run (one account per map): both runners stopped, for different reasons.
- **Stuck claims.** A claimed Plan row ("Running since ... by <who>") was only freed by the 25-minute timeout. Now: the recorder's `rstop` sends `action: "release"` for the test it holds (`releaseClaim`), and `nextItem_` first gives back every claim the same runner still holds on that map (`releaseClaims_`; a runner only asks for its next test after finishing or dropping the last one, so those are dead). Other runners' claims are never touched. The "nothing is free" reason (`noneReason_`) names who holds the open tests. `who` is the label plus a 4-character id stored in that browser (`pll_run_id`, `runnerWho()`), so two browsers with the same label never share claims.
- **Starting tactics.** The game page re-sends its own last strategy/pace/defend at the start of every race (`na({aggression:e6.current,...})` in the live client) and, since alpha.68, the page is not reloaded between races, so clicks from the previous race leaked into the next race's key (Safe/Push instead of Balanced/Balanced). The race matched no plan row, was not ticked, and its claim hung. Messages the runner sends are now marked (`by: "runner"` in `rec.inputs`) and `inputTactics` takes the runner's first value of each kind over the page's; hand-played races still use the first value sent.
- **Standard setup points.** Settings > "Standard setup points" (default 12/18/8 = car/driver/pit crew; `pll_run_points`). The runner sends it with every `next`; `nextItem_` fits the plan row to it with `fitKey_` and rewrites the row's key so the finished race ticks it. Rule: right total = untouched; no points at all (all ones) = the standard build 7|7|1|1 / 10,1,1,1,1,10 / 6,4,1,1; otherwise points are added in the order Handling, Engine, Aero, Reliability / Pace, Nerve, Control, Focus, Racecraft, Intellect / Tyre gun, Fuel rig, Mechanics, Calm (each up to 10) and taken away in the reverse order (down to 1). Fields after the 16th (chassis, tactics) are kept. The room form is built with the standard points, and the runner stops with a clear message if a row still does not fit, or if the sheet script is older than the runner (no `released` field in the reply). An all-ones Start setup key now seeds the standard build instead of six rows nobody can set up.
- Tests: `tests/gs_mock_test.js` (release, fit, rewritten key, start key), `tests/recorder_start_tactics_test.js` (new), `tests/runner_tactics_test.js` (runner messages are marked), `tests/runner_loop_test.js` (standard points stop, release posted).
- Redeploy: paste the new `tools/pll_upload.gs` into the PLLRanked script and Deploy > Manage deployments > edit > New version (the runner now needs it), install `PLL Recorder 3.7.user.js` in both browsers.

## Wider test rounds (alpha.70)
- **Planner (`pll_upload.gs` and `pll_testloop.py`, kept identical by `tests/node_plan_parity.py`).** A round is 16 runs. The leader gets 1 to 3 (fewer as it collects runs); up to two close setups get follow-up runs; three one-input challengers (one per kind, rotating: car, tactics, tyre, pit crew, driver); two experiments that move two inputs at once. Every setup other than the leader is run twice per round, interleaved so each is seen once before any is repeated.
- **Steady weather ranks.** Leader, noise floor and statistics use dry runs where the weather did not change, if there are at least 8 of them; otherwise every run. The Findings tabs are formulas and still count every run.
- **A setup needs 3 runs to lead.** One lucky run can no longer take the lead.
- **Waiting rows never block.** A map whose only open rows are "Waiting: weather" rows now plans a new round. The runner asks again after 45 s (up to 20 times) when another runner holds the last open test, and stops only when the sheet says it will not get one (stop switch, bad key).
- **Race id receipts.** The pasted sheet script's race-id feature (`recordIdentity`, one row per race and driver, rows repaired in place) is merged in; recorders that do not send it still use the older path.
- Redeploy the Apps Script after pasting (Deploy, Manage deployments, edit, New version); the web app keeps running the old code until then.

## Map guide, campaigns and history rebuild (alpha.71, recorder 4.12)
- **Recorder 4.12 is the 4.11 recorder (left panel, comparison runner, upload queue) plus the 3.8 retry.** `tools/pll_recorder.user.js` ships with `UPLOAD_URL`, `UPLOAD_KEY` and `UPLOAD_LABEL` blank; fill them in your own copy.
- **Campaign setting** (Settings > "Test campaign", `pll_run_campaign`): `sheet` = the sheet's own planner (the old sheet-plan runner), `engine` = the engine/handling comparison, `modes` (strategy x pace x defend, 18 setups), `tactics` (baseline and one input at a time), `tyres` (3 compounds at each length in `campaign_laps`, default 4,6,8,10), `chassis` and `all`. Each setup is played "Races per setup" times. The same setup is never played twice (`itemSig`), the base race length goes first, then the others short to long, and a different length means leaving the room and making a new one. A race whose length is not the item's stops the runner. Older saved comparisons count as `engine`. Pit racing stays on in every room and is not a campaign dimension, so rankings never mix two rule sets.
- **testContext v2** on every campaign race: `campaign`, `tag`, `laps`, `setupIndex`, `setupCount`, `repeat`, `repeats`, `engineOffset`.
- **Run facts tab** (hidden, written with every run by `pll_upload.gs`): one row per race and driver with the race delta and clean delta against the other cars, the lap-level delta per weather state, weather path, tyre wear, pits and finish. Failing to write facts is a `warnings` entry, never an `errors` entry (the recorder's queue treats any error as a failed upload).
- **Map guide** (action `mapguide`, tab "Map guide", recorder panel section): all recorded maps, then per map the best build, tyres by race length (4/6/8/10 and any other seen), modes, weather laps and weather-change paths by compound. Weather cannot be forced, so it comes only from races where it happened.
- **Rebuild history** (action `rebuild`, recorder button): fills only blank derived cells from each row's Raw JSON, adds missing facts and Map intel rows, in chunks (cursor `REBUILD_CURSOR`); `force` restarts from the top.
- **Planner** (`pll_upload.gs` only, `pll_testloop.py` unchanged): after calibration, up to two coverage rows per round run the leader's build on a compound at a ranked race length with fewer than two runs. The plan sheet has a "Laps" column (H); `matchPlan_` only ticks a row of the same length, and `next` serves a row of the runner's current room length first.
- Redeploy: paste the new `tools/pll_upload.gs`, Deploy > Manage deployments > edit > New version; install the 4.12 recorder; press **Rebuild history** once.
- Tests: `tests/gs_guide_test.js` (facts, guide, rebuild, coverage), `tests/campaign_test.js` (campaign builders), `tests/runner_loop_test.js` (tyre campaign rooms), `tests/recorder_deliver_test.js`.

## Key builds, role sync and new rules (alpha.72)
- **Key builds tab** (`pll_upload.gs`, action `keybuilds`, also refreshed by every run upload at most every two minutes, by `mapguide` with `write: true` and by the rebuild): one row for EVERY map the workbook knows (Run facts, Plan, Map intel). Status: Key build ready (3+ runs), Provisional (2), Testing, Planned, Not tested yet. Columns: runs, plan progress (done and waiting rows; superseded rows ignored), car / driver / pit crew points, tyre, chassis / strategy / pace / defend, best tyre at 4 / 6 / 8 / 10 laps, weather, evidence, setup key. Maps appear when they are in the Plan or have a run; to list a map early, give it a Plan row.
- **PLLStats Ranked tab** (needs the script property `STATS_ID`): every known map gets a row. A map without a build gets `Auto: not tested yet (x of y planned tests done)` until it has 3+ runs, then the existing best-build publishing fills it. A row someone wrote by hand under a shorter name ("Albert Park" for "Albert Park Circuit") counts as the same map and is never overwritten or duplicated; map names ignore accents and the words circuit, international, autodromo, de, grand prix.
- **Role sync** (`discord-bot/role_sync.py`, `.github/workflows/discord-role-sync.yml`): Driver + team role for every member whose nickname, display name or username equals a roster driver (or is listed in PLLTrack `Discord Aliases`); removes an old team role after a transfer; never touches non-drivers or other roles; stops on a broken roster. See DISCORD.md.
- **Discord rules** reduced to three light-toned rules (secret project, passwords, respect); `tools/discord_setup.py` posts them for new servers.
- Tests: `tests/gs_keybuilds_test.js`, `tests/test_role_sync.py`.
- Redeploy the Apps Script (paste, New version), set `STATS_ID` if it is not set, then run the recorder's Map guide refresh once (or POST `keybuilds`) to create the tab.

## Pit, wet tyres, nitro, weather checks, requests and leaders (alpha.73, recorder 4.13)
- **Game protocol** (read from the game's own page code, racing.mdesigns.dk, chunk `3869...js`): `{type:"input", pit:true|false}` arms or cancels the next stop, `compound:"soft|medium|hard|inter|wet"` picks the next stop's tyre (inter and wet are offered only in rooms with weather), `nitro:true` fires a charge. A snapshot's `s[i]` is metres since the start line and keeps growing past the lap length, so the old `myLap()` always said lap 1; it now uses `RUN.lapOf` (scheduled lap changes work).
- **Setup key fields 20 and 21** (blank = nothing sent, as before): pit plan `off | auto[:limit][:compound][:follow] | lap:N[:compound][:follow] | follow`; nitro plan `off | longest | second | third | all | late`. `auto` stops only when the wear predicted for the end of the race is over the limit (default 85) and a stop still pays. `follow` swaps to inter/wet when rain has been steady for 6 s and back to slicks after 20 s dry. Nitro fires within `max(15 m, 0.4 s of travel)` before the chosen straight (straights come from the track's curvature, minimum 4% of the lap), once per lap and straight, never in the pit lane. Compounds in field 10 now include `inter` and `wet`.
- **Campaigns** (Settings > Test campaign): new `driver`, `crew`, `pit`, `nitro`, `wet`; `full` = everything (engine, tactics, chassis, tyres, driver, crew, pit, nitro, wet). `all` is unchanged. `full` is large: use fewer repeats.
- **Weather check before every race.** The lobby's FORECAST panel is read once per race (`RUN.forecastOf`; the parse is regex based and advisory because the game's wording is not documented). A weather-gated test (`wx` rain/heavy/dry) runs only when the forecast fits and the race length is the room's; otherwise the current ordinary test repeats, then the first plain test, then a filler (least-run plain test, at most 60 per campaign). A race counts toward a gated test only if the weather it really had matched (`raceForecast`); the rest are fillers. A room without INTER/WET buttons makes the runner choose another test (`wx:` error) instead of stopping.
- **Sheet script alpha.73** (`tools/pll_upload.gs`, paste and deploy a new version):
  - Plan tab column I = weather needed (dry/rain/heavy; blank or any = none). A row that needs weather is `Waiting: weather X`, which never holds a round up, and goes back to waiting (not Pending) when released. Old `Waiting: weather X` rows work as before. `next` carries `weather`, `wxOn`, `lobby`, `recheck`, `current`; gated rows are handed out only for a lobby whose forecast fits; `recheck` swaps the held test for a request or a weather test and never the other way. When only weather rows are left it answers `none` with `retry` and `weather`, so the runner waits instead of stopping.
  - **Requests tab** (made by the first ask): Map, Changes (`engine=+1; handling=-1`, `tyre=inter; pit=auto:80:hard; nitro=longest`), Base setup key (blank = the map's #1), Laps, Weather needed, Repeats, Status, Progress, Setup key that will be run, Request #. Each row becomes `REQ-<no>-<n>` Plan rows that go out first (action `request` for the campaign runner, also first in `next`). Points must still add up to the room's points, so move a point instead of adding one; a broken row shows `Error: ...` and is checked again. Type Cancel in Status to drop what is left.
  - **Leaders tab and Leader log tab**: the #1 setup per map for dry and for wet races (races whose weather held steady and without contact), margin over #2, what #2 differs by, since when; a log row whenever a #1 changes. Rebuilt with the Key builds tab.
  - **Weather backfill** (`backfillWeather_`): for maps that have shown rain, the top dry setups with no run in that weather, and the leader on inter tyres, get `BF-...` Waiting rows (at most 8 waiting rows per map). The planner's own output (`planRound_`) is unchanged.
  - A run with a pit or nitro plan carries it in its key from field 21; the sheet's own Setup key column cannot show it, so the row's Plan ID starts with `EXP` and the planner leaves it out, while Run facts, Leaders and the Map guide use the full key. A row with a plan is ticked only by a run with the same plan, and a plain row never by a run with a plan.
- Tests: `tests/runner_pitnitro_test.js`, `tests/gs_requests_test.js`, `tests/runner_core_sync_test.js` (the recorder's embedded core equals `tools/pll_runner_core.js`), the weather scenarios at the end of `tests/runner_loop_test.js`, and the new block of `tests/campaign_test.js`.
- Redeploy the Apps Script (paste, New version), install recorder 4.13; sessions already running need it.

