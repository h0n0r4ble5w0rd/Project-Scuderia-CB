"""Pit Lane Legends assistant: password-locked Streamlit app on top of the PLLTrack / PLLStats Google Sheets."""
import datetime as dt
import hashlib
import hmac
import json
import os

import pandas as pd
import streamlit as st

import pll_logic as L

st.set_page_config(page_title="PLL Assistant", page_icon="🏁", layout="wide")

TEAMS = ["Edge", "BMW", "Carbon", "Ferrari"]
PAIR_BLOCKS = {"Edge": (7, 14), "BMW": (18, 25), "Carbon": (29, 36), "Ferrari": (40, 47)}  # 1-based data rows on Pairs
STAT_COLS = ["Pace", "Focus", "Control", "Craft", "Intel", "Nerve"]
MODES = ["Daily", "Ladder", "Vej", "Ranked", "Other"]
RARITIES = ["Bronze", "Silver", "Gold", "Platinum", "Diamond"]


# ---------------------------------------------------------------- secrets + login
def secrets_ok() -> bool:
    """Show a plain-language diagnosis (never any values) if required secrets are missing."""
    try:
        found = list(st.secrets.keys())
    except Exception as e:
        st.error("The secrets file could not be read.")
        st.code(str(e)[:300])
        found = None
    has_gcp = found is not None and ("gcp_service_account_json" in found or "gcp_service_account" in found)
    if found is not None and "passwords" in found and "app" in found and has_gcp:
        return True
    st.error("Secrets are not set up correctly, so the app cannot start.")
    st.write("**Sections found:**", found if found is not None else "none (file missing or broken)")
    st.write("**Sections required:**", ["passwords", "gcp_service_account_json (or gcp_service_account)", "app"])
    st.write("**App is running from:**", os.getcwd())
    return False


def check_password(role: str, password: str) -> bool:
    stored = st.secrets["passwords"].get(role)
    if not stored or "$" not in stored:
        return False
    salt, digest = stored.split("$", 1)
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200000).hex()
    return hmac.compare_digest(test, digest)


def login():
    if st.session_state.get("role"):
        return True
    st.title("🏁 PLL Assistant")
    st.caption("Enter your team password. Admin sees every team.")
    with st.form("login"):
        role = st.selectbox("Team", TEAMS + ["admin"])
        pw = st.text_input("Password", type="password")
        go = st.form_submit_button("Log in")
    if go:
        fails = st.session_state.get("fails", 0)
        if fails >= 5:
            st.error("Too many attempts. Reload the page in a few minutes.")
        elif check_password(role, pw):
            st.session_state["role"] = role
            st.session_state["fails"] = 0
            st.rerun()
        else:
            st.session_state["fails"] = fails + 1
            st.error("Wrong password.")
    return False


# ---------------------------------------------------------------- data
@st.cache_resource
def client():
    import gspread

    if "gcp_service_account_json" in st.secrets:
        info = json.loads(st.secrets["gcp_service_account_json"])
    else:
        info = dict(st.secrets["gcp_service_account"])
    return gspread.service_account_from_dict(info)


def to_df(grid, header_row=0):
    if not grid:
        return pd.DataFrame()
    cols = [str(c) for c in grid[header_row]]
    if len(grid) <= header_row + 1:
        return pd.DataFrame(columns=cols)
    width = len(cols)
    rows = [(r + [""] * width)[:width] for r in grid[header_row + 1:]]
    return pd.DataFrame(rows, columns=cols)


