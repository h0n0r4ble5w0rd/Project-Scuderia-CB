# 🧪 PLL Assistant closed beta

The beta is the `beta` branch of this repo. The live app keeps running from `main`, so nothing here changes it.

## What is different in the beta
- **Admins only.** Anyone else who logs in sees a "closed beta" page and no data is loaded for them.
- **BETA chip** in the header, a warning on the login page, and the browser tab says "(beta)".
- **🧭 Menu layout (experimental):** the left menu holds Home, Profile, Knowledge and Ranked (plus an Admin group for admins: Synergy, Accounts, Trends). Home is the standings, with Teams as a sub section (admins see every team, a team login sees its own). The page is kept in the address (`?page=Ranked`), so a refresh stays put. The avatar card ("Logged in as") is the pill and drops down with My profile and Log out. Pages with sections open them right under the page in the menu (Home: Standings, Teams. Profile: Overview, Car Planner, Driver Skills, Loadout, Stash, Race data. Knowledge: Cards, Combos, Prices. Trends: Vej, Ladder, Builds vs results), and the section is kept in the address (`?page=Knowledge&sub=Combos`). A toggle at the bottom of the menu switches back to the old tabs.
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
