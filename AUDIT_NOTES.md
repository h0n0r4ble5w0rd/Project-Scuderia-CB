# Full audit: PLL Assistant, recorder, Apps Script, sheets, Discord bot

Audit date: 2026-12-09, against the code at alpha.66 (commit eb62a3f) and the live deployment.

**How it was done**

- Static pass over every Python module: dead-code chains (a function nobody calls, plus everything only it calls), unused imports, duplicate widget keys, every sheet read and write.
- Tab cross-reference: every tab in PLLTrack and PLLStats against every place the code, the Apps Script and the Discord bot names it.
- Live crawl of the deployed app as admin: every page and sub-page opened, looking for error boxes, exceptions, slow loads and empty states. Result: 34 views, no exceptions, no error alerts, each view settles in about 2 seconds.
- Chart inventory and readability review.
- Recorder and Apps Script review (menus, settings, upload paths).

Status column: **Done** = changed in this patch (alpha.67). **Open** = needs a decision from the owner or cannot be done from here.

---

## 1. Dead code (nothing calls it)

| # | Where | What | Why it is dead | Action | Status |
|---|---|---|---|---|---|
| 1.1 | `streamlit_app.py` `hico` | glyph/heading helper | no caller | remove | Done |
| 1.2 | `streamlit_app.py` `last_full_sync_owners` | reads the last sync result | the sync page now shows its own result | remove | Done |
| 1.3 | `streamlit_app.py` `ranked_notes`, `ranked_notes_rows`, `ranked_notes_save`, `_notes_editor` | the "Ranked Basics" notes editor and reader | no page calls the editor, and the `Ranked Basics` tab does not exist in PLLStats, so the reader always returned nothing | remove the whole chain | Done |
| 1.4 | `pll_ranked.py` `systems_table`, `nitro_cards`, `notes_by_topic`, `SYSTEM_GUIDE`, `NITRO_GUIDE` | old Ranked "basic knowledge" blocks | replaced by the Maps and Strategy pages | remove | Done |
| 1.5 | `pll_insights.py` `_med` | median helper | superseded | remove | Done |
| 1.6 | `pll_telemetry.py` `import math` | unused import | | remove | Done |
| 1.7 | `streamlit_app.py` `tab_ranked` "old tab layout" branch | fallback used when no section is passed | every caller passes a section | keep as a safe fallback but give it its own widget key (see 2.1) | Done |
| 1.8 | recorder `num()` | identity function | | remove | Done |
| 1.9 | recorder local-helper path (`queueRace`, `flushQueue`, "Set local helper connection code", the "Local" panel row) | posts races to `http://127.0.0.1:38764` | no such helper exists in the repo; it only ever ran when a connection code was set | remove | Done |
| 1.10 | recorder menu: "Configure test runner" and "Configure PLL app upload" (prompt-based) | duplicate of the Settings panel | the panel does both and validates better | remove the two prompt dialogs, keep the Settings panel | Done |

## 2. Bugs and fragile spots

| # | Where | Finding | Action | Status |
|---|---|---|---|---|
| 2.1 | `streamlit_app.py` Ranked | the widget key `rk_search` was used by two different search boxes. If both ever rendered in one run Streamlit would raise a duplicate-key error. | the fallback layout box now has its own key | Done |
| 2.2 | `plans_for` (Car Planner) | read the whole `Car Plans` tab from Google on **every rerun** of the planner (every slider or select). Google allows about 60 reads a minute per project, so a few people planning at once could throw rate-limit errors for everyone. | cached for 2 minutes, cleared on save | Done |
| 2.3 | `save_plan` | decided "update or add" from a possibly stale list | clears the cache first, and again after writing | Done |
| 2.4 | `requirements.txt` | said `streamlit>=1.37` while `pyproject.toml` (what the host actually installs with uv) says `>=1.61.1`; `pandas` had no floor | aligned to pyproject | Done |
| 2.5 | `pyproject.toml` | project still called `blank-app-template` with the template description | renamed and described | Done |
| 2.6 | `README.md` | listed old tabs (Profile, Standings) and missed Telemetry, Trends, Synergy, the recorder, the Apps Script and the test loop | rewritten | Done |

## 3. Spreadsheet tabs against code

PLLStats (17 tabs), PLLTrack (15 tabs). Every tab was matched to a reader and a writer.

