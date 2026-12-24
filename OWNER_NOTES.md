# PLL Assistant: Version 1 (owner notes, not for drivers)

Release log for the password-locked Streamlit site on top of the PLLTrack and PLLStats Google Sheets.
> Older than the current layout: the pages and tabs below were reorganised later (see README.md for the current map, AUDIT_NOTES.md for the cleanup list).

Status: **paused**. The AI features are built but hidden (see "Paused" at the end).

## Access and security
- One password per team (Edge, BMW, Carbon, Ferrari, Snow) plus an admin password. Passwords are stored as salted PBKDF2-SHA256 hashes in the Streamlit secrets, never in the repo.
- 5 wrong attempts lock the login for that session.
- A team login sees only its own team's detail. Admin sees everything.
- Owner-only information (composite internals, Teams, Synergy, error details) is hidden from drivers.
- Ferrari, Carbon and Snow driver and car stats stay blank, because they are not publicly visible.
- Data is read through a Google service account and cached for 5 minutes. "Refresh data" in the sidebar forces a reload.

## Look and feel
- Per-team themes and logos: Edge green on dark green, BMW gold on blue, Ferrari yellow on red, Carbon red on black, Snow sky blue on black, admin keeps the dark red scheme.
- Driver car image on the profile when an image is added to `assets/cars/<Driver>.png`.

