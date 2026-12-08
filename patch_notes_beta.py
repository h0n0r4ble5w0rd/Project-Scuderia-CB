"""Beta-only patch notes, same format as patch_notes.py. patch_notes.py stays identical to the live app, so merging beta into main never touches the live version.
They show above the live patches on the beta Patch notes page, under their own "Beta" series."""
BETA_VERSION = "1.0-alpha.54"
CHANNEL = "alpha"  # alpha = closed, admins only; beta = invited players; rc = release candidate; release = 1.0 (see RELEASES.md)

BETA_PATCHES = [
    dict(v="1.0-alpha.54", tag="ALPHA", date="Dec 8", series="1.0 Alpha", title="Plan rows now tick off and the runner finds the right button",
         fixed=["A finished test never ticked its Plan row when the plan's setup key had 16 parts and the run's had 20 (blank tactics), or when tyre was spelt 'Hard' in one and 'hard' in the other. The row stayed Pending, so no new round was planned and the runner would have repeated the same test. Keys now compare as the same setup in both cases (app and script).",
                "The runner clicks the room form's own Create room button, not the button that opens the form."]),
    dict(v="1.0-alpha.53", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test runner: the recorder builds and starts the tests itself",
         added=["Recorder 2.6 has a Test runner (Tampermonkey menu: dry run, start, stop). It asks the PLLRanked script for the next Pending test, makes a private room on the map with the point budgets that setup needs, sets tyre, fuel and every car, driver and pit-crew stat in the lobby, readies up and starts. When the race ends the recorder writes the run to the sheet, which ticks the plan and plans the next round, and the runner goes on to the next test.",
                "Safety: it stops by itself after RUNNER_MAX_RACES races (6), when the lobby's points do not come out as the plan says, when the sheet rejects a race, or when a race has not saved in 20 minutes. The dry run sets up one lobby and starts nothing. It only clicks the game's room and lobby buttons by their labels; it never touches the shop, coins or cards."],
         better=["Checked against a mock of the game's room form and lobby (headless browser), including a lobby that already has points spent. Not yet run on the live game."]),
    dict(v="1.0-alpha.52", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Planner runs in the script and can move points",
         added=["The Apps Script in PLLRanked now plans the next round itself after it writes a race (same rules as the app, checked by a test), so neither importing nor planning needs the app.",
                "Challengers now include moving one point between two car stats (Engine, Handling, Aero, Reliability) or two driver stats, keeping the totals, as well as tyre compound, fuel and tactics. Before, only compound, fuel and tactics were tried, so the Engine/Handling split was never planned."],
         fixed=["A compound spelt in lower case in the sheet ('hard') was planned again as 'Hard'."]),
    dict(v="1.0-alpha.51", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Ranked test rig writes straight to the sheet",
         added=["Recorder 2.5 with DIRECT_RUNS = true works out each finished race's run rows itself (setup, lap results, weather per lap, fuel, nitro, tactics) and the Apps Script in PLLRanked writes them into the map tab, ticks the matching Plan row, updates Map intel and makes the map's tabs the first time. The app is not involved, so no sync and no Google read quota. The same race sent by two recorders is added once."],
         better=["The app's Import button still works for races already in the PLL Race Uploads tab. A test checks that the recorder's calculation gives the same rows as the app's Python."]),
    dict(v="1.0-alpha.50", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Sheets quota: back off when Google says 429",
         fixed=["The quota can be shared with the other deployment (main and beta), the Discord bot and scripts, so the app's own counter was not enough. The counter is now 30 a minute per app, and when Google still answers 429 every request pauses for a minute and the failed one is retried, instead of showing 'Sync failed'."]),
    dict(v="1.0-alpha.49", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Sync no longer hits Google's read quota",
         fixed=["'Sync failed: 429 Quota exceeded for Read requests per minute' (a sync, Sync all and normal browsing add up to more than Google's 60 requests a minute). Every Sheets call now takes a slot from one shared counter (48 a minute) and waits for a free one instead of failing, so a big sync is slower but completes."]),
    dict(v="1.0-alpha.48", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Personal information moved to PLLTrack",
         better=["Logins (usernames, password hashes, Discord names), Discord aliases, claim codes, saved game sessions and feedback are now read and written in PLLTrack instead of PLLStats. PLLStats keeps only league and game data. The Discord bot saves its claim codes in PLLTrack too (it already has PLLTRACK_ID)."]),
    dict(v="1.0-alpha.47", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test loop: duplicate races and tidier views",
         fixed=["The same race sent by two players' recorders (same driver, same lap times, different race id) was added twice. The import now adds it once and reports how many copies it skipped.",
                "The import read only 300 rows of a track tab and the planner 300 plan rows; both now read 2,000 and 1,000."],
         better=["Findings tabs: one ranked list (best first) with spread, status and median fuel per lap; the working columns moved out of the way to U:AB. New maps get the same layout."]),
    dict(v="1.0-alpha.46", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Bring earlier tracked players into Build",
         added=["Players who were synced before registration existed only had a page in PLLDrivers, so they never appeared in Build, the planner or the assistant. Admins get 'Add every connected account to Build' (every connected game account, no earlier full sync needed). Personal logins get 'Add my game accounts to Build'. Each non-roster player becomes a driver of the login that connected it (listed as Independent), then its car, stats, stash and loadout are written. Roster drivers and players already added are left alone."]),
    dict(v="1.0-alpha.45", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="More room for individual players",
         fixed=["The app read only the first 60 to 100 rows of the Driver, Car, Settings and roster tabs, so players registered after that point (individual accounts are added at the bottom) would silently not appear in Build, the planner or login access. It now reads 400 rows."]),
    dict(v="1.0-alpha.44", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test loop: fuel carried and fuel used",
         added=["Each test run now records fuel at the start, fuel at the end, fuel used (falling readings only, so a pit refuel does not hide the burn), fuel per lap, fuel added at a stop, and the fuel left at the end of each lap. Columns AP to AU of the track tab; the full figures are also in Raw."]),
    dict(v="1.0-alpha.43", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test loop: weather and values read properly",
         fixed=["Weather was usually recorded as 'unknown': the recorder only kept a weather reading when it arrived in the same message as a sampled snapshot. Recorder 2.4 keeps every weather change and carries the latest reading onto each sampled snapshot.",
                "Run # on the test tabs showed dates (12/31, 1/1): the column was date-formatted. It is now a plain number."],
         better=["A run's weather is now read lap by lap (stored in Raw as weatherByLap): the state most clean laps ran in, and 'Weather changed?' says yes only when two real states appeared. Readings are trimmed and lower-cased, and laps before the first reading are left blank, not guessed.",
                 "Test tabs: Top 10 board, filter on the header, Raw column collapsed, and the Findings formulas no longer stop at row 300."]),
    dict(v="1.0-alpha.42", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Ranked: Basic knowledge removed",
         better=["The Basic knowledge page (tire duration, run modes, pit and nitro guide) is gone from the Ranked tab. Maps and Strategy remain. The team notes it displayed are still stored in the sheet."]),
    dict(v="1.0-alpha.41", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Simpler Telemetry screen",
         better=["**One sync button (admins):** the Test loop section is now a single 'Sync test races' button. It imports every new race into its map's tab and then plans the next round, and shows one line of what it did. The label filter, map picker and override box are gone.",
                 "The Telemetry screen's intro and recording steps are shorter, and the test workbook is no longer opened every time the screen draws."]),
    dict(v="1.0-alpha.40", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Tactics and nitro in the test loop",
         added=[
             "**New run columns:** Car type, Strategy (Safe / Balanced / Attack), Pace mode (Conserve / Balanced / Push), Defend (On / Off), Nitro uses and Nitro where (lap and how far round the lap each use started). The import fills them from the recording; anything it cannot find stays blank to be typed in.",
             "**Tactics are part of the setup key,** so each combination is compared on its own. The planner now also tests one tactic change at a time from the leader (strategy, pace mode, defend), and a run whose tactics could not be read still answers the plan row it matches on everything else.",
         ]),
    dict(v="1.0-alpha.39", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Map intel and a tab for every map",
         added=[
             "**Map intel from the uploads:** importing a race records what it says about its map (name, id, length, laps, every field the game sent about the track, weather seen, the fastest lap by any car and who set it) on a new Map intel tab, one row per map. The upload row gets the map name in column H so it is only handled once.",
             "**A tab for every map:** the first run on a new map makes that map's own run tab (a copy of the hidden Template) and a '<map> Findings' tab, with the Findings formulas pointed at the new run tab. Runs are sorted into their map's tab automatically.",
             "**Plan queue per map:** the Plan tab has a Map column; each map gets its own calibration and rounds, and a run only ticks off plan rows for its own map. The planner can plan every map at once or the maps you pick.",
         ]),
    dict(v="1.0-alpha.38", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test races stay in PLLRanked",
         better=["**One home for test data:** the test loop now reads the recorder's uploads from the PLLRanked workbook itself (install tools/pll_upload.gs there), so test races no longer pass through PLLStats and nothing is stored twice. The label filter is optional.",
                 "The upload script's notes now say it can be installed in either workbook."]),
    dict(v="1.0-alpha.37", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Test loop: recorder to test workbook to next round",
         added=[
             "**Test loop (admins, Telemetry tab):** finished races uploaded by the recorder whose label contains a chosen word (default 'test') are added to the test workbook's track tab as run rows: setup, lap results, weather, the other car's pace, clean laps, clean median and lap slope, with everything collected kept in Raw. Only data is written; nothing in the app changes.",
             "**Planner:** reads the runs and writes the next round to the Plan tab. Calibration runs (same setup in both cars) come first to measure the noise floor. After that about 70% of the round repeats the leader and 30% tests setups one input away from it (another tyre compound or fuel laps), fewest runs first. A challenger with 3 or more runs that is clearly behind is not tested again, and a weather the leader never ran in is queued to wait for it.",
             "**Plan rows tick themselves off:** an imported run is matched to the oldest open plan row with the same setup, and takes its Round and Plan ID.",
         ]),
    dict(v="1.0-alpha.36", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Linked players are full drivers",
         added=[
             "**Every linked account is fully tracked:** a game account that is not on the roster is now added as a driver of the login that linked it (Driver and Car tabs, label Independent, real game handle saved in Settings, an Active Accounts row for that login). Their car, driver stats, stash, loadout and PLLDrivers page are then written like any roster driver's. No team is created.",
             "**They work in every assistant feature:** the login owns them, so driver pickers, profile, car planner, stash, loadout and the rest list them. A login with only such players gets the neutral Independent role (never admin); a login with a team driver keeps its team. Admins see them too.",
             "**Short nicknames:** a player's saved name is a short readable nickname made from the handle (H0n0r4ble5w0rd becomes Honorabl). The real handle stays in Settings for matching.",
             "**Fill missing card data (admins):** a new check on the Game account page reads every linked account's cards and fills blank Use Count cells in the Skills and Sponsors catalogs when the held cards prove the number. Cards nobody holds are listed and left blank.",
         ],
         better=["The Driver and Car tabs are read to row 100, so added players fit."]),
    dict(v="1.0-alpha.35", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Track players outside our five teams",
         added=[
             "**Player and team reader:** a sync now reads who the game account is: the player's handle and the team they are in, whichever team that is, from the game's own pages. The game team is kept only as text; no team is ever created.",
             "**Tracking starts on its own:** a player who is not on the roster no longer ends with 'nothing was copied'. Their stats (car, driver stats, cards, wallet, history) are written to their own page in the PLLDrivers sheet under their game handle, and the inventory log records their handle, game team and the page. The stats sheet's own driver, car, stash and loadout tabs are not touched.",
             "**Apply it to the last full sync (admins):** a new button re-reads the accounts of the last full sync, leaves roster drivers exactly as they were, and starts tracking everyone else.",
         ]),
    dict(v="1.0-alpha.34", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Connect your PLL account with Instagram",
         added=[
             "**Instagram sign-in for the account link:** under Connect my PLL accounts, choose **Instagram code**. Comment login on the game's latest Instagram post, then paste the code or link the game sends you. It works the same as the email code, for players who only have their Instagram login. Nothing from the message is stored; only the sealed session, as with email.",
         ],
         fixed=[
             "Removed the admin-issued link codes from alpha.32: they were the wrong idea. Race numbers stay.",
         ]),
    dict(v="1.0-alpha.33", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Recorder 2.2: league history from your sheet",
         added=[
             "**League history in the recorder panel:** when a race starts, the recorder asks your Apps Script to read the PLL Telemetry tab and shows, for that track, how many races are logged, the lap record, winners' average best lap, how many stops podium finishers made, top speed seen, and your own record there. The panel presents them as observations from past races, not advice.",
         ],
         better=[
             "**New panel design:** the recorder's panel is redesigned (live state, wear and pressure meters, sections for race, advice, setup, history and recording), and it also reads the game's pit-wall text.",
         ]),
    dict(v="1.0-alpha.32", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Race numbers and Instagram/email link codes",
         added=[
             "**Race numbers:** every uploaded race gets a short number (R0001, R0002, ...) instead of a long string. The recorder shows it after an upload, the Telemetry list uses it, you can open a race by typing its number, and saved rows carry it in a Race ID column.",
         ]),
    dict(v="1.0-alpha.31", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Combined races and one performance table",
         added=[
             "**Overlapping races combine:** when two drivers record the same race, opening one reads both together. The combined race keeps every driver's own exact setup, fills gaps either recording missed, and shows more of the field's builds.",
             "**Combine in the sheet (admins):** a new panel under Telemetry lists uploads that look like the same race and merges them into one, removing the extras so the sheet holds less.",
         ],
         better=[
             "**Car, pit crew and driver read together:** the Builds tab is now one table, one row per racer, with area totals, pit crew and driver attributes side by side (a switch shows every part). It also says whose own setup was recorded.",
             "**No duplicate saves:** saving a race to the PLL Telemetry tab replaces earlier rows of the same race instead of adding them again. The saved-races list shows car, pit and driver in one column.",
         ]),
    dict(v="1.0-alpha.30", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Lighter, safer race uploads",
         better=[
             "**Smaller uploads:** the recorder rounds long decimals before compressing, and the panel shows the size sent.",
             "**No double uploads:** a manual re-send first asks the sheet whether the race is already there. A mid-race send is kept apart from the finished race, so it can no longer block it.",
             "**Faster, tidier sheet:** the Apps Script finds duplicates without reading the whole tab and removes the oldest whole races past 2,900 rows, so the tab stays within what the app reads.",
         ]),
    dict(v="1.0-alpha.29", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Recorder with advisory panel",
         added=[
             "**Recorder 1.8:** the recorder now also shows a read-only panel during a race (fuel, tyre, wear, nitro, pit, weather, your starting setup). It only listens and never sends anything to the game.",
             "**Set up with two lines:** paste your Apps Script URL and key into `UPLOAD_URL` and `UPLOAD_KEY` at the top of the recorder (or use the Tampermonkey menu instead).",
         ],
         better=[
             "**Sends itself and says whether it worked:** a race is sent when it ends, or when its data stops for 20 seconds, and the panel reports saved, duplicate or rejected (wrong key). Clicking the button sends it again.",
             "**Builds read from your starting setup:** car levels (Engine, Handling, Aero, Reliability), driver attributes, pit crew and start tyres are read straight from what the game sends for you.",
         ]),
    dict(v="1.0-alpha.28", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Races to the sheet; Instagram link",
         added=[
             "**Recorder sends races to your sheet (Telemetry):** with a small Google Apps Script (tools/pll_upload.gs) the recorder uploads each finished race to a PLL Race Uploads tab by itself. Open it from the Telemetry page, no file to download or upload.",
             "**Instagram link (first version):** a driver or an admin can add an Instagram handle on the driver's profile. It is optional, shows as a link on the profile and only to people signed in to the app. Only the handle is stored.",
         ]),
    dict(v="1.0-alpha.27", tag="ALPHA", date="Dec 7", series="1.0 Alpha", title="Deeper build reading; Match removed",
         added=[
             "**Builds are read, not shown as text (Telemetry, Builds):** each racer's build is split into Engine, Handling, Aero and Reliability part levels with totals, a Pit view (Tyre, Fuel, Mechanic, Composure and the tyre plan), a Driver view (Pace, Focus, Control, Craft, Intel, Nerve) and their cards. Anything not recognised is listed under Unread.",
             "**Saved races carry the split too:** the PLL Telemetry tab gets columns for each area, pit, driver attributes and cards.",
         ],
         better=[
             "**Use counts on the Skills and Sponsors tabs filled and corrected** from the game, and Bulkhead and Roll Cage added.",
         ],
         fixed=[
             "**Match tracker removed:** the Match page, its code and its tab are gone. Telemetry is unchanged.",
         ]),
    dict(v="1.0-alpha.26", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Sync handles from PLL",
         added=[
             "**Sync handles from PLL (admins):** on Race data, one button reads every team page on the game site (Edge, BMW, Carbon, Ferrari, Snow), matches members to your roster by name and fills blank handles on Settings. Saved handles are never changed; single leftovers show as guesses you tick.",
             "**Scan everyone after the sync:** an option runs the results scan for every driver with a handle, so Daily, Vej and ladder tiers fill in as in earlier versions.",
         ],
         better=[
             "**All 28 roster handles filled**, including Ferrari (Scuderia Ferrari HP, SF26).",
         ]),
    dict(v="1.0-alpha.25", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Fix: two connected game accounts",
         fixed=[
             "**Account page error with two connected game accounts:** syncing a second game account crashed the page. Each connected account now has its own controls.",
         ]),
    dict(v="1.0-alpha.24", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Fix: connect your game account",
         fixed=[
             "**Connect my PLL accounts is back for everyone:** it only showed for admins, so players could not link their game account. It now shows on every personal login's Account page, with Sync now, coins and ladder, and your car, stash and loadout copied to your own driver page.",
         ],
         better=[
             "**Players only write to their own drivers:** a sync from your account only updates drivers you have claimed.",
             "**Clearer wording:** the Link another game account box now says it claims one more driver profile and points to Connect my PLL accounts for syncing.",
         ]),
    dict(v="1.0-alpha.23", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Fix: linking and sign-in after an update",
         fixed=[
             "**Linking and sign-in after an update:** after a new version went live, the running app could keep an older copy of part of itself and fail when a player claimed a driver or signed in. The app now refreshes its own files itself.",
         ]),
    dict(v="1.0-alpha.22", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Race telemetry",
         added=[
             "**Telemetry (admins):** record a ranked race in your own browser with the small recorder script, upload the file, and see lap times, lap gains against any rival, running order by lap, top and average speeds, events and every racer's build.",
             "**Saved races:** one row per racer goes to a new PLL Telemetry tab, so builds and results can be compared across races.",
         ]),
    dict(v="1.0-alpha.20", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Gold and silver, pick your colors",
         added=[
             "**Pick your colors:** admins, and players with drivers on more than one team, get a Colors picker in the side menu. It only changes the look, never what you can open.",
             "**Auto fill roles:** on Admin, Accounts, Access check, one button fills the Role column (driver) for every account and fixes teams from the roster, so every account's role is tracked. New claims get their role automatically.",
         ],
         better=[
             "**Admin look:** the admin panel is now gold and silver.",
         ]),
    dict(v="1.0-alpha.19", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Sync all, tighter roles",
         added=[
             "**Sync all connected accounts:** one button syncs every connected game account in turn and shows a result for each. One failing account never stops the rest.",
             "**Access check for admins** (Accounts page): shows what access every login gets, lists the admin accounts, flags anything odd and offers safe fixes.",
         ],
         better=[
             "**Admin is stricter:** it only comes from an Active row whose Role says admin. Pending, removed or mistyped rows never count.",
             "**Teams follow the roster:** a player's team is read from the roster, so a stale team on their row cannot give the wrong access.",
             "**Changes apply quickly:** if an account is demoted, moved or removed, an open session loses the old access within about 20 seconds.",
         ]),
    dict(v="1.0-alpha.18", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Longer announcements",
         better=[
             "**Announcements keep their formatting:** admins can paste a long note straight from Discord (up to 3,900 characters) and the bold text, bullet points and blank lines stay. Long notes show their start with a Read more button.",
         ]),
    dict(v="1.0-alpha.17", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="More pages open to every team",
         added=[
             "**Trends for everyone:** every team login now has the Vej and Ladder trends. Before, they were admin only.",
             "**Ladder, Vej and Tier in every driver profile.**",
         ],
         better=[
             "**Live app looks like the new build:** the side menu, team icons and banners are on for everyone.",
         ]),
    dict(v="1.0-alpha.16", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Pages for every driver, claims for every name",
         added=[
             "**A page for every driver:** the PLLDrivers sheet now has a tab for each driver, not only those with an account. New ones start from what the stats sheet holds and fill in on the first game sync. Admins can add pages for new drivers with one button.",
             "**Claim when your names differ:** if your Discord name does not match your driver name, an admin lists your Discord ID once and the claim code works.",
         ],
         better=[
             "**Discord bot answers faster:** a slow lookup no longer holds up commands.",
         ]),
    dict(v="1.0-alpha.15", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Discord bot and safer profile claims",
         added=[
             "**Discord bot:** /standings, /rank, /next-race in the league server.",
             "**Claim with a Discord code:** type /link in the server, and the bot privately gives you a one-time code. Enter it when you claim your profile. It proves the Discord account is yours, replacing the shared team password. The app then gives you your Driver and team roles.",
         ]),
    dict(v="1.0-alpha.14", tag="ALPHA", date="Dec 6", series="1.0 Alpha", title="Release plan, announcements, feedback and Discord",
         added=[
             "**Version numbers:** this build is the start of the 1.0 line. Everything before it is filed as Pre-release.",
             "**Announcements:** admins can post a message that every player sees at the top of the app, and send it to Discord at the same time.",
             "**Send feedback:** every player can report a bug or suggest something from the menu. It lands in the sheet and in your Discord feedback channel.",
             "**Discord button:** one click from the menu to the league server.",
         ]),
    dict(v="1.0-alpha.13", tag="BETA", date="Dec 6", series="1.0 Alpha", title="Sign-in hardening",
         fixed=[
             "**Wrong-password lockout that a reload cannot reset:** after 6 wrong tries for a username in 15 minutes (or 80 across the whole app in 10), sign-in and profile claiming wait. The count now lives on the server, not in your browser tab.",
             "**Sign-in addresses expire sooner:** the signed token that can ride in the page address now lasts 3 days instead of 30 (the cookie still lasts 30).",
             "**Error messages:** players see a short, generic message when a Google write fails; admins still see the full detail.",
             "**Admin warning** appears if SESSION_SECRET is not set in Secrets.",
         ]),
    dict(v="1.0-alpha.12", tag="BETA", date="Dec 6", series="1.0 Alpha", title="Team-coloured car",
         added=[
             "**The Combos car takes your team's colours:** green for Edge, blue for BMW, red for Ferrari, ice blue for Snow, black and red for Carbon, violet for admin. The drawing also got a gloss highlight, side stripes and a rear light.",
         ]),
    dict(v="1.0-alpha.11", tag="BETA", date="Dec 6", series="1.0 Alpha", title="Game-style car, wallet in the menu",
         added=[
             "**New car on the Combos page:** a top-down car in the game's white and blue look, with the four tyre slots, front and rear wings. Parts sit on it as level pins: handling and anti-roll at the rear tyres, brake discs at the front, engine parts in the engine cover.",
         ],
         fixed=[
             "**Coins and Pit Bucks moved out of the header pill** into the side menu, right under your account card, one row per linked account.",
         ]),
    dict(v="1.0-alpha.10", tag="BETA", date="Dec 6", series="1.0 Alpha", title="Combo map is back, coins per account",
         added=[
             "**Combo map, redone:** parts on the left, combos on the right, and no lines until you pick something. Pick a combo to see a line from each part it needs (the weakest one is dotted red), or pick a part to see the combos it feeds. Everything else fades.",
             "**Coins and Pit Bucks per account:** with more than one game account linked, the header shows each account's coins and PB separately.",
         ]),
    dict(v="1.0-alpha.9", tag="BETA", date="Dec 6", series="1.0 Alpha", title="Combo page redesign and lighter reads",
         added=[
             "**New combo page:** a clean side-on car with a level pin on every part, and one card per combo listing the parts it needs, with - and + to try levels. Click a combo or a pin to light up what is linked. Filter by Engine, Handling, Aero or Reliability, and order by closest to the next step.",
         ],
         fixed=[
             "**Less confusing:** the crossing-lines map is gone. A red edge marks each combo's weakest part.",
             "**Fewer Google reads:** the saved-link list is shared for 20 seconds, the round banner only looks up your saved game session if the open request fails, and logos and styles are built once.",
         ]),
    dict(v="1.0-alpha.8", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Fewer Google reads on Sync",
         fixed=[
             "**Sync no longer trips Google's read limit:** tab lists are remembered for a few minutes instead of being fetched before every read and write, and the PLLDrivers sheet is opened once an hour.",
             "**A rate-limit pause that is long enough:** when Google still says 429, the app now waits 15, 30 and 45 seconds before trying again (the limit is per minute, so 2 seconds never helped).",
         ]),
    dict(v="1.0-alpha.7", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Dev points check",
         new=[
             "**Dev points check** on Sync: each Main part above level 10 is checked against the dev points invested in it, using the Point Cost table on the Car tab (level 13 takes 4, level 15 takes 9). It says OK, or which level the points add up to when they don't match.",
         ]),
    dict(v="1.0-alpha.6", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Queue card and phone layout",
         new=[
             "**Currently queued** card in the round banner: how many drivers are waiting for the next ranked round, and how many are racing now.",
         ],
         better=[
             "**Easier on a phone held upright:** tighter margins, a tab bar you swipe sideways, metric tiles two across, bigger tap targets, and the podium with 1st place on top.",
             "**Round banner swipes sideways** on narrow screens instead of stacking tall.",
             "**Combo diagram fits narrow screens** without sideways scrolling.",
         ]),
    dict(v="1.0-alpha.5", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Dev levels and the round banner",
         fixed=[
             "**Levels above 10 sync correctly:** Engine, Handling, Aero and Reliability were adding the dev points spent on top of the level the game already shows (15 read as 17, 12 as 15). They now match the game.",
             "**Round banner connects:** it uses its own socket client instead of an extra package. If the game can't be reached it now says why.",
         ]),
    dict(v="1.0-alpha.4", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Round timers banner",
         new=[
             "**Ranked round banner** under the header on every page: the map and type of the round in front of you with a live countdown, then the next two round types.",
             "**Daily race timer** beside it, counting down to the next daily race.",
         ],
         better=[
             "**Timers tick in your browser** and the schedule refreshes about every 20 seconds, so the page itself doesn't reload.",
             "**Honest about what the game shows:** only the next round's map is published, so later rounds show their type and say the map appears when the round opens.",
         ]),
    dict(v="1.0-alpha.3", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Several game accounts, tidier tables",
         new=[
             "**Several game accounts per profile:** connect up to 6 PLL accounts under one login. Each is sealed and synced on its own, and your first link keeps working.",
             "**Patch notes page** in the menu, with the whole history.",
             "**Teams page** ranked like Standings, with medals.",
         ],
         better=[
             "**Leaderboards re-sort on their own** when the sheet changes. Pair ranking uses your real pairs (the Current pairs tab).",
             "**Tables match everywhere,** with a dash where a value is missing and the top-15 chart in rank order.",
             "**Fewer Google requests** and about a dozen unused bits of code removed.",
         ]),
    dict(v="1.0-alpha.2", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Advice pages and game sync",
         new=[
             "**Connect my PLL account:** the game emails a 6-digit code and the app keeps only a sealed session. Sync now reads coins, car, driver, cards and ladder.",
             "**Sync fills everything:** driver page, car levels, driver stats, Stash and Loadout Log, and it says what it wrote.",
             "**Driver pages:** every sync writes that driver's own tab in the PLLDrivers sheet, with a small history of coins and Pit Bucks.",
             "**Coins and PB chip** in the header, updated the moment you press Sync now.",
             "**Stash and Loadout are advice pages:** what to sell and keep, and which skill and sponsor to run in each style.",
             "**Driver Skills advice:** where your next stat points help most, from four angles.",
             "**Trends:** Vej and Ladder by day, who is improving or slipping, and builds vs results.",
             "**Admins can edit Ranked:** map priority, pits, tire plans and team notes.",
             "**Car planner views:** Best value now, Combos, By section and Side by side.",
         ],
         better=[
             "**Recommendations lean on the data:** the better drivers, the league average and the Ranked maps, each weighted by how many drivers back it.",
             "**Card names match your sheet:** the game's names (Turbocharger) land on your rows (Turbo) instead of making new ones.",
             "**Stay signed in** also works when the browser refuses the cookie: the signed token rides in the page address.",
         ]),
    dict(v="1.0-alpha.1", tag="BETA", date="Dec 5", series="1.0 Alpha", title="Closed beta opens",
         new=[
             "**Menu layout (experimental):** Home, Build, Knowledge and Ranked in the left menu, with a page's sections right under it.",
             "**My profile:** tap your name for Profile and Account settings. Log out is there too.",
             "**View as (admins):** see the app the way a team login does.",
             "**New art:** a matching icon set, medals and hexagon tier badges, header art, and a new tab icon, all in team colours.",
             "**Ranked redesign:** maps coloured by priority, plus Strategy and Basic knowledge sections.",
             "**Snow team:** login, sky blue on black page and pairs.",
         ]),
]