| Workbook | Tab | Written by | Read by | Verdict | Action | Status |
|---|---|---|---|---|---|---|
| PLLStats | Ranked Basics | (none) | `ranked_notes*` (dead) | **does not exist**, and nothing could create it any more | chain removed (1.3) | Done |
| PLLStats | Team Handles | (nothing) | (nothing) | **orphan**: neither the app nor any script reads or writes it. Handles live in `Settings!K:N`, which the app reads and the "Sync handles from PLL" button updates. It is a hand-made reference copy and goes stale. | Not deleted (it is your data). Documented in the Guide as "manual reference, not used by the app". Delete it whenever you like. | Open (your call) |
| PLLStats | Catalog snapshot | app | app | used (card catalog change detection) | none | n/a |
| PLLStats | Scan Log | app, created on demand | admin page | used; not present until the first scan | none | n/a |
| PLLStats | Car Plans, Settings, Stash (hidden) | app | app | used; the hidden state is intentional | none | n/a |
| PLLStats | PLL Cards, PLL Inventory, PLL Telemetry, PLL Race Uploads, Announcements | app / Apps Script | app | used | none | n/a |
| PLLTrack | Current pairs | you, by hand | Pairs formulas (Driver A / Driver B), which the app then reads | **an input, not an orphan**: the code never names it, but every pair the app shows comes from it through Pairs. The old Guide did not say so, and still described the retired pair strategies as live. | Guide now lists it as the place to edit pairs, and marks the old strategy section as retired. Not changed on the sheet itself: the unused `Strategy` cell and the helper columns Q:R on Pairs still exist (they feed nothing now). Remove them whenever you like. | Done (docs) / Open (helper columns) |
| PLLTrack | Accounts, PLL Links, Claim Codes, Discord Aliases, Feedback | app | app / bot | used (secrets, never read during this audit) | none | n/a |
| PLLRanked (test workbook) | Run sigs (hidden), Changes, Plan, Map intel, Template, Findings template, per-map tabs | Apps Script / app | app / Apps Script | used; `Run sigs` and `Changes` are now reserved names so a map can never take them | none | Done earlier (alpha.66) |
| PLLDrivers | one tab per driver | app / backfill | app | used | none | n/a |

Text fixes inside the sheets (Guide tabs): the PLLStats Guide, the PLLTrack Guide and the PLLRanked "How it works" note now describe the current flow (recorder uploads every race, the test workbook also gets run rows when its script says it is a test workbook; a new map gets its own tab automatically; a map is published to Ranked after 3 runs of the same setup).

## 4. Performance and robustness

| # | Finding | Result |
|---|---|---|
| 4.1 | Main loader reads both workbooks in a few `values_batch_get` calls, cached 5 minutes, with retry on 429/5xx | fine, no change |
| 4.2 | Tab list is memoized per workbook handle | fine |
| 4.3 | Car Planner re-read `Car Plans` on every rerun | fixed (2.2) |
| 4.4 | Remaining uncached reads (`Feedback`, `Claim Codes`, upload index, `PLL Links`) are admin pages, one-shot actions, or already behind their own caches | fine |
| 4.5 | The 60-second auto refresh fragment and `data_stamp` use one cheap OVR read shared by all sessions | fine |
| 4.6 | Live crawl: slowest view about 2.6s (Feedback), everything else 1.6 to 2.1s | fine |
| 4.7 | Charts used `st.line_chart` / `st.bar_chart` with no axis titles, no direct labels, colours that changed with the selection, and gaps drawn as joined lines | replaced, see section 5 |

## 5. Charts: readability and information

Six chart calls existed (`st.line_chart` x4, `st.bar_chart` x2 as a fallback pair). All are replaced by one small module, `pll_charts.py`. It needs no extra libraries: each chart is a self-drawing page (the same way the Combos page works), so text keeps its size on a phone and every chart has a hover tooltip.

What every chart now has: one dark card whatever the team theme (a red or blue page would clash with series colours), a validated eight-colour order that never cycles and keeps each driver on the same colour while you add or remove others, axis titles, hairline grid, thin lines with markers, a legend for two or more series, direct end labels when four or fewer lines stay apart, and a tooltip listing every series at the hovered point. The tables that sit beside each chart stay as the text view.

| Chart | Problem before | Now |
|---|---|---|
| Trends: League by day | thin default lines, three unlabeled series, no axis titles, lower-is-better drawn upside down | Median line with a shaded best-to-worst band (Vej), 1 at the top, axis titles, hollow points for days with few entries, tooltip with day, median, range and entry count |
| Trends: Compare drivers | default colours, colours changed when the selection changed, gaps joined up | stable colours per driver, gaps shown as gaps, dashed league median for reference, end labels, up to eight drivers, tooltip with every driver and the league median |
| Standings: composite bars (admin) | alphabetical or unlabeled bars, no team, no values | best 15 as bars coloured by team (team name printed beside each driver too), value at the bar end, your drivers starred, tooltip with rank, tier, daily average, ballast, daily/ladder skill, Vej and partner |
| Telemetry: Lap gains | one unlabeled line | gap after lap (shaded above/below the zero line) and lap gain per lap on one axis, "who is ahead" labels, tooltip |
| Telemetry: Speed | multiple unlabeled series | true time axis in seconds, one colour per racer, end labels, hover for every racer's speed |
| Telemetry: Lap times (new) | the lap table had no chart | lap time by lap for you plus the fastest racers (pick up to eight), option to leave out the standing-start lap, best lap per racer under the chart |
| Telemetry: Running order (new) | positions were a table only | position by lap, 1 at the top, same racer picker |