@st.cache_data(ttl=300, show_spinner="Reading sheets...")
def load():
    gc = client()
    track = gc.open_by_key(st.secrets["app"]["PLLTRACK_ID"])
    stats = gc.open_by_key(st.secrets["app"]["PLLSTATS_ID"])

    ovr = to_df(track.worksheet("OVR").get_values("A1:K100", value_render_option="UNFORMATTED_VALUE"))
    ovr = ovr[ovr["Driver"].astype(str).str.strip() != ""].copy()
    for c in ["Daily AVG", "Ballast", "Daily Skill", "Ladder Skill", "Vej", "Composite", "Rank", "Tier"]:
        ovr[c] = pd.to_numeric(ovr[c], errors="coerce")
    teams = to_df(track.worksheet("Teams").get_values("A4:I8"))
    pairs_raw = track.worksheet("Pairs").get_values("F1:O47")
    syn = to_df(track.worksheet("Synergy").get_values("A4:E100"))
    syn = syn[syn["Driver 1"].astype(str).str.strip() != ""]

    drivers = to_df(stats.worksheet("Driver").get_values("A1:I60"))
    drivers = drivers[drivers["Driver"].astype(str).str.strip() != ""]
    car = to_df(stats.worksheet("Car").get_values("A1:Z60"))
    car = car[car["Driver"].astype(str).str.strip() != ""]
    costs = L.parse_costs(stats.worksheet("Car").get_values("AA1:AJ60"))
    skills = to_df(stats.worksheet("Skills").get_values("A1:W400"))
    skills = skills[skills["Name"].astype(str).str.strip() != ""]
    sponsors = to_df(stats.worksheet("Sponsors").get_values("A1:G200"))
    sponsors = sponsors[sponsors["Name"].astype(str).str.strip() != ""]
    ranked = to_df(stats.worksheet("Ranked").get_values("A1:V60"))
    ranked = ranked[ranked["Map"].astype(str).str.strip() != ""]
    log = to_df(stats.worksheet("Loadout Log").get_values("A1:J2000"))
    log = log[log["Driver"].astype(str).str.strip() != ""] if not log.empty else log
    return dict(ovr=ovr, teams=teams, pairs=pairs_raw, syn=syn, drivers=drivers, car=car, costs=costs,
                skills=skills, sponsors=sponsors, ranked=ranked, log=log)


def pairs_for(team, raw):
    lo, hi = PAIR_BLOCKS[team]
    cols = ["Pair", "Rank A", "Rank B", "Driver A", "Driver B", "Avg composite", "Spread", "Tier gap", "Ladder overlap", "Known synergy"]
    rows = []
    for r in raw[lo - 1:hi]:
        r = list(r) + [""] * (10 - len(r))
        if str(r[3]).strip():
            rows.append(r[:10])
    return pd.DataFrame(rows, columns=cols)


def append_row(sheet_key, tab, row):
    ss = client().open_by_key(st.secrets["app"][sheet_key])
    ss.worksheet(tab).append_row(row, value_input_option="USER_ENTERED")
    load.clear()


# ---------------------------------------------------------------- sections
def tab_my_driver(d, mine_drivers, role):
    st.subheader("My driver")
    if not mine_drivers:
        st.info("No drivers found for this login.")
        return
    name = st.selectbox("Driver", mine_drivers, key="md_driver")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Driver stats**")
        row = d["drivers"][d["drivers"]["Driver"] == name]
        if row.empty or all(str(row.iloc[0][s]).strip() == "" for s in STAT_COLS):
            st.caption("No stats on file for this driver.")
        else:
            st.dataframe(row.drop(columns=["Driver"]), hide_index=True, width="stretch")
            weak = [s for s in STAT_COLS if str(row.iloc[0][s]).strip() and L.num(row.iloc[0][s]) <= 5]
            if weak:
                st.caption("Stats at 5 or below: " + ", ".join(weak))
        o = d["ovr"][d["ovr"]["Driver"] == name]
        if not o.empty:
            st.markdown("**Standing**")
            st.dataframe(o[["Rank", "Composite", "Daily AVG", "Ladder Skill", "Vej", "Tier"]], hide_index=True, width="stretch")
    with c2:
        st.markdown("**Current loadout (latest log entry)**")
        lg = d["log"]
        mine = lg[lg["Driver"] == name] if not lg.empty else lg
        if mine is None or mine.empty:
            st.caption("No loadout logged yet. Use the Combos tab to log one.")
        else:
            last = mine.iloc[-1]
            st.write(f"Skill: **{last['Skill']} {last['Skill rarity']}**  |  Sponsor: **{last['Sponsor']} {last['Sponsor rarity']}**")
            st.caption(f"Logged {last['Date']}")
    levels = car_levels(d, name)
    if levels is None:
        st.warning("No car data on file for this driver (cost figures below assume level 0).")
        levels = {p: 0 for p in car_parts(d)}
    st.markdown("**Car combos: cheapest way to unlock or complete each one**")
    st.caption("Combos need every listed part at level 5 or higher; they reach full strength with every part at 10.")
    rows = []
    for c in L.combo_status(levels, d["costs"]["combos"]):
        rows.append({"Combo": c["name"], "Needs": " + ".join(c["parts"]), "Lowest part": int(c["lowest"]), "Status": c["status"],
                     "Coins to unlock (all 5)": L.unlock_cost(d["costs"], levels, c["parts"], 5),
                     "Coins to complete (all 10)": L.unlock_cost(d["costs"], levels, c["parts"], 10), "Boost": c["boosts"]})
    if rows:
        st.dataframe(pd.DataFrame(rows).sort_values("Coins to unlock (all 5)"), hide_index=True, width="stretch")
    st.markdown("**Track guidance (Ranked tab)**")
    st.dataframe(d["ranked"], hide_index=True, width="stretch")