## Tabs
**Profile** (pick a driver, five sub-tabs)
- **Overview:** rank, composite, daily average, partner and pair rank, last loadout, driver stats, full car build and combo cards.
- **Car Planner:** see below.
- **Driver Skills:** six stats from 1 to 10 (9 upgrade levels per path), every stat point is one level. The level follows stat changes and can only be raised by hand once all six stats are 10. Drivers without a level get an estimate (stat total minus 5).
- **Loadout:** log a skill and sponsor with the mode, placement and notes. No per-run uses (a card is used once on the Daily and stays active for non-ranked rounds that day); the Skill/Sponsor uses columns in Loadout Log are left blank. Cards show their star rating, score and rank.
- **Stash:** one count per card (stacks derived from the sheet's Use Count). Recommendations per driver build: area strength = mean of each Main part + its 4 subs (capped at 10); Complimentary favors effects in weak areas, Supplementary in strong ones, High Risk High Reward adds reward:risk grades, Stockpile favors low tiers. Effect-to-area mapping lives on the **Settings** tab (columns G:I). Rating column: Skills!Y, Sponsors!I (stars like 4 or ★★★★, or finer: 3.5, 7/10, 85/100, 85%; one per card covers all its rarities, or rate a single rarity on its own row). Every card also gets an auto score (Power, Safety, Uses against its rarity peers), blended with your rating, and a rank (Knowledge > Cards > Ranking). Sell values come from the Rarity / Sell Value table on the Driver tab (J:O); a Skills/Sponsors column with "sell" or "price" in its header overrides it per card. Sell advice: Bronze and Silver always sell; Gold sells under a score of 65, Platinum under 35, Diamond under 25 (so those two are usually kept), only for cards you have rated; a small stash sells less and a large one more; cards in the current loadout are kept.

**Knowledge**
- **Cards:** skills and sponsors with filters by name, rarity and effect.
- **Combos:** interactive map of parts to combos. Click to follow links, use - and + to try levels, start from a driver's real car.
- **Prices:** upgrade prices, dev points per level, and the sheet's totals.

**Ranked:** map list with a search box, fully separate from the rest.

**Standings:** alliance ranking with medals, partner and pair rank, and the pair ranking table.

**Admin only:** Teams and Synergy.

## Car Planner
- Edit **Current** to match the real car: changes are written to the Car tab automatically.
- Edit **Target** to plan; every upgrade above the current level is priced.
- Main parts (Engine, Handling, Aerodynamics, Reliability) go to 20. Levels above 10 use dev points, shared across the car, capped at 60. Each dev point costs the next price on the sheet's Dev list (5,000 rising 400 per point).
- Totals for Main, Subs, Pit and Dev, plus a per-part breakdown.
- **Upgrade path:** an ordered list of steps (unlock combos at 5, fill to 10, then dev upgrades), with coins, running total, dev points and the combo effect of each step.
- **Recommended upgrades:** cheapest next step per combo.
- **Plans:** save as In progress or Completed, reopen later, update under the same name, and "Mark targets as bought" writes the targets to the Car tab.

## Combo cards
- Status (Locked, Active, Full), bonus strength (lowest part level x 10%, unlocks at 5, full at 10).
- Each part's base improvement and category (E Engine, H Handling, A Aero, R Reliability).
- Which categories a combo improves, read from the **Combo Assignments** tab (editable in the sheet; assignments are best readings of the combo text, the game gives no numbers).
- Cheapest next step with cost.

## Sheet changes
PLLStats: **Loadout Log** (plus Skill/Sponsor uses columns), **Car Plans**, **Settings** (combo assignments A:E, effect map G:I), **Stash**; a Scan Log tab is created on demand if AI scanning is ever switched on.
PLLTrack: **Synergy** and **Teams** tabs, and a Known synergy column on Pairs.

## Assumptions to check against the game
- Dev points are priced one price per point from the shared list (it totals 1,008,000, matching the sheet's own Dev total).
- Blank prices in the sheet count as 0 coins.
- Combo categories on the Combo Assignments tab.
- Loadout recommendation scores use invented weights (counts = 3 points, drawback multiplier = 5 points per x, sponsor per-placement value assumes 10 placements). Many cards still have no effect values.

## Paused (built, hidden)
Assistant tab, card screenshot scanning, and auto car and driver builds. The code is in the repo behind one switch. To bring them back, add `AI_FEATURES = "true"` under `[app]` in the Streamlit secrets, and an Anthropic key under `[anthropic]`. 


## v1.1 changes
- Loadout edit rule (pll_logic.loadout_change_kind): same four cards and same mode = update the log row in place; different cards, mode, or a different placement on an entry that already has one = new row. The row is checked to belong to the driver before overwriting.
- Combos tab is car combos only; the logged skill/sponsor results moved to the Loadout tab.
- Combo insights (scoreboard, best-value parts, combo vs composite rank correlation) are computed from the Car and OVR tabs; the correlation needs 5 drivers with data.

## Race data scan (profile scan on request)
- **Profile > Race data** tab: reads `https://racing.mdesigns.dk/racers/<handle>` (public page, server-rendered; parser in `pll_scan.py`, stdlib only) and fills EMPTY Daily/Vej cells in PLLTrack for the dates in the page's "Recent races" table (the site lists only the last 10 races, about 5 days of Daily + Vej). Ladder normally only gets the league tier (Ladder!League column); ladder placements are filled only if a race name contains "ladder". Race names with no daily/vej/ladder keyword are listed but never written.
- Handles live in PLLStats Settings K:M (Driver, handle, last scan). No guessing from the driver name (a wrong guess would write someone else's results). Drivers can fill their own handle in the app.
- Safety: only whole numbers 1-5000 or DNF, only on the driver's own row, the game is the source of truth: blanks are filled and differing values are corrected, 10-minute cache per profile, 0.4s pause between drivers. Needs the service account to have **Editor** access to PLLTrack.
- Not verified live: the profile HTML was read through a text view only. Use "Preview only" first; unknown race types are listed in the notes so the classifier can be adjusted.

## Claimed profiles and personal logins
- Login page: "New here? Claim your profile". Flow: driver name + site handle (prefilled from Settings K:L if already on file) + the driver's team password + a consent tick (this account is mine, the helper may read its public profile) -> choose username + password (8+ chars) -> logged in. No display-name change is needed (the game only allows one).
- The team password proves the person is on that team (the same shared secret the team already uses). A claim turns on immediately only if the handle equals the one on file for that driver in Settings K:L. If no handle is on file (or it differs) the claim is Pending and an admin approves it on the **Accounts** tab (approve, remove/release, reset password); approving stores the handle in Settings. Check the profile link before approving.
- Weak spot: a teammate who knows the team password could claim another teammate's driver before they do, if no handle is on file yet. Pre-filling handles in Settings K:L (or approving by hand) closes that.
- Multiple game accounts: one username owns one row per driver in the PLLStats **Accounts** tab (created on first claim; columns Username, Credential (PBKDF2 salt$hash, never shown), Driver, Team, Handle, Status, Created, Last login). A logged-in personal user links more under Profile > "Link another game account" (same checks, minus the new login).
- A personal login sees only its own claimed drivers, with the team views of its first driver's team. Team and admin passwords are unchanged. One driver and one handle can only be claimed once. Failed team-password tries count toward the 5-attempt lockout.
- **Personal admin:** put `admin` in the Role column (I) of an Accounts row and that login gets the full admin view (all teams, Accounts tab) while keeping its linked drivers. Sword (H0n0r on Edge, Angybirb on BMW) is set up this way. Only people with edit access to the sheet can change Role.
- **Discord name:** the claim form asks for the Discord name (the name used in the spreadsheets) and then the in-game username separately, since they can differ. The Discord name is matched to the driver names in the sheets; both are stored on the Accounts tab (column J holds the Discord name as typed).

## UI
Styling lives in `css(role)` (per-team theme from THEMES): pill tabs, gradient hero with a checkered strip, accent-bordered metric cards, styled buttons/expanders/tables, a driver header card (avatar, level and rank pills, six stat bars) on Profile > Overview, and a feature strip on the login page. Button/tab text colour is picked automatically for contrast (`_on`). Fonts (Rajdhani, Inter) load from Google Fonts and fall back to system fonts if blocked.

## Google quota
The Sheets API allows about 60 read requests per minute for the whole app. `load()` now reads each workbook with one batch request (about 5 requests instead of 20+; note gspread's `worksheet()` itself costs a request), the Accounts tab is cached for 20 seconds, and a 429 shows "wait a minute" instead of an error. Avoid adding per-rerun `worksheet(...).get_values(...)` calls.

## Ballast input
Profile > Race data > **Current ballast**: the player says whether the reading was taken before or after that day's Daily. After: it goes in day D+1's column (the 4th's reading goes in the 5th). Before: it counts for the same day (column D). The last reading and its applies-on date are kept in PLLStats Settings O:P (same row as the driver's handle row). Days after a reading with no new reading are filled (only when blank, only up to tomorrow) with the value easing off in equal steps over 5 days (10, 8, 6, 4, 2, 0); a reading of 0 stays 0 with no easement; days with no reading at all get 0. A new reading also replaces the old easing chain cells it overlaps, never anything a player typed. Gap filling runs on a reading, after profile scans, and from the admin "Fill ballast gaps" button. The reading date defaults to today (server UTC) and can be changed. Note on the league: ballast tends to rise after a top 50 Daily finish, no exact numbers yet.

## Stay signed in
- The login form has "Keep me signed in on this device" (on by default). It writes a signed cookie (`pll_session`, 30 days) from the browser; no password is stored in it.
- The cookie stops working when that account's password hash changes, the account is removed or not Active, or the admin role is taken away. Log out clears it.
- Optional: set `SESSION_SECRET` under `[app]` to any long random text. Without it the app derives a secret from the stored password hashes (changing any password then signs everyone out).
- Needs Streamlit 1.37+ (reads cookies with `st.context.cookies`).