Checked by: unit tests (spec building, data that tries to break out of the page, gaps, colour stability), a real-browser test of every chart form at desktop and phone width (draws without errors, fits its frame, hover works), and screenshots.

## 6. Things that are fine and were left alone

- Auth, token handling and the encrypted PLL link (no changes, no secrets read).
- The Discord bot (`discord-bot/`): no dead code found; it reads Claim Codes and Teams only.
- Apps Script upload path and dedupe (`Run sigs`): covered by tests, unchanged this patch.
- Patch notes: new entry is written without explicit data, as agreed.

## 7. After this patch you need to do

1. Reboot the Streamlit app once (Manage app, Reboot) so the new code and requirements load.
2. Install the new recorder (v3.5) in Tampermonkey. The old prompt-based "Configure ..." menu items are gone, use **Settings** in the panel or the Tampermonkey menu.
3. Re-deploy the Apps Script only if you want the new text: the script itself did not change in this patch.
4. Decide whether to delete the `Team Handles` tab in PLLStats (see 3).

## Efficiency audit, 2026-12-11 (alpha.76)
**Reads (the limit is about 60 read requests a minute for the service account)**
- A full app load is 3 batch requests (two on PLLTrack, because OVR is read unformatted and the rest formatted, and one on PLLStats). It is cached for 5 minutes for every session together. Steady state with nobody doing anything: load 0.6 a minute, `data_stamp` 1, `roster` 0.5, `release_data` 0.2, so about 2.3 a minute. The Accounts page adds 3 a minute while it is open. No code path reads a whole tab (`get_all_values` and `get_all_records` appear nowhere in the app), and the 14 cached readers all use bounded ranges.
- The Release overlay costs one extra request per 5 minutes. The admin sync costs one read and one write however many maps it touches.
- Not changed, low value: `data_stamp` and `load` both read OVR (two requests in the worst minute).

**Writes**
- A game sync for one driver (`write_driver_page`) makes about 6 requests (read history, clear, two updates, bold the headers, sometimes add rows). Syncing all 39 drivers in one go would exceed the write limit, so the sync stays per driver or in batches. Merging the two updates and the clear into one `values_batch_update` would cut it to 3 and is the first thing to do if the all-drivers sync is wanted. Not done here because it cannot be tried against a real game page from this workspace.
- Creating new driver tabs is already one request for all of them, and it now carries their formatting too.

**Size (cell limit is 10 million per workbook)**
- PLLStats: 17 tabs, about 391,000 cells (3.9 percent). The biggest is the empty tail of `PLL Telemetry` (5,000 rows by 23). PLLDrivers: 39 tabs, about 447,000 cells, of which 4 tabs still have the old 1,000 by 26 grid. Nothing is near a limit, so no tab was trimmed: the app appends to several of them and a smaller grid only moves work to row-adding calls.

**Sheets: what was wrong and what was done**
- The tabs the app creates (Ranked in PLLStats, PLL Race Uploads, Announcements, PLL Telemetry, Catalog snapshot, PLL Cards, PLL Inventory, driver tabs) had the default look. The test workbook's findings tabs had a 420 px first column and no header or freeze, and its tabs were in a messy order. All are formatted now; see BETA_NOTES for the rules.
- PLLStats Ranked held one map. It now holds the five released maps.
- Still open: 28 of the 39 driver tabs say "never synced". Only the game-link sync in the app fills them, and it needs the player's own game page. Team Handles has one entry marked "Not in roster".
- Hidden templates (`Template`, `Findings template`) in the test workbook were formatted too, so a copied map tab starts in the house look.

## Build and sheet check, 2026-12-13 (alpha.77)
- **App build:** the live app was stopped at "Error installing requirements" (host log: the lockfile needs to be updated). Cause: `uv.lock` still named the project `blank-app-template` after `pyproject.toml` was renamed. Fixed by renaming the lock's root entry (no versions changed); the host built and the login page loaded afterwards. The log also says more than one requirements file was found (`uv.lock`, `pyproject.toml`, `requirements.txt`); the host uses `uv.lock`. Keep the three in step.
- **Sheets:** header fill and bold now match the house look on every tab of the test workbook, PLLStats and PLLTrack; frozen rows and tab colours were filled in where missing. The driver workbook already matched.
- **Receivers:** the sheet script gained a ranked-race receiver with its own tab. The recorder has no sender for it yet.