def car_parts(d):
    return [c for c in d["car"].columns if c not in ("Driver", "Team")]


def car_levels(d, name):
    r = d["car"][d["car"]["Driver"] == name]
    if r.empty:
        return None
    r = r.iloc[0]
    vals = {p: str(r[p]).strip() for p in car_parts(d)}
    if all(v == "" for v in vals.values()):
        return None
    return {p: int(L.num(v)) for p, v in vals.items()}


def tab_planner(d, mine_drivers, role):
    st.subheader("Car planner")
    st.caption("Set target levels to see the coin cost and which combos you would unlock. Prices come from the Car tab of PLLStats. Blank prices in the sheet count as 0.")
    if not mine_drivers:
        st.info("No drivers found for this login.")
        return
    name = st.selectbox("Driver", mine_drivers, key="pl_driver")
    cur = car_levels(d, name)
    if cur is None:
        st.warning("No car data on file for this driver. Edit the Current column to match the real car.")
        cur = {p: 0 for p in car_parts(d)}
    base = pd.DataFrame({"Part": list(cur), "Group": [L.part_group(p) for p in cur], "Current": list(cur.values()), "Target": list(cur.values())})
    ed = st.data_editor(base, hide_index=True, width="stretch", key=f"plan_{name}",
                        disabled=["Part", "Group"],
                        column_config={"Current": st.column_config.NumberColumn(min_value=0, max_value=20, step=1),
                                       "Target": st.column_config.NumberColumn(min_value=0, max_value=20, step=1)})
    cur2 = dict(zip(ed["Part"], ed["Current"].astype(int)))
    tgt = dict(zip(ed["Part"], ed["Target"].astype(int)))
    bad = [p for p in tgt if (L.part_group(p) != "Main" and tgt[p] > 10)]
    if bad:
        st.error("Only Main parts (Engine, Handling, Aerodynamics, Reliability) go above level 10: " + ", ".join(bad))
        return
    by_group, total, pts = L.plan_cost(d["costs"], cur2, tgt)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total coins", f"{total:,.0f}")
    m2.metric("Main", f"{by_group['Main']:,.0f}")
    m3.metric("Subs", f"{by_group['Sub']:,.0f}")
    m4.metric("Pit", f"{by_group['Pit']:,.0f}")
    st.caption(f"Main dev points above level 10: {pts:,.0f}")
    rows = L.combo_status(tgt, d["costs"]["combos"])
    now = {c["name"]: c["status"] for c in L.combo_status(cur2, d["costs"]["combos"])}
    st.markdown("**Combos at your target levels**")
    st.dataframe(pd.DataFrame([{"Combo": c["name"], "Needs": " + ".join(c["parts"]), "Now": now.get(c["name"], ""), "At target": c["status"], "Boost": c["boosts"]} for c in rows]),
                 hide_index=True, width="stretch")
    with st.form("save_plan"):
        pname = st.text_input("Plan name", value="Plan")
        notes = st.text_input("Notes")
        if st.form_submit_button("Save plan"):
            levels = "; ".join(f"{p}={tgt[p]}" for p in tgt)
            active = ", ".join(c["name"] for c in rows if c["status"] != "Locked")
            try:
                append_row("PLLSTATS_ID", "Car Plans", [str(dt.date.today()), team_of(d, name), name, pname, total, pts, levels, active, notes])
                st.success("Plan saved to the Car Plans tab.")
            except Exception as e:
                st.error(f"Could not save: {e}")
    plans = None
    try:
        plans = to_df(client().open_by_key(st.secrets["app"]["PLLSTATS_ID"]).worksheet("Car Plans").get_values("A1:I500"))
    except Exception:
        pass
    if plans is not None and not plans.empty:
        plans = plans[plans["Driver"] == name]
        if not plans.empty:
            st.markdown("**Saved plans for this driver**")
            st.dataframe(plans.drop(columns=["Team"]), hide_index=True, width="stretch")


def team_of(d, name):
    r = d["drivers"][d["drivers"]["Driver"] == name]
    return r.iloc[0]["Team"] if not r.empty else ""


