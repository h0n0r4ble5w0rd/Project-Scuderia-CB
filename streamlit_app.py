"""Pit Lane Legends assistant: password-locked Streamlit app on top of the PLLTrack / PLLStats Google Sheets."""
import hashlib
import hmac

import pandas as pd
import streamlit as st

st.set_page_config(page_title="PLL Assistant", page_icon="🏁", layout="wide")

TEAMS = ["Edge", "BMW", "Carbon", "Ferrari"]
PAIR_BLOCKS = {"Edge": (7, 14), "BMW": (18, 25), "Carbon": (29, 36), "Ferrari": (40, 47)}  # 1-based data rows on Pairs


def secrets_ok() -> bool:
    """Show a plain-language diagnosis (never any values) if required secrets are missing."""
    import os
    try:
        found = list(st.secrets.keys())
    except Exception as e:  # file missing or unparseable
        st.error("The secrets file could not be read.")
        st.code(str(e)[:300])
        found = None
    need = ["passwords", "gcp_service_account_json (or gcp_service_account)", "app"]
    has_gcp = found is not None and ("gcp_service_account_json" in found or "gcp_service_account" in found)
    if found is not None and "passwords" in found and "app" in found and has_gcp:
        return True
    cwd = os.getcwd()
    st.error("Secrets are not set up correctly, so the app cannot start.")
    st.write("**Sections found:**", found if found is not None else "none (file missing or broken)")
    st.write("**Sections required:**", need)
    st.write("**App is running from:**", cwd)
    for path in [os.path.join(cwd, ".streamlit", "secrets.toml"), os.path.expanduser("~/.streamlit/secrets.toml")]:
        st.write(f"`{path}` exists:", os.path.exists(path))
    st.info("Line 1 of the project secrets file must be exactly [passwords]. Stop the app (Ctrl+C) and start it again after saving.")
    return False


# ---------------------------------------------------------------- login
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
        role = st.selectbox("Team", ["Edge", "BMW", "Carbon", "Ferrari", "admin"])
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
    import json
    if "gcp_service_account_json" in st.secrets:
        info = json.loads(st.secrets["gcp_service_account_json"])
    else:
        info = dict(st.secrets["gcp_service_account"])
    return gspread.service_account_from_dict(info)


@st.cache_data(ttl=300, show_spinner="Reading sheets...")
def load():
    gc = client()
    track = gc.open_by_key(st.secrets["app"]["PLLTRACK_ID"])
    ovr = pd.DataFrame(track.worksheet("OVR").get_values("A1:K100", value_render_option="UNFORMATTED_VALUE"))
    ovr.columns = ovr.iloc[0]
    ovr = ovr[1:]
    ovr = ovr[ovr["Driver"].astype(str).str.strip() != ""].copy()
    for c in ["Daily AVG", "Ballast", "Daily Skill", "Ladder Skill", "Vej", "Composite", "Rank", "Tier"]:
        ovr[c] = pd.to_numeric(ovr[c], errors="coerce")
    teams = pd.DataFrame(track.worksheet("Teams").get_values("A4:I8"))
    teams.columns = teams.iloc[0]
    teams = teams[1:]
    pairs_raw = track.worksheet("Pairs").get_values("F1:O47")
    syn = pd.DataFrame(track.worksheet("Synergy").get_values("A4:E100"))
    syn.columns = syn.iloc[0]
    syn = syn[1:]
    syn = syn[syn["Driver 1"].astype(str).str.strip() != ""]
    return ovr, teams, pairs_raw, syn


def pairs_for(team, raw):
    lo, hi = PAIR_BLOCKS[team]
    cols = ["Pair", "Rank A", "Rank B", "Driver A", "Driver B", "Avg composite", "Spread", "Tier gap", "Ladder overlap", "Known synergy"]
    rows = []
    for r in raw[lo - 1:hi]:
        r = list(r) + [""] * (10 - len(r))
        if str(r[3]).strip():
            rows.append(r[:10])
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------- assistant
def assistant(ovr, teams_df, pairs_text, scope):
    key = st.secrets.get("anthropic", {}).get("api_key", "")
    if not key:
        st.info("Assistant is off. Add an Anthropic API key under [anthropic] in the app secrets to turn it on.")
        return
    import anthropic

    api = anthropic.Anthropic(api_key=key)
    model = st.secrets["anthropic"].get("model", "claude-sonnet-5-5")
    system = (
        "You are the race-league assistant for the game Pit Lane Legends. Lower placement and lower composite are better. "
        "Composite = geometric mean of Daily skill and Ladder skill (each divided by its median) multiplied by a small Vej factor. "
        "Data covers only a few days, so say when a conclusion rests on small samples. Never invent stats; if something is blank, say it is unknown. "
        f"You are talking to: {scope}. Use only the data below.\n\nRANKINGS:\n{ovr.to_csv(index=False)}\n\nTEAMS:\n{teams_df.to_csv(index=False)}\n\nPAIR SUGGESTIONS:\n{pairs_text}"
    )
    hist = st.session_state.setdefault("chat", [])
    for m in hist:
        st.chat_message(m["role"]).write(m["content"])
    q = st.chat_input("Ask about pairs, form, who to watch...")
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
    ovr, teams, pairs_raw, syn = load()

    with st.sidebar:
        st.write(f"Logged in as **{role}**")
        if st.button("Refresh data"):
            load.clear()
            st.rerun()
        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()
        st.caption("Data refreshes every 5 minutes. Lower is better everywhere.")

    st.title("🏁 PLL Assistant")
    mine = TEAMS if is_admin else [role]

    tabs = st.tabs(["Rankings", "Pairs", "Teams", "Synergy", "Assistant"])

    with tabs[0]:
        view = ovr if is_admin else ovr[ovr["Team"] == role]
        st.subheader("League rankings" if is_admin else f"{role} drivers")
        league = st.toggle("Show whole league", value=is_admin, disabled=is_admin)
        if league and not is_admin:
            st.caption("Other teams show rank, driver, team and composite only.")
            view = ovr[["Rank", "Driver", "Team", "Composite"]]
        st.dataframe(view.sort_values("Rank"), use_container_width=True, hide_index=True)
        if not ovr.empty:
            st.bar_chart(ovr.set_index("Driver")["Composite"].sort_values().head(15))

    with tabs[1]:
        st.caption("Best-overlap pairs from the PLLTrack Pairs tab (strategy is set in that sheet).")
        for t in mine:
            st.subheader(t)
            st.dataframe(pairs_for(t, pairs_raw), use_container_width=True, hide_index=True)

    with tabs[2]:
        show = teams if is_admin else teams[teams["Team"] == role]
        st.dataframe(show, use_container_width=True, hide_index=True)

    with tabs[3]:
        show = syn if is_admin else syn[syn["Team"] == role]
        st.dataframe(show, use_container_width=True, hide_index=True)

    with tabs[4]:
        scoped = ovr if is_admin else ovr[ovr["Team"] == role]
        scope = "admin (all teams)" if is_admin else f"team {role}; other teams' detail is hidden"
        pairs_text = "\n".join(pairs_for(t, pairs_raw).to_csv(index=False) for t in mine)
        t_df = teams if is_admin else teams[teams["Team"] == role]
        assistant(scoped, t_df, pairs_text, scope)


main()