def tab_cards(d):
    st.subheader("Cards")
    kind = st.radio("Show", ["Skills", "Sponsors"], horizontal=True)
    df = d["skills"] if kind == "Skills" else d["sponsors"]
    f1, f2 = st.columns(2)
    names = f1.multiselect("Name", sorted(df["Name"].unique()))
    rar = f2.multiselect("Rarity", [r for r in RARITIES if r in set(df["Rarity"])])
    if kind == "Skills":
        eff = [c for c in df.columns if c not in ("Name", "Rarity", "Type")]
        want = st.multiselect("Has effect", eff)
    out = df.copy()
    if names:
        out = out[out["Name"].isin(names)]
    if rar:
        out = out[out["Rarity"].isin(rar)]
    if kind == "Skills" and want:
        for w in want:
            out = out[out[w].astype(str).str.strip() != ""]
    keep = [c for c in out.columns if c in ("Name", "Rarity", "Type") or (out[c].astype(str).str.strip() != "").any()]
    st.dataframe(out[keep], hide_index=True, width="stretch")
    st.caption("A * is a multiplier and is usually a drawback (for example Mistake rate or Form Swing). Card data is still being filled in.")


def tab_combos(d, mine_drivers, role):
    st.subheader("Combos")
    st.markdown("**Skill + sponsor results logged by drivers**")
    lg = d["log"]
    if lg is not None and not lg.empty:
        view = lg if role == "admin" else lg[lg["Team"] == role]
        res = L.combos_from_log(view.to_dict("records"))
    else:
        res = []
    if res:
        mn = st.slider("Minimum runs", 1, 10, 1)
        rdf = pd.DataFrame([r for r in res if r["Runs"] >= mn])
        st.dataframe(rdf, hide_index=True, width="stretch")
        st.caption("Lower average placement is better. Small run counts are not reliable.")
    else:
        st.info("No results logged yet. Log a loadout with a placement below and this table fills in.")
    st.markdown("**Log a loadout**")
    if not mine_drivers:
        return
    sk, sp = d["skills"], d["sponsors"]
    with st.form("log_loadout"):
        c1, c2, c3 = st.columns(3)
        name = c1.selectbox("Driver", mine_drivers)
        mode = c2.selectbox("Mode", MODES)
        place = c3.text_input("Placement (leave blank to just record the loadout)")
        c4, c5, c6, c7 = st.columns(4)
        skill = c4.selectbox("Skill", sorted(sk["Name"].unique()))
        srar = c5.selectbox("Skill rarity", RARITIES, index=2)
        spon = c6.selectbox("Sponsor", sorted(sp["Name"].unique()))
        sprar = c7.selectbox("Sponsor rarity", RARITIES, index=2)
        notes = st.text_input("Notes")
        if st.form_submit_button("Save"):
            if place.strip() and not place.strip().isdigit():
                st.error("Placement must be a whole number.")
            else:
                try:
                    append_row("PLLSTATS_ID", "Loadout Log", [str(dt.date.today()), team_of(d, name), name, mode, skill, srar, spon, sprar, place.strip(), notes])
                    st.success("Saved.")
                except Exception as e:
                    st.error(f"Could not save: {e}")
    st.markdown("**Car combos (from the Car tab)**")
    st.dataframe(pd.DataFrame(d["costs"]["combos"]), hide_index=True, width="stretch")


def tab_prices(d):
    st.subheader("Upgrade prices")
    c = d["costs"]
    lv = pd.DataFrame(c["level"]).T
    lv.index.name = "Level"
    st.markdown("**Coin price to reach each level** (Main/Pit apply to Engine, Handling, Aerodynamics, Reliability and the four Pit parts; Sub apply to the other 16 parts)")
    st.dataframe(lv.reset_index(), hide_index=True, width="stretch")
    st.caption("Blank prices in the sheet are shown as 0. Dev columns are listed exactly as the sheet gives them.")
    if c["totals"]:
        st.markdown("**Cost to max out a car (from the sheet)**")
        st.dataframe(pd.DataFrame({"Section": list(c["totals"]), "Cost": list(c["totals"].values())}), hide_index=True, width="stretch")
    if c["dev_points"]:
        st.markdown("**Main parts above level 10: dev points per level**")
        st.dataframe(pd.DataFrame({"Main level": list(c["dev_points"]), "Point cost": list(c["dev_points"].values())}), hide_index=True, width="stretch")


def tab_assistant(d, scope_drivers, scope_label, pairs_text):
    key = st.secrets.get("anthropic", {}).get("api_key", "")
    if not key:
        st.info("Assistant is off. Add an Anthropic API key under [anthropic] in the app secrets to turn it on.")
        return
    import anthropic

    api = anthropic.Anthropic(api_key=key)
    model = st.secrets["anthropic"].get("model", "claude-sonnet-5-5")
    ovr = d["ovr"][d["ovr"]["Driver"].isin(scope_drivers)]
    stats = d["drivers"][d["drivers"]["Driver"].isin(scope_drivers)]
    car = d["car"][d["car"]["Driver"].isin(scope_drivers)]
    combos = pd.DataFrame(d["costs"]["combos"])
    system = (
        "You are the race-league assistant for the game Pit Lane Legends. Lower placement and composite are better. "
        "Data covers only a few days, so say when a conclusion rests on small samples. Never invent stats, prices or card values; "
        "if something is blank, say it is unknown. Car part levels cost coins as given in the price table. Combos need all listed parts at 5+. "
        f"You are talking to: {scope_label}. Use only the data below.\n\nRANKINGS:\n{ovr.to_csv(index=False)}\n\nDRIVER STATS:\n{stats.to_csv(index=False)}"
        f"\n\nCAR LEVELS:\n{car.to_csv(index=False)}\n\nCAR COMBOS:\n{combos.to_csv(index=False)}\n\nPRICES (level: Main/Pit, Sub, Dev):\n"
        f"{pd.DataFrame(d['costs']['level']).T.to_csv()}\n\nPAIRS:\n{pairs_text}"
    )
    hist = st.session_state.setdefault("chat", [])
    for m in hist:
        st.chat_message(m["role"]).write(m["content"])
    q = st.chat_input("Ask about builds, combos, prices, pairs...")
    if q:
        if len(hist) >= 40:
            st.warning("Chat is long; press Clear chat.")
            return
        hist.append({"role": "user", "content": q})
        st.chat_message("user").write(q)
        resp = api.messages.create(model=model, max_tokens=900, system=system, messages=hist)
        a = resp.content[0].text
        hist.append({"role": "assistant", "content": a})
        st.chat_message("assistant").write(a)
    if hist and st.button("Clear chat"):
        st.session_state["chat"] = []
        st.rerun()


# ---------------------------------------------------------------- main
def main():
    if not secrets_ok():
        return
    if not login():
        return
    role = st.session_state["role"]
    is_admin = role == "admin"
    d = load()
    ovr, teams, pairs_raw, syn = d["ovr"], d["teams"], d["pairs"], d["syn"]
    mine = TEAMS if is_admin else [role]
    mine_drivers = sorted(d["drivers"][d["drivers"]["Team"].isin(mine)]["Driver"].unique())

    with st.sidebar:
        st.write(f"Logged in as **{role}**")
        if st.button("Refresh data"):
            load.clear()
            st.rerun()
        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()
        st.caption("Data refreshes every 5 minutes. Lower placement is better.")

    st.title("🏁 PLL Assistant")
    tabs = st.tabs(["My Driver", "Car Planner", "Cards", "Combos", "Prices", "Rankings", "Pairs", "Teams", "Synergy", "Assistant"])

    with tabs[0]:
        tab_my_driver(d, mine_drivers, role)
    with tabs[1]:
        tab_planner(d, mine_drivers, role)
    with tabs[2]:
        tab_cards(d)
    with tabs[3]:
        tab_combos(d, mine_drivers, role)
    with tabs[4]:
        tab_prices(d)
    with tabs[5]:
        view = ovr if is_admin else ovr[ovr["Team"] == role]
        league = st.toggle("Show whole league", value=is_admin, disabled=is_admin)
        if league and not is_admin:
            st.caption("Other teams show rank, driver, team and composite only.")
            view = ovr[["Rank", "Driver", "Team", "Composite"]]
        st.dataframe(view.sort_values("Rank"), hide_index=True, width="stretch")
        if not ovr.empty:
            st.bar_chart(ovr.set_index("Driver")["Composite"].sort_values().head(15))
    with tabs[6]:
        st.caption("Best-overlap pairs from the PLLTrack Pairs tab (strategy is set in that sheet).")
        for t in mine:
            st.subheader(t)
            st.dataframe(pairs_for(t, pairs_raw), hide_index=True, width="stretch")
    with tabs[7]:
        show = teams if is_admin else teams[teams["Team"] == role]
        st.dataframe(show, hide_index=True, width="stretch")
    with tabs[8]:
        show = syn if is_admin else syn[syn["Team"] == role]
        st.dataframe(show, hide_index=True, width="stretch")
    with tabs[9]:
        scope = "admin (all teams)" if is_admin else f"team {role}; other teams' detail is hidden"
        pairs_text = "\n".join(pairs_for(t, pairs_raw).to_csv(index=False) for t in mine)
        tab_assistant(d, mine_drivers, scope, pairs_text)


main()
